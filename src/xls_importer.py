"""Importador de listas de estudantes exportadas do Portal do Docente (.pdf, .xls, .xlsx, .csv)."""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
import re
from typing import Any


@dataclass
class ImportResult:
    """Resultado estruturado da leitura de um PDF ou planilha do Portal do Docente."""

    nome_curso: str = ""
    tipo_curso: str = ""
    turno: str = ""
    codigo_evento: str = ""
    docente: str = ""
    escola: str = ""
    alunos: list[dict[str, str]] = field(default_factory=list)
    arquivo_origem: str = ""


class _SimpleHTMLTableParser(HTMLParser):
    """Fallback para arquivos .xls que na verdade são tabelas HTML (comum em portais web)."""

    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self._current_row: list[str] | None = None
        self._current_cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t == "tr":
            self._current_row = []
        elif t in ("td", "th") and self._current_row is not None:
            self._current_cell = []

    def handle_data(self, data: str) -> None:
        if self._current_cell is not None:
            self._current_cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("td", "th") and self._current_cell is not None and self._current_row is not None:
            self._current_row.append("".join(self._current_cell).strip())
            self._current_cell = None
        elif t == "tr" and self._current_row is not None:
            self.rows.append(self._current_row)
            self._current_row = None


def _clean_cell(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, float):
        if val.is_integer():
            return str(int(val))
        return str(val).strip()
    return str(val).strip()


def _read_rows_xls(path: Path) -> list[list[str]]:
    import xlrd  # type: ignore

    wb = xlrd.open_workbook(str(path), ignore_workbook_corruption=True)
    all_rows: list[list[str]] = []
    for sheet in wb.sheets():
        for r in range(sheet.nrows):
            all_rows.append([_clean_cell(sheet.cell_value(r, c)) for c in range(sheet.ncols)])
    return all_rows


def _read_rows_xlsx(path: Path) -> list[list[str]]:
    import openpyxl  # type: ignore

    wb = openpyxl.load_workbook(str(path), data_only=True, read_only=True)
    all_rows: list[list[str]] = []
    try:
        for sheet in wb.worksheets:
            for row in sheet.iter_rows(values_only=True):
                all_rows.append([_clean_cell(v) for v in row])
    finally:
        wb.close()
    return all_rows


def _read_rows_html(path: Path) -> list[list[str]]:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        text = raw.decode("latin-1", errors="replace")

    parser = _SimpleHTMLTableParser()
    parser.feed(text)
    return parser.rows


def _read_rows_csv(path: Path) -> list[list[str]]:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        text = raw.decode("latin-1", errors="replace")

    # Detecta separador entre vírgula e ponto-e-vírgula
    sample = text[:4096]
    delimiter = ";" if sample.count(";") > sample.count(",") else ","
    reader = csv.reader(text.splitlines(), delimiter=delimiter)
    return [[_clean_cell(c) for c in row] for row in reader]


def _load_spreadsheet_rows(path: Path) -> list[list[str]]:
    suffix = path.suffix.lower()
    errors: list[str] = []

    if suffix == ".xlsx":
        try:
            return _read_rows_xlsx(path)
        except Exception as exc:
            errors.append(f"xlsx: {exc}")

    if suffix in (".xls", ""):
        try:
            return _read_rows_xls(path)
        except Exception as exc:
            errors.append(f"xls: {exc}")
            # Alguns sistemas exportam HTML ou XLSX com extensão .xls
            try:
                rows = _read_rows_html(path)
                if rows:
                    return rows
            except Exception as html_exc:
                errors.append(f"html: {html_exc}")
            try:
                return _read_rows_xlsx(path)
            except Exception as xlsx_exc:
                errors.append(f"xlsx-fallback: {xlsx_exc}")

    if suffix == ".csv":
        try:
            return _read_rows_csv(path)
        except Exception as exc:
            errors.append(f"csv: {exc}")

    # Tentativa genérica caso a extensão seja diferente
    for reader in (_read_rows_xls, _read_rows_xlsx, _read_rows_csv, _read_rows_html):
        try:
            rows = reader(path)
            if rows:
                return rows
        except Exception:
            continue

    raise ValueError(
        "Não foi possível ler o arquivo selecionado. "
        "Verifique se é uma planilha válida (.xls, .xlsx ou .csv).\n"
        f"Detalhes: {'; '.join(errors)}"
    )


