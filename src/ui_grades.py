"""Tela da Lista de Notas da Unidade Curricular (v0.9.0: coluna fixa Nome do Aluno + recolhimento individual de aulas)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from PySide6.QtCore import QEasingCurve, QModelIndex, QPoint, QRect, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import (
    QAction,
    QBrush,
    QColor,
    QCursor,
    QFont,
    QFontMetrics,
    QKeySequence,
    QPainter,
    QPen,
    QShortcut,
)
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
    QTableView,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from pdf_exporter import choose_pdf_mode, export_uc_pdf
from storage import (
    DataStore,
    alunos_ativos,
    alunos_evadidos,
    arredondar_nota,
    calcular_nota_avaliacao,
    calcular_situacao,
    calcular_total_aluno_uc,
    contar_situacoes_uc,
    ensure_uc_structure,
    format_turma_title,
    get_soft_skills_max,
    is_ponderada,
    pontos_restantes,
    total_hardskills_max,
    total_pontos_configurados,
    valor_por_aula,
)
from styles import get_palette
from version import (
    CALC_MODES,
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
_CALC_MODE_LABELS = dict(CALC_MODES)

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
    """Formata valores de configuração (ex.: 20 -> '20', 6.67 -> '6,67')."""
    if val is None:
        return ""
    rounded = round(float(val), 2)
    if rounded.is_integer():
        return str(int(rounded))
    text = f"{rounded:.2f}".rstrip("0").rstrip(".")
    return text.replace(".", ",")


def _format_grade(val: float | None) -> str:
    """Formata notas dos alunos sem casas decimais (arredondamento escolar: ,5 para cima)."""
    if val is None:
        return ""
    return str(arredondar_nota(val))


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


class NoScrollDoubleSpinBox(QDoubleSpinBox):
    """Caixa numérica que ignora a rodinha do mouse para não alterar o teto de pontos sem querer."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFocusPolicy(Qt.ClickFocus)

    def wheelEvent(self, event) -> None:
        event.ignore()


class ColoredHeaderView(QHeaderView):
    """
    Cabeçalho personalizado com:
    - Cores distintas por coluna de aula contínua;
    - Pílula visual clicável ('▶ Expandir (X)' / '◀ Recolher') nas avaliações contínuas;
    - Cursor de mãozinha e destaque hover nas colunas clicáveis;
    - Cálculo automático de altura para nunca cortar nomes longos.
    """

    def __init__(self, orientation: Qt.Orientation, parent: QWidget | None = None) -> None:
        super().__init__(orientation, parent)
        self.default_bg = QColor("#004A8F")
        self.text_fg = QColor("#FFFFFF")
        self.column_colors: dict[int, QColor] = {}
        self.column_pills: dict[int, tuple[str, bool]] = {}  # col -> (texto, is_collapsed)
        self.clickable_cols: set[int] = set()
        self._hovered_col: int = -1
        self.setDefaultAlignment(Qt.AlignCenter)
        self.setMouseTracking(True)

    def set_theme_colors(self, default_bg: str, text_fg: str) -> None:
        self.default_bg = QColor(default_bg)
        self.text_fg = QColor(text_fg)
        self.viewport().update()

    def set_column_colors(self, mapping: dict[int, str]) -> None:
        self.column_colors = {idx: QColor(hex_c) for idx, hex_c in mapping.items()}
        self.viewport().update()

    def set_column_pills(
        self, pills: dict[int, tuple[str, bool]], clickable: set[int]
    ) -> None:
        self.column_pills = dict(pills)
        self.clickable_cols = set(clickable)
        self.viewport().update()

    def mouseMoveEvent(self, event) -> None:
        idx = self.logicalIndexAt(event.pos())
        if idx != self._hovered_col:
            self._hovered_col = idx
            self.viewport().update()
        if idx in self.clickable_cols:
            self.setCursor(Qt.PointingHandCursor)
        else:
            self.setCursor(Qt.ArrowCursor)
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered_col = -1
        self.setCursor(Qt.ArrowCursor)
        self.viewport().update()
        super().leaveEvent(event)

    def compute_required_height(self) -> int:
        model = self.model()
        if model is None:
            return 54
        font = QFont(self.font())
        font.setBold(True)
        font.setPointSize(9)
        fm = QFontMetrics(font)

        max_h = 52
        for col in range(self.count()):
            if self.isSectionHidden(col):
                continue
            w = max(80, self.sectionSize(col) - 14)
            raw = model.headerData(col, self.orientation(), Qt.DisplayRole)
            text = str(raw) if raw is not None else ""
            br = fm.boundingRect(QRect(0, 0, w, 400), Qt.AlignCenter | Qt.TextWordWrap, text)
            needed = br.height() + 16
            if col in self.column_pills:
                needed += 26  # espaço confortável para a pílula clicável abaixo do texto
            if needed > max_h:
                max_h = needed
        return min(110, max_h)

    def paintSection(self, painter: QPainter, rect, logicalIndex: int) -> None:
        if not rect.isValid() or rect.width() <= 0:
            return
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)

        bg = self.column_colors.get(logicalIndex, self.default_bg)
        painter.fillRect(rect, bg)

        # Destaque sutil ao passar o mouse em colunas clicáveis
        is_hovered = (
            logicalIndex == self._hovered_col and logicalIndex in self.clickable_cols
        )
        if is_hovered:
            painter.fillRect(rect, QColor(255, 255, 255, 24))

        # Linha divisória vertical sutil entre colunas
        painter.setPen(QColor(255, 255, 255, 48))
        painter.drawLine(rect.topRight(), rect.bottomRight())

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

        pill_info = self.column_pills.get(logicalIndex)
        if pill_info is not None and rect.width() >= 90:
            pill_text, is_collapsed = pill_info
            # Área superior para o nome + pontuação
            text_rect = rect.adjusted(6, 5, -6, -28)
            painter.drawText(text_rect, Qt.AlignCenter | Qt.TextWordWrap, text)

            # Pílula clicável destacada na base do cabeçalho
            pill_font = QFont(font)
            pill_font.setPointSize(8)
            pill_font.setBold(True)
            pfm = QFontMetrics(pill_font)
            pill_w = min(rect.width() - 14, pfm.horizontalAdvance(pill_text) + 20)
            pill_h = 20
            pill_x = rect.x() + (rect.width() - pill_w) // 2
            pill_y = rect.bottom() - pill_h - 5
            pill_rect = QRect(pill_x, pill_y, pill_w, pill_h)

            if is_collapsed:
                # Laranja vibrante SENAI chamando atenção para expandir
                pill_bg = QColor("#EA580C" if is_hovered else "#F25C05")
                pill_border = QColor("#FED7AA")
            else:
                # Branco translúcido elegante indicando recolher
                pill_bg = QColor(255, 255, 255, 68 if is_hovered else 42)
                pill_border = QColor(255, 255, 255, 190)

            painter.setBrush(pill_bg)
            painter.setPen(QPen(pill_border, 1.2))
            painter.drawRoundedRect(pill_rect, 9, 9)

            painter.setFont(pill_font)
            painter.setPen(QColor("#FFFFFF"))
            painter.drawText(pill_rect, Qt.AlignCenter, pill_text)
        else:
            text_rect = rect.adjusted(6, 5, -6, -5)
            painter.drawText(text_rect, Qt.AlignCenter | Qt.TextWordWrap, text)

        painter.restore()


