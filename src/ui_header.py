"""Cabeçalho fixo e rodapé com alternância em loop (10s) entre Tiago Bolinha e logo do SENAI."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QAction, QColor, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from version import (
    APP_COLLABORATORS,
    APP_SHORT_NAME,
    APP_VERSION,
    get_asset_path,
    get_storage_mode_label,
)


class TopHeader(QFrame):
    """Barra superior exibida em todas as páginas do ADAS."""

    theme_toggled = Signal()
    export_backup_requested = Signal()
    import_backup_requested = Signal()
    clear_data_requested = Signal()
    update_clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("TopHeader")
        self.setFixedHeight(74)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(22, 10, 22, 10)
        layout.setSpacing(16)

        # Logo SENAI (adapta automaticamente ao modo claro/escuro)
        self.senai_logo_label = QLabel()
        self.senai_logo_label.setAlignment(Qt.AlignVCenter | Qt.AlignLeft)
        layout.addWidget(self.senai_logo_label)

        # Divisor vertical sutil
        divider = QFrame()
        divider.setFrameShape(QFrame.VLine)
        divider.setFixedHeight(38)
        divider.setStyleSheet("color: rgba(148, 163, 184, 0.45);")
        layout.addWidget(divider)

        # Nome do sistema
        title_box = QVBoxLayout()
        title_box.setSpacing(1)
        self.title_label = QLabel(APP_SHORT_NAME)
        self.title_label.setObjectName("AppTitle")
        self.subtitle_label = QLabel("Acompanhamento de Alunos do SENAI")
        self.subtitle_label.setObjectName("AppSubtitle")
        title_box.addWidget(self.title_label)
        title_box.addWidget(self.subtitle_label)
        layout.addLayout(title_box)

        layout.addStretch(1)

        # Botão verde pulsando lentamente (só aparece quando houver atualização no GitHub)
        self.update_btn = QPushButton("✨  Nova Versão Disponível")
        self.update_btn.setCursor(Qt.PointingHandCursor)
        self.update_btn.setVisible(False)
        self.update_btn.setToolTip(
            "Clique para ver o que mudou na nova versão (atualização opcional)"
        )
        self.update_btn.clicked.connect(self.update_clicked.emit)
        layout.addWidget(self.update_btn)

        self._pulse_anim = QVariantAnimation(self)
        self._pulse_anim.setStartValue(0.0)
        self._pulse_anim.setEndValue(1.0)
        self._pulse_anim.setDuration(1400)
        self._pulse_anim.setEasingCurve(QEasingCurve.InOutSine)
        self._pulse_anim.valueChanged.connect(self._apply_update_pulse_style)
        self._pulse_anim.finished.connect(self._reverse_pulse)
        self._pulse_forward = True

        # Botão Backup (Exportar / Importar / Limpar dados)
        self.backup_btn = QPushButton("💾  Backup ▾")
        self.backup_btn.setObjectName("ThemeToggleButton")
        self.backup_btn.setCursor(Qt.PointingHandCursor)
        self.backup_btn.setToolTip(
            "Leve suas turmas para outro computador ou limpe os dados deste PC"
        )
        backup_menu = QMenu(self.backup_btn)

        act_export = QAction("⬆  Exportar meus dados (.adas)...", self)
        act_export.triggered.connect(self.export_backup_requested.emit)
        backup_menu.addAction(act_export)

        act_import = QAction("⬇  Importar meus dados (.adas)...", self)
        act_import.triggered.connect(self.import_backup_requested.emit)
        backup_menu.addAction(act_import)

        backup_menu.addSeparator()

        act_clear = QAction("🗑  Limpar dados deste computador...", self)
        act_clear.triggered.connect(self.clear_data_requested.emit)
        backup_menu.addAction(act_clear)

        self.backup_btn.setMenu(backup_menu)
        layout.addWidget(self.backup_btn)

        # Botão alternador Claro / Escuro
        self.theme_btn = QPushButton()
        self.theme_btn.setObjectName("ThemeToggleButton")
        self.theme_btn.setCursor(Qt.PointingHandCursor)
        self.theme_btn.clicked.connect(self.theme_toggled.emit)
        layout.addWidget(self.theme_btn)

        # Selo de versão
        self.version_label = QLabel(APP_VERSION)
        self.version_label.setObjectName("VersionBadge")
        self.version_label.setToolTip(
            f"Versão atual do programa: {APP_VERSION}\n"
            "Padrão SemVer (Principal.Novidade.Correção)"
        )
        layout.addWidget(self.version_label, 0, Qt.AlignVCenter)

        self.apply_theme("light")

    def apply_theme(self, theme: str) -> None:
        logo_file = (
            "senai_branco_completo.png" if theme == "dark" else "senai_cor_completo.png"
        )
        logo_path = get_asset_path(logo_file)
        if logo_path.exists():
            pix = QPixmap(str(logo_path)).scaledToHeight(
                42, Qt.SmoothTransformation
            )
            self.senai_logo_label.setPixmap(pix)
        else:
            self.senai_logo_label.setText("SENAI")

        if theme == "dark":
            self.theme_btn.setText("☀  Modo Claro")
        else:
            self.theme_btn.setText("🌙  Modo Escuro")

    def show_update_available(self, version_tag: str) -> None:
        self.update_btn.setText(f"✨  Nova Versão Disponível ({version_tag})")
        self._apply_update_pulse_style(0.0)
        self.update_btn.setVisible(True)
        if self._pulse_anim.state() != QVariantAnimation.Running:
            self._pulse_forward = True
            self._pulse_anim.setStartValue(0.0)
            self._pulse_anim.setEndValue(1.0)
            self._pulse_anim.start()

    def _reverse_pulse(self) -> None:
        if not self.update_btn.isVisible():
            return
        self._pulse_forward = not self._pulse_forward
        if self._pulse_forward:
            self._pulse_anim.setStartValue(0.0)
            self._pulse_anim.setEndValue(1.0)
        else:
            self._pulse_anim.setStartValue(1.0)
            self._pulse_anim.setEndValue(0.0)
        self._pulse_anim.start()

    def _apply_update_pulse_style(self, value) -> None:
        t = float(value)
        # Alterna suavemente entre verde-esmeralda calmo (#15803D) e verde luminoso (#22C55E)
        r = int(21 + (34 - 21) * t)
        g = int(128 + (197 - 128) * t)
        b = int(61 + (94 - 61) * t)
        border_r = int(134 + (187 - 134) * t)
        border_g = int(239 + (247 - 239) * t)
        border_b = int(172 + (208 - 172) * t)
        self.update_btn.setStyleSheet(
            f"QPushButton {{"
            f"  background-color: rgb({r}, {g}, {b});"
            f"  color: #FFFFFF;"
            f"  border: 2px solid rgb({border_r}, {border_g}, {border_b});"
            f"  border-radius: 16px;"
            f"  padding: 5px 14px;"
            f"  font-size: 12px;"
            f"  font-weight: 700;"
            f"}}"
            f"QPushButton:hover {{"
            f"  background-color: #16A34A;"
            f"  border: 2px solid #FFFFFF;"
            f"}}"
        )


class BottomFooter(QFrame):
    """
    Rodapé presente em todas as telas com alternância em loop a cada 10 segundos:
    - Slide 1: [Foto pequena do Bolinha] Desenvolvido por Tiago Bolinha
    - Slide 2: [Logo do SENAI]
    - Slide 3: 🤝 Colaboração: Prof.ª Karen Hayron (pronto para novos colaboradores)
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("BottomFooter")
        self.setFixedHeight(42)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(22, 4, 22, 4)
        layout.setSpacing(12)

        self.left_label = QLabel(
            f"ADAS {APP_VERSION}  •  {get_storage_mode_label()}"
        )
        self.left_label.setObjectName("FooterText")
        layout.addWidget(self.left_label)

        layout.addStretch(1)

        # Bloco central em loop alternado (10 segundos)
        self.brand_stack = QStackedWidget()
        self.brand_stack.setFixedHeight(30)

        # Slide 0: Foto pequena do Bolinha + "Desenvolvido por Tiago Bolinha"
        bolinha_slide = QWidget()
        b_lay = QHBoxLayout(bolinha_slide)
        b_lay.setContentsMargins(0, 0, 0, 0)
        b_lay.setSpacing(8)
        b_lay.setAlignment(Qt.AlignCenter)

        mini_pic = QLabel()
        mini_pic.setFixedSize(24, 24)
        mini_pic.setAlignment(Qt.AlignCenter)
        bol_path = get_asset_path("bolinha_avatar.png")
        if not bol_path.exists():
            bol_path = get_asset_path("bolinha.jpg")
        if bol_path.exists():
            mini_pic.setPixmap(
                QPixmap(str(bol_path)).scaled(
                    24, 24, Qt.KeepAspectRatio, Qt.SmoothTransformation
                )
            )
        b_text = QLabel("Desenvolvido por Tiago Bolinha")
        b_text.setObjectName("FooterBrandText")
        b_lay.addWidget(mini_pic)
        b_lay.addWidget(b_text)
        self.brand_stack.addWidget(bolinha_slide)

        # Slide 1: Logo do SENAI
        senai_slide = QWidget()
        s_lay = QHBoxLayout(senai_slide)
        s_lay.setContentsMargins(0, 0, 0, 0)
        s_lay.setAlignment(Qt.AlignCenter)
        self.footer_senai_logo = QLabel()
        self.footer_senai_logo.setAlignment(Qt.AlignCenter)
        s_lay.addWidget(self.footer_senai_logo)
        self.brand_stack.addWidget(senai_slide)

        # Slide 2: Colaboradores (pronto para adicionar mais nomes no futuro)
        if APP_COLLABORATORS:
            collab_slide = QWidget()
            c_lay = QHBoxLayout(collab_slide)
            c_lay.setContentsMargins(0, 0, 0, 0)
            c_lay.setSpacing(6)
            c_lay.setAlignment(Qt.AlignCenter)
            nomes_colab = "  •  ".join(APP_COLLABORATORS)
            c_text = QLabel(f"🤝  Colaboração: {nomes_colab}")
            c_text.setObjectName("FooterBrandText")
            c_lay.addWidget(c_text)
            self.brand_stack.addWidget(collab_slide)

        self.brand_stack.setCurrentIndex(0)
        layout.addWidget(self.brand_stack)

        layout.addStretch(1)

        self.status_label = QLabel("Pronto")
        self.status_label.setObjectName("FooterText")
        layout.addWidget(self.status_label)

        # Timer de 10 segundos (10.000 ms) para alternar em loop contínuo
        self._loop_timer = QTimer(self)
        self._loop_timer.setInterval(10000)
        self._loop_timer.timeout.connect(self._toggle_brand_slide)
        self._loop_timer.start()

        self.apply_theme("light")

    def _toggle_brand_slide(self) -> None:
        total = self.brand_stack.count()
        if total <= 1:
            return
        next_idx = (self.brand_stack.currentIndex() + 1) % total
        self.brand_stack.setCurrentIndex(next_idx)

    def apply_theme(self, theme: str) -> None:
        logo_file = (
            "senai_branco_completo.png" if theme == "dark" else "senai_cor_completo.png"
        )
        logo_path = get_asset_path(logo_file)
        if logo_path.exists():
            pix = QPixmap(str(logo_path)).scaledToHeight(
                22, Qt.SmoothTransformation
            )
            self.footer_senai_logo.setPixmap(pix)
        else:
            self.footer_senai_logo.setText("SENAI")

    def set_status(self, message: str) -> None:
        self.status_label.setText(message)
