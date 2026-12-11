"""Tela da Lista de Notas da Unidade Curricular (v0.4.0: scroll protegido, cores por aula, largura 100% e animação baralho)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from PySide6.QtCore import QEasingCurve, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QAction, QBrush, QColor, QCursor, QFont, QPainter
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from pdf_exporter import export_uc_pdf
from storage import (
    DataStore,
    calcular_nota_avaliacao,
    calcular_situacao,
    calcular_total_aluno_uc,
    contar_situacoes_uc,
    ensure_uc_structure,
    format_turma_title,
    pontos_restantes,
    total_pontos_configurados,
    valor_por_aula,
)
from styles import get_palette
from version import (
    CONCEPT_MULTIPLIER,
    CONTINUA_OPTIONS,
    CRITERIO_OPTIONS,
    SOFT_SKILLS_CRITERIA,
    SOFT_SKILLS_ID,
    SOFT_SKILLS_MAX,
    SOFT_SKILLS_MODES,
    TOTAL_MAX_POINTS,
)

_MODE_LABELS = dict(SOFT_SKILLS_MODES)

LESSON_COL_WIDTH = 176
MIN_NAME_COL_WIDTH = 270

# Paleta harmônica para diferenciar cada coluna de aula contínua
# (header_light, header_dark, cell_tint_light, cell_tint_dark)
LESSON_COLOR_PALETTE: list[tuple[str, str, str, str]] = [
    ("#0F766E", "#115E59", "#F0FDFA", "#122B2C"),  # 1: Verde Esmeralda / Teal
    ("#0369A1", "#075985", "#F0F9FF", "#10263B"),  # 2: Azul Ciano / Petróleo
    ("#15803D", "#166534", "#F0FDF4", "#122A1E"),  # 3: Verde Floresta
    ("#4338CA", "#3730A3", "#EEF2FF", "#1D1F42"),  # 4: Índigo Suave
    ("#1D4ED8", "#1E40AF", "#EFF6FF", "#142447"),  # 5: Azul Real
    ("#6D28D9", "#5B21B6", "#F5F3FF", "#251B42"),  # 6: Violeta Petróleo
]


def _lesson_colors(lesson_index: int, theme: str) -> tuple[str, str]:
    """Retorna (cor_cabecalho, cor_fundo_suave) para o índice da aula contínua."""
    hl, hd, cl, cd = LESSON_COLOR_PALETTE[lesson_index % len(LESSON_COLOR_PALETTE)]
    if theme == "dark":
        return hd, cd
    return hl, cl


def _format_number(val: float | None) -> str:
    """Formata notas no padrão brasileiro (ex.: 20 -> '20', 15.5 -> '15,5')."""
    if val is None:
        return ""
    rounded = round(float(val), 2)
    if rounded.is_integer():
        return str(int(rounded))
    text = f"{rounded:.2f}".rstrip("0").rstrip(".")
    return text.replace(".", ",")


def _parse_number(text: str) -> float | None:
    cleaned = text.strip().replace(",", ".")
    if not cleaned:
        return None
    return float(cleaned)


def _safe_filename(name: str) -> str:
    invalid = '<>:"/\\|?*'
    cleaned = "".join("_" if ch in invalid else ch for ch in name).strip()
    return cleaned[:70] or "relatorio_adas"


class NoScrollComboBox(QComboBox):
    """Lista suspensa que ignora a rodinha do mouse para nunca alterar notas ao rolar a página."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFocusPolicy(Qt.ClickFocus)

    def wheelEvent(self, event) -> None:
        # Repassa o scroll para a tabela / página em vez de mudar a seleção
        event.ignore()


class ColoredHeaderView(QHeaderView):
    """Cabeçalho personalizado que permite colorir cada coluna de aula contínua individualmente."""

    def __init__(self, orientation: Qt.Orientation, parent: QWidget | None = None) -> None:
        super().__init__(orientation, parent)
        self.default_bg = QColor("#004A8F")
        self.text_fg = QColor("#FFFFFF")
        self.column_colors: dict[int, QColor] = {}
        self.setDefaultAlignment(Qt.AlignCenter)

    def set_theme_colors(self, default_bg: str, text_fg: str) -> None:
        self.default_bg = QColor(default_bg)
        self.text_fg = QColor(text_fg)
        self.viewport().update()

    def set_column_colors(self, mapping: dict[int, str]) -> None:
        self.column_colors = {idx: QColor(hex_c) for idx, hex_c in mapping.items()}
        self.viewport().update()

    def paintSection(self, painter: QPainter, rect, logicalIndex: int) -> None:
        if not rect.isValid() or rect.width() <= 0:
            return
        painter.save()
        bg = self.column_colors.get(logicalIndex, self.default_bg)
        painter.fillRect(rect, bg)

        # Linha divisória vertical sutil entre colunas
        painter.setPen(QColor(255, 255, 255, 48))
        painter.drawLine(rect.topRight(), rect.bottomRight())

        # Texto centralizado em negrito
        model = self.model()
        text = ""
        if model is not None:
            raw = model.headerData(logicalIndex, self.orientation(), Qt.DisplayRole)
            text = str(raw) if raw is not None else ""

        font = QFont(painter.font())
        font.setBold(True)
        font.setPointSize(9)
        painter.setFont(font)
        painter.setPen(self.text_fg)
        text_rect = rect.adjusted(6, 4, -6, -4)
        painter.drawText(text_rect, Qt.AlignCenter | Qt.TextWordWrap, text)
        painter.restore()


class EvaluationDialog(QDialog):
    """Janela para adicionar ou editar um Tipo de Avaliação (com opção Contínua)."""

    def __init__(
        self,
        max_disponivel: float,
        titulo: str = "Adicionar Tipo de Avaliação",
        nome_inicial: str = "",
        valor_inicial: float | None = None,
        continua_inicial: bool = False,
        is_edit: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(titulo)
        self.setModal(True)
        self.setMinimumWidth(500)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(12)

        header = QLabel(titulo)
        header.setStyleSheet("font-size: 17px; font-weight: 700;")
        layout.addWidget(header)

        info = QLabel(
            f"A soma de todas as avaliações (incluindo Soft Skills = 20) deve chegar até "
            f"{int(TOTAL_MAX_POINTS)} pontos.\n"
            f"Pontos disponíveis para distribuir: {_format_number(max_disponivel)} pts."
        )
        info.setObjectName("PillInfo")
        info.setWordWrap(True)
        layout.addWidget(info)

        lbl_nome = QLabel("TIPO DE AVALIAÇÃO")
        lbl_nome.setObjectName("FieldLabel")
        self.nome_input = QLineEdit(nome_inicial)
        self.nome_input.setPlaceholderText(
            "Ex.: TRABALHO, CADERNO, ATIVIDADE EM SALA, VÍDEO, WORKSHOP, PROVA..."
        )
        layout.addWidget(lbl_nome)
        layout.addWidget(self.nome_input)

        lbl_valor = QLabel("VALOR DA NOTA (PONTOS)")
        lbl_valor.setObjectName("FieldLabel")
        self.valor_spin = QDoubleSpinBox()
        self.valor_spin.setDecimals(1)
        self.valor_spin.setMinimum(0.5)
        self.valor_spin.setMaximum(max(0.5, round(max_disponivel, 2)))
        self.valor_spin.setSingleStep(5.0)
        self.valor_spin.setSuffix(" pts")
        default_val = (
            valor_inicial
            if valor_inicial is not None
            else min(20.0, max(0.5, round(max_disponivel, 2)))
        )
        self.valor_spin.setValue(min(default_val, self.valor_spin.maximum()))
        layout.addWidget(lbl_valor)
        layout.addWidget(self.valor_spin)

        # Opção Avaliação Contínua
        self.continua_check = QCheckBox(
            "Avaliação Contínua (dividida por aulas com critérios)"
        )
        self.continua_check.setChecked(continua_inicial)
        self.continua_check.setStyleSheet("font-weight: 600; margin-top: 4px;")
        layout.addWidget(self.continua_check)

        self._needs_first_aula = (not is_edit) or (not continua_inicial)

        self.aula_box = QFrame()
        self.aula_box.setObjectName("PreviewBox")
        al = QVBoxLayout(self.aula_box)
        al.setContentsMargins(12, 10, 12, 10)
        al.setSpacing(6)
        aula_hint = QLabel(
            "O valor total será dividido igualmente entre as aulas que você adicionar.\n"
            "Conceitos por aula: Plenamente (100%), Parcialmente (50%), Não Atendeu (0%), Ausente (0%)."
        )
        aula_hint.setObjectName("SectionHint")
        aula_hint.setWordWrap(True)
        al.addWidget(aula_hint)

        self.primeira_aula_input = QLineEdit()
        self.primeira_aula_input.setPlaceholderText(
            "Ex.: Dia 16/11, Aula 1, Sistema de Freios..."
        )
        if self._needs_first_aula:
            lbl_a1 = QLabel("NOME DA 1ª AULA (tema, data ou número)")
            lbl_a1.setObjectName("FieldLabel")
            al.addWidget(lbl_a1)
            al.addWidget(self.primeira_aula_input)
        layout.addWidget(self.aula_box)

        self.aula_box.setVisible(continua_inicial)
        self.continua_check.toggled.connect(self._on_continua_toggled)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        cancel_btn = QPushButton("Cancelar")
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)

        save_btn = QPushButton("Salvar Avaliação")
        save_btn.setObjectName("PrimaryButton")
        save_btn.setCursor(Qt.PointingHandCursor)
        save_btn.clicked.connect(self._validate_and_accept)

        btn_row.addStretch(1)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        layout.addSpacing(4)
        layout.addLayout(btn_row)

        self.nome_input.setFocus()

    def _on_continua_toggled(self, checked: bool) -> None:
        self.aula_box.setVisible(checked)
        if checked and self._needs_first_aula:
            self.primeira_aula_input.setFocus()

    def _validate_and_accept(self) -> None:
        if not self.nome_input.text().strip():
            QMessageBox.warning(
                self,
                "Campo obrigatório",
                "Informe o nome do Tipo de Avaliação (ex.: TRABALHO, CADERNO, PROVA).",
            )
            self.nome_input.setFocus()
            return
        if (
            self.continua_check.isChecked()
            and self._needs_first_aula
            and not self.primeira_aula_input.text().strip()
        ):
            QMessageBox.warning(
                self,
                "Nome da 1ª aula obrigatório",
                "Por favor, informe o nome, tema ou data da 1ª aula contínua\n"
                "(ex.: Dia 16/11, Aula 1, Freios).",
            )
            self.primeira_aula_input.setFocus()
            return
        self.accept()

    def get_values(self) -> tuple[str, float, bool, str]:
        return (
            self.nome_input.text().strip(),
            round(self.valor_spin.value(), 2),
            self.continua_check.isChecked(),
            self.primeira_aula_input.text().strip(),
        )