def _strip_leading_code(text: str) -> str:
    """Remove prefixo numérico opcional como '11 - ' mantendo o nome legível."""
    cleaned = re.sub(r"^\s*\d+\s*-\s*", "", text).strip()
    return cleaned if cleaned else text.strip()


def _normalize_turno(text: str) -> str:
    up = text.upper()
    if "MATUT" in up or "MANH" in up:
        return "MATUTINO"
    if "VESPERT" in up or "TARDE" in up:
        return "VESPERTINO"
    if "NOTUR" in up or "NOITE" in up:
        return "NOTURNO"
    return ""


def _detect_tipo_curso(text: str) -> str:
    up = text.upper()
    # Ignora o nome institucional do SENAI no cabeçalho ("SERVIÇO NACIONAL DE APRENDIZAGEM INDUSTRIAL")
    if "SERVIÇO NACIONAL DE APRENDIZAGEM" in up or "SERVICO NACIONAL DE APRENDIZAGEM" in up:
        return ""
    if "APRENDIZ" in up:
        return "APRENDIZAGEM"
    if "QUALIFIC" in up or "APERFEI" in up or "INICIA" in up:
        return "QUALIFICAÇÃO"
    if "TÉCNIC" in up or "TECNIC" in up:
        return "TÉCNICO"
    return ""


def _is_label_or_noise(text: str) -> bool:
    up = text.upper().strip(" .:-")
    noise_prefixes = (
        "DATA INÍCIO",
        "DATA INICIO",
        "CARGA HORÁRIA",
        "CARGA HORARIA",
        "HORA INÍCIO",
        "HORA INICIO",
        "TURNO",
        "ETAPA",
        "DOCENTE",
        "MÓDULO",
        "MODULO",
        "EVENTO/CURSO",
        "PÁGINA",
        "PAGINA",
        "PORTAL DO DOCENTE",
    )
    return any(up.startswith(p) for p in noise_prefixes)


def _extract_value_near_label(rows: list[list[str]], row_idx: int, col_idx: int) -> str:
    """Procura o valor associado a um rótulo na mesma linha (à direita) ou na linha de baixo."""
    row = rows[row_idx]
    # 1) Na mesma linha, à direita do rótulo
    for c in range(col_idx + 1, len(row)):
        val = row[c].strip()
        if not val:
            continue
        if _is_label_or_noise(val):
            break
        return val

    # 2) Na linha seguinte (comum no Portal do Docente para EVENTO/CURSO e MÓDULO)
    if row_idx + 1 < len(rows):
        next_row = rows[row_idx + 1]
        for val in next_row:
            v = val.strip()
            if not v:
                continue
            if _is_label_or_noise(v):
                continue
            return v

    return ""


def _is_student_header_row(non_empty: list[str]) -> bool:
    joined = " ".join(non_empty).upper()
    return "NOME DO ALUNO" in joined or ("ALUNO" in joined and ("MATR" in joined or "Nº" in joined))


def _is_footer_or_header_noise(non_empty: list[str]) -> bool:
    joined = " ".join(non_empty).upper()
    skip_markers = (
        "PORTAL DO DOCENTE",
        "NOME DO ALUNO",
        "SENAI - SERVIÇO",
        "SENAI - SERVICO",
        "ESCOLA SENAI",
        "EVENTO/CURSO",
        "CARGA HORÁRIA",
        "CARGA HORARIA",
        "DATA INÍCIO",
        "DATA INICIO",
        "HORA INÍCIO",
        "HORA INICIO",
        "DOCENTE",
        "ETAPA",
        "MÓDULO",
        "MODULO",
        "PÁGINA:",
        "PAGINA:",
    )
    return any(marker in joined for marker in skip_markers)


def _looks_like_matricula(token: str) -> bool:
    cleaned = token.replace(".", "").replace("-", "").strip()
    return cleaned.isdigit() and 3 <= len(cleaned) <= 15


def _looks_like_email(token: str) -> bool:
    return "@" in token and "." in token and " " not in token.strip()


def _looks_like_student_name(token: str) -> bool:
    t = token.strip()
    if len(t) < 3 or _looks_like_email(t) or _looks_like_matricula(t):
        return False
    # Precisa ter letras e não ser um horário/número
    letters = sum(1 for ch in t if ch.isalpha())
    return letters >= 3


