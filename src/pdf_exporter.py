"""Gerador de relatórios em PDF (Simplificado ou Detalhado, A4 Paisagem) com QPdfWriter."""

from __future__ import annotations

import base64
from datetime import datetime
import html
from pathlib import Path
from typing import Any

from PySide6.QtCore import QMarginsF, QSizeF, Qt
from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter, QTextDocument
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from storage import (
    alunos_ativos,
    alunos_evadidos,
    arredondar_nota,
    calcular_nota_avaliacao,
    calcular_situacao,
    calcular_total_aluno_uc,
    contar_situacoes_uc,
    ensure_uc_structure,
    format_turma_title,
    valor_por_aula,
)
from version import (
    APP_VERSION,
    CONTINUA_SHORT_LABELS,
    get_asset_path,
)


class PdfModeDialog(QDialog):
    """Janela para escolher entre Relatório PDF Simplificado ou Detalhado."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Tipo de Relatório em PDF")
        self.setModal(True)
        self.setMinimumWidth(470)
        self.selected_mode: str | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 18)
        layout.setSpacing(14)

        title = QLabel("Escolha o modelo do relatório em PDF")
        title.setStyleSheet("font-size: 16px; font-weight: 700;")
        layout.addWidget(title)

        sub = QLabel(
            "Selecione se deseja emitir somente a tabela resumida de notas ou incluir "
            "também o detalhamento de cada aula contínua:"
        )
        sub.setObjectName("SectionHint")
        sub.setWordWrap(True)
        layout.addWidget(sub)

        # Opção 1: Simplificado
        card_simp = QFrame()
        card_simp.setObjectName("Card")
        cs_lay = QHBoxLayout(card_simp)
        cs_lay.setContentsMargins(14, 12, 14, 12)
        cs_lay.setSpacing(12)
        cs_info = QVBoxLayout()
        cs_info.setSpacing(2)
        cs_t = QLabel("📄  Relatório Simplificado")
        cs_t.setStyleSheet("font-size: 14px; font-weight: 700;")
        cs_d = QLabel(
            "Somente a tabela principal com as notas finais, total e situação de cada aluno."
        )
        cs_d.setObjectName("SectionHint")
        cs_d.setWordWrap(True)
        cs_info.addWidget(cs_t)
        cs_info.addWidget(cs_d)
        cs_lay.addLayout(cs_info, 1)

        btn_simp = QPushButton("Simplificado")
        btn_simp.setObjectName("PrimaryButton")
        btn_simp.setCursor(Qt.PointingHandCursor)
        btn_simp.setMinimumWidth(120)
        btn_simp.clicked.connect(lambda: self._pick("simplificado"))
        cs_lay.addWidget(btn_simp)
        layout.addWidget(card_simp)

        # Opção 2: Detalhado
        card_det = QFrame()
        card_det.setObjectName("Card")
        cd_lay = QHBoxLayout(card_det)
        cd_lay.setContentsMargins(14, 12, 14, 12)
        cd_lay.setSpacing(12)
        cd_info = QVBoxLayout()
        cd_info.setSpacing(2)
        cd_t = QLabel("📋  Relatório Detalhado")
        cd_t.setStyleSheet("font-size: 14px; font-weight: 700;")
        cd_d = QLabel(
            "Tabela principal + detalhamento de todas as aulas e conceitos das avaliações contínuas."
        )
        cd_d.setObjectName("SectionHint")
        cd_d.setWordWrap(True)
        cd_info.addWidget(cd_t)
        cd_info.addWidget(cd_d)
        cd_lay.addLayout(cd_info, 1)

        btn_det = QPushButton("Detalhado")
        btn_det.setObjectName("AccentButton")
        btn_det.setCursor(Qt.PointingHandCursor)
        btn_det.setMinimumWidth(120)
        btn_det.clicked.connect(lambda: self._pick("detalhado"))
        cd_lay.addWidget(btn_det)
        layout.addWidget(card_det)

        cancel_row = QHBoxLayout()
        cancel_row.addStretch(1)
        cancel_btn = QPushButton("Cancelar")
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)
        cancel_row.addWidget(cancel_btn)
        layout.addLayout(cancel_row)

    def _pick(self, mode: str) -> None:
        self.selected_mode = mode
        self.accept()


def choose_pdf_mode(parent: QWidget | None = None) -> str | None:
    """Abre a janela de seleção e retorna 'simplificado', 'detalhado' ou None."""
    dlg = PdfModeDialog(parent)
    if dlg.exec() == QDialog.Accepted:
        return dlg.selected_mode
    return None


def _fmt_num(val: float | None) -> str:
    if val is None:
        return "—"
    rounded = round(float(val), 2)
    if rounded.is_integer():
        return str(int(rounded))
    return f"{rounded:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def _fmt_grade(val: float | None) -> str:
    """Formata notas sem casas decimais (arredondamento escolar: ,5 para cima)."""
    if val is None:
        return "—"
    return str(arredondar_nota(val))


def _img_data_uri(filename: str) -> str:
    p = get_asset_path(filename)
    if not p.exists():
        return ""
    ext = p.suffix.lower().lstrip(".")
    mime = "image/jpeg" if ext in ("jpg", "jpeg") else "image/png"
    b64 = base64.b64encode(p.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _status_style(situacao: str) -> tuple[str, str]:
    if situacao == "APROVADO":
        return "#DCFCE7", "#166534"
    if situacao == "RECUPERAÇÃO":
        return "#FEF3C7", "#92400E"
    return "#FEE2E2", "#991B1B"


def _concept_style(conceito: str) -> tuple[str, str]:
    if conceito == "pleno":
        return "#DCFCE7", "#166534"
    if conceito == "parcial":
        return "#FEF3C7", "#92400E"
    if conceito == "nao_atendeu":
        return "#FEE2E2", "#991B1B"
    if conceito == "ausente":
        return "#E2E8F0", "#475569"
    return "#FFFFFF", "#64748B"


def _build_header_html(turma: dict[str, Any], uc_nome: str | None = None) -> str:
    senai_uri = _img_data_uri("senai_cor_completo.png")
    bolinha_uri = _img_data_uri("bolinha_avatar.png")
    emitido = datetime.now().strftime("%d/%m/%Y às %H:%M")

    senai_tag = f'<img src="{senai_uri}" height="38" />' if senai_uri else "<b>SENAI</b>"
    bolinha_tag = (
        f'<img src="{bolinha_uri}" width="26" height="26" style="vertical-align: middle;" />'
        if bolinha_uri
        else ""
    )

    titulo_turma = html.escape(format_turma_title(turma))
    tipo = html.escape(turma.get("tipo_curso") or "—")
    cod_ev = html.escape((turma.get("codigo_evento") or "").strip())
    evento_html = f" &nbsp;|&nbsp; <b>Código do Evento:</b> {cod_ev}" if cod_ev else ""
    docente = html.escape(turma.get("docente") or "")
    docente_html = f" &nbsp;|&nbsp; <b>Docente:</b> {docente}" if docente else ""

    qtd_ativos = len(alunos_ativos(turma))
    qtd_ev = len(alunos_evadidos(turma))
    ev_count_html = f" ({qtd_ev} evadido(s))" if qtd_ev > 0 else ""

    uc_html = (
        f'<div style="margin-top:4px; font-size:13px; color:#004A8F;"><b>Unidade Curricular:</b> {html.escape(uc_nome)}</div>'
        if uc_nome
        else ""
    )

    return f"""
    <table width="100%" cellspacing="0" cellpadding="0" style="border-bottom: 2px solid #004A8F; padding-bottom: 8px; margin-bottom: 10px;">
      <tr>
        <td align="left" valign="middle" width="32%">{senai_tag}</td>
        <td align="center" valign="middle" width="40%">
          <div style="font-size: 16px; font-weight: bold; color: #004A8F;">ADAS – Relatório de Notas</div>
          <div style="font-size: 10px; color: #486581;">Acompanhamento de Alunos do SENAI • {APP_VERSION}</div>
        </td>
        <td align="right" valign="middle" width="28%">
          <div style="font-size: 10px; color: #486581;">Emitido em {emitido}</div>
          <div style="font-size: 10px; color: #102A43; margin-top: 3px;">
            {bolinha_tag} &nbsp;Desenvolvido por <b>Tiago Bolinha</b>
          </div>
        </td>
      </tr>
    </table>
    <div style="background-color: #F3F6FA; border: 1px solid #D5DFEA; padding: 8px 12px; margin-bottom: 8px;">
      <div style="font-size: 13px; font-weight: bold; color: #102A43;">{titulo_turma}</div>
      <div style="font-size: 11px; color: #486581; margin-top: 2px;">
        <b>Tipo de Curso:</b> {tipo}{evento_html} &nbsp;|&nbsp; <b>Estudantes ativos:</b> {qtd_ativos}{ev_count_html}{docente_html}
      </div>
      {uc_html}
    </div>
    """


def _build_uc_section_html(
    turma: dict[str, Any], uc: dict[str, Any], detailed: bool = True
) -> str:
    ensure_uc_structure(uc)
    ativos = alunos_ativos(turma)
    evadidos = alunos_evadidos(turma)
    avaliacoes = uc.get("avaliacoes", [])
    contagem = contar_situacoes_uc(turma, uc)

    ev_badge = (
        f'&nbsp;<span style="background-color:#FEE2E2; color:#991B1B; padding:2px 8px; font-weight:bold;">Evadidos: {contagem["EVADIDO"]}</span>'
        if contagem.get("EVADIDO", 0) > 0
        else ""
    )

    # Sem textos de Modo Soft Skills nem Critérios de Situação (conforme solicitado!)
    summary_html = f"""
    <table width="100%" cellspacing="0" cellpadding="4" style="margin-bottom: 6px; font-size: 10.5px;">
      <tr>
        <td align="right">
          <span style="background-color:#DCFCE7; color:#166534; padding:2px 8px; font-weight:bold;">Aprovados: {contagem['APROVADO']}</span>
          &nbsp;
          <span style="background-color:#FEF3C7; color:#92400E; padding:2px 8px; font-weight:bold;">Recuperação: {contagem['RECUPERAÇÃO']}</span>
          &nbsp;
          <span style="background-color:#FEE2E2; color:#991B1B; padding:2px 8px; font-weight:bold;">Reprovados: {contagem['REPROVADO']}</span>
          {ev_badge}
        </td>
      </tr>
    </table>
    """

    # Cabeçalho da tabela principal
    ths = [
        '<th width="34" align="center">#</th>',
        '<th align="left">Nome do Aluno</th>',
    ]
    for av in avaliacoes:
        tag_cont = " [Contínua]" if (detailed and av.get("continua")) else ""
        ths.append(
            f'<th align="center">{html.escape(av["nome"])}<br/>'
            f'<span style="font-weight:normal; font-size:9px;">({_fmt_num(av["valor"])} pts{tag_cont})</span></th>'
        )
    ths.append(
        '<th width="62" align="center">TOTAL<br/><span style="font-weight:normal; font-size:9px;">(100 pts)</span></th>'
    )
    ths.append('<th width="96" align="center">SITUAÇÃO</th>')

    rows_html: list[str] = []
    seq = 1

    # 1) Alunos ativos
    for aluno in ativos:
        row_bg = "#F8FAFC" if seq % 2 == 0 else "#FFFFFF"
        tds = [
            f'<td align="center" style="color:#486581;">{seq}</td>',
            f'<td align="left"><b>{html.escape(aluno.get("nome", ""))}</b></td>',
        ]
        for av in avaliacoes:
            nota = calcular_nota_avaliacao(uc, aluno["id"], av)
            tds.append(f'<td align="center">{_fmt_grade(nota)}</td>')

        total = calcular_total_aluno_uc(uc, aluno["id"])
        sit = calcular_situacao(total)
        sbg, sfg = _status_style(sit)
        tds.append(f'<td align="center"><b>{_fmt_grade(total)}</b></td>')
        tds.append(
            f'<td align="center" style="background-color:{sbg}; color:{sfg}; font-weight:bold;">{sit}</td>'
        )
        rows_html.append(f'<tr style="background-color:{row_bg};">{"".join(tds)}</tr>')
        seq += 1

    # 2) Alunos evadidos no final da tabela, em vermelho, com EVADIDO somente na coluna Situação
    for aluno in evadidos:
        tds = [
            f'<td align="center" style="color:#991B1B; font-weight:bold;">{seq}</td>',
            f'<td align="left" style="color:#991B1B;"><b>{html.escape(aluno.get("nome", ""))}</b></td>',
        ]
        for _av in avaliacoes:
            tds.append('<td align="center" style="color:#991B1B;">—</td>')
        tds.append('<td align="center" style="color:#991B1B;">—</td>')
        tds.append(
            '<td align="center" style="background-color:#FEE2E2; color:#991B1B; font-weight:bold;">EVADIDO</td>'
        )
        rows_html.append(f'<tr style="background-color:#FEF2F2;">{"".join(tds)}</tr>')
        seq += 1

    main_table = f"""
    <table width="100%" cellspacing="0" cellpadding="5" border="1" style="border-collapse: collapse; border-color: #CBD5E1; font-size: 10.5px;">
      <thead>
        <tr style="background-color: #004A8F; color: #FFFFFF; font-weight: bold;">
          {"".join(ths)}
        </tr>
      </thead>
      <tbody>
        {"".join(rows_html)}
      </tbody>
    </table>
    """

    # No modo Simplificado, retorna somente a tabela principal!
    if not detailed:
        return summary_html + main_table

    # No modo Detalhado, inclui as tabelas de aulas contínuas abaixo
    cont_sections: list[str] = []
    for av in avaliacoes:
        if not av.get("continua") or not av.get("aulas"):
            continue
        aulas = av["aulas"]
        v_aula = valor_por_aula(av)
        cths = ['<th width="34" align="center">#</th>', '<th align="left">Nome do Aluno</th>']
        for aula in aulas:
            cths.append(
                f'<th align="center">{html.escape(aula["nome"])}<br/>'
                f'<span style="font-weight:normal; font-size:8.5px;">({_fmt_num(v_aula)} pts)</span></th>'
            )
        cths.append(
            f'<th width="68" align="center">Nota<br/><span style="font-weight:normal; font-size:8.5px;">({_fmt_num(av["valor"])} pts)</span></th>'
        )

        crows = []
        for idx, aluno in enumerate(ativos, start=1):
            row_bg = "#F8FAFC" if idx % 2 == 0 else "#FFFFFF"
            av_map = uc.get("notas_continuas", {}).get(aluno["id"], {}).get(av["id"], {})
            ctds = [
                f'<td align="center" style="color:#486581;">{idx}</td>',
                f'<td align="left">{html.escape(aluno.get("nome", ""))}</td>',
            ]
            for aula in aulas:
                conceito = av_map.get(aula["id"], "")
                label = CONTINUA_SHORT_LABELS.get(conceito, "—")
                cbg, cfg = _concept_style(conceito)
                ctds.append(
                    f'<td align="center" style="background-color:{cbg}; color:{cfg}; font-size:9.5px;">{label}</td>'
                )
            nota_av = calcular_nota_avaliacao(uc, aluno["id"], av)
            ctds.append(f'<td align="center"><b>{_fmt_grade(nota_av)}</b></td>')
            crows.append(f'<tr style="background-color:{row_bg};">{"".join(ctds)}</tr>')

        cont_sections.append(
            f"""
            <div style="margin-top: 14px; font-size: 11.5px; font-weight: bold; color: #004A8F;">
              Detalhamento da Avaliação Contínua: {html.escape(av['nome'])} ({_fmt_num(av['valor'])} pts • {len(aulas)} aula(s) × {_fmt_num(v_aula)} pts)
            </div>
            <table width="100%" cellspacing="0" cellpadding="4" border="1" style="margin-top: 4px; border-collapse: collapse; border-color: #CBD5E1; font-size: 10px;">
              <thead>
                <tr style="background-color: #1E40AF; color: #FFFFFF; font-weight: bold;">
                  {"".join(cths)}
                </tr>
              </thead>
              <tbody>
                {"".join(crows)}
              </tbody>
            </table>
            """
        )

    return summary_html + main_table + "".join(cont_sections)


def _render_html_to_pdf(full_html: str, dest_path: str | Path) -> Path:
    path = Path(dest_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    writer = QPdfWriter(str(path))
    layout = QPageLayout(
        QPageSize(QPageSize.A4),
        QPageLayout.Landscape,
        QMarginsF(12, 12, 12, 12),
        QPageLayout.Millimeter,
    )
    writer.setPageLayout(layout)
    writer.setResolution(150)

    doc = QTextDocument()
    doc.setDefaultStyleSheet("body { font-family: 'Segoe UI', Arial, sans-serif; color: #102A43; }")
    page_rect = writer.pageLayout().paintRectPixels(writer.resolution())
    doc.setPageSize(QSizeF(page_rect.width(), page_rect.height()))
    doc.setHtml(full_html)
    doc.print_(writer)
    return path


def export_uc_pdf(
    turma: dict[str, Any],
    uc: dict[str, Any],
    dest_path: str | Path,
    detailed: bool = True,
) -> Path:
    """Gera o relatório em PDF (Simplificado ou Detalhado) de uma Unidade Curricular."""
    body = _build_header_html(turma, uc.get("nome", "Unidade Curricular"))
    body += _build_uc_section_html(turma, uc, detailed=detailed)
    full_html = f"<html><head><meta charset='utf-8'></head><body>{body}</body></html>"
    return _render_html_to_pdf(full_html, dest_path)


def export_turma_pdf(
    turma: dict[str, Any],
    dest_path: str | Path,
    detailed: bool = True,
) -> Path:
    """Gera o relatório completo em PDF de uma turma (todas as Unidades Curriculares)."""
    ucs = turma.get("ucs", [])
    sections: list[str] = []

    if not ucs:
        header = _build_header_html(turma)
        ativos = alunos_ativos(turma)
        evadidos = alunos_evadidos(turma)
        rows = []
        seq = 1
        for al in ativos:
            bg = "#F8FAFC" if seq % 2 == 0 else "#FFFFFF"
            rows.append(
                f'<tr style="background-color:{bg};"><td align="center">{seq}</td>'
                f'<td><b>{html.escape(al.get("nome", ""))}</b></td>'
                f'<td align="center" style="background-color:#DCFCE7; color:#166534; font-weight:bold;">ATIVO</td></tr>'
            )
            seq += 1
        for al in evadidos:
            rows.append(
                f'<tr style="background-color:#FEF2F2;"><td align="center" style="color:#991B1B; font-weight:bold;">{seq}</td>'
                f'<td style="color:#991B1B;"><b>{html.escape(al.get("nome", ""))}</b></td>'
                f'<td align="center" style="background-color:#FEE2E2; color:#991B1B; font-weight:bold;">EVADIDO</td></tr>'
            )
            seq += 1
        sections.append(
            header
            + '<div style="margin-bottom:8px; font-size:11px; color:#486581;">Nenhuma Unidade Curricular cadastrada ainda. Lista de estudantes da turma:</div>'
            + '<table width="100%" cellspacing="0" cellpadding="5" border="1" style="border-collapse:collapse; border-color:#CBD5E1; font-size:10.5px;">'
            + '<thead><tr style="background-color:#004A8F; color:#FFFFFF;">'
            + '<th width="40">#</th><th align="left">Nome do Aluno</th><th width="110" align="center">SITUAÇÃO</th></tr></thead>'
            + f'<tbody>{"".join(rows)}</tbody></table>'
        )
    else:
        for i, uc in enumerate(ucs):
            pb = ' style="page-break-before: always;"' if i > 0 else ""
            block = (
                f"<div{pb}>"
                + _build_header_html(turma, uc.get("nome", f"Unidade Curricular {i + 1}"))
                + _build_uc_section_html(turma, uc, detailed=detailed)
                + "</div>"
            )
            sections.append(block)

    full_html = f"<html><head><meta charset='utf-8'></head><body>{''.join(sections)}</body></html>"
    return _render_html_to_pdf(full_html, dest_path)