class SoftSkillsCriteriosaDialog(QDialog):
    """Janela de avaliação Criteriosa de Soft Skills com os 5 itens socioemocionais."""

    def __init__(
        self,
        aluno_nome: str,
        aluno_pos: int,
        total_alunos: int,
        criterios_atuais: dict[str, str],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Avaliação Criteriosa — Soft Skills (20 pontos)")
        self.setModal(True)
        self.setMinimumWidth(680)
        self.setMinimumHeight(540)
        self.save_and_next = False
        self.groups: dict[str, QButtonGroup] = {}
        self.btn_codes: dict[QRadioButton, str] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(12)

        top_row = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        lbl_aluno = QLabel(aluno_nome)
        lbl_aluno.setStyleSheet("font-size: 16px; font-weight: 700;")
        lbl_sub = QLabel(
            f"Aluno {aluno_pos} de {total_alunos}  •  "
            "5 capacidades × 4 pontos cada (Pleno 100% = 4 pts | Parcial 50% = 2 pts | Não Atendeu = 0 pts)"
        )
        lbl_sub.setObjectName("SectionHint")
        title_col.addWidget(lbl_aluno)
        title_col.addWidget(lbl_sub)
        top_row.addLayout(title_col, 1)

        self.score_badge = QLabel("Nota: 0 / 20 pts")
        self.score_badge.setObjectName("PillInfo")
        top_row.addWidget(self.score_badge, 0, Qt.AlignVCenter)
        layout.addLayout(top_row)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_content = QWidget()
        scroll_content.setObjectName("ScrollContent")
        cards_lay = QVBoxLayout(scroll_content)
        cards_lay.setContentsMargins(2, 2, 6, 4)
        cards_lay.setSpacing(10)

        peso_item = SOFT_SKILLS_MAX / len(SOFT_SKILLS_CRITERIA)

        for idx, crit in enumerate(SOFT_SKILLS_CRITERIA, start=1):
            card = QFrame()
            card.setObjectName("Card")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(14, 10, 14, 10)
            cl.setSpacing(6)

            c_title = QLabel(
                f"{idx}. {crit['titulo']}  ({_format_number(peso_item)} pts)"
            )
            c_title.setStyleSheet("font-size: 13.5px; font-weight: 700;")
            cl.addWidget(c_title)

            c_ind = QLabel(f"Indicador prático: {crit['indicador']}")
            c_ind.setObjectName("SectionHint")
            c_ind.setWordWrap(True)
            cl.addWidget(c_ind)

            opt_row = QHBoxLayout()
            opt_row.setSpacing(16)
            group = QButtonGroup(self)
            atual = criterios_atuais.get(crit["id"], "")

            for code, label, mult in CRITERIO_OPTIONS:
                pts_opt = peso_item * mult
                rb = QRadioButton(f"{label} ({_format_number(pts_opt)} pts)")
                rb.setCursor(Qt.PointingHandCursor)
                if atual == code:
                    rb.setChecked(True)
                group.addButton(rb)
                self.btn_codes[rb] = code
                rb.toggled.connect(self._update_score_preview)
                opt_row.addWidget(rb)

            opt_row.addStretch(1)
            cl.addLayout(opt_row)
            self.groups[crit["id"]] = group
            cards_lay.addWidget(card)

        cards_lay.addStretch(1)
        scroll.setWidget(scroll_content)
        layout.addWidget(scroll, 1)

        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(10)

        all_pleno_btn = QPushButton("Marcar todos: Plenamente")
        all_pleno_btn.setObjectName("SmallSecondaryButton")
        all_pleno_btn.setCursor(Qt.PointingHandCursor)
        all_pleno_btn.clicked.connect(self._mark_all_pleno)
        bottom_row.addWidget(all_pleno_btn)

        bottom_row.addStretch(1)

        cancel_btn = QPushButton("Cancelar")
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)
        bottom_row.addWidget(cancel_btn)

        save_btn = QPushButton("Salvar")
        save_btn.setObjectName("PrimaryButton")
        save_btn.setCursor(Qt.PointingHandCursor)
        save_btn.clicked.connect(self._on_save)
        bottom_row.addWidget(save_btn)

        if aluno_pos < total_alunos:
            next_btn = QPushButton("Salvar e Próximo Aluno →")
            next_btn.setObjectName("AccentButton")
            next_btn.setCursor(Qt.PointingHandCursor)
            next_btn.clicked.connect(self._on_save_next)
            bottom_row.addWidget(next_btn)

        layout.addLayout(bottom_row)
        self._update_score_preview()

    def _mark_all_pleno(self) -> None:
        for group in self.groups.values():
            for btn in group.buttons():
                if self.btn_codes.get(btn) == "pleno":
                    btn.setChecked(True)
                    break
        self._update_score_preview()

    def get_criterios(self) -> dict[str, str]:
        result: dict[str, str] = {}
        for cid, group in self.groups.items():
            checked = group.checkedButton()
            if checked is not None:
                result[cid] = self.btn_codes[checked]
        return result

    def _update_score_preview(self) -> None:
        peso = SOFT_SKILLS_MAX / len(SOFT_SKILLS_CRITERIA)
        criterios = self.get_criterios()
        soma = sum(peso * CONCEPT_MULTIPLIER.get(c, 0.0) for c in criterios.values())
        self.score_badge.setText(f"Nota: {_format_number(soma)} / 20 pts")
        if len(criterios) == len(SOFT_SKILLS_CRITERIA):
            self.score_badge.setObjectName("PillSuccess")
        else:
            self.score_badge.setObjectName("PillInfo")
        self.score_badge.style().unpolish(self.score_badge)
        self.score_badge.style().polish(self.score_badge)

    def _on_save(self) -> None:
        self.save_and_next = False
        self.accept()

    def _on_save_next(self) -> None:
        self.save_and_next = True
        self.accept()