def _strip_pdf_trailing_labels(text: str) -> str:
    """Remove rótulos da coluna direita que podem aparecer grudados no fim da linha no PDF."""
    cleaned = re.split(
        r"\b(?:Turma|Turno|DATA\s+IN[ÍI]CIO|DATA\s+T[ÉE]RMINO|Carga\s+hor[áa]ria|HORA\s+IN[ÍI]CIO|HORA\s+T[ÉE]RMINO)\s*:?",
        text,
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0]
    return cleaned.strip(" .:-")


def _extract_pdf_pages_text(path: Path) -> list[str]:
    """Extrai o texto de todas as páginas de um arquivo PDF usando o motor QtPdf (PDFium)."""
    from PySide6.QtPdf import QPdfDocument

    doc = QPdfDocument()
    err = doc.load(str(path))
    if err != QPdfDocument.Error.None_:
        raise ValueError(
            "Não foi possível abrir o arquivo PDF selecionado. "
            "Verifique se o PDF não está corrompido ou protegido por senha."
        )
    try:
        pages: list[str] = []
        for idx in range(doc.pageCount()):
            pages.append(doc.getAllText(idx).text() or "")
        return pages
    finally:
        doc.close()


def _import_student_list_pdf(path: Path) -> ImportResult:
    """
    Lê a Listagem de Alunos em PDF exportada do Portal do Docente do SENAI.
    Extrai automaticamente:
    - codigo_evento (somente os números antes da barra em EVENTO/CURSO)
    - tipo_curso (de MODALIDADE)
    - nome_curso (de MÓDULO, com fallback para EVENTO/CURSO)
    - turno (MATUTINO / VESPERTINO / NOTURNO)
    - docente, escola e todos os alunos (inclusive em PDFs com múltiplas páginas).
    """
    pages_text = _extract_pdf_pages_text(path)
    if not pages_text or not any(p.strip() for p in pages_text):
        raise ValueError(
            "O arquivo PDF não contém texto legível.\n"
            "Baixe o PDF diretamente da guia Alunos no Portal do Docente."
        )

    result = ImportResult(arquivo_origem=path.name)

    # 1) Metadados do cabeçalho (da primeira página, antes da tabela de alunos)
    first_lines = [ln.strip() for ln in pages_text[0].splitlines() if ln.strip()]
    header_end = len(first_lines)
    for i, ln in enumerate(first_lines):
        up = ln.upper()
        if "NOME DO ALUNO" in up or ("ALUNO" in up and ("E-MAIL" in up or "EMAIL" in up or "Nº" in up)):
            header_end = i
            break
    header_lines = first_lines[:header_end]

    evento_curso_nome = ""
    modulo_nome = ""
    evento_line_idx: int | None = None
    modalidade_line_idx: int | None = None

    for idx, ln in enumerate(header_lines):
        up = ln.upper()

        # Escola SENAI
        if "ESCOLA SENAI" in up and not result.escola:
            result.escola = ln.strip()

        # Turno (em qualquer linha do cabeçalho: ex. "... Turma: 00002/202 VESPERTINO" ou "Turno: MATUTINO")
        if not result.turno:
            m_turno = re.search(r"\b(MATUTINO|VESPERTINO|NOTURNO)\b", up)
            if m_turno:
                result.turno = m_turno.group(1)

        # EVENTO/CURSO: ex. "104520/12345 - NOME DO CURSO Turma: ..."
        if not result.codigo_evento:
            m_ev = re.search(r"(?:EVENTO/CURSO[\.\s:]*)?(\d{4,12})\s*/\s*(\d{2,10})\s*-\s*(.+)", ln, flags=re.IGNORECASE)
            if m_ev:
                result.codigo_evento = m_ev.group(1).strip()
                evento_curso_nome = _strip_pdf_trailing_labels(m_ev.group(3))
                evento_line_idx = idx

        # MÓDULO explícito na mesma linha (caso outro layout junte rótulo + valor)
        if not modulo_nome and re.match(r"^M[ÓO]DULO\b", up):
            after = re.sub(r"^M[ÓO]DULO[\.\s:]*", "", ln, flags=re.IGNORECASE).strip()
            after = _strip_pdf_trailing_labels(after)
            if after and len(_strip_leading_code(after)) >= 4:
                modulo_nome = _strip_leading_code(after)

        # MODALIDADE (detecta APRENDIZAGEM / QUALIFICAÇÃO / TÉCNICO ignorando título do SENAI)
        if not result.tipo_curso:
            tc = _detect_tipo_curso(ln)
            if tc:
                result.tipo_curso = tc
                modalidade_line_idx = idx

        # DOCENTE explícito na mesma linha
        if not result.docente and re.match(r"^DOCENTE\b", up):
            after_doc = re.sub(r"^DOCENTE[\.\s:]*", "", ln, flags=re.IGNORECASE).strip()
            after_doc = _strip_pdf_trailing_labels(after_doc)
            if after_doc and len(after_doc) >= 4:
                result.docente = after_doc

    # No layout padrão do Portal do Docente (rótulos empilhados à esquerda e valores empilhados à direita),
    # a linha do MÓDULO vem logo após MODALIDADE (ou após EVENTO/CURSO) no formato "12345 - NOME DO CURSO"
    if not modulo_nome:
        start_search = (
            modalidade_line_idx + 1
            if modalidade_line_idx is not None
            else (evento_line_idx + 1 if evento_line_idx is not None else 0)
        )
        for idx in range(start_search, len(header_lines)):
            ln = header_lines[idx]
            up = ln.upper()
            if "FASE ESCOLAR" in up or "ESCOLA SENAI" in up or "CARGA HOR" in up:
                continue
            m_mod = re.match(r"^\s*(\d{2,8})\s*-\s*(.+)$", ln)
            if m_mod:
                cand = _strip_pdf_trailing_labels(m_mod.group(2))
                # Ignora se for linha de modalidade repetida
                if _detect_tipo_curso(cand) and ("FORM." in cand.upper() or "BÁSICA" in cand.upper() or "BASICA" in cand.upper()):
                    continue
                if len(cand) >= 4:
                    modulo_nome = cand
                    break

    # Nome do Curso: prioriza MÓDULO (mais detalhado), fallback para EVENTO/CURSO
    if modulo_nome:
        result.nome_curso = modulo_nome
    elif evento_curso_nome:
        result.nome_curso = evento_curso_nome

    # Docente: busca no rodapé ("Por: 1000 - NOME DO DOCENTE Página: 1") se ainda não encontrou
    if not result.docente:
        for ln in reversed(first_lines):
            m_por = re.search(r"\bPor:\s*(.+?)(?:\s+P[áa]gina\s*:|\s*$)", ln, flags=re.IGNORECASE)
            if m_por:
                result.docente = m_por.group(1).strip()
                break

    # 2) Extrai estudantes de TODAS as páginas do PDF
    seen_keys: set[str] = set()
    for page_txt in pages_text:
        lines = [ln.strip() for ln in page_txt.splitlines() if ln.strip()]
        in_table = False
        for ln in lines:
            up = ln.upper()
            if "NOME DO ALUNO" in up or ("ALUNO" in up and ("E-MAIL" in up or "EMAIL" in up or "Nº" in up)):
                in_table = True
                continue
            if not in_table:
                continue
            if "PORTAL DO DOCENTE" in up or up.startswith("PÁGINA") or up.startswith("PAGINA"):
                continue

            # Formato padrão: "2900001 NOME DO ESTUDANTE email@dominio.com" (e-mail opcional)
            m_st = re.match(r"^\s*(\d{4,15})\s+(.+?)\s*$", ln)
            if not m_st:
                continue

            matricula = m_st.group(1).strip()
            rest = m_st.group(2).strip()
            email = ""

            m_email = re.search(r"\s+(\S+@\S+\.\S+)\s*$", rest)
            if m_email:
                email = m_email.group(1).strip()
                rest = rest[: m_email.start()].strip()

            nome = rest.strip()
            if _looks_like_student_name(nome):
                dedup_key = f"{matricula}|{nome.upper()}"
                if dedup_key not in seen_keys:
                    seen_keys.add(dedup_key)
                    result.alunos.append(
                        {
                            "matricula": matricula,
                            "nome": nome,
                            "email": email,
                        }
                    )

    if not result.alunos:
        raise ValueError(
            "Nenhum estudante foi encontrado no PDF selecionado.\n"
            "Verifique se o arquivo é a Listagem de Alunos baixada da guia Alunos no Portal do Docente."
        )

    return result