class FrozenNameTableWidget(QTableWidget):
    """
    Tabela com a coluna 0 ('Nome do Aluno') sempre congelada à esquerda (igual ao Excel),
    mesmo quando há muitas aulas contínuas e o professor rola horizontalmente para a direita.
    """

    frozen_context_menu_requested = Signal(int, QPoint)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._syncing_width = False

        self.frozen_view = QTableView(self)
        self.frozen_view.setModel(self.model())
        self.frozen_view.setSelectionModel(self.selectionModel())
        self.frozen_view.setFocusPolicy(Qt.NoFocus)
        self.frozen_view.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.frozen_view.setAlternatingRowColors(True)
        self.frozen_view.setSelectionBehavior(QAbstractItemView.SelectItems)
        self.frozen_view.setSelectionMode(QAbstractItemView.SingleSelection)
        self.frozen_view.setFrameShape(QFrame.NoFrame)
        self.frozen_view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.frozen_view.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.frozen_view.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.frozen_view.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.frozen_view.verticalHeader().hide()
        self.frozen_view.verticalHeader().setDefaultSectionSize(38)

        self.frozen_header = ColoredHeaderView(Qt.Horizontal, self.frozen_view)
        self.frozen_header.setHighlightSections(False)
        self.frozen_header.setSectionsClickable(False)
        self.frozen_header.setFixedHeight(44)
        self.frozen_header.setMinimumSectionSize(120)
        self.frozen_view.setHorizontalHeader(self.frozen_header)

        self.frozen_view.setContextMenuPolicy(Qt.CustomContextMenu)
        self.frozen_view.customContextMenuRequested.connect(self._on_frozen_context_menu)

        self.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)

        # Garante que o painel congelado fique acima das células e combos ao rolar
        self.viewport().stackUnder(self.frozen_view)

        # Sincronização de scroll vertical nos dois sentidos
        self.verticalScrollBar().valueChanged.connect(
            self.frozen_view.verticalScrollBar().setValue
        )
        self.frozen_view.verticalScrollBar().valueChanged.connect(
            self.verticalScrollBar().setValue
        )

        # Sincronização de redimensionamento da coluna 0 e altura das linhas
        self.verticalHeader().sectionResized.connect(self._on_row_resized)
        self.verticalHeader().geometriesChanged.connect(self.update_frozen_geometry)
        self.frozen_header.sectionResized.connect(self._on_frozen_section_resized)

        self.apply_frozen_theme("light")

    def setHorizontalHeader(self, header: QHeaderView) -> None:
        super().setHorizontalHeader(header)
        header.sectionResized.connect(self._on_main_section_resized)
        header.geometriesChanged.connect(self.update_frozen_geometry)

    def apply_frozen_theme(self, theme: str) -> None:
        p = get_palette(theme)
        self.frozen_header.set_theme_colors(p["table_header_bg"], p["table_header_fg"])
        divider = "#94A3B8" if theme == "light" else "#475569"
        self.frozen_view.setStyleSheet(
            f"QTableView {{ "
            f"  background-color: {p['surface']}; "
            f"  alternate-background-color: {p['table_alt']}; "
            f"  color: {p['text']}; "
            f"  gridline-color: {p['table_grid']}; "
            f"  selection-background-color: {p['selection_bg']}; "
            f"  selection-color: {p['selection_fg']}; "
            f"  font-size: 13px; "
            f"  border: none; "
            f"  border-right: 2px solid {divider}; "
            f"}} "
            f"QTableView::item {{ padding: 6px 8px; }}"
        )

    def set_header_height(self, height: int) -> None:
        if self.horizontalHeader().height() != height:
            self.horizontalHeader().setFixedHeight(height)
        if self.frozen_header.height() != height:
            self.frozen_header.setFixedHeight(height)
        self.update_frozen_geometry()

    def sync_frozen_columns(self) -> None:
        """Mantém apenas a coluna 0 ('Nome do Aluno') visível no painel congelado."""
        col_count = self.columnCount()
        if col_count == 0:
            self.frozen_view.hide()
            return
        self.frozen_view.show()
        self.frozen_view.setColumnHidden(0, False)
        for c in range(1, col_count):
            self.frozen_view.setColumnHidden(c, True)
        self.frozen_view.verticalHeader().setDefaultSectionSize(
            self.verticalHeader().defaultSectionSize()
        )
        w0 = self.columnWidth(0)
        self._syncing_width = True
        try:
            self.frozen_view.setColumnWidth(0, w0)
        finally:
            self._syncing_width = False
        self.frozen_header.setFixedHeight(self.horizontalHeader().height())
        self.update_frozen_geometry()
        self.viewport().stackUnder(self.frozen_view)
        self.frozen_view.raise_()

    def setRowHidden(self, row: int, hide: bool) -> None:
        super().setRowHidden(row, hide)
        self.frozen_view.setRowHidden(row, hide)

    def update_frozen_geometry(self) -> None:
        if self.columnCount() == 0:
            self.frozen_view.hide()
            return
        x = self.verticalHeader().width() + self.frameWidth()
        y = self.frameWidth()
        w = self.columnWidth(0)
        h = self.viewport().height() + self.horizontalHeader().height()
        if w > 0 and h > 0:
            self.frozen_view.setGeometry(x, y, w, h)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.update_frozen_geometry()

    def scrollTo(
        self,
        index: QModelIndex,
        hint: QAbstractItemView.ScrollHint = QAbstractItemView.EnsureVisible,
    ) -> None:
        # Só rola horizontalmente para colunas depois do painel congelado
        if index.column() > 0:
            super().scrollTo(index, hint)

    def _on_main_section_resized(
        self, logical_index: int, _old_size: int, new_size: int
    ) -> None:
        if logical_index == 0 and not self._syncing_width:
            self._syncing_width = True
            try:
                self.frozen_view.setColumnWidth(0, new_size)
            finally:
                self._syncing_width = False
            self.update_frozen_geometry()

    def _on_frozen_section_resized(
        self, logical_index: int, _old_size: int, new_size: int
    ) -> None:
        if logical_index == 0 and not self._syncing_width:
            self._syncing_width = True
            try:
                self.setColumnWidth(0, new_size)
            finally:
                self._syncing_width = False
            self.update_frozen_geometry()

    def _on_row_resized(
        self, logical_index: int, _old_size: int, new_size: int
    ) -> None:
        self.frozen_view.setRowHeight(logical_index, new_size)

    def _on_frozen_context_menu(self, pos: QPoint) -> None:
        idx = self.frozen_view.indexAt(pos)
        if not idx.isValid() or idx.column() != 0:
            return
        self.frozen_context_menu_requested.emit(
            idx.row(), self.frozen_view.viewport().mapToGlobal(pos)
        )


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
        ponderada: bool = False,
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

        if ponderada:
            info_text = (
                "Modo Média Ponderada (20% Soft + 80% Hard): sem limite de 80 pontos!\n"
                "Todas as avaliações técnicas (Hard Skills) entram juntas na média normalizada "
                "(peso 80% da nota final) e Soft Skills entra com peso 20%."
            )
            spin_max = 10000.0
            default_val = valor_inicial if valor_inicial is not None else 20.0
        else:
            info_text = (
                f"A soma de todas as avaliações (incluindo Soft Skills = 20) deve chegar até "
                f"{int(TOTAL_MAX_POINTS)} pontos.\n"
                f"Pontos disponíveis para distribuir: {_format_number(max_disponivel)} pts."
            )
            spin_max = max(0.5, round(max_disponivel, 2))
            default_val = (
                valor_inicial
                if valor_inicial is not None
                else min(20.0, spin_max)
            )

        info = QLabel(info_text)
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
        self.valor_spin.setMaximum(spin_max)
        self.valor_spin.setSingleStep(5.0)
        self.valor_spin.setSuffix(" pts")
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
    """Janela de avaliação Criteriosa de Soft Skills com os critérios socioemocionais oficiais."""

    def __init__(
        self,
        aluno_nome: str,
        aluno_pos: int,
        total_alunos: int,
        criterios_atuais: dict[str, str],
        soft_max: float = SOFT_SKILLS_MAX,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.soft_max = float(soft_max) if soft_max > 0 else SOFT_SKILLS_MAX
        qtd_crit = len(SOFT_SKILLS_CRITERIA)
        peso_item = self.soft_max / qtd_crit
        meio_item = peso_item * 0.5

        self.setWindowTitle(
            f"Avaliação Criteriosa — Soft Skills ({_format_number(self.soft_max)} pontos)"
        )
        self.setModal(True)
        self.setMinimumWidth(780)
        self.setMinimumHeight(600)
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
            f"{qtd_crit} capacidades × {_format_number(peso_item)} pts cada "
            f"(Pleno = {_format_number(peso_item)} pts | Parcial = {_format_number(meio_item)} pts | Não Atendeu = 0 pts)"
        )
        lbl_sub.setObjectName("SectionHint")
        lbl_sub.setWordWrap(True)
        title_col.addWidget(lbl_aluno)
        title_col.addWidget(lbl_sub)
        top_row.addLayout(title_col, 1)

        self.score_badge = QLabel(f"Nota: 0 / {_format_number(self.soft_max)} pts")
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
        peso = self.soft_max / len(SOFT_SKILLS_CRITERIA)
        criterios = self.get_criterios()
        soma = sum(peso * CONCEPT_MULTIPLIER.get(c, 0.0) for c in criterios.values())
        self.score_badge.setText(
            f"Nota: {_format_grade(soma)} / {_format_number(self.soft_max)} pts"
        )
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

        pond = is_ponderada(uc)
        if pond:
            s_max = get_soft_skills_max(uc)
            h_max = total_hardskills_max(uc)
            self.summary_label.setText(
                f"Média Ponderada: Soft Skills ({_format_number(s_max)} pts → peso 20%)  •  "
                f"Hard Skills ({_format_number(h_max)} pts → peso 80%)"
            )
            self.summary_label.setObjectName("PillSuccess" if h_max > 0 else "PillWarning")
        else:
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
                if pond:
                    fixed_tag = QLabel("Peso 20% (Ponderada)")
                    fixed_tag.setObjectName("PillInfo")
                    top_row.addWidget(fixed_tag)
                    edit_ss_btn = QPushButton("Editar Máx.")
                    edit_ss_btn.setObjectName("SmallSecondaryButton")
                    edit_ss_btn.setCursor(Qt.PointingHandCursor)
                    edit_ss_btn.clicked.connect(
                        lambda _=False, a=av: self._edit_soft_max(a)
                    )
                    top_row.addWidget(edit_ss_btn)
                else:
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

    def _edit_soft_max(self, av: dict[str, Any]) -> None:
        atual = float(av.get("valor", SOFT_SKILLS_MAX))
        novo, ok = QInputDialog.getDouble(
            self,
            "Total Máximo de Soft Skills (Média Ponderada)",
            "Informe o total máximo de pontos de Soft Skills distribuídos\n"
            "(padrão sugerido: 20 pts — o peso na nota final será sempre 20%):",
            atual,
            0.5,
            10000.0,
            1,
        )
        if not ok or abs(novo - atual) < 1e-6:
            return
        if novo < atual:
            afetados = self.store.count_grades_above(
                self.turma_id, self.uc_id, SOFT_SKILLS_ID, novo
            )
            if afetados > 0:
                resp = QMessageBox.warning(
                    self,
                    "Atenção: notas de Soft Skills serão reduzidas",
                    f"{afetados} aluno(s) já possuem nota de Soft Skills maior que {_format_number(novo)} pts.\n\n"
                    f"Ao reduzir o máximo para {_format_number(novo)} pts, essas notas serão ajustadas ao novo limite.\n"
                    f"(Você ainda poderá usar '↩ Desfazer' depois na tela de notas.)\n\n"
                    f"Deseja continuar?",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                if resp != QMessageBox.Yes:
                    return
        ok_set, msg = self.store.set_soft_skills_max(self.turma_id, self.uc_id, novo)
        if not ok_set:
            QMessageBox.warning(self, "Aviso", msg)
        else:
            self.changed = True
            self._refresh_list()

    def _edit_av(self, av: dict[str, Any]) -> None:
        uc = self.store.get_uc(self.turma_id, self.uc_id)
        if not uc:
            return
        pond = is_ponderada(uc)
        max_disp = 10000.0 if pond else (pontos_restantes(uc) + float(av["valor"]))
        dlg = EvaluationDialog(
            max_disponivel=max_disp,
            titulo="Editar Avaliação",
            nome_inicial=av["nome"],
            valor_inicial=float(av["valor"]),
            continua_inicial=bool(av.get("continua")),
            is_edit=True,
            ponderada=pond,
            parent=self,
        )
        if dlg.exec() == QDialog.Accepted:
            novo_nome, novo_valor, continua, primeira_aula = dlg.get_values()
            if not continua and novo_valor < float(av["valor"]):
                afetados = self.store.count_grades_above(
                    self.turma_id, self.uc_id, av["id"], novo_valor
                )
                if afetados > 0:
                    resp = QMessageBox.warning(
                        self,
                        "Atenção: notas existentes serão reduzidas",
                        f"{afetados} aluno(s) já possuem nota maior que {_format_number(novo_valor)} pts "
                        f"em \"{av['nome']}\".\n\n"
                        f"Ao reduzir o valor para {_format_number(novo_valor)} pts, essas notas serão "
                        f"ajustadas para o novo limite.\n"
                        f"(Dica: se precisar voltar atrás depois, basta clicar em \"↩ Desfazer\" na tela de notas.)\n\n"
                        f"Deseja realmente reduzir o valor desta avaliação?",
                        QMessageBox.Yes | QMessageBox.No,
                        QMessageBox.No,
                    )
                    if resp != QMessageBox.Yes:
                        return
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
        self._hidden_lessons: set[str] = set()  # aula_id recolhidas individualmente
        self._col_specs: list[dict[str, Any]] = []
        self._active_alunos: list[dict[str, Any]] = []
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

        self.undo_btn = QPushButton("↩  Desfazer")
        self.undo_btn.setCursor(Qt.PointingHandCursor)
        self.undo_btn.setEnabled(False)
        self.undo_btn.setToolTip("Nenhuma alteração recente para desfazer (Ctrl+Z)")
        self.undo_btn.clicked.connect(self._on_undo)
        nav_row.addWidget(self.undo_btn)

        self.redo_btn = QPushButton("↪  Avançar")
        self.redo_btn.setCursor(Qt.PointingHandCursor)
        self.redo_btn.setEnabled(False)
        self.redo_btn.setToolTip("Nenhuma alteração desfeita para avançar (Ctrl+Y)")
        self.redo_btn.clicked.connect(self._on_redo)
        nav_row.addWidget(self.redo_btn)

        # Atalhos de teclado Ctrl+Z (Desfazer) e Ctrl+Y / Ctrl+Shift+Z (Avançar)
        self._undo_shortcut = QShortcut(QKeySequence("Ctrl+Z"), self)
        self._undo_shortcut.setContext(Qt.WidgetWithChildrenShortcut)
        self._undo_shortcut.activated.connect(self._on_undo_shortcut)

        self._redo_shortcut = QShortcut(QKeySequence("Ctrl+Y"), self)
        self._redo_shortcut.setContext(Qt.WidgetWithChildrenShortcut)
        self._redo_shortcut.activated.connect(self._on_redo_shortcut)

        self._redo_shortcut_alt = QShortcut(QKeySequence("Ctrl+Shift+Z"), self)
        self._redo_shortcut_alt.setContext(Qt.WidgetWithChildrenShortcut)
        self._redo_shortcut_alt.activated.connect(self._on_redo_shortcut)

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

        self.evadidos_badge = QLabel("")
        self.evadidos_badge.setObjectName("PillDanger")
        self.evadidos_badge.setVisible(False)

        badges_row.addStretch(1)
        badges_row.addWidget(self.alunos_badge)
        badges_row.addWidget(self.pontos_badge)
        badges_row.addWidget(self.aprovados_badge)
        badges_row.addWidget(self.recuperacao_badge)
        badges_row.addWidget(self.reprovados_badge)
        badges_row.addWidget(self.evadidos_badge)
        badges_row.addStretch(1)
        info_lay.addLayout(badges_row)

        outer.addWidget(info_card)

        # 3) Barra de ferramentas: Busca + Cálculo da Nota + Seletor de Modo Soft Skills
        tools_row = QHBoxLayout()
        tools_row.setSpacing(10)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("🔍  Filtrar aluno por nome...")
        self.search_input.setMinimumWidth(200)
        self.search_input.setMaximumWidth(260)
        self.search_input.textChanged.connect(self._apply_search_filter)
        tools_row.addWidget(self.search_input)

        calc_lbl = QLabel("Cálculo:")
        calc_lbl.setObjectName("FieldLabel")
        tools_row.addWidget(calc_lbl)

        self.calc_mode_combo = NoScrollComboBox()
        self.calc_mode_combo.setMinimumWidth(205)
        self.calc_mode_combo.setToolTip(
            "Soma Direta: Soft Skills (20) + avaliações somando 80 = 100 pts.\n"
            "Média Ponderada (sem casas decimais): ((Soft ÷ Máx. Soft) × 20) + ((Hard ÷ Máx. Hard) × 80)."
        )
        for code, label in CALC_MODES:
            self.calc_mode_combo.addItem(label, code)
        self.calc_mode_combo.currentIndexChanged.connect(self._on_calc_mode_changed)
        tools_row.addWidget(self.calc_mode_combo)

        self.soft_max_label = QLabel("Máx. Soft:")
        self.soft_max_label.setObjectName("FieldLabel")
        self.soft_max_label.setVisible(False)
        tools_row.addWidget(self.soft_max_label)

        self.soft_max_spin = NoScrollDoubleSpinBox()
        self.soft_max_spin.setDecimals(1)
        self.soft_max_spin.setMinimum(0.5)
        self.soft_max_spin.setMaximum(10000.0)
        self.soft_max_spin.setSingleStep(5.0)
        self.soft_max_spin.setSuffix(" pts")
        self.soft_max_spin.setKeyboardTracking(False)
        self.soft_max_spin.setMinimumWidth(92)
        self.soft_max_spin.setMaximumWidth(110)
        self.soft_max_spin.setToolTip(
            "Total máximo de pontos de Soft Skills distribuídos (padrão: 20 pts; peso na nota final = 20%)"
        )
        self.soft_max_spin.valueChanged.connect(self._on_soft_max_spin_changed)
        self.soft_max_spin.setVisible(False)
        tools_row.addWidget(self.soft_max_spin)

        self.ss_lbl = QLabel("Soft Skills (20 pts):")
        self.ss_lbl.setObjectName("FieldLabel")
        tools_row.addWidget(self.ss_lbl)

        self.ss_mode_combo = NoScrollComboBox()
        self.ss_mode_combo.setMinimumWidth(125)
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
        self.cont_bar_outer = QVBoxLayout(self.cont_bar)
        self.cont_bar_outer.setContentsMargins(12, 6, 12, 6)
        self.cont_bar_outer.setSpacing(4)
        self.cont_bar.setVisible(False)
        outer.addWidget(self.cont_bar)

        # 5) Tabela principal com coluna 0 ('Nome do Aluno') fixa e cabeçalho colorido customizado
        self.table = FrozenNameTableWidget()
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
        self.table.frozen_context_menu_requested.connect(self._open_student_context_menu)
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
        self.table.apply_frozen_theme(theme)
        if self.current_turma_id and self.current_uc_id:
            self.refresh()

    def load_uc(self, turma_id: str, uc_id: str) -> None:
        self._stop_animation()
        self.current_turma_id = turma_id
        self.current_uc_id = uc_id
        uc = self.store.get_uc(turma_id, uc_id)
        if uc is not None:
            saved_exp = uc.get("cont_expanded", {})
            self._expanded_cont = {
                str(k): bool(v) for k, v in saved_exp.items()
            } if isinstance(saved_exp, dict) else {}
            saved_hid = uc.get("hidden_lessons", [])
            self._hidden_lessons = (
                {str(x) for x in saved_hid} if isinstance(saved_hid, list) else set()
            )
        else:
            self._expanded_cont = {}
            self._hidden_lessons = set()
        self.search_input.clear()
        self.refresh()

    def _persist_cont_view_state(self) -> None:
        if not self.current_turma_id or not self.current_uc_id:
            return
        self.store.set_cont_view_state(
            self.current_turma_id,
            self.current_uc_id,
            self._expanded_cont,
            self._hidden_lessons,
        )

    def _enforce_column_visibility(self) -> None:
        """
        Garante que TODAS as colunas principais (Nome, Avaliações, Total, Situação)
        nunca fiquem ocultas por engano, e que cada aula contínua respeite seu estado real.
        """
        for c_idx, spec in enumerate(self._col_specs):
            k = spec["kind"]
            if k == "lesson":
                vis = self._is_lesson_visible(spec["av"]["id"], spec["aula"]["id"])
                self.table.setColumnHidden(c_idx, not vis)
                self.table.setColumnWidth(c_idx, LESSON_COL_WIDTH if vis else 0)
            else:
                self.table.setColumnHidden(c_idx, False)
                if k == "eval":
                    w_eval = 156 if spec["av"].get("continua") else 142
                    if self.table.columnWidth(c_idx) < 80:
                        self.table.setColumnWidth(c_idx, w_eval)
                elif k == "total":
                    if self.table.columnWidth(c_idx) < 60:
                        self.table.setColumnWidth(c_idx, 96)
                elif k == "situacao":
                    if self.table.columnWidth(c_idx) < 80:
                        self.table.setColumnWidth(c_idx, 128)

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
            if self._col_specs:
                self._enforce_column_visibility()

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
        self._adjust_header_height()
        self.table.update_frozen_geometry()

    def _adjust_header_height(self) -> None:
        """Ajusta automaticamente a altura do cabeçalho (principal e congelado) para nunca cortar nomes longos."""
        h = self.colored_header.compute_required_height()
        self.table.set_header_height(h)

    def _hidden_lessons_count(self, av: dict[str, Any]) -> int:
        return sum(1 for a in av.get("aulas", []) if a["id"] in self._hidden_lessons)

    def _is_lesson_visible(self, av_id: str, aula_id: str) -> bool:
        return self._expanded_cont.get(av_id, True) and (aula_id not in self._hidden_lessons)

    def _sync_header_pills(self) -> None:
        """Atualiza as pílulas clicáveis ('▶ Expandir (X)' / '▶ +X ocultas' / '◀ Recolher') e colunas clicáveis."""
        pills: dict[int, tuple[str, bool]] = {}
        clickable: set[int] = set()
        for c_idx, spec in enumerate(self._col_specs):
            if spec["kind"] == "eval" and spec["av"].get("continua"):
                av = spec["av"]
                expanded = self._expanded_cont.get(av["id"], True)
                qtd = len(av.get("aulas", []))
                hidden_cnt = self._hidden_lessons_count(av)
                if not expanded:
                    pill_text = f"▶  Expandir ({qtd})"
                    accent = True
                elif hidden_cnt > 0:
                    suf = "oculta" if hidden_cnt == 1 else "ocultas"
                    pill_text = f"▶  +{hidden_cnt} {suf}"
                    accent = True
                else:
                    pill_text = "◀  Recolher"
                    accent = False
                pills[c_idx] = (pill_text, accent)
                clickable.add(c_idx)
            elif spec["kind"] == "lesson":
                clickable.add(c_idx)
        self.colored_header.set_column_pills(pills, clickable)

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

        alunos = alunos_ativos(turma)
        self._active_alunos = alunos
        avaliacoes = uc.get("avaliacoes", [])
        ss_mode = uc.get("soft_skills_mode", "manual")

        self.alunos_badge.setText(
            f"{len(alunos)} aluno ativo" if len(alunos) == 1 else f"{len(alunos)} alunos ativos"
        )
        self._update_points_badge(uc)

        pond = is_ponderada(uc)
        soft_max = get_soft_skills_max(uc)

        self.calc_mode_combo.blockSignals(True)
        idx_calc = self.calc_mode_combo.findData(uc.get("calc_mode", "soma"))
        self.calc_mode_combo.setCurrentIndex(idx_calc if idx_calc >= 0 else 0)
        self.calc_mode_combo.blockSignals(False)

        self.soft_max_label.setVisible(pond)
        self.soft_max_spin.setVisible(pond)
        self.soft_max_spin.blockSignals(True)
        self.soft_max_spin.setValue(soft_max)
        self.soft_max_spin.blockSignals(False)
        self.ss_lbl.setText("Soft Skills (peso 20%):" if pond else "Soft Skills (20 pts):")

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
                headers.append(f"SOFT SKILLS\n({_format_number(av['valor'])} pts • {mode_lbl})")
            elif av.get("continua"):
                headers.append(
                    f"{av['nome']}\n({_format_number(av['valor'])} pts)"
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
                        f"{aula['nome']} ✎\n({_format_number(v_aula)} pts)"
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
                            "Clique com o botão direito para renomear, marcar como evadido ou excluir"
                        )
                        self.table.setItem(row_idx, col_idx, item)

                    elif kind == "eval":
                        av = spec["av"]
                        nota = calcular_nota_avaliacao(uc, aluno_id, av)
                        item = QTableWidgetItem()
                        item.setTextAlignment(Qt.AlignCenter)

                        if av["id"] == SOFT_SKILLS_ID:
                            if ss_mode == "manual":
                                item.setText(_format_grade(nota))
                                item.setToolTip(
                                    f"Soft Skills (Manual) — digite de 0 a {_format_number(av['valor'])}"
                                )
                            elif ss_mode == "criteriosa":
                                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                                item.setText(
                                    "Avaliar..." if nota is None else f"{_format_grade(nota)}  ✎"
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
                                    f"Clique para abrir os {len(SOFT_SKILLS_CRITERIA)} critérios da avaliação de Soft Skills"
                                )
                            else:
                                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                                item.setText(_format_grade(nota))
                                item.setFont(bold_font)
                                item.setToolTip(
                                    "Calculada automaticamente conforme o modo selecionado"
                                )
                        elif av.get("continua"):
                            item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                            item.setText(_format_grade(nota) if nota is not None else "0")
                            item.setFont(bold_font)
                            item.setToolTip(
                                "Calculada automaticamente pelas aulas contínuas (clique no cabeçalho para expandir/recolher)"
                            )
                        else:
                            item.setText(_format_grade(nota))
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
                        item = QTableWidgetItem(_format_grade(tot))
                        item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                        item.setTextAlignment(Qt.AlignCenter)
                        item.setFont(bold_font)
                        if is_ponderada(uc):
                            item.setToolTip(
                                "Média Ponderada (arredondada): ((Soft ÷ Máx. Soft) × 20) + ((Hard ÷ Máx. Hard) × 80)"
                            )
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
                    self.table.setColumnHidden(c_idx, False)
                    self.table.setColumnWidth(c_idx, MIN_NAME_COL_WIDTH)
                elif k == "eval":
                    av = spec["av"]
                    w_eval = 156 if av.get("continua") else 142
                    self.table.setColumnHidden(c_idx, False)
                    self.table.setColumnWidth(c_idx, w_eval)
                elif k == "lesson":
                    av_id = spec["av"]["id"]
                    aula_id = spec["aula"]["id"]
                    visible = self._is_lesson_visible(av_id, aula_id)
                    if visible:
                        self.table.setColumnHidden(c_idx, False)
                        self.table.setColumnWidth(c_idx, LESSON_COL_WIDTH)
                    else:
                        self.table.setColumnWidth(c_idx, 0)
                        self.table.setColumnHidden(c_idx, True)
                elif k == "total":
                    self.table.setColumnHidden(c_idx, False)
                    self.table.setColumnWidth(c_idx, 96)
                elif k == "situacao":
                    self.table.setColumnHidden(c_idx, False)
                    self.table.setColumnWidth(c_idx, 128)
        finally:
            self._updating_table = False

        self.table.sync_frozen_columns()
        self._sync_header_pills()
        self._rebalance_column_widths()
        QTimer.singleShot(0, self._rebalance_column_widths)
        self._update_summary_counters(turma, uc)
        self._apply_search_filter(self.search_input.text())
        self._update_undo_button()

    def _update_undo_button(self) -> None:
        if self.store.can_undo():
            lbl = self.store.undo_label()
            self.undo_btn.setEnabled(True)
            self.undo_btn.setToolTip(f"Desfazer: {lbl} (Ctrl+Z)")
        else:
            self.undo_btn.setEnabled(False)
            self.undo_btn.setToolTip("Nenhuma alteração recente para desfazer (Ctrl+Z)")

        if self.store.can_redo():
            rlbl = self.store.redo_label()
            self.redo_btn.setEnabled(True)
            self.redo_btn.setToolTip(f"Avançar: {rlbl} (Ctrl+Y)")
        else:
            self.redo_btn.setEnabled(False)
            self.redo_btn.setToolTip("Nenhuma alteração desfeita para avançar (Ctrl+Y)")

    def _on_undo_shortcut(self) -> None:
        if self.search_input.hasFocus():
            self.search_input.undo()
            return
        self._on_undo()

    def _on_redo_shortcut(self) -> None:
        if self.search_input.hasFocus():
            self.search_input.redo()
            return
        self._on_redo()

    def _sync_uc_view_after_history(self) -> None:
        if self.current_turma_id and self.current_uc_id:
            uc = self.store.get_uc(self.current_turma_id, self.current_uc_id)
            if uc is not None:
                saved_exp = uc.get("cont_expanded", {})
                self._expanded_cont = (
                    {str(k): bool(v) for k, v in saved_exp.items()}
                    if isinstance(saved_exp, dict)
                    else {}
                )
                saved_hid = uc.get("hidden_lessons", [])
                self._hidden_lessons = (
                    {str(x) for x in saved_hid}
                    if isinstance(saved_hid, list)
                    else set()
                )

    def _on_undo(self) -> None:
        if not self.store.can_undo():
            return
        ok, desc = self.store.undo()
        if not ok:
            return
        self._sync_uc_view_after_history()
        self.refresh()
        self.status_changed.emit(f"↩ Ação desfeita: {desc}")

    def _on_redo(self) -> None:
        if not self.store.can_redo():
            return
        ok, desc = self.store.redo()
        if not ok:
            return
        self._sync_uc_view_after_history()
        self.refresh()
        self.status_changed.emit(f"↪ Ação refeita: {desc}")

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

    def _clear_layout(self, layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
            elif item.layout() is not None:
                self._clear_layout(item.layout())

    def _rebuild_continuous_bar(self, uc: dict[str, Any]) -> None:
        self._clear_layout(self.cont_bar_outer)

        cont_avs = [av for av in uc.get("avaliacoes", []) if av.get("continua")]
        if not cont_avs:
            self.cont_bar.setVisible(False)
            return

        self.cont_bar.setVisible(True)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)

        lbl = QLabel("Avaliações Contínuas:")
        lbl.setObjectName("FieldLabel")
        row.addWidget(lbl)

        for av in cont_avs:
            av_id = av["id"]
            qtd_aulas = len(av.get("aulas", []))
            expanded = self._expanded_cont.get(av_id, True)
            hidden_cnt = self._hidden_lessons_count(av)

            if expanded and hidden_cnt > 0:
                suf = "oculta" if hidden_cnt == 1 else "ocultas"
                show_all_btn = QPushButton(
                    f"▸ Mostrar todas de {av['nome']} ({hidden_cnt} {suf})"
                )
                show_all_btn.setObjectName("AccentButton")
                show_all_btn.setCursor(Qt.PointingHandCursor)
                show_all_btn.setStyleSheet("padding: 5px 12px; font-size: 12px;")
                show_all_btn.clicked.connect(
                    lambda _=False, aid=av_id: self._expand_all_lessons(aid)
                )
                row.addWidget(show_all_btn)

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
            row.addWidget(toggle_btn)

            add_aula_btn = QPushButton(f"Adicionar aula em {av['nome']}")
            add_aula_btn.setObjectName("PrimaryButton")
            add_aula_btn.setCursor(Qt.PointingHandCursor)
            add_aula_btn.setStyleSheet("padding: 5px 12px; font-size: 12px;")
            add_aula_btn.clicked.connect(
                lambda _=False, a=av: self._quick_add_aula(a)
            )
            row.addWidget(add_aula_btn)

        tip_lbl = QLabel(
            "Dica: clique no cabeçalho de qualquer aula (✎) para recolher só ela, renomear ou excluir."
        )
        tip_lbl.setObjectName("SectionHint")
        has_show_all = any(
            self._expanded_cont.get(av["id"], True) and self._hidden_lessons_count(av) > 0
            for av in cont_avs
        )
        if len(cont_avs) == 1 and not has_show_all:
            row.addWidget(tip_lbl)
            row.addStretch(1)
            self.cont_bar_outer.addLayout(row)
        else:
            row.addStretch(1)
            self.cont_bar_outer.addLayout(row)
            self.cont_bar_outer.addWidget(tip_lbl)

    def _animate_columns(
        self, cols: list[int], expanding: bool, animate: bool = True
    ) -> None:
        """Anima um conjunto de colunas com efeito suave 'baralho de cartas'."""
        if not cols:
            self._rebalance_column_widths()
            return

        self._stop_animation()

        if not animate:
            for c_idx in cols:
                self.table.setColumnHidden(c_idx, not expanding)
                self.table.setColumnWidth(c_idx, LESSON_COL_WIDTH if expanding else 0)
            self._rebalance_column_widths()
            return

        n = len(cols)
        card_span = 0.62 if n > 1 else 1.0
        stagger_total = 1.0 - card_span

        if expanding:
            for c_idx in cols:
                self.table.setColumnWidth(c_idx, 0)
                self.table.setColumnHidden(c_idx, False)

        anim = QVariantAnimation(self)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setDuration(min(540, 220 + 60 * n))
        anim.setEasingCurve(QEasingCurve.Linear)

        def on_step(val: Any) -> None:
            progress = float(val)
            for idx, c_idx in enumerate(cols):
                order = idx if expanding else (n - 1 - idx)
                start_t = (order / (n - 1)) * stagger_total if n > 1 else 0.0
                local_t = max(0.0, min(1.0, (progress - start_t) / card_span))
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
            for c_idx in cols:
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

    def _toggle_continuous_expand(self, av_id: str, animate: bool = True) -> None:
        _, uc = self._get_context()
        if uc is None:
            return
        expanding = not self._expanded_cont.get(av_id, True)
        self._expanded_cont[av_id] = expanding

        av = next((a for a in uc.get("avaliacoes", []) if a["id"] == av_id), None)
        if expanding and av is not None:
            # Ao expandir o grupo inteiro, limpa recolhimentos individuais dessa avaliação
            for aula in av.get("aulas", []):
                self._hidden_lessons.discard(aula["id"])

        self._persist_cont_view_state()
        self._rebuild_continuous_bar(uc)
        self._sync_header_pills()

        if expanding:
            target_cols = [
                i
                for i, s in enumerate(self._col_specs)
                if s["kind"] == "lesson"
                and s["av"]["id"] == av_id
                and self.table.isColumnHidden(i)
            ]
        else:
            target_cols = [
                i
                for i, s in enumerate(self._col_specs)
                if s["kind"] == "lesson"
                and s["av"]["id"] == av_id
                and not self.table.isColumnHidden(i)
            ]
        self._animate_columns(target_cols, expanding=expanding, animate=animate)

    def _collapse_single_lesson(
        self, av_id: str, aula_id: str, animate: bool = True
    ) -> None:
        """Recolhe individualmente apenas uma coluna de aula contínua (ex.: aula já lançada)."""
        _, uc = self._get_context()
        if uc is None:
            return
        self._hidden_lessons.add(aula_id)

        av = next((a for a in uc.get("avaliacoes", []) if a["id"] == av_id), None)
        if av is not None:
            # Se TODAS as aulas da avaliação foram recolhidas, marca o grupo inteiro como recolhido
            if all(a["id"] in self._hidden_lessons for a in av.get("aulas", [])):
                self._expanded_cont[av_id] = False

        self._persist_cont_view_state()
        self._rebuild_continuous_bar(uc)
        self._sync_header_pills()

        col_idx = next(
            (
                i
                for i, s in enumerate(self._col_specs)
                if s["kind"] == "lesson"
                and s["av"]["id"] == av_id
                and s["aula"]["id"] == aula_id
            ),
            None,
        )
        if col_idx is not None:
            self._animate_columns([col_idx], expanding=False, animate=animate)
        self.status_changed.emit(
            "Aula recolhida individualmente. Clique em 'Mostrar todas' para reabri-la."
        )

    def _expand_all_lessons(self, av_id: str, animate: bool = True) -> None:
        """Reabre todas as aulas ocultas individualmente (ou recolhidas) de uma avaliação contínua."""
        _, uc = self._get_context()
        if uc is None:
            return
        av = next((a for a in uc.get("avaliacoes", []) if a["id"] == av_id), None)
        if av is None:
            return
        for aula in av.get("aulas", []):
            self._hidden_lessons.discard(aula["id"])
        self._expanded_cont[av_id] = True

        self._persist_cont_view_state()
        self._rebuild_continuous_bar(uc)
        self._sync_header_pills()

        hidden_cols = [
            i
            for i, s in enumerate(self._col_specs)
            if s["kind"] == "lesson"
            and s["av"]["id"] == av_id
            and self.table.isColumnHidden(i)
        ]
        self._animate_columns(hidden_cols, expanding=True, animate=animate)
        self.status_changed.emit(f"Todas as aulas de {av['nome']} estão visíveis.")

    def _on_header_clicked(self, col_idx: int) -> None:
        if not (0 <= col_idx < len(self._col_specs)):
            return
        spec = self._col_specs[col_idx]
        if spec["kind"] == "eval" and spec["av"].get("continua"):
            av = spec["av"]
            if self._expanded_cont.get(av["id"], True) and self._hidden_lessons_count(av) > 0:
                self._expand_all_lessons(av["id"])
            else:
                self._toggle_continuous_expand(av["id"])
        elif spec["kind"] == "lesson":
            self._open_lesson_header_menu(spec["av"], spec["aula"])

    def _open_lesson_header_menu(
        self, av: dict[str, Any], aula: dict[str, str]
    ) -> None:
        menu = QMenu(self)
        act_collapse = QAction(f"◀  Recolher somente \"{aula['nome']}\"", self)
        act_collapse.triggered.connect(
            lambda _=False: self._collapse_single_lesson(av["id"], aula["id"])
        )
        menu.addAction(act_collapse)

        menu.addSeparator()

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
        if is_ponderada(uc):
            s_max = get_soft_skills_max(uc)
            max_h = total_hardskills_max(uc)
            if max_h > 0:
                self.pontos_badge.setText(
                    f"Ponderada: Soft ({_format_number(s_max)}→20%) + Hard ({_format_number(max_h)}→80%) ✓"
                )
                self.pontos_badge.setObjectName("PillSuccess")
            else:
                self.pontos_badge.setText("Ponderada: adicione avaliações Hard Skills")
                self.pontos_badge.setObjectName("PillWarning")
        else:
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
        qtd_ev = cont.get("EVADIDO", 0)
        if qtd_ev > 0:
            self.evadidos_badge.setText(f"Evadidos: {qtd_ev}")
            self.evadidos_badge.setVisible(True)
        else:
            self.evadidos_badge.setVisible(False)

    def _update_ss_hint(self, uc: dict[str, Any]) -> None:
        mode = uc.get("soft_skills_mode", "manual")
        s_max = get_soft_skills_max(uc)
        if mode == "manual":
            self.ss_hint_label.setText(
                f"Digite de 0 a {_format_number(s_max)} diretamente na coluna Soft Skills."
            )
        elif mode == "automatica":
            if is_ponderada(uc):
                self.ss_hint_label.setText(
                    f"Automática (Ponderada): (Hard ÷ Máx. Hard) × {_format_number(s_max)} (peso 20%)."
                )
            else:
                self.ss_hint_label.setText(
                    "Automática: proporcional às outras notas — (soma das outras ÷ 80) × 20."
                )
        elif mode == "criteriosa":
            self.ss_hint_label.setText(
                f"Criteriosa: clique na célula de Soft Skills de um aluno para avaliar os {len(SOFT_SKILLS_CRITERIA)} critérios."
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

    def _on_calc_mode_changed(self, _index: int) -> None:
        if not self.current_turma_id or not self.current_uc_id:
            return
        mode = self.calc_mode_combo.currentData()
        if not mode:
            return
        ok, msg = self.store.set_calc_mode(
            self.current_turma_id, self.current_uc_id, mode
        )
        if not ok:
            QMessageBox.warning(self, "Não foi possível alterar o modo de cálculo", msg)
            _, uc = self._get_context()
            if uc is not None:
                self.calc_mode_combo.blockSignals(True)
                idx = self.calc_mode_combo.findData(uc.get("calc_mode", "soma"))
                self.calc_mode_combo.setCurrentIndex(idx if idx >= 0 else 0)
                self.calc_mode_combo.blockSignals(False)
            return
        self.refresh()
        self.status_changed.emit(
            f"Cálculo da nota alterado para: {_CALC_MODE_LABELS.get(mode, mode)}"
        )

    def _on_soft_max_spin_changed(self, novo_valor: float) -> None:
        if not self.current_turma_id or not self.current_uc_id:
            return
        _, uc = self._get_context()
        if uc is None or not is_ponderada(uc):
            return
        atual = get_soft_skills_max(uc)
        if abs(novo_valor - atual) < 1e-6:
            return
        if novo_valor < atual:
            afetados = self.store.count_grades_above(
                self.current_turma_id, self.current_uc_id, SOFT_SKILLS_ID, novo_valor
            )
            if afetados > 0:
                resp = QMessageBox.warning(
                    self,
                    "Atenção: notas de Soft Skills serão reduzidas",
                    f"{afetados} aluno(s) já possuem nota de Soft Skills maior que {_format_number(novo_valor)} pts.\n\n"
                    f"Ao reduzir o máximo para {_format_number(novo_valor)} pts, essas notas serão ajustadas ao novo limite.\n"
                    f"(Você pode usar '↩ Desfazer' depois se mudar de ideia.)\n\n"
                    f"Deseja continuar?",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                if resp != QMessageBox.Yes:
                    self.soft_max_spin.blockSignals(True)
                    self.soft_max_spin.setValue(atual)
                    self.soft_max_spin.blockSignals(False)
                    return
        ok, msg = self.store.set_soft_skills_max(
            self.current_turma_id, self.current_uc_id, novo_valor
        )
        if not ok:
            QMessageBox.warning(self, "Aviso", msg)
            self.soft_max_spin.blockSignals(True)
            self.soft_max_spin.setValue(atual)
            self.soft_max_spin.blockSignals(False)
            return
        self.refresh()
        self.status_changed.emit(
            f"Total máximo de Soft Skills atualizado para {_format_number(novo_valor)} pts (peso 20%)."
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
        if not (0 <= row_idx < len(self._active_alunos)):
            return
        aluno = self._active_alunos[row_idx]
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
                        item.setText(_format_grade(n))
                    elif av["id"] == SOFT_SKILLS_ID and ss_mode == "criteriosa":
                        n = calcular_nota_avaliacao(uc, aluno_id, av)
                        item.setText(
                            f"{_format_grade(n)}  ✎" if n is not None else "Avaliar..."
                        )
                    elif av.get("continua"):
                        n = calcular_nota_avaliacao(uc, aluno_id, av)
                        item.setText(_format_grade(n) if n is not None else "0")
                elif k == "total":
                    tot = calcular_total_aluno_uc(uc, aluno_id)
                    item.setText(_format_grade(tot))
                elif k == "situacao":
                    tot = calcular_total_aluno_uc(uc, aluno_id)
                    sit = calcular_situacao(tot)
                    item.setText(sit)
                    self._paint_status_item(item, sit)
        finally:
            self._updating_table = False

        self._update_summary_counters(turma, uc)
        self._update_undo_button()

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
        aluno_nome = (
            self._active_alunos[row_idx]["nome"]
            if 0 <= row_idx < len(self._active_alunos)
            else ""
        )
        self.status_changed.emit(f"✓ Conceito salvo automaticamente ({aluno_nome})")

    def _on_table_context_menu(self, pos) -> None:
        """Menu de contexto (botão direito) no nome do aluno: Renomear, Evadido ou Excluir."""
        item = self.table.itemAt(pos)
        if item is None or item.column() != 0:
            return
        self._open_student_context_menu(
            item.row(), self.table.viewport().mapToGlobal(pos)
        )

    def _open_student_context_menu(self, row: int, global_pos: QPoint) -> None:
        if not (0 <= row < len(self._active_alunos)):
            return
        aluno = self._active_alunos[row]

        menu = QMenu(self)
        act_rename = QAction(f"✏  Renomear \"{aluno['nome']}\"...", self)
        act_rename.triggered.connect(lambda _=False, a=aluno: self._rename_student(a))
        menu.addAction(act_rename)

        menu.addSeparator()

        act_evadido = QAction("🚪  Marcar como Evadido...", self)
        act_evadido.triggered.connect(
            lambda _=False, a=aluno: self._mark_student_evadido(a)
        )
        menu.addAction(act_evadido)

        act_remove = QAction("🗑  Excluir aluno definitivamente...", self)
        act_remove.triggered.connect(
            lambda _=False, a=aluno: self._remove_dropout_student(a)
        )
        menu.addAction(act_remove)

        menu.exec(global_pos)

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

    def _mark_student_evadido(self, aluno: dict[str, Any]) -> None:
        if not self.current_turma_id:
            return
        resp = QMessageBox.question(
            self,
            "Marcar aluno como Evadido",
            f"Marcar \"{aluno['nome']}\" como EVADIDO?\n\n"
            "• Ele sairá da lista de lançamento de notas e avaliações.\n"
            "• Nos relatórios em PDF, aparecerá ao final da tabela em vermelho com situação EVADIDO.\n"
            "• Você poderá restaurá-lo ou excluí-lo a qualquer momento em 'Gerenciar Alunos'.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if resp != QMessageBox.Yes:
            return
        if self.store.set_aluno_evadido(self.current_turma_id, aluno["id"], True):
            self.refresh()
            self.status_changed.emit(f"Aluno marcado como evadido: {aluno['nome']}.")

    def _remove_dropout_student(self, aluno: dict[str, Any]) -> None:
        if not self.current_turma_id:
            return
        resp = QMessageBox.question(
            self,
            "Excluir aluno definitivamente",
            f"Tem certeza que deseja EXCLUIR DEFINITIVAMENTE \"{aluno['nome']}\" da turma?\n\n"
            "Esta ação remove o aluno de TODAS as listas, telas e relatórios PDF (não poderá ser desfeita).\n"
            "Dica: se quiser que ele apareça como EVADIDO nos PDFs, use 'Marcar como Evadido'.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if resp != QMessageBox.Yes:
            return
        if self.store.remove_aluno(self.current_turma_id, aluno["id"]):
            self.refresh()
            self.status_changed.emit(
                f"Aluno excluído definitivamente da turma: {aluno['nome']}."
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
            alunos = self._active_alunos
            if not (0 <= row < len(alunos)):
                return

            aluno = alunos[row]
            atuais = uc.get("soft_skills_criterios", {}).get(aluno["id"], {})
            dlg = SoftSkillsCriteriosaDialog(
                aluno_nome=aluno["nome"],
                aluno_pos=row + 1,
                total_alunos=len(alunos),
                criterios_atuais=atuais,
                soft_max=get_soft_skills_max(uc),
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
        if not (0 <= row < len(self._active_alunos)):
            return
        aluno = self._active_alunos[row]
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

        if parsed is not None:
            parsed = float(arredondar_nota(parsed))
            if parsed > max_val + 1e-6:
                parsed = float(int(max_val))

        self.store.set_nota(
            self.current_turma_id, self.current_uc_id, aluno_id, av["id"], parsed
        )

        self._updating_table = True
        try:
            item.setText(_format_grade(parsed))
        finally:
            self._updating_table = False

        self._recalculate_row_ui(turma, uc, row)
        self.status_changed.emit(
            f"✓ Nota salva automaticamente ({aluno['nome']} — {av['nome']})"
        )

    def _restore_cell(self, item: QTableWidgetItem, valor_anterior: float | None) -> None:
        self._updating_table = True
        try:
            item.setText(_format_grade(valor_anterior))
        finally:
            self._updating_table = False

    def _open_add_evaluation(self) -> None:
        _, uc = self._get_context()
        if uc is None:
            return

        pond = is_ponderada(uc)
        rest = pontos_restantes(uc)
        if not pond and rest <= 0.001:
            QMessageBox.information(
                self,
                "Total de 100 pontos já atingido",
                "Esta Unidade Curricular já atingiu o limite máximo de 100 pontos no modo Soma Direta.\n\n"
                "• Para ajustar ou remover avaliações, clique em \"Gerenciar Avaliações\".\n"
                "• Se suas avaliações passam de 80 pontos, mude \"Cálculo\" para \"Média Ponderada (→ 80 pts)\".",
            )
            return

        dlg = EvaluationDialog(
            max_disponivel=10000.0 if pond else rest,
            ponderada=pond,
            parent=self,
        )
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
        mode = choose_pdf_mode(self)
        if mode is None:
            return
        detailed = mode == "detalhado"
        sufixo = "Detalhado" if detailed else "Simplificado"
        hoje = datetime.now().strftime("%Y-%m-%d")
        suggested = str(
            Path.home() / f"ADAS_{_safe_filename(uc['nome'])}_{sufixo}_{hoje}.pdf"
        )
        dest, _ = QFileDialog.getSaveFileName(
            self,
            f"Salvar PDF ({sufixo})",
            suggested,
            "Arquivo PDF (*.pdf)",
        )
        if not dest:
            return
        try:
            export_uc_pdf(turma, uc, dest, detailed=detailed)
            self.status_changed.emit(f"✓ PDF {sufixo} salvo: {Path(dest).name}")
            QMessageBox.information(
                self,
                "PDF gerado com sucesso",
                f"O relatório PDF ({sufixo}) da Unidade Curricular \"{uc['nome']}\" foi salvo em:\n{dest}",
            )
        except Exception as exc:
            QMessageBox.warning(self, "Erro ao gerar PDF", str(exc))

    def _apply_search_filter(self, text: str) -> None:
        query = text.strip().upper()
        for row in range(self.table.rowCount()):
            nome = (self.table.item(row, 0).text() if self.table.item(row, 0) else "").upper()
            self.table.setRowHidden(row, bool(query) and (query not in nome))
