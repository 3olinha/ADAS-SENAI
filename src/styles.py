"""Estilos visuais (Modo Claro e Modo Escuro) do ADAS."""

from __future__ import annotations

LIGHT_PALETTE = {
    "bg": "#F3F6FA",
    "surface": "#FFFFFF",
    "surface_alt": "#F8FAFC",
    "border": "#D5DFEA",
    "border_strong": "#B6C6D8",
    "text": "#102A43",
    "text_muted": "#486581",
    "primary": "#004A8F",
    "primary_hover": "#003870",
    "primary_soft": "#E6F0FA",
    "accent": "#F25C05",
    "accent_hover": "#D94F04",
    "danger": "#D64545",
    "danger_hover": "#B83232",
    "danger_soft": "#FEE2E2",
    "success_bg": "#DCFCE7",
    "success_fg": "#166534",
    "reproved_bg": "#FEE2E2",
    "reproved_fg": "#991B1B",
    "warning_bg": "#FEF3C7",
    "warning_fg": "#92400E",
    "table_header_bg": "#004A8F",
    "table_header_fg": "#FFFFFF",
    "table_alt": "#F4F8FC",
    "table_grid": "#D9E2EC",
    "selection_bg": "#D6E8FB",
    "selection_fg": "#102A43",
}

DARK_PALETTE = {
    "bg": "#0F172A",
    "surface": "#1E293B",
    "surface_alt": "#162032",
    "border": "#334155",
    "border_strong": "#475569",
    "text": "#F1F5F9",
    "text_muted": "#94A3B8",
    "primary": "#2563EB",
    "primary_hover": "#1D4ED8",
    "primary_soft": "#1E3A5F",
    "accent": "#F97316",
    "accent_hover": "#EA580C",
    "danger": "#DC2626",
    "danger_hover": "#B91C1C",
    "danger_soft": "#451A1A",
    "success_bg": "#14532D",
    "success_fg": "#86EFAC",
    "reproved_bg": "#7F1D1D",
    "reproved_fg": "#FCA5A5",
    "warning_bg": "#451A03",
    "warning_fg": "#FCD34D",
    "table_header_bg": "#0C3B73",
    "table_header_fg": "#F8FAFC",
    "table_alt": "#172133",
    "table_grid": "#334155",
    "selection_bg": "#1E3A8A",
    "selection_fg": "#F8FAFC",
}


def get_palette(theme: str) -> dict[str, str]:
    return DARK_PALETTE if theme == "dark" else LIGHT_PALETTE


