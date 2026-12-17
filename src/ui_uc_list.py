"""Tela de Unidades Curriculares (Matérias/Módulos) dentro de uma Turma."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from pdf_exporter import choose_pdf_mode, export_turma_pdf, export_uc_pdf
from storage import (
    DataStore,
    alunos_ativos,
    alunos_evadidos,
    contar_situacoes_uc,
    format_turma_title,
    get_soft_skills_max,
    is_ponderada,
    total_hardskills_max,
    total_pontos_configurados,
)
from ui_class_form import PasteStudentsDialog


def _safe_filename(name: str) -> str:
    invalid = '<>:"/\\|?*'
    cleaned = "".join("_" if ch in invalid else ch for ch in name).strip()
    return cleaned[:70] or "relatorio_adas"


class DeleteUCDialog(QDialog):
    """Confirmação de exclusão de Unidade Curricular com opção de Salvar PDF antes."""

    RESULT_CANCEL = 0
    RESULT_DELETE = 1
    RESULT_SAVE_PDF = 2

    def __init__(self, uc_nome: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Excluir Unidade Curricular")
        self.setModal(True)
        self.setMinimumWidth(450)
        self.choice = self.RESULT_CANCEL

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(14)

        title = QLabel("Tem certeza que deseja excluir esta Unidade Curricular?")
        title.setStyleSheet("font-size: 16px; font-weight: 700;")
        layout.addWidget(title)

        box = QFrame()
        box.setObjectName("PreviewBox")
        bl = QVBoxLayout(box)
        bl.setContentsMargins(14, 10, 14, 10)
        lbl = QLabel(uc_nome)
        lbl.setAlignment(Qt.AlignCenter)
        lbl.setWordWrap(True)
        lbl.setStyleSheet("font-size: 14px; font-weight: 700;")
        bl.addWidget(lbl)
        layout.addWidget(box)

        warn = QLabel(
            "Todas as avaliações e notas lançadas nesta Unidade Curricular serão apagadas.\n"
            "Se quiser guardar um registro antes, clique em \"Salvar PDF\"."
        )
        warn.setObjectName("SectionHint")
        warn.setWordWrap(True)
        layout.addWidget(warn)

        row = QHBoxLayout()
        row.setSpacing(10)

        btn_no = QPushButton("Não")
        btn_no.setCursor(Qt.PointingHandCursor)
        btn_no.clicked.connect(self.reject)

        btn_pdf = QPushButton("📄  Salvar PDF")
        btn_pdf.setObjectName("PrimaryButton")
        btn_pdf.setCursor(Qt.PointingHandCursor)
        btn_pdf.clicked.connect(self._on_pdf)

        btn_yes = QPushButton("Sim, excluir")
        btn_yes.setObjectName("DangerButton")
        btn_yes.setCursor(Qt.PointingHandCursor)
        btn_yes.clicked.connect(self._on_yes)

        row.addWidget(btn_no)
        row.addStretch(1)
        row.addWidget(btn_pdf)
        row.addWidget(btn_yes)
        layout.addLayout(row)

    def _on_yes(self) -> None:
        self.choice = self.RESULT_DELETE
        self.accept()

    def _on_pdf(self) -> None:
        self.choice = self.RESULT_SAVE_PDF
        self.accept()


class ManageStudentsDialog(QDialog):
    """Janela rápida para adicionar alunos novos, renomear ou remover alunos desistentes."""

    def __init__(
        self, store: DataStore, turma_id: str, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.store = store
        self.turma_id = turma_id
        self.changed = False

        self.setWindowTitle("Gerenciar Alunos da Turma")
        self.setModal(True)
        self.setMinimumWidth(680)
        self.setMinimumHeight(490)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(12)

        title = QLabel("Estudantes da Turma")
        title.setStyleSheet("font-size: 16px; font-weight: 700;")
        layout.addWidget(title)

        hint = QLabel(
            "Adicione novos estudantes, marque como EVADIDO (sai da lista de notas e aparece em vermelho no PDF), "
            "restaure um aluno evadido ou exclua definitivamente."
        )
        hint.setObjectName("SectionHint")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        add_row = QHBoxLayout()
        add_row.setSpacing(8)
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Digite o nome do novo aluno e aperte Enter...")
        self.name_input.returnPressed.connect(self._add_one)
        add_row.addWidget(self.name_input, 1)

        add_btn = QPushButton("+ Adicionar")
        add_btn.setObjectName("PrimaryButton")
        add_btn.setCursor(Qt.PointingHandCursor)
        add_btn.clicked.connect(self._add_one)
        add_row.addWidget(add_btn)

        paste_btn = QPushButton("📋  Colar lista")
        paste_btn.setObjectName("SmallSecondaryButton")
        paste_btn.setCursor(Qt.PointingHandCursor)
        paste_btn.clicked.connect(self._paste_many)
        add_row.addWidget(paste_btn)
        layout.addLayout(add_row)

        self.list_widget = QListWidget()
        self.list_widget.currentItemChanged.connect(self._update_evadido_btn_label)
        layout.addWidget(self.list_widget, 1)

        act_row = QHBoxLayout()
        act_row.setSpacing(8)

        sort_btn = QPushButton("Ordenar A–Z")
        sort_btn.setObjectName("SmallSecondaryButton")
        sort_btn.setCursor(Qt.PointingHandCursor)
        sort_btn.clicked.connect(self._sort_az)
        act_row.addWidget(sort_btn)

        ren_btn = QPushButton("✏  Renomear")
        ren_btn.setObjectName("SmallSecondaryButton")
        ren_btn.setCursor(Qt.PointingHandCursor)
        ren_btn.clicked.connect(self._rename_selected)
        act_row.addWidget(ren_btn)

        self.evadido_btn = QPushButton("🚪  Marcar Evadido")
        self.evadido_btn.setObjectName("SmallSecondaryButton")
        self.evadido_btn.setCursor(Qt.PointingHandCursor)
        self.evadido_btn.clicked.connect(self._toggle_evadido_selected)
        act_row.addWidget(self.evadido_btn)

        act_row.addStretch(1)

        rem_btn = QPushButton("🗑  Excluir")
        rem_btn.setObjectName("DangerOutlineButton")
        rem_btn.setCursor(Qt.PointingHandCursor)
        rem_btn.setToolTip("Excluir definitivamente de todas as listas e relatórios")
        rem_btn.clicked.connect(self._remove_selected)
        act_row.addWidget(rem_btn)
        layout.addLayout(act_row)

        close_row = QHBoxLayout()
        self.count_pill = QLabel("0 alunos")
        self.count_pill.setObjectName("PillInfo")
        close_row.addWidget(self.count_pill)
        close_row.addStretch(1)
        close_btn = QPushButton("Fechar")
        close_btn.setObjectName("PrimaryButton")
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self.accept)
        close_row.addWidget(close_btn)
        layout.addLayout(close_row)

        self._refresh()

    def _refresh(self) -> None:
        self.list_widget.clear()
        turma = self.store.get_turma(self.turma_id)
        if not turma:
            return
        ativos = alunos_ativos(turma)
        evadidos = alunos_evadidos(turma)

        seq = 1
        for al in ativos:
            item = QListWidgetItem(f"{seq}.  {al.get('nome', '')}")
            item.setData(Qt.UserRole, al["id"])
            item.setData(Qt.UserRole + 1, False)
            self.list_widget.addItem(item)
            seq += 1

        for al in evadidos:
            item = QListWidgetItem(f"{seq}.  [EVADIDO]  {al.get('nome', '')}")
            item.setData(Qt.UserRole, al["id"])
            item.setData(Qt.UserRole + 1, True)
            item.setForeground(QBrush(QColor("#DC2626")))
            self.list_widget.addItem(item)
            seq += 1

        if evadidos:
            a_lbl = "ativo" if len(ativos) == 1 else "ativos"
            e_lbl = "evadido" if len(evadidos) == 1 else "evadidos"
            self.count_pill.setText(f"{len(ativos)} {a_lbl} • {len(evadidos)} {e_lbl}")
        else:
            self.count_pill.setText(
                f"{len(ativos)} aluno" if len(ativos) == 1 else f"{len(ativos)} alunos"
            )
        self._update_evadido_btn_label()

    def _update_evadido_btn_label(self, *_args) -> None:
        item = self.list_widget.currentItem()
        if item is not None and bool(item.data(Qt.UserRole + 1)):
            self.evadido_btn.setText("↩  Restaurar Aluno")
        else:
            self.evadido_btn.setText("🚪  Marcar Evadido")

    def _toggle_evadido_selected(self) -> None:
        item = self.list_widget.currentItem()
        if item is None:
            QMessageBox.information(
                self,
                "Selecione um aluno",
                "Clique em um estudante na lista para marcar como evadido ou restaurar.",
            )
            return
        aid = item.data(Qt.UserRole)
        is_ev = bool(item.data(Qt.UserRole + 1))
        turma = self.store.get_turma(self.turma_id)
        if not turma:
            return
        nome = next((a["nome"] for a in turma["alunos"] if a["id"] == aid), "")

        if is_ev:
            resp = QMessageBox.question(
                self,
                "Restaurar estudante",
                f"Restaurar \"{nome}\" para a lista ativa da turma?\n\n"
                "Todas as notas que já haviam sido lançadas para ele voltarão normalmente.",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.Yes,
            )
            if resp == QMessageBox.Yes:
                if self.store.set_aluno_evadido(self.turma_id, aid, False):
                    self.changed = True
                    self._refresh()
        else:
            resp = QMessageBox.question(
                self,
                "Marcar aluno como Evadido",
                f"Marcar \"{nome}\" como EVADIDO?\n\n"
                "• Ele sairá das listas de lançamento de notas.\n"
                "• Aparecerá em vermelho no final dos relatórios PDF com situação EVADIDO.\n"
                "• Você poderá restaurá-lo aqui a qualquer momento.",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if resp == QMessageBox.Yes:
                if self.store.set_aluno_evadido(self.turma_id, aid, True):
                    self.changed = True
                    self._refresh()

    def _add_one(self) -> None:
        nome = self.name_input.text().strip()
        if not nome:
            return
        if self.store.add_aluno(self.turma_id, nome):
            self.changed = True
            self.name_input.clear()
            self._refresh()
            self.list_widget.scrollToBottom()

    def _paste_many(self) -> None:
        dlg = PasteStudentsDialog(self)
        if dlg.exec() != QDialog.Accepted:
            return
        names = dlg.get_names()
        added = 0
        for nome in names:
            if self.store.add_aluno(self.turma_id, nome):
                added += 1
        if added > 0:
            self.changed = True
            self._refresh()

    def _sort_az(self) -> None:
        if self.store.sort_alunos_az(self.turma_id):
            self.changed = True
            self._refresh()

    def _rename_selected(self) -> None:
        item = self.list_widget.currentItem()
        if item is None:
            QMessageBox.information(
                self, "Selecione um aluno", "Clique em um estudante na lista para renomear."
            )
            return
        aid = item.data(Qt.UserRole)
        turma = self.store.get_turma(self.turma_id)
        if not turma:
            return
        atual = next((a["nome"] for a in turma["alunos"] if a["id"] == aid), "")
        novo, ok = QInputDialog.getText(
            self, "Renomear Estudante", "Nome completo:", QLineEdit.Normal, atual
        )
        if ok and novo.strip():
            self.store.rename_aluno(self.turma_id, aid, novo.strip())
            self.changed = True
            self._refresh()

    def _remove_selected(self) -> None:
        item = self.list_widget.currentItem()
        if item is None:
            QMessageBox.information(
                self,
                "Selecione um aluno",
                "Clique no estudante desistente na lista antes de clicar em Remover.",
            )
            return
        aid = item.data(Qt.UserRole)
        turma = self.store.get_turma(self.turma_id)
        if not turma:
            return
        nome = next((a["nome"] for a in turma["alunos"] if a["id"] == aid), "")
        resp = QMessageBox.question(
            self,
            "Excluir aluno definitivamente",
            f"Tem certeza que deseja EXCLUIR DEFINITIVAMENTE \"{nome}\"?\n\n"
            "O estudante será apagado de todas as listas, Unidades Curriculares e relatórios PDF "
            "(para mantê-lo como EVADIDO no PDF, use 'Marcar Evadido').",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if resp != QMessageBox.Yes:
            return
        if self.store.remove_aluno(self.turma_id, aid):
            self.changed = True
            self._refresh()


class UCListPage(QWidget):
    """Página que lista as Unidades Curriculares (matérias) de uma turma."""

    back_requested = Signal()
    open_uc_requested = Signal(str, str)  # (turma_id, uc_id)
    status_changed = Signal(str)

    def __init__(self, store: DataStore, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.store = store
        self.current_turma_id: str | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 20, 28, 16)
        outer.setSpacing(16)

        # Barra de navegação superior
        nav_row = QHBoxLayout()
        nav_row.setSpacing(12)

        back_btn = QPushButton("← Voltar para Turmas")
        back_btn.setCursor(Qt.PointingHandCursor)
        back_btn.clicked.connect(self.back_requested.emit)
        nav_row.addWidget(back_btn)

        nav_row.addStretch(1)

        self.students_btn = QPushButton("👥  Gerenciar Alunos")
        self.students_btn.setCursor(Qt.PointingHandCursor)
        self.students_btn.clicked.connect(self._manage_students)
        nav_row.addWidget(self.students_btn)

        self.pdf_turma_btn = QPushButton("📄  Salvar PDF da Turma")
        self.pdf_turma_btn.setCursor(Qt.PointingHandCursor)
        self.pdf_turma_btn.clicked.connect(self._export_turma_pdf)
        nav_row.addWidget(self.pdf_turma_btn)

        self.create_uc_btn = QPushButton("+ Nova Unidade Curricular")
        self.create_uc_btn.setObjectName("AccentButton")
        self.create_uc_btn.setCursor(Qt.PointingHandCursor)
        self.create_uc_btn.setMinimumHeight(40)
        self.create_uc_btn.clicked.connect(self._create_uc)
        nav_row.addWidget(self.create_uc_btn)

        outer.addLayout(nav_row)

        # Cartão informativo da turma
        info_card = QFrame()
        info_card.setObjectName("Card")
        info_lay = QVBoxLayout(info_card)
        info_lay.setContentsMargins(20, 14, 20, 14)
        info_lay.setSpacing(8)

        self.turma_title_label = QLabel("")
        self.turma_title_label.setAlignment(Qt.AlignCenter)
        self.turma_title_label.setWordWrap(True)
        self.turma_title_label.setStyleSheet("font-size: 18px; font-weight: 700;")
        info_lay.addWidget(self.turma_title_label)

        meta_row = QHBoxLayout()
        meta_row.setSpacing(10)
        self.tipo_badge = QLabel("")
        self.tipo_badge.setObjectName("PillInfo")
        self.evento_badge = QLabel("")
        self.evento_badge.setObjectName("PillInfo")
        self.evento_badge.setVisible(False)
        self.alunos_badge = QLabel("")
        self.alunos_badge.setObjectName("PillInfo")
        self.ucs_badge = QLabel("")
        self.ucs_badge.setObjectName("PillInfo")

        meta_row.addStretch(1)
        meta_row.addWidget(self.tipo_badge)
        meta_row.addWidget(self.evento_badge)
        meta_row.addWidget(self.alunos_badge)
        meta_row.addWidget(self.ucs_badge)
        meta_row.addStretch(1)
        info_lay.addLayout(meta_row)

        outer.addWidget(info_card)

        # Título da seção
        section_lbl = QLabel("Unidades Curriculares (Matérias)")
        section_lbl.setStyleSheet("font-size: 16px; font-weight: 700;")
        outer.addWidget(section_lbl)

        # Área rolável com os cartões das Unidades Curriculares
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

    def load_turma(self, turma_id: str) -> None:
        self.current_turma_id = turma_id
        self.refresh()

    def refresh(self) -> None:
        while self.cards_layout.count():
            item = self.cards_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

        if not self.current_turma_id:
            return
        turma = self.store.get_turma(self.current_turma_id)
        if turma is None:
            self.back_requested.emit()
            return

        self.turma_title_label.setText(format_turma_title(turma))
        self.tipo_badge.setText(f"Curso: {turma.get('tipo_curso', '-')}")

        cod_ev = (turma.get("codigo_evento") or "").strip()
        if cod_ev:
            self.evento_badge.setText(f"Evento: {cod_ev}")
            self.evento_badge.setVisible(True)
        else:
            self.evento_badge.setVisible(False)

        qtd_ativos = len(alunos_ativos(turma))
        qtd_ev = len(alunos_evadidos(turma))
        if qtd_ev > 0:
            self.alunos_badge.setText(f"{qtd_ativos} ativos • {qtd_ev} evadido(s)")
        else:
            self.alunos_badge.setText(
                f"{qtd_ativos} aluno" if qtd_ativos == 1 else f"{qtd_ativos} alunos"
            )

        ucs = turma.get("ucs", [])
        self.ucs_badge.setText(
            f"{len(ucs)} Unidade Curricular"
            if len(ucs) == 1
            else f"{len(ucs)} Unidades Curriculares"
        )

        if not ucs:
            self._add_empty_state()
            return

        grid_host = QWidget()
        grid = QGridLayout(grid_host)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(18)

        cols = 2
        for idx, uc in enumerate(ucs):
            card = self._build_uc_card(turma, uc)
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
        lay.setContentsMargins(36, 36, 36, 36)
        lay.setSpacing(14)
        lay.setAlignment(Qt.AlignCenter)

        headline = QLabel("Nenhuma Unidade Curricular criada nesta turma")
        headline.setAlignment(Qt.AlignCenter)
        headline.setStyleSheet("font-size: 17px; font-weight: 700;")

        desc = QLabel(
            "O acompanhamento de notas é organizado por Unidade Curricular (matéria).\n"
            "Clique no botão abaixo para criar a primeira matéria desta turma."
        )
        desc.setObjectName("SectionHint")
        desc.setAlignment(Qt.AlignCenter)
        desc.setWordWrap(True)

        btn = QPushButton("+ Criar Primeira Unidade Curricular")
        btn.setObjectName("AccentButton")
        btn.setCursor(Qt.PointingHandCursor)
        btn.setMinimumHeight(44)
        btn.setMinimumWidth(260)
        btn.clicked.connect(self._create_uc)

        lay.addWidget(headline)
        lay.addWidget(desc)
        lay.addSpacing(6)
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

    def _build_uc_card(self, turma: dict[str, Any], uc: dict[str, Any]) -> QFrame:
        turma_id = turma["id"]
        uc_id = uc["id"]
        pts = total_pontos_configurados(uc)
        cont = contar_situacoes_uc(turma, uc)

        card = QFrame()
        card.setObjectName("TurmaCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 16, 16, 14)
        lay.setSpacing(10)

        main_btn = QPushButton(uc["nome"])
        main_btn.setObjectName("TurmaMainButton")
        main_btn.setCursor(Qt.PointingHandCursor)
        main_btn.setMinimumHeight(74)
        main_btn.setToolTip("Clique para abrir a lista de notas desta Unidade Curricular")
        main_btn.clicked.connect(
            lambda _=False, tid=turma_id, uid=uc_id: self.open_uc_requested.emit(tid, uid)
        )
        lay.addWidget(main_btn)

        # Badges de resumo da UC
        meta_row = QHBoxLayout()
        meta_row.setSpacing(6)

        if is_ponderada(uc):
            s_max = get_soft_skills_max(uc)
            max_h = total_hardskills_max(uc)
            pts_lbl = QLabel(f"Ponderada ({s_max:g}S / {max_h:g}H)")
            pts_lbl.setObjectName("PillSuccess" if max_h > 0 else "PillWarning")
        else:
            pts_lbl = QLabel(f"{pts:g}/100 pts")
            pts_lbl.setObjectName("PillSuccess" if abs(pts - 100.0) < 0.01 else "PillWarning")
        meta_row.addWidget(pts_lbl)

        ap_lbl = QLabel(f"Aprov: {cont['APROVADO']}")
        ap_lbl.setObjectName("PillSuccess")
        meta_row.addWidget(ap_lbl)

        rec_lbl = QLabel(f"Recup: {cont['RECUPERAÇÃO']}")
        rec_lbl.setObjectName("PillWarning")
        meta_row.addWidget(rec_lbl)

        rep_lbl = QLabel(f"Reprov: {cont['REPROVADO']}")
        rep_lbl.setObjectName("PillDanger")
        meta_row.addWidget(rep_lbl)

        meta_row.addStretch(1)
        lay.addLayout(meta_row)

        # Botões Renomear e Excluir
        actions = QHBoxLayout()
        actions.setSpacing(10)

        ren_btn = QPushButton("Renomear")
        ren_btn.setObjectName("SmallSecondaryButton")
        ren_btn.setCursor(Qt.PointingHandCursor)
        ren_btn.clicked.connect(lambda _=False, u=uc: self._rename_uc(u))

        del_btn = QPushButton("Excluir")
        del_btn.setObjectName("DangerOutlineButton")
        del_btn.setCursor(Qt.PointingHandCursor)
        del_btn.clicked.connect(lambda _=False, u=uc: self._delete_uc(turma, u))

        actions.addWidget(ren_btn, 1)
        actions.addWidget(del_btn, 1)
        lay.addLayout(actions)

        return card

    def _manage_students(self) -> None:
        if not self.current_turma_id:
            return
        dlg = ManageStudentsDialog(self.store, self.current_turma_id, self)
        dlg.exec()
        if dlg.changed:
            self.refresh()
            self.status_changed.emit("Lista de estudantes da turma atualizada.")

    def _create_uc(self) -> None:
        if not self.current_turma_id:
            return
        nome, ok = QInputDialog.getText(
            self,
            "Nova Unidade Curricular",
            "Digite o nome da Unidade Curricular (matéria/módulo):\n"
            "(Ex.: Fundamentos de Mecânica, Sistemas de Freios, Eletricidade...)",
            QLineEdit.Normal,
            "",
        )
        if not ok:
            return
        nome = nome.strip()
        if not nome:
            QMessageBox.warning(
                self, "Campo obrigatório", "Informe o nome da Unidade Curricular."
            )
            return

        uc = self.store.create_uc(self.current_turma_id, nome)
        if uc:
            self.status_changed.emit(f"Unidade Curricular criada: {nome}")
            self.refresh()

    def _rename_uc(self, uc: dict[str, Any]) -> None:
        if not self.current_turma_id:
            return
        novo, ok = QInputDialog.getText(
            self,
            "Renomear Unidade Curricular",
            "Novo nome da Unidade Curricular:",
            QLineEdit.Normal,
            uc["nome"],
        )
        if ok and novo.strip():
            self.store.rename_uc(self.current_turma_id, uc["id"], novo.strip())
            self.status_changed.emit(f"Unidade Curricular renomeada para: {novo.strip()}")
            self.refresh()

    def _delete_uc(self, turma: dict[str, Any], uc: dict[str, Any]) -> None:
        dlg = DeleteUCDialog(uc["nome"], self)
        dlg.exec()

        if dlg.choice == DeleteUCDialog.RESULT_DELETE:
            self.store.delete_uc(turma["id"], uc["id"])
            self.status_changed.emit(f"Unidade Curricular removida: {uc['nome']}")
            self.refresh()
        elif dlg.choice == DeleteUCDialog.RESULT_SAVE_PDF:
            if self._save_single_uc_pdf(turma, uc):
                resp = QMessageBox.question(
                    self,
                    "PDF salvo!",
                    "O PDF foi salvo com sucesso.\nDeseja excluir a Unidade Curricular agora?",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                if resp == QMessageBox.Yes:
                    self.store.delete_uc(turma["id"], uc["id"])
                    self.status_changed.emit(f"PDF salvo e UC removida: {uc['nome']}")
                    self.refresh()

    def _save_single_uc_pdf(self, turma: dict[str, Any], uc: dict[str, Any]) -> bool:
        mode = choose_pdf_mode(self)
        if mode is None:
            return False
        detailed = mode == "detalhado"
        sufixo = "Detalhado" if detailed else "Simplificado"
        hoje = datetime.now().strftime("%Y-%m-%d")
        suggested = str(
            Path.home()
            / f"ADAS_{_safe_filename(uc['nome'])}_{sufixo}_{hoje}.pdf"
        )
        dest, _ = QFileDialog.getSaveFileName(
            self,
            f"Salvar PDF ({sufixo}) da Unidade Curricular",
            suggested,
            "Arquivo PDF (*.pdf)",
        )
        if not dest:
            return False
        try:
            export_uc_pdf(turma, uc, dest, detailed=detailed)
            self.status_changed.emit(f"PDF {sufixo} salvo em: {Path(dest).name}")
            QMessageBox.information(
                self, "PDF gerado com sucesso", f"Relatório ({sufixo}) salvo em:\n{dest}"
            )
            return True
        except Exception as exc:
            QMessageBox.warning(self, "Erro ao gerar PDF", str(exc))
            return False

    def _export_turma_pdf(self) -> None:
        if not self.current_turma_id:
            return
        turma = self.store.get_turma(self.current_turma_id)
        if turma is None:
            return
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
            f"Salvar PDF ({sufixo}) completo da Turma",
            suggested,
            "Arquivo PDF (*.pdf)",
        )
        if not dest:
            return
        try:
            export_turma_pdf(turma, dest, detailed=detailed)
            self.status_changed.emit(f"PDF da turma ({sufixo}) salvo: {Path(dest).name}")
            QMessageBox.information(
                self, "PDF gerado com sucesso", f"Relatório completo ({sufixo}) salvo em:\n{dest}"
            )
        except Exception as exc:
            QMessageBox.warning(self, "Erro ao gerar PDF", str(exc))