def import_student_list(file_path: str | Path) -> ImportResult:
    """
    Lê a Lista de Estudantes do Portal do Docente (PDF ou planilha .xls/.xlsx/.csv) e retorna:
    - código do evento (quando disponível no PDF)
    - nome do curso (buscado de MÓDULO ou EVENTO/CURSO)
    - tipo de curso (APRENDIZAGEM / QUALIFICAÇÃO / TÉCNICO)
    - turno (MATUTINO / VESPERTINO / NOTURNO)
    - docente e escola
    - lista de alunos (matrícula, nome, e-mail)
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Arquivo não encontrado: {path}")

    if path.suffix.lower() == ".pdf":
        return _import_student_list_pdf(path)

    rows = _load_spreadsheet_rows(path)
    result = ImportResult(arquivo_origem=path.name)

    evento_curso = ""
    modulo = ""
    header_found_idx: int | None = None

    # 1) Varre o cabeçalho em busca de metadados e do início da lista de alunos
    for r_idx, row in enumerate(rows):
        non_empty = [c for c in row if c]
        if not non_empty:
            continue

        if _is_student_header_row(non_empty):
            if header_found_idx is None:
                header_found_idx = r_idx
            continue

        # Metadados só antes da tabela de alunos (ou no topo de páginas)
        if header_found_idx is None:
            for c_idx, cell in enumerate(row):
                if not cell:
                    continue
                up = cell.upper()

                if "ESCOLA SENAI" in up and not result.escola:
                    result.escola = cell.strip()

                if up.startswith("TURNO") or "TURNO:" in up:
                    # 1) Mesma célula ("Turno: VESPERTINO")
                    turno_val = _normalize_turno(cell)
                    # 2) À direita na mesma linha
                    if not turno_val:
                        for c2 in range(c_idx + 1, len(row)):
                            if row[c2]:
                                turno_val = _normalize_turno(row[c2])
                                if turno_val:
                                    break
                    # 3) Na linha abaixo (caso o relatório quebre o turno na linha seguinte)
                    if not turno_val and r_idx + 1 < len(rows):
                        for val_below in rows[r_idx + 1]:
                            if val_below:
                                turno_val = _normalize_turno(val_below)
                                if turno_val:
                                    break
                    if turno_val and not result.turno:
                        result.turno = turno_val

                # Fallback: célula isolada no cabeçalho contendo exatamente o turno
                if not result.turno and up.strip() in (
                    "MATUTINO",
                    "VESPERTINO",
                    "NOTURNO",
                    "MANHÃ",
                    "MANHA",
                    "TARDE",
                    "NOITE",
                ):
                    result.turno = _normalize_turno(up)

                if "EVENTO/CURSO" in up and not evento_curso:
                    evento_curso = _extract_value_near_label(rows, r_idx, c_idx)

                if (up.startswith("MÓDULO") or up.startswith("MODULO")) and not modulo:
                    val = _extract_value_near_label(rows, r_idx, c_idx)
                    if val and not re.match(r"^\d+:\d+", val):
                        modulo = val

                if up.startswith("DOCENTE") and not result.docente:
                    result.docente = _extract_value_near_label(rows, r_idx, c_idx)

    # Escolhe o melhor nome de curso: prioriza MÓDULO se vier preenchido com nome real,
    # senão usa EVENTO/CURSO
    if modulo and len(_strip_leading_code(modulo)) >= 4:
        result.nome_curso = _strip_leading_code(modulo)
    elif evento_curso:
        result.nome_curso = _strip_leading_code(evento_curso)

    # Detecta o tipo de curso quando mencionado no cabeçalho
    result.tipo_curso = _detect_tipo_curso(evento_curso) or _detect_tipo_curso(modulo)

    # 2) Extrai os alunos a partir da linha de cabeçalho (ou da planilha toda como fallback)
    start_row = (header_found_idx + 1) if header_found_idx is not None else 0
    seen_keys: set[str] = set()

    for r_idx in range(start_row, len(rows)):
        non_empty = [c.strip() for c in rows[r_idx] if c and c.strip()]
        if not non_empty:
            continue
        if _is_footer_or_header_noise(non_empty):
            continue

        matricula = ""
        nome = ""
        email = ""

        for token in non_empty:
            if not matricula and _looks_like_matricula(token):
                matricula = token.replace(".0", "").strip()
            elif not email and _looks_like_email(token):
                email = token.strip()
            elif not nome and _looks_like_student_name(token):
                nome = token.strip()

        if nome:
            dedup_key = f"{matricula}|{nome.upper()}"
            if dedup_key not in seen_keys:
                seen_keys.add(dedup_key)
                result.alunos.append(
                    {
                        "matricula": matricula,
                        "nome": nome,
                        "email": email,
                    }
                )

    if not result.alunos:
        raise ValueError(
            "Nenhum estudante foi encontrado na planilha selecionada.\n"
            "Verifique se o arquivo é a Lista de Estudantes exportada do Portal do Docente."
        )

    return result
