"""Tela Inicial do ADAS: lista de turmas criadas, botão + Criar Turma, Editar e Excluir com PDF."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from pdf_exporter import choose_pdf_mode, export_turma_pdf
from storage import (
    DataStore,
    alunos_ativos,
    alunos_evadidos,
    format_turma_title,
)


def _safe_filename(name: str) -> str:
    invalid = '<>:"/\\|?*'
    cleaned = "".join("_" if ch in invalid else ch for ch in name).strip()
    return cleaned[:70] or "turma_adas"


class DeleteTurmaDialog(QDialog):
    """Caixa de confirmação de exclusão com opções: Não / Sim / Salvar PDF."""

    RESULT_CANCEL = 0
    RESULT_DELETE = 1
    RESULT_SAVE_PDF = 2

    def __init__(self, turma_titulo: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Confirmar exclusão da turma")
        self.setModal(True)
        self.setMinimumWidth(460)
        self.choice = self.RESULT_CANCEL

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(16)

        title = QLabel("Tem certeza que deseja excluir esta turma?")
        title.setStyleSheet("font-size: 16px; font-weight: 700;")
        layout.addWidget(title)

        turma_box = QFrame()
        turma_box.setObjectName("PreviewBox")
        tb_layout = QVBoxLayout(turma_box)
        tb_layout.setContentsMargins(14, 12, 14, 12)
        turma_lbl = QLabel(turma_titulo)
        turma_lbl.setWordWrap(True)
        turma_lbl.setAlignment(Qt.AlignCenter)
        turma_lbl.setStyleSheet("font-size: 14px; font-weight: 700;")
        tb_layout.addWidget(turma_lbl)
        layout.addWidget(turma_box)

        warn = QLabel(
            "Ao excluir, todas as Unidades Curriculares e notas registradas nesta turma serão removidas.\n"
            "Se preferir guardar um registro antes, clique em \"Salvar PDF\"."
        )
        warn.setObjectName("SectionHint")
        warn.setWordWrap(True)
        layout.addWidget(warn)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        btn_no = QPushButton("Não")
        btn_no.setCursor(Qt.PointingHandCursor)
        btn_no.clicked.connect(self._on_no)

        btn_pdf = QPushButton("📄  Salvar PDF")
        btn_pdf.setObjectName("PrimaryButton")
        btn_pdf.setCursor(Qt.PointingHandCursor)
        btn_pdf.clicked.connect(self._on_pdf)

        btn_yes = QPushButton("Sim, excluir")
        btn_yes.setObjectName("DangerButton")
        btn_yes.setCursor(Qt.PointingHandCursor)
        btn_yes.clicked.connect(self._on_yes)

        btn_row.addWidget(btn_no)
        btn_row.addStretch(1)
        btn_row.addWidget(btn_pdf)
        btn_row.addWidget(btn_yes)
        layout.addLayout(btn_row)

    def _on_no(self) -> None:
        self.choice = self.RESULT_CANCEL
        self.reject()

    def _on_yes(self) -> None:
        self.choice = self.RESULT_DELETE
        self.accept()

    def _on_pdf(self) -> None:
        self.choice = self.RESULT_SAVE_PDF
        self.accept()


class HomePage(QWidget):
    """Página inicial com as turmas cadastradas e acesso à criação/edição/exclusão."""

    create_requested = Signal()
    open_turma_requested = Signal(str)
    edit_turma_requested = Signal(str)
    status_changed = Signal(str)

    def __init__(self, store: DataStore, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.store = store
        self._build_ui()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 22, 28, 18)
        outer.setSpacing(18)

        # Barra superior da página
        top_bar = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(2)

        page_title = QLabel("Minhas Turmas")
        page_title.setObjectName("PageTitle")
        self.count_label = QLabel("Nenhuma turma cadastrada")
        self.count_label.setObjectName("SectionHint")

        title_col.addWidget(page_title)
        title_col.addWidget(self.count_label)
        top_bar.addLayout(title_col)
        top_bar.addStretch(1)

        self.create_btn = QPushButton("+ Criar Turma")
        self.create_btn.setObjectName("PrimaryButton")
        self.create_btn.setCursor(Qt.PointingHandCursor)
        self.create_btn.setMinimumHeight(42)
        self.create_btn.setMinimumWidth(165)
        self.create_btn.clicked.connect(self.create_requested.emit)
        top_bar.addWidget(self.create_btn)

        outer.addLayout(top_bar)

        # Área rolável com os cartões das turmas
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        self.scroll_content = QWidget()
        self.scroll_content.setObjectName("ScrollContent")
        self.cards_layout = QVBoxLayout(self.scroll_content)
        self.cards_layout.setContentsMargins(2, 4, 8, 16)
        self.cards_layout.setSpacing(16)
        self.scroll.setWidget(self.scroll_content)

        outer.addWidget(self.scroll, 1)

    def refresh(self) -> None:
        while self.cards_layout.count():
            item = self.cards_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

        turmas = self.store.list_turmas()
        qtd = len(turmas)
        if qtd == 0:
            self.count_label.setText(
                "Clique em \"+ Criar Turma\" para importar sua primeira lista do Portal do Docente."
            )
            self._add_empty_state()
            return

        self.count_label.setText(
            f"{qtd} turma cadastrada" if qtd == 1 else f"{qtd} turmas cadastradas"
        )

        grid_host = QWidget()
        grid = QGridLayout(grid_host)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(18)

        cols = 2
        for idx, turma in enumerate(turmas):
            card = self._build_turma_card(turma)
            grid.addWidget(card, idx // cols, idx % cols)

        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        self.cards_layout.addWidget(grid_host)
        self.cards_layout.addStretch(1)

    def _add_empty_state(self) -> None:
        card = QFrame()
        card.setObjectName("Card")
        card.setMaximumWidth(620)

        lay = QVBoxLayout(card)
        lay.setContentsMargins(36, 40, 36, 40)
        lay.setSpacing(14)
        lay.setAlignment(Qt.AlignCenter)

        headline = QLabel("Nenhuma turma criada ainda")
        headline.setAlignment(Qt.AlignCenter)
        headline.setStyleSheet("font-size: 18px; font-weight: 700;")

        desc = QLabel(
            "Para começar, baixe a lista de estudantes em formato .xls no Portal do Docente\n"
            "e clique no botão abaixo para criar sua primeira turma no ADAS."
        )
        desc.setObjectName("SectionHint")
        desc.setAlignment(Qt.AlignCenter)
        desc.setWordWrap(True)

        btn = QPushButton("+ Criar Primeira Turma")
        btn.setObjectName("AccentButton")
        btn.setCursor(Qt.PointingHandCursor)
        btn.setMinimumHeight(44)
        btn.setMinimumWidth(220)
        btn.clicked.connect(self.create_requested.emit)

        lay.addWidget(headline)
        lay.addWidget(desc)
        lay.addSpacing(8)
        lay.addWidget(btn, alignment=Qt.AlignCenter)

        wrapper = QHBoxLayout()
        wrapper.addStretch(1)
        wrapper.addWidget(card)
        wrapper.addStretch(1)

        holder = QWidget()
        holder.setLayout(wrapper)
        self.cards_layout.addStretch(1)
        self.cards_layout.addWidget(holder)
        self.cards_layout.addStretch(2)

    def _build_turma_card(self, turma: dict[str, Any]) -> QFrame:
        turma_id = turma["id"]
        titulo = format_turma_title(turma)
        tipo = turma.get("tipo_curso", "")
        qtd_ativos = len(alunos_ativos(turma))
        qtd_ev = len(alunos_evadidos(turma))
        qtd_ucs = len(turma.get("ucs", []))

        card = QFrame()
        card.setObjectName("TurmaCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 16, 16, 14)
        lay.setSpacing(12)

        main_btn = QPushButton(titulo)
        main_btn.setObjectName("TurmaMainButton")
        main_btn.setCursor(Qt.PointingHandCursor)
        main_btn.setMinimumHeight(88)
        main_btn.setToolTip("Clique para abrir as Unidades Curriculares desta turma")
        main_btn.clicked.connect(
            lambda _=False, tid=turma_id: self.open_turma_requested.emit(tid)
        )

        if len(titulo) > 48:
            partes = titulo.split(" / ")
            if len(partes) >= 2:
                main_btn.setText(f"{partes[0]}\n{' / '.join(partes[1:])}")

        lay.addWidget(main_btn)

        meta_row = QHBoxLayout()
        meta_row.setSpacing(8)

        if tipo:
            badge_tipo = QLabel(tipo)
            badge_tipo.setObjectName("PillInfo")
            meta_row.addWidget(badge_tipo)

        cod_ev = (turma.get("codigo_evento") or "").strip()
        if cod_ev:
            badge_ev = QLabel(f"Evento: {cod_ev}")
            badge_ev.setObjectName("PillInfo")
            meta_row.addWidget(badge_ev)

        badge_alunos = QLabel(
            f"{qtd_ativos} ativos • {qtd_ev} evad."
            if qtd_ev > 0
            else (f"{qtd_ativos} aluno" if qtd_ativos == 1 else f"{qtd_ativos} alunos")
        )
        badge_alunos.setObjectName("PillInfo")
        meta_row.addWidget(badge_alunos)

        badge_ucs = QLabel(
            "Nenhuma UC ainda"
            if qtd_ucs == 0
            else (f"{qtd_ucs} Unidade Curricular" if qtd_ucs == 1 else f"{qtd_ucs} Unidades Curriculares")
        )
        badge_ucs.setObjectName("PillSuccess" if qtd_ucs > 0 else "PillWarning")
        meta_row.addWidget(badge_ucs)
        meta_row.addStretch(1)

        lay.addLayout(meta_row)

        actions = QHBoxLayout()
        actions.setSpacing(10)

        edit_btn = QPushButton("Editar")
        edit_btn.setObjectName("SmallSecondaryButton")
        edit_btn.setCursor(Qt.PointingHandCursor)
        edit_btn.clicked.connect(
            lambda _=False, tid=turma_id: self.edit_turma_requested.emit(tid)
        )

        del_btn = QPushButton("Excluir")
        del_btn.setObjectName("DangerOutlineButton")
        del_btn.setCursor(Qt.PointingHandCursor)
        del_btn.clicked.connect(lambda _=False, t=turma: self._confirm_delete(t))

        actions.addWidget(edit_btn, 1)
        actions.addWidget(del_btn, 1)
        lay.addLayout(actions)

        return card

    def _confirm_delete(self, turma: dict[str, Any]) -> None:
        titulo = format_turma_title(turma)
        dlg = DeleteTurmaDialog(titulo, self)
        dlg.exec()

        if dlg.choice == DeleteTurmaDialog.RESULT_DELETE:
            self.store.delete_turma(turma["id"])
            self.status_changed.emit(f"Turma removida: {titulo}")
            self.refresh()
        elif dlg.choice == DeleteTurmaDialog.RESULT_SAVE_PDF:
            mode = choose_pdf_mode(self)
            if mode is None:
                return
            detailed = mode == "detalhado"
            sufixo = "Detalhado" if detailed else "Simplificado"
            hoje = datetime.now().strftime("%Y-%m-%d")
            suggested = str(
                Path.home()
                / f"ADAS_{_safe_filename(turma.get('nome_curso', 'turma'))}_{sufixo}_{hoje}.pdf"
            )
            dest, _ = QFileDialog.getSaveFileName(
                self,
                f"Salvar PDF ({sufixo}) completo da Turma antes de excluir",
                suggested,
                "Arquivo PDF (*.pdf)",
            )
            if not dest:
                return
            try:
                export_turma_pdf(turma, dest, detailed=detailed)
            except Exception as exc:
                QMessageBox.warning(self, "Erro ao gerar PDF", str(exc))
                return

            self.status_changed.emit(f"PDF salvo em: {Path(dest).name}")
            resp = QMessageBox.question(
                self,
                "PDF salvo com sucesso!",
                f"O PDF completo da turma foi salvo em:\n{dest}\n\n"
                "Deseja concluir e excluir a turma do ADAS agora?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if resp == QMessageBox.Yes:
                self.store.delete_turma(turma["id"])
                self.status_changed.emit(f"PDF salvo e turma removida: {titulo}")
                self.refresh()
