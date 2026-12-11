"""Gerador de relatórios em PDF (A4 Paisagem) com QPdfWriter nativo do PySide6."""

from __future__ import annotations

import base64
from datetime import datetime
import html
from pathlib import Path
from typing import Any

from PySide6.QtCore import QMarginsF, QSizeF
from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter, QTextDocument

from storage import (
    calcular_nota_avaliacao,
    calcular_total_aluno_uc,
    calcular_situacao,
    contar_situacoes_uc,
    ensure_uc_structure,
    format_turma_title,
    valor_por_aula,
)
from version import (
    APP_VERSION,
    CONTINUA_SHORT_LABELS,
    SOFT_SKILLS_MODES,
    get_asset_path,
)

_MODE_LABELS = dict(SOFT_SKILLS_MODES)


def _fmt_num(val: float | None) -> str:
    if val is None:
        return "—"
    rounded = round(float(val), 2)
    if rounded.is_integer():
        return str(int(rounded))
    return f"{rounded:.2f}".rstrip("0").rstrip(".").replace(".", ",")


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
    <div style="background-color: #F3F6FA; border: 1px solid #D5DFEA; padding: 8px 12px; margin-bottom: 10px;">
      <div style="font-size: 13px; font-weight: bold; color: #102A43;">{titulo_turma}</div>
      <div style="font-size: 11px; color: #486581; margin-top: 2px;">
        <b>Tipo de Curso:</b> {tipo}{evento_html} &nbsp;|&nbsp; <b>Estudantes:</b> {len(turma.get('alunos', []))}{docente_html}
      </div>
      {uc_html}
    </div>
    """


def _build_uc_section_html(turma: dict[str, Any], uc: dict[str, Any]) -> str:
    ensure_uc_structure(uc)
    alunos = turma.get("alunos", [])
    avaliacoes = uc.get("avaliacoes", [])
    contagem = contar_situacoes_uc(turma, uc)
    ss_mode = _MODE_LABELS.get(uc.get("soft_skills_mode", "manual"), "Manual")

    summary_html = f"""
    <table width="100%" cellspacing="0" cellpadding="4" style="margin-bottom: 8px; font-size: 10.5px;">
      <tr>
        <td align="left" style="color: #486581;">
          <b>Modo Soft Skills:</b> {html.escape(ss_mode)}
          &nbsp;&nbsp;|&nbsp;&nbsp;
          <b>Critérios de Situação:</b> 0–39 Reprovado &nbsp;•&nbsp; 40–59 Recuperação &nbsp;•&nbsp; 60–100 Aprovado
        </td>
        <td align="right">
          <span style="background-color:#DCFCE7; color:#166534; padding:2px 8px; font-weight:bold;">Aprovados: {contagem['APROVADO']}</span>
          &nbsp;
          <span style="background-color:#FEF3C7; color:#92400E; padding:2px 8px; font-weight:bold;">Recuperação: {contagem['RECUPERAÇÃO']}</span>
          &nbsp;
          <span style="background-color:#FEE2E2; color:#991B1B; padding:2px 8px; font-weight:bold;">Reprovados: {contagem['REPROVADO']}</span>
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
        tag_cont = " [Contínua]" if av.get("continua") else ""
        ths.append(
            f'<th align="center">{html.escape(av["nome"])}<br/>'
            f'<span style="font-weight:normal; font-size:9px;">({_fmt_num(av["valor"])} pts{tag_cont})</span></th>'
        )
    ths.append('<th width="62" align="center">TOTAL<br/><span style="font-weight:normal; font-size:9px;">(100 pts)</span></th>')
    ths.append('<th width="96" align="center">SITUAÇÃO</th>')

    rows_html = []
    for idx, aluno in enumerate(alunos, start=1):
        row_bg = "#F8FAFC" if idx % 2 == 0 else "#FFFFFF"
        tds = [
            f'<td align="center" style="color:#486581;">{idx}</td>',
            f'<td align="left"><b>{html.escape(aluno.get("nome", ""))}</b></td>',
        ]
        for av in avaliacoes:
            nota = calcular_nota_avaliacao(uc, aluno["id"], av)
            tds.append(f'<td align="center">{_fmt_num(nota)}</td>')

        total = calcular_total_aluno_uc(uc, aluno["id"])
        sit = calcular_situacao(total)
        sbg, sfg = _status_style(sit)
        tds.append(f'<td align="center"><b>{_fmt_num(total)}</b></td>')
        tds.append(
            f'<td align="center" style="background-color:{sbg}; color:{sfg}; font-weight:bold;">{sit}</td>'
        )
        rows_html.append(f'<tr style="background-color:{row_bg};">{"".join(tds)}</tr>')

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

    # Detalhamento opcional de avaliações contínuas (por aula)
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
        for idx, aluno in enumerate(alunos, start=1):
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
            ctds.append(f'<td align="center"><b>{_fmt_num(nota_av)}</b></td>')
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
    # Ajusta a largura da página do documento para caber perfeitamente em A4 Paisagem a 150 DPI
    page_rect = writer.pageLayout().paintRectPixels(writer.resolution())
    doc.setPageSize(QSizeF(page_rect.width(), page_rect.height()))
    doc.setHtml(full_html)
    doc.print_(writer)
    return path


def export_uc_pdf(
    turma: dict[str, Any], uc: dict[str, Any], dest_path: str | Path
) -> Path:
    """Gera o relatório em PDF de uma Unidade Curricular específica."""
    body = _build_header_html(turma, uc.get("nome", "Unidade Curricular"))
    body += _build_uc_section_html(turma, uc)
    full_html = f"<html><head><meta charset='utf-8'></head><body>{body}</body></html>"
    return _render_html_to_pdf(full_html, dest_path)


def export_turma_pdf(turma: dict[str, Any], dest_path: str | Path) -> Path:
    """Gera o relatório completo em PDF de uma turma (todas as Unidades Curriculares)."""
    ucs = turma.get("ucs", [])
    sections: list[str] = []

    if not ucs:
        header = _build_header_html(turma)
        alunos = turma.get("alunos", [])
        rows = []
        for idx, al in enumerate(alunos, start=1):
            bg = "#F8FAFC" if idx % 2 == 0 else "#FFFFFF"
            rows.append(
                f'<tr style="background-color:{bg};"><td align="center">{idx}</td>'
                f'<td>{html.escape(al.get("nome", ""))}</td>'
                f'<td>{html.escape(al.get("email", "") or "—")}</td></tr>'
            )
        sections.append(
            header
            + '<div style="margin-bottom:8px; font-size:11px; color:#486581;">Nenhuma Unidade Curricular cadastrada ainda. Lista de estudantes da turma:</div>'
            + '<table width="100%" cellspacing="0" cellpadding="5" border="1" style="border-collapse:collapse; border-color:#CBD5E1; font-size:10.5px;">'
            + '<thead><tr style="background-color:#004A8F; color:#FFFFFF;">'
            + '<th width="40">#</th><th align="left">Nome do Aluno</th><th align="left">E-mail</th></tr></thead>'
            + f'<tbody>{"".join(rows)}</tbody></table>'
        )
    else:
        for i, uc in enumerate(ucs):
            pb = ' style="page-break-before: always;"' if i > 0 else ""
            block = (
                f"<div{pb}>"
                + _build_header_html(turma, uc.get("nome", f"Unidade Curricular {i + 1}"))
                + _build_uc_section_html(turma, uc)
                + "</div>"
            )
            sections.append(block)

    full_html = f"<html><head><meta charset='utf-8'></head><body>{''.join(sections)}</body></html>"
    return _render_html_to_pdf(full_html, dest_path)