def build_stylesheet(theme: str) -> str:
    p = get_palette(theme)
    return f"""
    QMainWindow, QWidget#AppRoot {{
        background-color: {p["bg"]};
        color: {p["text"]};
        font-family: "Segoe UI", Arial, sans-serif;
        font-size: 13px;
    }}

    QWidget {{
        color: {p["text"]};
        font-family: "Segoe UI", Arial, sans-serif;
    }}

    QDialog {{
        background-color: {p["bg"]};
    }}

    /* Cabeçalho fixo em todas as telas */
    QFrame#TopHeader {{
        background-color: {p["surface"]};
        border-bottom: 2px solid {p["border"]};
    }}

    QLabel#AppTitle {{
        font-size: 18px;
        font-weight: 700;
        color: {p["primary"] if theme == "light" else "#60A5FA"};
    }}

    QLabel#AppSubtitle {{
        font-size: 12px;
        color: {p["text_muted"]};
    }}

    QLabel#VersionBadge {{
        background-color: {p["primary_soft"]};
        color: {p["primary"] if theme == "light" else "#93C5FD"};
        border: 1px solid {p["border"]};
        border-radius: 11px;
        padding: 3px 10px;
        font-size: 11px;
        font-weight: 700;
    }}

    QFrame#AvatarFrame {{
        border: 2px solid {p["accent"]};
        border-radius: 23px;
        background-color: {p["surface"]};
    }}

    /* Rodapé fixo */
    QFrame#BottomFooter {{
        background-color: {p["surface"]};
        border-top: 1px solid {p["border"]};
    }}

    QLabel#FooterText {{
        font-size: 11px;
        color: {p["text_muted"]};
    }}

    QLabel#FooterBrandText {{
        font-size: 12px;
        font-weight: 700;
        color: {p["text"]};
    }}

    QCheckBox, QRadioButton {{
        spacing: 8px;
        color: {p["text"]};
        font-size: 13px;
    }}

    QRadioButton::indicator {{
        width: 16px;
        height: 16px;
        border-radius: 9px;
    }}

    QRadioButton::indicator:unchecked {{
        background-color: #FFFFFF;
        border: 2px solid #94A3B8;
    }}

    QRadioButton::indicator:unchecked:hover {{
        background-color: #FFFFFF;
        border: 2px solid {p["primary"]};
    }}

    QRadioButton::indicator:checked {{
        background-color: {p["primary"]};
        border: 2px solid {p["primary"]};
    }}

    QCheckBox::indicator {{
        width: 16px;
        height: 16px;
        border-radius: 4px;
    }}

    QCheckBox::indicator:unchecked {{
        background-color: #FFFFFF;
        border: 2px solid #94A3B8;
    }}

    QCheckBox::indicator:unchecked:hover {{
        border: 2px solid {p["primary"]};
    }}

    QCheckBox::indicator:checked {{
        background-color: {p["primary"]};
        border: 2px solid {p["primary"]};
    }}

    /* Títulos de página */
    QLabel#PageTitle {{
        font-size: 22px;
        font-weight: 700;
        color: {p["text"]};
    }}

    QLabel#SectionHint {{
        font-size: 13px;
        color: {p["text_muted"]};
    }}

    /* Cartões */
    QFrame#Card {{
        background-color: {p["surface"]};
        border: 1px solid {p["border"]};
        border-radius: 12px;
    }}

    QFrame#UploadBox {{
        background-color: {p["surface_alt"]};
        border: 2px dashed {p["primary"]};
        border-radius: 10px;
    }}

    QFrame#PreviewBox {{
        background-color: {p["primary_soft"]};
        border: 1px solid {p["border"]};
        border-radius: 8px;
    }}

    /* Cartão de Turma na Tela Inicial */
    QFrame#TurmaCard {{
        background-color: {p["surface"]};
        border: 1px solid {p["border"]};
        border-radius: 14px;
    }}

    QPushButton#TurmaMainButton {{
        background-color: {p["surface"]};
        color: {p["text"]};
        border: 2px solid {p["primary"]};
        border-radius: 10px;
        padding: 18px 20px;
        font-size: 15px;
        font-weight: 700;
        text-align: center;
    }}

    QPushButton#TurmaMainButton:hover {{
        background-color: {p["primary_soft"]};
        border-color: {p["accent"]};
    }}

    /* Botões */
    QPushButton {{
        background-color: {p["surface"]};
        color: {p["text"]};
        border: 1px solid {p["border_strong"]};
        border-radius: 8px;
        padding: 8px 16px;
        font-size: 13px;
        font-weight: 600;
    }}

    QPushButton:hover {{
        background-color: {p["surface_alt"]};
        border-color: {p["primary"]};
    }}

    QPushButton:pressed {{
        background-color: {p["primary_soft"]};
    }}

    QPushButton:disabled {{
        background-color: {p["surface_alt"]};
        color: {p["text_muted"]};
        border-color: {p["border"]};
    }}

    QPushButton#PrimaryButton {{
        background-color: {p["primary"]};
        color: #FFFFFF;
        border: none;
        border-radius: 8px;
        padding: 10px 20px;
        font-size: 13px;
        font-weight: 700;
    }}

    QPushButton#PrimaryButton:hover {{
        background-color: {p["primary_hover"]};
    }}

    QPushButton#AccentButton {{
        background-color: {p["accent"]};
        color: #FFFFFF;
        border: none;
        border-radius: 8px;
        padding: 10px 20px;
        font-size: 13px;
        font-weight: 700;
    }}

    QPushButton#AccentButton:hover {{
        background-color: {p["accent_hover"]};
    }}

    QPushButton#DangerButton {{
        background-color: {p["danger"]};
        color: #FFFFFF;
        border: none;
        border-radius: 8px;
        padding: 8px 16px;
        font-size: 13px;
        font-weight: 600;
    }}

    QPushButton#DangerButton:hover {{
        background-color: {p["danger_hover"]};
    }}

    QPushButton#DangerOutlineButton {{
        background-color: transparent;
        color: {p["danger"]};
        border: 1px solid {p["danger"]};
        border-radius: 8px;
        padding: 7px 14px;
        font-size: 12px;
        font-weight: 600;
    }}

    QPushButton#DangerOutlineButton:hover {{
        background-color: {p["danger_soft"]};
    }}

    QPushButton#SmallSecondaryButton {{
        background-color: {p["surface_alt"]};
        color: {p["text"]};
        border: 1px solid {p["border_strong"]};
        border-radius: 8px;
        padding: 7px 14px;
        font-size: 12px;
        font-weight: 600;
    }}

    QPushButton#SmallSecondaryButton:hover {{
        border-color: {p["primary"]};
        background-color: {p["primary_soft"]};
    }}

    QPushButton#ThemeToggleButton {{
        background-color: {p["surface_alt"]};
        color: {p["text"]};
        border: 1px solid {p["border_strong"]};
        border-radius: 16px;
        padding: 6px 14px;
        font-size: 12px;
        font-weight: 600;
    }}

    QPushButton#ThemeToggleButton:hover {{
        border-color: {p["accent"]};
    }}

    QPushButton#ThemeToggleButton::menu-indicator {{
        width: 0px;
        image: none;
    }}

    QMenu {{
        background-color: {p["surface"]};
        color: {p["text"]};
        border: 1px solid {p["border_strong"]};
        border-radius: 8px;
        padding: 6px;
    }}

    QMenu::item {{
        padding: 8px 16px;
        border-radius: 6px;
        font-size: 13px;
    }}

    QMenu::item:selected {{
        background-color: {p["primary_soft"]};
        color: {p["primary"] if theme == "light" else "#93C5FD"};
    }}

    QMenu::separator {{
        height: 1px;
        background: {p["border"]};
        margin: 6px 8px;
    }}

    /* Campos de formulário e visualizadores de texto (imunes ao tema escuro/claro do Windows) */
    QLineEdit, QComboBox, QDoubleSpinBox, QSpinBox, QPlainTextEdit, QTextEdit, QTextBrowser {{
        background-color: {p["surface"]};
        color: {p["text"]};
        border: 1px solid {p["border_strong"]};
        border-radius: 8px;
        padding: 8px 12px;
        font-size: 13px;
        min-height: 22px;
    }}

    QTextBrowser {{
        background-color: {p["surface"]};
        color: {p["text"]};
        selection-background-color: {p["selection_bg"]};
        selection-color: {p["selection_fg"]};
        padding: 10px 12px;
    }}

    QProgressBar {{
        background-color: {p["surface_alt"]};
        color: {p["text"]};
        border: 1px solid {p["border_strong"]};
        border-radius: 6px;
        text-align: center;
        font-size: 12px;
        font-weight: 600;
        min-height: 18px;
    }}

    QProgressBar::chunk {{
        background-color: #16A34A;
        border-radius: 5px;
    }}

    QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus, QSpinBox:focus, QPlainTextEdit:focus {{
        border: 2px solid {p["primary"]};
    }}

    /* Destaque visual após importar PDF/.xls: verde clarinho (auto) e vermelho clarinho (manual) */
    QLineEdit[fieldState="auto"], QComboBox[fieldState="auto"] {{
        background-color: {"#ECFDF5" if theme == "light" else "#102C22"};
        border: 1.5px solid {"#6EE7B7" if theme == "light" else "#2E7D5B"};
    }}

    QLineEdit[fieldState="auto"]:focus, QComboBox[fieldState="auto"]:focus {{
        border: 2px solid {"#10B981" if theme == "light" else "#34D399"};
    }}

    QLineEdit[fieldState="manual"], QComboBox[fieldState="manual"] {{
        background-color: {"#FEF2F2" if theme == "light" else "#33171B"};
        border: 1.5px solid {"#FCA5A5" if theme == "light" else "#B91C1C"};
    }}

    QLineEdit[fieldState="manual"]:focus, QComboBox[fieldState="manual"]:focus {{
        border: 2px solid {"#EF4444" if theme == "light" else "#F87171"};
    }}

    QTabWidget::pane {{
        border: 1px solid {p["border"]};
        border-radius: 8px;
        background-color: {p["surface_alt"]};
        padding: 10px;
    }}

    QTabBar::tab {{
        background-color: {p["surface"]};
        color: {p["text_muted"]};
        border: 1px solid {p["border"]};
        border-bottom: none;
        border-top-left-radius: 8px;
        border-top-right-radius: 8px;
        padding: 8px 16px;
        margin-right: 4px;
        font-size: 12.5px;
        font-weight: 600;
    }}

    QTabBar::tab:selected {{
        background-color: {p["primary"]};
        color: #FFFFFF;
        border-color: {p["primary"]};
    }}

    QTabBar::tab:hover:!selected {{
        background-color: {p["primary_soft"]};
        color: {p["text"]};
    }}

    QListWidget {{
        background-color: {p["surface"]};
        color: {p["text"]};
        border: 1px solid {p["border_strong"]};
        border-radius: 8px;
        padding: 4px;
        font-size: 13px;
    }}

    QListWidget::item {{
        padding: 6px 10px;
        border-radius: 6px;
    }}

    QListWidget::item:selected {{
        background-color: {p["selection_bg"]};
        color: {p["selection_fg"]};
        font-weight: 600;
    }}

    QComboBox QAbstractItemView {{
        background-color: {p["surface"]};
        color: {p["text"]};
        border: 1px solid {p["border_strong"]};
        selection-background-color: {p["primary"]};
        selection-color: #FFFFFF;
    }}

    /* Labels de formulário */
    QLabel#FieldLabel {{
        font-size: 12px;
        font-weight: 700;
        color: {p["text"]};
        letter-spacing: 0.4px;
    }}

    /* Badges informativos */
    QLabel#PillInfo {{
        background-color: {p["primary_soft"]};
        color: {p["primary"] if theme == "light" else "#93C5FD"};
        border-radius: 10px;
        padding: 4px 10px;
        font-size: 12px;
        font-weight: 600;
    }}

    QLabel#PillSuccess {{
        background-color: {p["success_bg"]};
        color: {p["success_fg"]};
        border-radius: 10px;
        padding: 4px 10px;
        font-size: 12px;
        font-weight: 700;
    }}

    QLabel#PillWarning {{
        background-color: {p["warning_bg"]};
        color: {p["warning_fg"]};
        border-radius: 10px;
        padding: 4px 10px;
        font-size: 12px;
        font-weight: 700;
    }}

    QLabel#PillDanger {{
        background-color: {p["reproved_bg"]};
        color: {p["reproved_fg"]};
        border-radius: 10px;
        padding: 4px 10px;
        font-size: 12px;
        font-weight: 700;
    }}

    /* Tabela de Notas (estilo planilha) */
    QTableWidget {{
        background-color: {p["surface"]};
        alternate-background-color: {p["table_alt"]};
        color: {p["text"]};
        gridline-color: {p["table_grid"]};
        border: 1px solid {p["border_strong"]};
        border-radius: 8px;
        selection-background-color: {p["selection_bg"]};
        selection-color: {p["selection_fg"]};
        font-size: 13px;
    }}

    QTableWidget::item {{
        padding: 6px 8px;
    }}

    QHeaderView::section {{
        background-color: {p["table_header_bg"]};
        color: {p["table_header_fg"]};
        padding: 8px 10px;
        border: none;
        border-right: 1px solid rgba(255, 255, 255, 0.18);
        font-size: 12px;
        font-weight: 700;
    }}

    QTableCornerButton::section {{
        background-color: {p["table_header_bg"]};
        border: none;
    }}

    QHeaderView {{
        background-color: {p["surface"]};
    }}

    QWidget#ScrollContent {{
        background-color: {p["bg"]};
    }}

    QScrollArea {{
        border: none;
        background-color: {p["bg"]};
    }}

    QScrollBar:vertical {{
        background: {p["bg"]};
        width: 10px;
        margin: 0px;
    }}

    QScrollBar::handle:vertical {{
        background: {p["border_strong"]};
        min-height: 28px;
        border-radius: 5px;
    }}

    QScrollBar:horizontal {{
        background: {p["bg"]};
        height: 10px;
        margin: 0px;
    }}

    QScrollBar::handle:horizontal {{
        background: {p["border_strong"]};
        min-width: 28px;
        border-radius: 5px;
    }}

    QScrollBar::add-line, QScrollBar::sub-line {{
        width: 0px;
        height: 0px;
    }}
    """
