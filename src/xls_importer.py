"""Importador de listas de estudantes exportadas do Portal do Docente (.xls, .xlsx, .csv)."""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
import re
from typing import Any


@dataclass
class ImportResult:
    """Resultado estruturado da leitura de uma planilha do Portal do Docente."""

    nome_curso: str = ""
    tipo_curso: str = ""
    turno: str = ""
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


def import_student_list(file_path: str | Path) -> ImportResult:
    """
    Lê a planilha de Lista de Estudantes do Portal do Docente e retorna:
    - nome do curso (buscado de MÓDULO ou EVENTO/CURSO)
    - turno (MATUTINO / VESPERTINO / NOTURNO)
    - docente e escola
    - lista de alunos (matrícula, nome, e-mail)
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Arquivo não encontrado: {path}")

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