class ManageEvaluationsDialog(QDialog):
    """Gerencia avaliações (editar/remover) e aulas das avaliações contínuas."""

    def __init__(
        self,
        store: DataStore,
        turma_id: str,
        uc_id: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.store = store
        self.turma_id = turma_id
        self.uc_id = uc_id
        self.changed = False

        self.setWindowTitle("Gerenciar Avaliações e Aulas")
        self.setModal(True)
        self.setMinimumWidth(580)
        self.setMinimumHeight(420)

        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(22, 18, 22, 18)
        self.main_layout.setSpacing(12)

        title = QLabel("Avaliações Configuradas na Unidade Curricular")
        title.setStyleSheet("font-size: 16px; font-weight: 700;")
        self.main_layout.addWidget(title)

        self.summary_label = QLabel("")
        self.main_layout.addWidget(self.summary_label)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.list_host = QWidget()
        self.list_host.setObjectName("ScrollContent")
        self.list_container = QVBoxLayout(self.list_host)
        self.list_container.setContentsMargins(2, 2, 6, 4)
        self.list_container.setSpacing(10)
        scroll.setWidget(self.list_host)
        self.main_layout.addWidget(scroll, 1)

        close_row = QHBoxLayout()
        close_row.addStretch(1)
        close_btn = QPushButton("Fechar")
        close_btn.setObjectName("PrimaryButton")
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self.accept)
        close_row.addWidget(close_btn)
        self.main_layout.addLayout(close_row)

        self._refresh_list()

    def _refresh_list(self) -> None:
        while self.list_container.count():
            item = self.list_container.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

        uc = self.store.get_uc(self.turma_id, self.uc_id)
        if not uc:
            return

        total_pts = total_pontos_configurados(uc)
        rest = pontos_restantes(uc)
        self.summary_label.setText(
            f"Total distribuído: {_format_number(total_pts)} / {int(TOTAL_MAX_POINTS)} pontos  •  "
            f"Faltam distribuir: {_format_number(rest)} pts"
        )
        self.summary_label.setObjectName(
            "PillSuccess" if abs(total_pts - TOTAL_MAX_POINTS) < 0.01 else "PillWarning"
        )
        self.summary_label.style().unpolish(self.summary_label)
        self.summary_label.style().polish(self.summary_label)

        for av in uc["avaliacoes"]:
            card = QFrame()
            card.setObjectName("Card")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(14, 10, 14, 10)
            cl.setSpacing(8)

            top_row = QHBoxLayout()
            top_row.setSpacing(8)
            tag_cont = "  •  CONTÍNUA" if av.get("continua") else ""
            lbl = QLabel(
                f"{av['nome']}  —  {_format_number(av['valor'])} pts{tag_cont}"
            )
            lbl.setStyleSheet("font-size: 13px; font-weight: 700;")
            top_row.addWidget(lbl)
            top_row.addStretch(1)

            if av.get("fixa"):
                fixed_tag = QLabel("Fixa (sempre 20 pts)")
                fixed_tag.setObjectName("PillInfo")
                top_row.addWidget(fixed_tag)
            else:
                edit_btn = QPushButton("Editar")
                edit_btn.setObjectName("SmallSecondaryButton")
                edit_btn.setCursor(Qt.PointingHandCursor)
                edit_btn.clicked.connect(lambda _=False, a=av: self._edit_av(a))

                rem_btn = QPushButton("Remover")
                rem_btn.setObjectName("DangerOutlineButton")
                rem_btn.setCursor(Qt.PointingHandCursor)
                rem_btn.clicked.connect(lambda _=False, a=av: self._remove_av(a))

                top_row.addWidget(edit_btn)
                top_row.addWidget(rem_btn)

            cl.addLayout(top_row)

            if av.get("continua"):
                aulas = av.get("aulas", [])
                v_aula = valor_por_aula(av)
                sub_lbl = QLabel(
                    f"Aulas vinculadas ({len(aulas)} aula(s) • {_format_number(v_aula)} pts por aula):"
                )
                sub_lbl.setObjectName("SectionHint")
                cl.addWidget(sub_lbl)

                for aula in aulas:
                    arow = QHBoxLayout()
                    arow.setSpacing(6)
                    aname = QLabel(f"• {aula['nome']}")
                    arow.addWidget(aname, 1)

                    ren_a = QPushButton("Renomear")
                    ren_a.setObjectName("SmallSecondaryButton")
                    ren_a.setCursor(Qt.PointingHandCursor)
                    ren_a.clicked.connect(
                        lambda _=False, a=av, au=aula: self._rename_aula(a, au)
                    )
                    arow.addWidget(ren_a)

                    if len(aulas) > 1:
                        del_a = QPushButton("Excluir")
                        del_a.setObjectName("DangerOutlineButton")
                        del_a.setCursor(Qt.PointingHandCursor)
                        del_a.clicked.connect(
                            lambda _=False, a=av, au=aula: self._remove_aula(a, au)
                        )
                        arow.addWidget(del_a)

                    cl.addLayout(arow)

                add_a_btn = QPushButton(f"Adicionar aula em {av['nome']}")
                add_a_btn.setObjectName("SmallSecondaryButton")
                add_a_btn.setCursor(Qt.PointingHandCursor)
                add_a_btn.clicked.connect(lambda _=False, a=av: self._add_aula(a))
                cl.addWidget(add_a_btn, 0, Qt.AlignLeft)

            self.list_container.addWidget(card)

        self.list_container.addStretch(1)

    def _edit_av(self, av: dict[str, Any]) -> None:
        uc = self.store.get_uc(self.turma_id, self.uc_id)
        if not uc:
            return
        max_disp = pontos_restantes(uc) + float(av["valor"])
        dlg = EvaluationDialog(
            max_disponivel=max_disp,
            titulo="Editar Avaliação",
            nome_inicial=av["nome"],
            valor_inicial=float(av["valor"]),
            continua_inicial=bool(av.get("continua")),
            is_edit=True,
            parent=self,
        )
        if dlg.exec() == QDialog.Accepted:
            novo_nome, novo_valor, continua, primeira_aula = dlg.get_values()
            ok, msg = self.store.update_avaliacao(
                self.turma_id,
                self.uc_id,
                av["id"],
                novo_nome,
                novo_valor,
                continua,
                primeira_aula=primeira_aula,
            )
            if not ok:
                QMessageBox.warning(self, "Não foi possível atualizar", msg)
            else:
                self.changed = True
                self._refresh_list()

    def _remove_av(self, av: dict[str, Any]) -> None:
        resp = QMessageBox.question(
            self,
            "Remover Avaliação",
            f"Deseja remover a avaliação \"{av['nome']} ({_format_number(av['valor'])} pts)\"?\n"
            "As notas lançadas nesta avaliação também serão removidas.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if resp == QMessageBox.Yes:
            ok, msg = self.store.remove_avaliacao(self.turma_id, self.uc_id, av["id"])
            if not ok:
                QMessageBox.warning(self, "Erro", msg)
            else:
                self.changed = True
                self._refresh_list()

    def _add_aula(self, av: dict[str, Any]) -> None:
        sugestao = f"Aula {len(av.get('aulas', [])) + 1}"
        nome, ok = QInputDialog.getText(
            self,
            f"Adicionar Aula — {av['nome']}",
            "Nome, tema ou data da aula (ex.: Dia 16/11, Freios ABS, Aula 2):",
            QLineEdit.Normal,
            sugestao,
        )
        if ok and nome.strip():
            ok_add, msg = self.store.add_aula_continua(
                self.turma_id, self.uc_id, av["id"], nome.strip()
            )
            if not ok_add:
                QMessageBox.warning(self, "Erro", msg)
            else:
                self.changed = True
                self._refresh_list()

    def _rename_aula(self, av: dict[str, Any], aula: dict[str, str]) -> None:
        novo, ok = QInputDialog.getText(
            self,
            "Renomear Aula",
            "Novo nome/tema/data da aula:",
            QLineEdit.Normal,
            aula["nome"],
        )
        if ok and novo.strip():
            self.store.rename_aula_continua(
                self.turma_id, self.uc_id, av["id"], aula["id"], novo.strip()
            )
            self.changed = True
            self._refresh_list()

    def _remove_aula(self, av: dict[str, Any], aula: dict[str, str]) -> None:
        resp = QMessageBox.question(
            self,
            "Excluir Aula",
            f"Remover a coluna \"{aula['nome']}\" de {av['nome']}?\n"
            "Os pontos das aulas restantes serão recalculados automaticamente.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if resp == QMessageBox.Yes:
            ok, msg = self.store.remove_aula_continua(
                self.turma_id, self.uc_id, av["id"], aula["id"]
            )
            if not ok:
                QMessageBox.warning(self, "Aviso", msg)
            else:
                self.changed = True
                self._refresh_list()


class GradesPage(QWidget):
    """Tela de Lista de Notas da Unidade Curricular."""

    back_requested = Signal()
    status_changed = Signal(str)

    def __init__(self, store: DataStore, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.store = store
        self.current_turma_id: str | None = None
        self.current_uc_id: str | None = None
        self.current_theme: str = "light"
        self._updating_table = False
        self._expanded_cont: dict[str, bool] = {}  # av_id -> True (estendida) / False (encolhida)
        self._col_specs: list[dict[str, Any]] = []
        self._active_anim: QVariantAnimation | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 16, 24, 12)
        outer.setSpacing(10)

        # 1) Barra superior de navegação e ações
        nav_row = QHBoxLayout()
        nav_row.setSpacing(10)

        back_btn = QPushButton("← Unidades Curriculares")
        back_btn.setCursor(Qt.PointingHandCursor)
        back_btn.clicked.connect(self.back_requested.emit)
        nav_row.addWidget(back_btn)

        nav_row.addStretch(1)

        self.pdf_btn = QPushButton("📄  Salvar PDF")
        self.pdf_btn.setObjectName("PrimaryButton")
        self.pdf_btn.setCursor(Qt.PointingHandCursor)
        self.pdf_btn.clicked.connect(self._export_pdf)
        nav_row.addWidget(self.pdf_btn)

        self.manage_av_btn = QPushButton("⚙  Gerenciar Avaliações")
        self.manage_av_btn.setCursor(Qt.PointingHandCursor)
        self.manage_av_btn.clicked.connect(self._open_manage_evaluations)
        nav_row.addWidget(self.manage_av_btn)

        self.add_av_btn = QPushButton("+ Adicionar Tipo de Avaliação")
        self.add_av_btn.setObjectName("AccentButton")
        self.add_av_btn.setCursor(Qt.PointingHandCursor)
        self.add_av_btn.clicked.connect(self._open_add_evaluation)
        nav_row.addWidget(self.add_av_btn)

        outer.addLayout(nav_row)

        # 2) Cartão de título e resumo da UC
        info_card = QFrame()
        info_card.setObjectName("Card")
        info_lay = QVBoxLayout(info_card)
        info_lay.setContentsMargins(18, 12, 18, 12)
        info_lay.setSpacing(6)

        self.uc_title_label = QLabel("")
        self.uc_title_label.setAlignment(Qt.AlignCenter)
        self.uc_title_label.setStyleSheet("font-size: 17px; font-weight: 700;")
        info_lay.addWidget(self.uc_title_label)

        self.turma_sub_label = QLabel("")
        self.turma_sub_label.setObjectName("SectionHint")
        self.turma_sub_label.setAlignment(Qt.AlignCenter)
        info_lay.addWidget(self.turma_sub_label)

        badges_row = QHBoxLayout()
        badges_row.setSpacing(8)

        self.alunos_badge = QLabel("")
        self.alunos_badge.setObjectName("PillInfo")

        self.pontos_badge = QLabel("")
        self.pontos_badge.setObjectName("PillWarning")

        self.aprovados_badge = QLabel("")
        self.aprovados_badge.setObjectName("PillSuccess")

        self.recuperacao_badge = QLabel("")
        self.recuperacao_badge.setObjectName("PillWarning")

        self.reprovados_badge = QLabel("")
        self.reprovados_badge.setObjectName("PillDanger")

        badges_row.addStretch(1)
        badges_row.addWidget(self.alunos_badge)
        badges_row.addWidget(self.pontos_badge)
        badges_row.addWidget(self.aprovados_badge)
        badges_row.addWidget(self.recuperacao_badge)
        badges_row.addWidget(self.reprovados_badge)
        badges_row.addStretch(1)
        info_lay.addLayout(badges_row)

        outer.addWidget(info_card)

        # 3) Barra de ferramentas: Busca + Seletor de Modo Soft Skills (protegido contra scroll)
        tools_row = QHBoxLayout()
        tools_row.setSpacing(12)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("🔍  Filtrar aluno por nome...")
        self.search_input.setMinimumWidth(240)
        self.search_input.setMaximumWidth(310)
        self.search_input.textChanged.connect(self._apply_search_filter)
        tools_row.addWidget(self.search_input)

        ss_lbl = QLabel("Modo Soft Skills (20 pts):")
        ss_lbl.setObjectName("FieldLabel")
        tools_row.addWidget(ss_lbl)

        self.ss_mode_combo = NoScrollComboBox()
        self.ss_mode_combo.setMinimumWidth(140)
        for code, label in SOFT_SKILLS_MODES:
            self.ss_mode_combo.addItem(label, code)
        self.ss_mode_combo.currentIndexChanged.connect(self._on_ss_mode_changed)
        tools_row.addWidget(self.ss_mode_combo)

        self.ss_hint_label = QLabel("")
        self.ss_hint_label.setObjectName("SectionHint")
        self.ss_hint_label.setWordWrap(True)
        tools_row.addWidget(self.ss_hint_label, 1)

        outer.addLayout(tools_row)

        # 4) Barra dinâmica de Avaliações Contínuas (Encolher / Estender + Adicionar Aula)
        self.cont_bar = QFrame()
        self.cont_bar.setObjectName("PreviewBox")
        self.cont_bar_layout = QHBoxLayout(self.cont_bar)
        self.cont_bar_layout.setContentsMargins(12, 6, 12, 6)
        self.cont_bar_layout.setSpacing(10)
        self.cont_bar.setVisible(False)
        outer.addWidget(self.cont_bar)

        # 5) Tabela principal com cabeçalho colorido customizado
        self.table = QTableWidget()
        self.colored_header = ColoredHeaderView(Qt.Horizontal, self.table)
        self.colored_header.setHighlightSections(False)
        self.colored_header.setFixedHeight(44)
        self.colored_header.setSectionsClickable(True)
        self.colored_header.setMinimumSectionSize(0)
        self.table.setHorizontalHeader(self.colored_header)

        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectItems)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(
            QAbstractItemView.DoubleClicked
            | QAbstractItemView.SelectedClicked
            | QAbstractItemView.EditKeyPressed
            | QAbstractItemView.AnyKeyPressed
        )
        self.table.verticalHeader().setDefaultSectionSize(38)
        self.table.verticalHeader().setVisible(True)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._on_table_context_menu)
        self.table.itemChanged.connect(self._on_item_changed)
        self.table.cellClicked.connect(self._on_cell_clicked)
        self.colored_header.sectionClicked.connect(self._on_header_clicked)

        outer.addWidget(self.table, 1)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._rebalance_column_widths()

    def apply_theme(self, theme: str) -> None:
        self.current_theme = theme
        p = get_palette(theme)
        self.colored_header.set_theme_colors(p["table_header_bg"], p["table_header_fg"])
        if self.current_turma_id and self.current_uc_id:
            self.refresh()

    def load_uc(self, turma_id: str, uc_id: str) -> None:
        self._stop_animation()
        self.current_turma_id = turma_id
        self.current_uc_id = uc_id
        self.search_input.clear()
        self.refresh()

    def _get_context(self) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
        if not self.current_turma_id or not self.current_uc_id:
            return None, None
        turma = self.store.get_turma(self.current_turma_id)
        uc = self.store.get_uc(self.current_turma_id, self.current_uc_id)
        return turma, uc

    def _stop_animation(self) -> None:
        if self._active_anim is not None:
            self._active_anim.stop()
            self._active_anim.deleteLater()
            self._active_anim = None

    def _rebalance_column_widths(self) -> None:
        """
        Mantém a tabela preenchendo 100% da largura da tela sem criar espaço branco
        à direita — expande 'Nome do Aluno' quando sobra espaço, ou usa barra horizontal
        quando há muitas aulas abertas.
        """
        if not self._col_specs or self.table.columnCount() == 0:
            return
        avail = self.table.viewport().width()
        if avail <= 0:
            return

        other_sum = 0
        for c_idx in range(1, self.table.columnCount()):
            if not self.table.isColumnHidden(c_idx):
                other_sum += self.table.columnWidth(c_idx)

        target_name_w = max(MIN_NAME_COL_WIDTH, avail - other_sum - 2)
        self.table.setColumnWidth(0, target_name_w)

    def refresh(self) -> None:
        self._stop_animation()
        turma, uc = self._get_context()
        if turma is None or uc is None:
            self.back_requested.emit()
            return

        ensure_uc_structure(uc)
        self.uc_title_label.setText(f"Unidade Curricular: {uc['nome']}")
        cod_ev = (turma.get("codigo_evento") or "").strip()
        ev_part = f"  •  Evento: {cod_ev}" if cod_ev else ""
        self.turma_sub_label.setText(
            f"{format_turma_title(turma)}  •  {turma.get('tipo_curso', '')}{ev_part}"
        )

        alunos = turma.get("alunos", [])
        avaliacoes = uc.get("avaliacoes", [])
        ss_mode = uc.get("soft_skills_mode", "manual")

        self.alunos_badge.setText(
            f"{len(alunos)} aluno" if len(alunos) == 1 else f"{len(alunos)} alunos"
        )
        self._update_points_badge(uc)

        self.ss_mode_combo.blockSignals(True)
        idx_mode = self.ss_mode_combo.findData(ss_mode)
        self.ss_mode_combo.setCurrentIndex(idx_mode if idx_mode >= 0 else 0)
        self.ss_mode_combo.blockSignals(False)
        self._update_ss_hint(uc)

        self._rebuild_continuous_bar(uc)

        # Todas as colunas de aulas contínuas existem sempre na tabela (ocultas quando recolhidas)
        # para permitir animação fluida de "baralho de cartas" sem recriar a tabela!
        col_specs: list[dict[str, Any]] = [{"kind": "nome"}]
        headers: list[str] = ["Nome do Aluno"]
        header_colors: dict[int, str] = {}

        for av in avaliacoes:
            col_specs.append({"kind": "eval", "av": av})
            if av["id"] == SOFT_SKILLS_ID:
                mode_lbl = _MODE_LABELS.get(ss_mode, "Manual")
                headers.append(f"SOFT SKILLS\n(20 pts • {mode_lbl})")
            elif av.get("continua"):
                expanded = self._expanded_cont.get(av["id"], True)
                seta = "▾" if expanded else "▸"
                headers.append(
                    f"{av['nome']} {seta}\n({_format_number(av['valor'])} pts • Contínua)"
                )
                v_aula = valor_por_aula(av)
                for l_idx, aula in enumerate(av.get("aulas", [])):
                    col_idx = len(col_specs)
                    col_specs.append(
                        {
                            "kind": "lesson",
                            "av": av,
                            "aula": aula,
                            "lesson_idx": l_idx,
                        }
                    )
                    headers.append(
                        f"{av['nome']}: {aula['nome']} ✎\n({_format_number(v_aula)} pts)"
                    )
                    hdr_hex, _ = _lesson_colors(l_idx, self.current_theme)
                    header_colors[col_idx] = hdr_hex
            else:
                headers.append(f"{av['nome']}\n({_format_number(av['valor'])} pts)")

        col_specs.append({"kind": "total"})
        headers.append("TOTAL\n(100 pts)")
        col_specs.append({"kind": "situacao"})
        headers.append("SITUAÇÃO")

        self._col_specs = col_specs
        p = get_palette(self.current_theme)
        self.colored_header.set_theme_colors(p["table_header_bg"], p["table_header_fg"])
        self.colored_header.set_column_colors(header_colors)

        self._updating_table = True
        try:
            self.table.clear()
            self.table.setColumnCount(len(headers))
            self.table.setHorizontalHeaderLabels(headers)
            self.table.setRowCount(len(alunos))
            self.table.setVerticalHeaderLabels([str(i) for i in range(1, len(alunos) + 1)])

            bold_font = QFont()
            bold_font.setBold(True)

            for row_idx, aluno in enumerate(alunos):
                aluno_id = aluno["id"]
                for col_idx, spec in enumerate(col_specs):
                    kind = spec["kind"]

                    if kind == "nome":
                        item = QTableWidgetItem(aluno.get("nome", ""))
                        item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                        item.setTextAlignment(Qt.AlignVCenter | Qt.AlignLeft)
                        item.setToolTip(
                            "Clique com o botão direito para renomear ou remover aluno desistente"
                        )
                        self.table.setItem(row_idx, col_idx, item)

                    elif kind == "eval":
                        av = spec["av"]
                        nota = calcular_nota_avaliacao(uc, aluno_id, av)
                        item = QTableWidgetItem()
                        item.setTextAlignment(Qt.AlignCenter)

                        if av["id"] == SOFT_SKILLS_ID:
                            if ss_mode == "manual":
                                item.setText(_format_number(nota))
                                item.setToolTip("Soft Skills (Manual) — digite de 0 a 20")
                            elif ss_mode == "criteriosa":
                                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                                item.setText(
                                    "Avaliar..." if nota is None else f"{_format_number(nota)}  ✎"
                                )
                                item.setFont(bold_font)
                                item.setForeground(
                                    QBrush(
                                        QColor(
                                            p["primary"]
                                            if self.current_theme == "light"
                                            else "#93C5FD"
                                        )
                                    )
                                )
                                item.setToolTip(
                                    "Clique para abrir os 5 critérios da avaliação de Soft Skills"
                                )
                            else:
                                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                                item.setText(_format_number(nota))
                                item.setFont(bold_font)
                                item.setToolTip(
                                    "Calculada automaticamente conforme o modo selecionado"
                                )
                        elif av.get("continua"):
                            item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                            item.setText(_format_number(nota) if nota is not None else "0")
                            item.setFont(bold_font)
                            item.setToolTip(
                                "Calculada automaticamente pelas aulas contínuas (clique no cabeçalho para expandir/recolher)"
                            )
                        else:
                            item.setText(_format_number(nota))
                            item.setToolTip(
                                f"{av['nome']} — Valor máximo: {_format_number(av['valor'])} pts"
                            )

                        self.table.setItem(row_idx, col_idx, item)

                    elif kind == "lesson":
                        av = spec["av"]
                        aula = spec["aula"]
                        l_idx = spec["lesson_idx"]
                        conceito = (
                            uc.get("notas_continuas", {})
                            .get(aluno_id, {})
                            .get(av["id"], {})
                            .get(aula["id"], "")
                        )
                        combo = self._make_lesson_combo(
                            row_idx, aluno_id, av["id"], aula["id"], l_idx, conceito
                        )
                        self.table.setCellWidget(row_idx, col_idx, combo)

                    elif kind == "total":
                        tot = calcular_total_aluno_uc(uc, aluno_id)
                        item = QTableWidgetItem(_format_number(tot))
                        item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                        item.setTextAlignment(Qt.AlignCenter)
                        item.setFont(bold_font)
                        self.table.setItem(row_idx, col_idx, item)

                    elif kind == "situacao":
                        tot = calcular_total_aluno_uc(uc, aluno_id)
                        sit = calcular_situacao(tot)
                        item = QTableWidgetItem(sit)
                        item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                        item.setTextAlignment(Qt.AlignCenter)
                        item.setFont(bold_font)
                        self._paint_status_item(item, sit)
                        self.table.setItem(row_idx, col_idx, item)

            # Define larguras base e oculta aulas das avaliações que estão recolhidas
            self.colored_header.setSectionResizeMode(QHeaderView.Interactive)
            self.colored_header.setStretchLastSection(False)

            for c_idx, spec in enumerate(col_specs):
                k = spec["kind"]
                if k == "nome":
                    self.table.setColumnWidth(c_idx, MIN_NAME_COL_WIDTH)
                elif k == "eval":
                    self.table.setColumnWidth(c_idx, 140)
                elif k == "lesson":
                    av_id = spec["av"]["id"]
                    expanded = self._expanded_cont.get(av_id, True)
                    if expanded:
                        self.table.setColumnHidden(c_idx, False)
                        self.table.setColumnWidth(c_idx, LESSON_COL_WIDTH)
                    else:
                        self.table.setColumnWidth(c_idx, 0)
                        self.table.setColumnHidden(c_idx, True)
                elif k == "total":
                    self.table.setColumnWidth(c_idx, 96)
                elif k == "situacao":
                    self.table.setColumnWidth(c_idx, 128)
        finally:
            self._updating_table = False

        self._rebalance_column_widths()
        QTimer.singleShot(0, self._rebalance_column_widths)
        self._update_summary_counters(turma, uc)
        self._apply_search_filter(self.search_input.text())

    def _make_lesson_combo(
        self,
        row_idx: int,
        aluno_id: str,
        av_id: str,
        aula_id: str,
        lesson_idx: int,
        conceito_atual: str,
    ) -> NoScrollComboBox:
        combo = NoScrollComboBox()
        combo.setCursor(Qt.PointingHandCursor)
        for code, label, _ in CONTINUA_OPTIONS:
            combo.addItem(label, code)
        idx = combo.findData(conceito_atual)
        combo.setCurrentIndex(idx if idx >= 0 else 0)
        self._style_lesson_combo(combo, conceito_atual, lesson_idx)
        combo.currentIndexChanged.connect(
            lambda _i, r=row_idx, aid=aluno_id, avid=av_id, auid=aula_id, li=lesson_idx, cb=combo: self._on_lesson_changed(
                r, aid, avid, auid, li, cb
            )
        )
        return combo

    def _style_lesson_combo(
        self, combo: QComboBox, conceito: str, lesson_idx: int
    ) -> None:
        p = get_palette(self.current_theme)
        hdr_hex, tint_hex = _lesson_colors(lesson_idx, self.current_theme)
        if conceito == "pleno":
            bg, fg = p["success_bg"], p["success_fg"]
        elif conceito == "parcial":
            bg, fg = p["warning_bg"], p["warning_fg"]
        elif conceito == "nao_atendeu":
            bg, fg = p["reproved_bg"], p["reproved_fg"]
        elif conceito == "ausente":
            bg = "#E2E8F0" if self.current_theme == "light" else "#334155"
            fg = "#475569" if self.current_theme == "light" else "#CBD5E1"
        else:
            bg, fg = tint_hex, p["text_muted"]
        combo.setStyleSheet(
            f"QComboBox {{ background-color: {bg}; color: {fg}; "
            f"border: none; border-left: 3px solid {hdr_hex}; "
            f"border-radius: 4px; padding: 2px 6px; font-size: 12px; font-weight: 600; }}"
        )

    def _paint_status_item(self, item: QTableWidgetItem, situacao: str) -> None:
        p = get_palette(self.current_theme)
        if situacao == "APROVADO":
            bg, fg = p["success_bg"], p["success_fg"]
        elif situacao == "RECUPERAÇÃO":
            bg, fg = p["warning_bg"], p["warning_fg"]
        else:
            bg, fg = p["reproved_bg"], p["reproved_fg"]
        item.setBackground(QBrush(QColor(bg)))
        item.setForeground(QBrush(QColor(fg)))

    def _rebuild_continuous_bar(self, uc: dict[str, Any]) -> None:
        while self.cont_bar_layout.count():
            item = self.cont_bar_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

        cont_avs = [av for av in uc.get("avaliacoes", []) if av.get("continua")]
        if not cont_avs:
            self.cont_bar.setVisible(False)
            return

        self.cont_bar.setVisible(True)
        lbl = QLabel("Avaliações Contínuas:")
        lbl.setObjectName("FieldLabel")
        self.cont_bar_layout.addWidget(lbl)

        for av in cont_avs:
            av_id = av["id"]
            qtd_aulas = len(av.get("aulas", []))
            expanded = self._expanded_cont.get(av_id, True)
            toggle_text = (
                f"▾ Recolher aulas de {av['nome']} ({qtd_aulas})"
                if expanded
                else f"▸ Expandir aulas de {av['nome']} ({qtd_aulas})"
            )
            toggle_btn = QPushButton(toggle_text)
            toggle_btn.setObjectName("SmallSecondaryButton")
            toggle_btn.setCursor(Qt.PointingHandCursor)
            toggle_btn.clicked.connect(
                lambda _=False, aid=av_id: self._toggle_continuous_expand(aid)
            )
            self.cont_bar_layout.addWidget(toggle_btn)

            add_aula_btn = QPushButton(f"Adicionar aula em {av['nome']}")
            add_aula_btn.setObjectName("PrimaryButton")
            add_aula_btn.setCursor(Qt.PointingHandCursor)
            add_aula_btn.setStyleSheet("padding: 5px 12px; font-size: 12px;")
            add_aula_btn.clicked.connect(
                lambda _=False, a=av: self._quick_add_aula(a)
            )
            self.cont_bar_layout.addWidget(add_aula_btn)

        tip_lbl = QLabel("Dica: clique no cabeçalho de qualquer aula (✎) para renomear ou excluir.")
        tip_lbl.setObjectName("SectionHint")
        self.cont_bar_layout.addWidget(tip_lbl)
        self.cont_bar_layout.addStretch(1)

    def _toggle_continuous_expand(self, av_id: str, animate: bool = True) -> None:
        _, uc = self._get_context()
        if uc is None:
            return
        expanding = not self._expanded_cont.get(av_id, True)
        self._expanded_cont[av_id] = expanding

        # Atualiza o texto do botão na barra e a setinha no cabeçalho da avaliação
        self._rebuild_continuous_bar(uc)
        eval_col = next(
            (
                i
                for i, s in enumerate(self._col_specs)
                if s["kind"] == "eval" and s["av"]["id"] == av_id
            ),
            None,
        )
        if eval_col is not None:
            av = self._col_specs[eval_col]["av"]
            seta = "▾" if expanding else "▸"
            hdr_item = self.table.horizontalHeaderItem(eval_col)
            if hdr_item is not None:
                hdr_item.setText(
                    f"{av['nome']} {seta}\n({_format_number(av['valor'])} pts • Contínua)"
                )

        lesson_cols = [
            i
            for i, s in enumerate(self._col_specs)
            if s["kind"] == "lesson" and s["av"]["id"] == av_id
        ]
        if not lesson_cols:
            return

        self._stop_animation()

        if not animate:
            for c_idx in lesson_cols:
                self.table.setColumnHidden(c_idx, not expanding)
                self.table.setColumnWidth(c_idx, LESSON_COL_WIDTH if expanding else 0)
            self._rebalance_column_widths()
            return

        # Animação estilo "baralho de cartas":
        # - Ao expandir: cartas abrem em leque da 1ª até a última saindo da coluna principal
        # - Ao recolher: cartas fecham em ordem inversa (da última para a 1ª) voltando para dentro
        n = len(lesson_cols)
        card_span = 0.62 if n > 1 else 1.0
        stagger_total = 1.0 - card_span

        if expanding:
            for c_idx in lesson_cols:
                self.table.setColumnWidth(c_idx, 0)
                self.table.setColumnHidden(c_idx, False)

        anim = QVariantAnimation(self)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setDuration(min(540, 260 + 60 * n))
        anim.setEasingCurve(QEasingCurve.Linear)

        def on_step(val: Any) -> None:
            progress = float(val)
            for idx, c_idx in enumerate(lesson_cols):
                order = idx if expanding else (n - 1 - idx)
                start_t = (order / (n - 1)) * stagger_total if n > 1 else 0.0
                local_t = max(0.0, min(1.0, (progress - start_t) / card_span))
                # Curva suave ease-out cúbica
                eased = 1.0 - (1.0 - local_t) ** 3
                if expanding:
                    w = int(round(LESSON_COL_WIDTH * eased))
                    self.table.setColumnHidden(c_idx, w <= 1)
                    if w > 1:
                        self.table.setColumnWidth(c_idx, w)
                else:
                    w = int(round(LESSON_COL_WIDTH * (1.0 - eased)))
                    if w <= 2:
                        self.table.setColumnWidth(c_idx, 0)
                        self.table.setColumnHidden(c_idx, True)
                    else:
                        self.table.setColumnWidth(c_idx, w)
            self._rebalance_column_widths()

        def on_done() -> None:
            for c_idx in lesson_cols:
                if expanding:
                    self.table.setColumnHidden(c_idx, False)
                    self.table.setColumnWidth(c_idx, LESSON_COL_WIDTH)
                else:
                    self.table.setColumnWidth(c_idx, 0)
                    self.table.setColumnHidden(c_idx, True)
            self._rebalance_column_widths()
            self._active_anim = None

        anim.valueChanged.connect(on_step)
        anim.finished.connect(on_done)
        self._active_anim = anim
        anim.start()

    def _on_header_clicked(self, col_idx: int) -> None:
        if not (0 <= col_idx < len(self._col_specs)):
            return
        spec = self._col_specs[col_idx]
        if spec["kind"] == "eval" and spec["av"].get("continua"):
            self._toggle_continuous_expand(spec["av"]["id"])
        elif spec["kind"] == "lesson":
            self._open_lesson_header_menu(spec["av"], spec["aula"])

    def _open_lesson_header_menu(
        self, av: dict[str, Any], aula: dict[str, str]
    ) -> None:
        menu = QMenu(self)
        act_rename = QAction(f"✏  Renomear aula \"{aula['nome']}\"...", self)
        act_rename.triggered.connect(
            lambda _=False: self._quick_rename_aula(av, aula)
        )
        menu.addAction(act_rename)

        act_delete = QAction(f"🗑  Excluir aula \"{aula['nome']}\"...", self)
        act_delete.triggered.connect(
            lambda _=False: self._quick_delete_aula(av, aula)
        )
        if len(av.get("aulas", [])) <= 1:
            act_delete.setEnabled(False)
            act_delete.setText("🗑  Excluir aula (mínimo de 1 aula)")
        menu.addAction(act_delete)

        menu.exec(QCursor.pos())

    def _quick_rename_aula(
        self, av: dict[str, Any], aula: dict[str, str]
    ) -> None:
        if not self.current_turma_id or not self.current_uc_id:
            return
        novo, ok = QInputDialog.getText(
            self,
            f"Renomear Aula — {av['nome']}",
            "Novo nome, tema ou data da aula:",
            QLineEdit.Normal,
            aula["nome"],
        )
        if ok and novo.strip():
            self.store.rename_aula_continua(
                self.current_turma_id,
                self.current_uc_id,
                av["id"],
                aula["id"],
                novo.strip(),
            )
            self.refresh()
            self.status_changed.emit(f"Aula renomeada para \"{novo.strip()}\"!")

    def _quick_delete_aula(
        self, av: dict[str, Any], aula: dict[str, str]
    ) -> None:
        if not self.current_turma_id or not self.current_uc_id:
            return
        resp = QMessageBox.question(
            self,
            f"Excluir Aula — {av['nome']}",
            f"Tem certeza que deseja excluir a aula \"{aula['nome']}\" de {av['nome']}?\n"
            "A pontuação das aulas restantes será recalculada automaticamente.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if resp != QMessageBox.Yes:
            return
        ok, msg = self.store.remove_aula_continua(
            self.current_turma_id, self.current_uc_id, av["id"], aula["id"]
        )
        if not ok:
            QMessageBox.warning(self, "Aviso", msg)
            return
        self.refresh()
        self.status_changed.emit(f"Aula \"{aula['nome']}\" excluída de {av['nome']}.")

    def _quick_add_aula(self, av: dict[str, Any]) -> None:
        if not self.current_turma_id or not self.current_uc_id:
            return
        sugestao = f"Aula {len(av.get('aulas', [])) + 1}"
        nome, ok = QInputDialog.getText(
            self,
            f"Adicionar Aula — {av['nome']}",
            f"Digite o tema, data ou número da nova aula para {av['nome']}:\n"
            "(Ex.: Dia 16/11, Aula 2, Sistema de Freios...)",
            QLineEdit.Normal,
            sugestao,
        )
        if not ok or not nome.strip():
            return
        ok_add, msg = self.store.add_aula_continua(
            self.current_turma_id, self.current_uc_id, av["id"], nome.strip()
        )
        if not ok_add:
            QMessageBox.warning(self, "Erro", msg)
            return
        self._expanded_cont[av["id"]] = True
        self.refresh()
        self.status_changed.emit(
            f"Aula \"{nome.strip()}\" adicionada em {av['nome']}!"
        )

    def _update_points_badge(self, uc: dict[str, Any]) -> None:
        total_pts = total_pontos_configurados(uc)
        rest = pontos_restantes(uc)
        if abs(total_pts - TOTAL_MAX_POINTS) < 0.01:
            self.pontos_badge.setText("Avaliações: 100 / 100 pts ✓")
            self.pontos_badge.setObjectName("PillSuccess")
        else:
            self.pontos_badge.setText(
                f"Avaliações: {_format_number(total_pts)} / 100 pts (faltam {_format_number(rest)})"
            )
            self.pontos_badge.setObjectName("PillWarning")
        self.pontos_badge.style().unpolish(self.pontos_badge)
        self.pontos_badge.style().polish(self.pontos_badge)

    def _update_summary_counters(
        self, turma: dict[str, Any], uc: dict[str, Any]
    ) -> None:
        cont = contar_situacoes_uc(turma, uc)
        self.aprovados_badge.setText(f"Aprovados (60–100): {cont['APROVADO']}")
        self.recuperacao_badge.setText(f"Recuperação (40–59): {cont['RECUPERAÇÃO']}")
        self.reprovados_badge.setText(f"Reprovados (0–39): {cont['REPROVADO']}")

    def _update_ss_hint(self, uc: dict[str, Any]) -> None:
        mode = uc.get("soft_skills_mode", "manual")
        if mode == "manual":
            self.ss_hint_label.setText("Digite de 0 a 20 diretamente na coluna Soft Skills.")
        elif mode == "automatica":
            self.ss_hint_label.setText(
                "Automática: proporcional às outras notas — (soma das outras ÷ 80) × 20."
            )
        elif mode == "criteriosa":
            self.ss_hint_label.setText(
                "Criteriosa: clique na célula de Soft Skills de um aluno para avaliar os 5 critérios."
            )
        elif mode == "continua":
            tem_cont = any(av.get("continua") for av in uc.get("avaliacoes", []))
            if tem_cont:
                self.ss_hint_label.setText(
                    "Contínua: vinculada automaticamente ao percentual da(s) avaliação(ões) contínua(s)."
                )
            else:
                self.ss_hint_label.setText(
                    "⚠ Crie ou marque uma avaliação como Contínua para calcular Soft Skills neste modo."
                )

    def _on_ss_mode_changed(self, _index: int) -> None:
        if not self.current_turma_id or not self.current_uc_id:
            return
        mode = self.ss_mode_combo.currentData()
        if mode:
            self.store.set_soft_skills_mode(
                self.current_turma_id, self.current_uc_id, mode
            )
            self.refresh()
            self.status_changed.emit(
                f"Modo Soft Skills alterado para: {_MODE_LABELS.get(mode, mode)}"
            )

    def _recalculate_row_ui(
        self, turma: dict[str, Any], uc: dict[str, Any], row_idx: int
    ) -> None:
        aluno = turma["alunos"][row_idx]
        aluno_id = aluno["id"]
        ss_mode = uc.get("soft_skills_mode", "manual")

        self._updating_table = True
        try:
            for c_idx, spec in enumerate(self._col_specs):
                k = spec["kind"]
                item = self.table.item(row_idx, c_idx)
                if item is None:
                    continue
                if k == "eval":
                    av = spec["av"]
                    if av["id"] == SOFT_SKILLS_ID and ss_mode in ("automatica", "continua"):
                        n = calcular_nota_avaliacao(uc, aluno_id, av)
                        item.setText(_format_number(n))
                    elif av["id"] == SOFT_SKILLS_ID and ss_mode == "criteriosa":
                        n = calcular_nota_avaliacao(uc, aluno_id, av)
                        item.setText(
                            f"{_format_number(n)}  ✎" if n is not None else "Avaliar..."
                        )
                    elif av.get("continua"):
                        n = calcular_nota_avaliacao(uc, aluno_id, av)
                        item.setText(_format_number(n) if n is not None else "0")
                elif k == "total":
                    tot = calcular_total_aluno_uc(uc, aluno_id)
                    item.setText(_format_number(tot))
                elif k == "situacao":
                    tot = calcular_total_aluno_uc(uc, aluno_id)
                    sit = calcular_situacao(tot)
                    item.setText(sit)
                    self._paint_status_item(item, sit)
        finally:
            self._updating_table = False

        self._update_summary_counters(turma, uc)

    def _on_lesson_changed(
        self,
        row_idx: int,
        aluno_id: str,
        av_id: str,
        aula_id: str,
        lesson_idx: int,
        combo: QComboBox,
    ) -> None:
        if self._updating_table:
            return
        turma, uc = self._get_context()
        if turma is None or uc is None:
            return
        conceito = combo.currentData() or ""
        self._style_lesson_combo(combo, conceito, lesson_idx)
        self.store.set_nota_continua(
            self.current_turma_id, self.current_uc_id, aluno_id, av_id, aula_id, conceito
        )
        self._recalculate_row_ui(turma, uc, row_idx)
        aluno_nome = turma["alunos"][row_idx]["nome"]
        self.status_changed.emit(f"✓ Conceito salvo automaticamente ({aluno_nome})")

    def _on_table_context_menu(self, pos) -> None:
        """Menu de contexto (botão direito) no nome do aluno: Renomear ou Remover desistente."""
        item = self.table.itemAt(pos)
        if item is None or item.column() != 0:
            return
        turma, _ = self._get_context()
        if turma is None:
            return
        row = item.row()
        alunos = turma.get("alunos", [])
        if not (0 <= row < len(alunos)):
            return
        aluno = alunos[row]

        menu = QMenu(self)
        act_rename = QAction(f"✏  Renomear \"{aluno['nome']}\"...", self)
        act_rename.triggered.connect(lambda _=False, a=aluno: self._rename_student(a))
        menu.addAction(act_rename)

        act_remove = QAction(f"🗑  Remover aluno desistente...", self)
        act_remove.triggered.connect(lambda _=False, a=aluno: self._remove_dropout_student(a))
        menu.addAction(act_remove)

        menu.exec(self.table.viewport().mapToGlobal(pos))

    def _rename_student(self, aluno: dict[str, Any]) -> None:
        if not self.current_turma_id:
            return
        novo, ok = QInputDialog.getText(
            self,
            "Renomear Estudante",
            "Nome completo do estudante:",
            QLineEdit.Normal,
            aluno.get("nome", ""),
        )
        if ok and novo.strip():
            self.store.rename_aluno(self.current_turma_id, aluno["id"], novo.strip())
            self.refresh()
            self.status_changed.emit(f"Estudante renomeado para {novo.strip().upper()}.")

    def _remove_dropout_student(self, aluno: dict[str, Any]) -> None:
        if not self.current_turma_id:
            return
        resp = QMessageBox.question(
            self,
            "Remover aluno desistente",
            f"Tem certeza que deseja remover o aluno desistente \"{aluno['nome']}\" da turma?\n\n"
            "Ele deixará de aparecer em todas as Unidades Curriculares desta turma e os "
            "contadores de Aprovados, Recuperação e Reprovados serão atualizados automaticamente.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if resp != QMessageBox.Yes:
            return
        if self.store.remove_aluno(self.current_turma_id, aluno["id"]):
            self.refresh()
            self.status_changed.emit(
                f"Aluno desistente removido da turma: {aluno['nome']}."
            )

    def _on_cell_clicked(self, row: int, col: int) -> None:
        turma, uc = self._get_context()
        if turma is None or uc is None:
            return
        if not (0 <= col < len(self._col_specs)):
            return
        spec = self._col_specs[col]
        if (
            spec["kind"] == "eval"
            and spec["av"]["id"] == SOFT_SKILLS_ID
            and uc.get("soft_skills_mode") == "criteriosa"
        ):
            self._open_criteriosa_for_row(row)

    def _open_criteriosa_for_row(self, start_row: int) -> None:
        row = start_row
        while True:
            turma, uc = self._get_context()
            if turma is None or uc is None:
                return
            alunos = turma.get("alunos", [])
            if not (0 <= row < len(alunos)):
                return

            aluno = alunos[row]
            atuais = uc.get("soft_skills_criterios", {}).get(aluno["id"], {})
            dlg = SoftSkillsCriteriosaDialog(
                aluno_nome=aluno["nome"],
                aluno_pos=row + 1,
                total_alunos=len(alunos),
                criterios_atuais=atuais,
                parent=self,
            )
            if dlg.exec() != QDialog.Accepted:
                return

            self.store.set_soft_skills_criterios(
                self.current_turma_id, self.current_uc_id, aluno["id"], dlg.get_criterios()
            )
            self._recalculate_row_ui(turma, uc, row)
            self.status_changed.emit(
                f"✓ Soft Skills Criteriosa salva ({aluno['nome']})"
            )
            if dlg.save_and_next and row + 1 < len(alunos):
                row += 1
            else:
                return

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if self._updating_table:
            return
        turma, uc = self._get_context()
        if turma is None or uc is None:
            return

        col = item.column()
        row = item.row()
        if not (0 <= col < len(self._col_specs)):
            return
        spec = self._col_specs[col]
        if spec["kind"] != "eval":
            return

        av = spec["av"]
        ss_mode = uc.get("soft_skills_mode", "manual")
        if av["id"] == SOFT_SKILLS_ID and ss_mode != "manual":
            return
        if av.get("continua"):
            return

        max_val = float(av["valor"])
        aluno = turma["alunos"][row]
        aluno_id = aluno["id"]
        anterior = uc.get("notas", {}).get(aluno_id, {}).get(av["id"])

        raw_text = item.text().strip()
        try:
            parsed = _parse_number(raw_text)
        except ValueError:
            QMessageBox.warning(
                self,
                "Valor inválido",
                f"Digite apenas números para \"{av['nome']}\" (ex.: 15 ou 15,5).",
            )
            self._restore_cell(item, anterior)
            return

        if parsed is not None:
            if parsed < 0:
                QMessageBox.warning(self, "Nota inválida", "A nota não pode ser negativa.")
                self._restore_cell(item, anterior)
                return
            if parsed > max_val + 1e-6:
                QMessageBox.warning(
                    self,
                    "Nota acima do limite",
                    f"A nota máxima para \"{av['nome']}\" é {_format_number(max_val)} pontos.",
                )
                self._restore_cell(item, anterior)
                return

        self.store.set_nota(
            self.current_turma_id, self.current_uc_id, aluno_id, av["id"], parsed
        )

        self._updating_table = True
        try:
            item.setText(_format_number(parsed))
        finally:
            self._updating_table = False

        self._recalculate_row_ui(turma, uc, row)
        self.status_changed.emit(
            f"✓ Nota salva automaticamente ({aluno['nome']} — {av['nome']})"
        )

    def _restore_cell(self, item: QTableWidgetItem, valor_anterior: float | None) -> None:
        self._updating_table = True
        try:
            item.setText(_format_number(valor_anterior))
        finally:
            self._updating_table = False

    def _open_add_evaluation(self) -> None:
        _, uc = self._get_context()
        if uc is None:
            return

        rest = pontos_restantes(uc)
        if rest <= 0.001:
            QMessageBox.information(
                self,
                "Total de 100 pontos já atingido",
                "Esta Unidade Curricular já atingiu o limite máximo de 100 pontos.\n\n"
                "Clique em \"Gerenciar Avaliações\" caso queira ajustar ou remover alguma avaliação.",
            )
            return

        dlg = EvaluationDialog(max_disponivel=rest, parent=self)
        if dlg.exec() == QDialog.Accepted:
            nome, valor, continua, primeira_aula = dlg.get_values()
            ok, msg = self.store.add_avaliacao(
                self.current_turma_id,
                self.current_uc_id,
                nome,
                valor,
                continua=continua,
                primeira_aula=primeira_aula,
            )
            if not ok:
                QMessageBox.warning(self, "Não foi possível adicionar", msg)
            else:
                self.refresh()
                self.status_changed.emit(
                    f"Avaliação \"{nome.upper()} ({_format_number(valor)} pts)\" adicionada!"
                )

    def _open_manage_evaluations(self) -> None:
        if not self.current_turma_id or not self.current_uc_id:
            return
        dlg = ManageEvaluationsDialog(
            self.store, self.current_turma_id, self.current_uc_id, self
        )
        dlg.exec()
        if dlg.changed:
            self.refresh()
            self.status_changed.emit("Avaliações da Unidade Curricular atualizadas.")

    def _export_pdf(self) -> None:
        turma, uc = self._get_context()
        if turma is None or uc is None:
            return
        hoje = datetime.now().strftime("%Y-%m-%d")
        suggested = str(
            Path.home() / f"ADAS_{_safe_filename(uc['nome'])}_{hoje}.pdf"
        )
        dest, _ = QFileDialog.getSaveFileName(
            self,
            "Salvar tabela de notas em PDF",
            suggested,
            "Arquivo PDF (*.pdf)",
        )
        if not dest:
            return
        try:
            export_uc_pdf(turma, uc, dest)
            self.status_changed.emit(f"✓ PDF salvo: {Path(dest).name}")
            QMessageBox.information(
                self,
                "PDF gerado com sucesso",
                f"O relatório em PDF da Unidade Curricular \"{uc['nome']}\" foi salvo em:\n{dest}",
            )
        except Exception as exc:
            QMessageBox.warning(self, "Erro ao gerar PDF", str(exc))

    def _apply_search_filter(self, text: str) -> None:
        query = text.strip().upper()
        for row in range(self.table.rowCount()):
            nome = (self.table.item(row, 0).text() if self.table.item(row, 0) else "").upper()
            self.table.setRowHidden(row, bool(query) and (query not in nome))
