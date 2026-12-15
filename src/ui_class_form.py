"""Tela de Criação e Edição de Turma (Importar PDF/.xls com preenchimento automático OU Cadastro Manual)."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import unicodedata

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from storage import DataStore
from version import TIPOS_CURSO, TURNOS
from xls_importer import ImportResult, import_student_list


def _sort_key(nome: str) -> str:
    nfkd = unicodedata.normalize("NFKD", nome or "")
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch)).upper().strip()


class _FormComboBox(QComboBox):
    """ComboBox que não muda acidentalmente ao girar a rodinha do mouse."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFocusPolicy(Qt.ClickFocus)

    def wheelEvent(self, event) -> None:
        event.ignore()


class _AdaptiveTabWidget(QTabWidget):
    """QTabWidget cuja altura acompanha exatamente a aba ativa (sem espaço vazio!)."""

    def sizeHint(self) -> QSize:
        w = self.currentWidget()
        if w is None:
            return super().sizeHint()
        tab_h = self.tabBar().sizeHint().height()
        content_h = w.sizeHint().height()
        return QSize(super().sizeHint().width(), tab_h + content_h + 24)

    def minimumSizeHint(self) -> QSize:
        w = self.currentWidget()
        if w is None:
            return super().minimumSizeHint()
        tab_h = self.tabBar().sizeHint().height()
        content_h = w.minimumSizeHint().height()
        return QSize(super().minimumSizeHint().width(), tab_h + content_h + 24)


class PasteStudentsDialog(QDialog):
    """Janela para colar vários nomes de alunos de uma só vez (1 nome por linha)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Colar Lista de Alunos")
        self.setModal(True)
        self.setMinimumWidth(480)
        self.setMinimumHeight(360)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(12)

        title = QLabel("Colar vários alunos de uma vez")
        title.setStyleSheet("font-size: 16px; font-weight: 700;")
        layout.addWidget(title)

        hint = QLabel(
            "Cole ou digite um nome completo por linha (você pode copiar de um arquivo Word, "
            "Excel ou WhatsApp). Linhas vazias e numeração inicial (ex.: '1 - ') são limpas automaticamente."
        )
        hint.setObjectName("SectionHint")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self.text_edit = QPlainTextEdit()
        self.text_edit.setPlaceholderText(
            "Exemplo:\n"
            "ANA PAULA MENDES\n"
            "BRUNO ALMEIDA COSTA\n"
            "CARLA FERNANDA LIMA"
        )
        layout.addWidget(self.text_edit, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)

        cancel_btn = QPushButton("Cancelar")
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)

        ok_btn = QPushButton("Adicionar Alunos")
        ok_btn.setObjectName("PrimaryButton")
        ok_btn.setCursor(Qt.PointingHandCursor)
        ok_btn.clicked.connect(self.accept)

        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(ok_btn)
        layout.addLayout(btn_row)

    def get_names(self) -> list[str]:
        import re

        names: list[str] = []
        for raw_line in self.text_edit.toPlainText().splitlines():
            # Remove numeração inicial opcional como "1 - ", "01. ", "1) "
            cleaned = re.sub(r"^\s*\d+\s*[\.\-\)]\s*", "", raw_line).strip()
            if cleaned:
                names.append(cleaned.upper())
        return names


class ClassFormPage(QWidget):
    """Página para criar uma nova turma ou editar uma turma existente."""

    cancelled = Signal()
    saved = Signal(str)
    status_changed = Signal(str)

    def __init__(self, store: DataStore, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.store = store
        self.editing_turma_id: str | None = None
        self.imported_result: ImportResult | None = None
        self.working_alunos: list[dict[str, str]] = []
        self.alunos_modified: bool = False
        self._build_ui()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 10, 24, 8)
        outer.setSpacing(6)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        scroll_host = QWidget()
        scroll_host.setObjectName("ScrollContent")
        host_layout = QHBoxLayout(scroll_host)
        host_layout.setContentsMargins(0, 2, 0, 8)

        card = QFrame()
        card.setObjectName("Card")
        card.setMaximumWidth(960)
        card.setMinimumWidth(620)
        card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)

        form = QVBoxLayout(card)
        form.setContentsMargins(24, 14, 24, 14)
        form.setSpacing(8)

        header_row = QHBoxLayout()
        self.page_title = QLabel("Criar Nova Turma")
        self.page_title.setObjectName("PageTitle")
        header_row.addWidget(self.page_title)
        header_row.addStretch(1)
        back_btn = QPushButton("← Voltar para Turmas")
        back_btn.setCursor(Qt.PointingHandCursor)
        back_btn.clicked.connect(self.cancelled.emit)
        header_row.addWidget(back_btn)
        form.addLayout(header_row)

        self.page_hint = QLabel(
            "Anexe a lista do Portal do Docente em PDF (preferencialmente) ou .xls para preencher tudo "
            "automaticamente, ou cadastre os estudantes manualmente caso o diário ainda não esteja pronto."
        )
        self.page_hint.setObjectName("SectionHint")
        self.page_hint.setWordWrap(True)
        form.addWidget(self.page_hint)

        # 1) LISTA DE ESTUDANTES (2 Abas com altura adaptativa por aba)
        lbl_est = QLabel("LISTA DE ESTUDANTES")
        lbl_est.setObjectName("FieldLabel")
        form.addWidget(lbl_est)

        self.students_tabs = _AdaptiveTabWidget()
        self.students_tabs.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        # ---- Aba 1: Importar .xls (compacta!) ----
        self.tab_xls = QWidget()
        xls_lay = QVBoxLayout(self.tab_xls)
        xls_lay.setContentsMargins(4, 4, 4, 4)
        xls_lay.setSpacing(6)

        upload_box = QFrame()
        upload_box.setObjectName("UploadBox")
        up_lay = QVBoxLayout(upload_box)
        up_lay.setContentsMargins(14, 10, 14, 10)
        up_lay.setSpacing(8)

        orientacao = QLabel(
            "Vá no Portal do Docente na turma desejada, clique na guia Alunos e baixe a lista em "
            "PDF (preferencialmente) ou .xls e anexe aqui."
        )
        orientacao.setWordWrap(True)
        orientacao.setStyleSheet("font-size: 12.5px; font-weight: 600;")
        up_lay.addWidget(orientacao)

        file_row = QHBoxLayout()
        file_row.setSpacing(12)

        self.browse_btn = QPushButton("📂  Procurar arquivo no computador...")
        self.browse_btn.setObjectName("PrimaryButton")
        self.browse_btn.setCursor(Qt.PointingHandCursor)
        self.browse_btn.setStyleSheet("padding: 7px 16px;")
        self.browse_btn.clicked.connect(self._choose_file)
        file_row.addWidget(self.browse_btn)

        self.file_name_label = QLabel("Nenhum arquivo selecionado")
        self.file_name_label.setObjectName("SectionHint")
        self.file_name_label.setWordWrap(True)
        file_row.addWidget(self.file_name_label, 1)
        up_lay.addLayout(file_row)

        self.import_status_label = QLabel("")
        self.import_status_label.setWordWrap(True)
        self.import_status_label.setVisible(False)
        up_lay.addWidget(self.import_status_label)

        xls_lay.addWidget(upload_box)
        self.students_tabs.addTab(self.tab_xls, "📂  Importar do Portal (PDF / .xls)")

        # ---- Aba 2: Adicionar / Gerenciar Alunos Manualmente ----
        self.tab_manual = QWidget()
        man_lay = QVBoxLayout(self.tab_manual)
        man_lay.setContentsMargins(6, 6, 6, 6)
        man_lay.setSpacing(6)

        man_hint = QLabel(
            "Diário ainda não saiu? Digite o nome do aluno e aperte Enter, ou cole uma lista completa. "
            "Você também pode remover alunos desistentes aqui."
        )
        man_hint.setObjectName("SectionHint")
        man_hint.setWordWrap(True)
        man_lay.addWidget(man_hint)

        add_row = QHBoxLayout()
        add_row.setSpacing(8)
        self.manual_name_input = QLineEdit()
        self.manual_name_input.setPlaceholderText(
            "Digite o nome completo do estudante e aperte Enter..."
        )
        self.manual_name_input.returnPressed.connect(self._add_manual_student)
        add_row.addWidget(self.manual_name_input, 1)

        add_one_btn = QPushButton("+ Adicionar")
        add_one_btn.setObjectName("PrimaryButton")
        add_one_btn.setCursor(Qt.PointingHandCursor)
        add_one_btn.setStyleSheet("padding: 7px 14px;")
        add_one_btn.clicked.connect(self._add_manual_student)
        add_row.addWidget(add_one_btn)

        paste_btn = QPushButton("📋  Colar lista")
        paste_btn.setObjectName("SmallSecondaryButton")
        paste_btn.setCursor(Qt.PointingHandCursor)
        paste_btn.setToolTip("Colar vários nomes de uma só vez (1 nome por linha)")
        paste_btn.clicked.connect(self._paste_manual_students)
        add_row.addWidget(paste_btn)
        man_lay.addLayout(add_row)

        self.students_list_widget = QListWidget()
        self.students_list_widget.setMinimumHeight(115)
        self.students_list_widget.setMaximumHeight(165)
        self.students_list_widget.currentRowChanged.connect(self._update_form_evadido_btn)
        man_lay.addWidget(self.students_list_widget)

        list_actions = QHBoxLayout()
        list_actions.setSpacing(8)

        self.manual_count_label = QLabel("0 alunos")
        self.manual_count_label.setObjectName("PillInfo")
        list_actions.addWidget(self.manual_count_label)
        list_actions.addStretch(1)

        sort_btn = QPushButton("Ordenar A–Z")
        sort_btn.setObjectName("SmallSecondaryButton")
        sort_btn.setCursor(Qt.PointingHandCursor)
        sort_btn.clicked.connect(self._sort_working_students)
        list_actions.addWidget(sort_btn)

        ren_btn = QPushButton("✏  Renomear")
        ren_btn.setObjectName("SmallSecondaryButton")
        ren_btn.setCursor(Qt.PointingHandCursor)
        ren_btn.clicked.connect(self._rename_selected_student)
        list_actions.addWidget(ren_btn)

        self.form_evadido_btn = QPushButton("🚪  Evadido")
        self.form_evadido_btn.setObjectName("SmallSecondaryButton")
        self.form_evadido_btn.setCursor(Qt.PointingHandCursor)
        self.form_evadido_btn.setToolTip("Marcar como evadido (ou restaurar) mantendo no final do PDF")
        self.form_evadido_btn.clicked.connect(self._toggle_evadido_selected_student)
        list_actions.addWidget(self.form_evadido_btn)

        rem_btn = QPushButton("🗑  Excluir")
        rem_btn.setObjectName("DangerOutlineButton")
        rem_btn.setCursor(Qt.PointingHandCursor)
        rem_btn.setToolTip("Excluir definitivamente de todas as listas e relatórios")
        rem_btn.clicked.connect(self._remove_selected_student)
        list_actions.addWidget(rem_btn)
        man_lay.addLayout(list_actions)

        self.students_tabs.addTab(self.tab_manual, "✏  Adicionar / Gerenciar Alunos (0)")
        self.students_tabs.currentChanged.connect(self._sync_tab_height)
        form.addWidget(self.students_tabs)
        self._sync_tab_height(0)

        # 2) TIPO DE CURSO e TURNO (Turno preenchido automaticamente pelo .xls, mas sempre editável!)
        row_tipo_turno = QHBoxLayout()
        row_tipo_turno.setSpacing(16)

        col_tipo = QVBoxLayout()
        col_tipo.setSpacing(5)
        lbl_tipo = QLabel("TIPO DE CURSO (auto do PDF/.xls ou manual)")
        lbl_tipo.setObjectName("FieldLabel")
        self.tipo_combo = _FormComboBox()
        self.tipo_combo.addItems(TIPOS_CURSO)
        self.tipo_combo.activated.connect(lambda _idx: self._on_manual_combo_picked(self.tipo_combo))
        col_tipo.addWidget(lbl_tipo)
        col_tipo.addWidget(self.tipo_combo)

        col_turno = QVBoxLayout()
        col_turno.setSpacing(5)
        lbl_turno = QLabel("TURNO (auto do PDF/.xls ou manual)")
        lbl_turno.setObjectName("FieldLabel")
        self.turno_combo = _FormComboBox()
        self.turno_combo.addItems(TURNOS)
        self.turno_combo.currentTextChanged.connect(self._update_preview)
        self.turno_combo.activated.connect(lambda _idx: self._on_manual_combo_picked(self.turno_combo))
        col_turno.addWidget(lbl_turno)
        col_turno.addWidget(self.turno_combo)

        row_tipo_turno.addLayout(col_tipo, 1)
        row_tipo_turno.addLayout(col_turno, 1)
        form.addLayout(row_tipo_turno)

        # 3) EMPRESA e CÓDIGO DO EVENTO lado a lado
        row_emp_ev = QHBoxLayout()
        row_emp_ev.setSpacing(16)

        col_emp = QVBoxLayout()
        col_emp.setSpacing(5)
        lbl_empresa = QLabel("EMPRESA")
        lbl_empresa.setObjectName("FieldLabel")
        self.empresa_input = QLineEdit()
        self.empresa_input.setPlaceholderText(
            "Empresa responsável pelos alunos (ex.: Indústria XYZ)"
        )
        self.empresa_input.textChanged.connect(self._update_preview)
        self.empresa_input.textEdited.connect(lambda _t: self._on_manual_input_edited(self.empresa_input))
        col_emp.addWidget(lbl_empresa)
        col_emp.addWidget(self.empresa_input)

        col_ev = QVBoxLayout()
        col_ev.setSpacing(5)
        lbl_evento = QLabel("CÓDIGO DO EVENTO (auto do PDF ou manual)")
        lbl_evento.setObjectName("FieldLabel")
        self.evento_input = QLineEdit()
        self.evento_input.setPlaceholderText(
            "Preenchido pelo PDF ou digite o nº do evento (ex.: 104520)"
        )
        self.evento_input.textEdited.connect(lambda _t: self._on_manual_input_edited(self.evento_input))
        col_ev.addWidget(lbl_evento)
        col_ev.addWidget(self.evento_input)

        row_emp_ev.addLayout(col_emp, 3)
        row_emp_ev.addLayout(col_ev, 2)
        form.addLayout(row_emp_ev)

        lbl_curso = QLabel("NOME DO CURSO (auto do PDF/.xls ou manual)")
        lbl_curso.setObjectName("FieldLabel")
        self.curso_input = QLineEdit()
        self.curso_input.setPlaceholderText(
            "Preenchido automaticamente pelo PDF/.xls ou digite o nome do curso aqui"
        )
        self.curso_input.textChanged.connect(self._update_preview)
        self.curso_input.textEdited.connect(lambda _t: self._on_manual_input_edited(self.curso_input))
        form.addWidget(lbl_curso)
        form.addWidget(self.curso_input)

        # Pré-visualização do botão na Tela Inicial
        preview_box = QFrame()
        preview_box.setObjectName("PreviewBox")
        prev_lay = QVBoxLayout(preview_box)
        prev_lay.setContentsMargins(12, 7, 12, 7)
        prev_lay.setSpacing(2)

        prev_title = QLabel("Pré-visualização do botão na Tela Inicial:")
        prev_title.setObjectName("SectionHint")
        prev_title.setAlignment(Qt.AlignCenter)

        self.preview_label = QLabel("NOME DO CURSO / EMPRESA / TURNO")
        self.preview_label.setAlignment(Qt.AlignCenter)
        self.preview_label.setWordWrap(True)
        self.preview_label.setStyleSheet("font-size: 13.5px; font-weight: 700;")

        prev_lay.addWidget(prev_title)
        prev_lay.addWidget(self.preview_label)
        form.addWidget(preview_box)

        # Botões finais: Cancelar e Criar
        btn_row = QHBoxLayout()
        btn_row.setSpacing(12)

        self.cancel_btn = QPushButton("Cancelar")
        self.cancel_btn.setCursor(Qt.PointingHandCursor)
        self.cancel_btn.setMinimumHeight(38)
        self.cancel_btn.setMinimumWidth(130)
        self.cancel_btn.clicked.connect(self.cancelled.emit)

        self.submit_btn = QPushButton("Criar")
        self.submit_btn.setObjectName("AccentButton")
        self.submit_btn.setCursor(Qt.PointingHandCursor)
        self.submit_btn.setMinimumHeight(38)
        self.submit_btn.setMinimumWidth(160)
        self.submit_btn.clicked.connect(self._on_submit)

        btn_row.addStretch(1)
        btn_row.addWidget(self.cancel_btn)
        btn_row.addWidget(self.submit_btn)
        form.addSpacing(2)
        form.addLayout(btn_row)

        host_layout.setAlignment(Qt.AlignTop)
        host_layout.addStretch(1)
        host_layout.addWidget(card, 10)
        host_layout.addStretch(1)

        scroll.setWidget(scroll_host)
        outer.addWidget(scroll, 1)

    def _sync_tab_height(self, current_index: int) -> None:
        """Ajusta a altura do QTabWidget para acompanhar exatamente a aba ativa (sem espaço vazio nem sobreposição!)."""
        for i in range(self.students_tabs.count()):
            page = self.students_tabs.widget(i)
            if page is None:
                continue
            if i == current_index:
                page.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
                page.setMaximumHeight(16777215)
                if page.layout() is not None:
                    page.layout().activate()
            else:
                page.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
                page.setMaximumHeight(0)
            page.updateGeometry()
        self.students_tabs.updateGeometry()
        active_page = self.students_tabs.widget(current_index)
        tab_h = self.students_tabs.tabBar().sizeHint().height()
        if active_page is not None:
            avail_w = max(480, self.students_tabs.width() - 28)
            content_h = (
                active_page.heightForWidth(avail_w)
                if active_page.hasHeightForWidth()
                else active_page.sizeHint().height()
            )
            content_h = max(content_h, active_page.sizeHint().height())
            target_h = tab_h + content_h + 40
        else:
            target_h = self.students_tabs.sizeHint().height()
        self.students_tabs.setFixedHeight(max(115, target_h))
        if self.students_tabs.parentWidget() is not None and self.students_tabs.parentWidget().layout() is not None:
            self.students_tabs.parentWidget().layout().activate()

    def _set_field_state(self, widget: QWidget, state: str) -> None:
        """Define o destaque visual do campo: 'auto' (verde clarinho), 'manual' (vermelho clarinho) ou ''."""
        widget.setProperty("fieldState", state)
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        widget.update()

    def _clear_all_field_states(self) -> None:
        for w in (
            self.tipo_combo,
            self.turno_combo,
            self.empresa_input,
            self.evento_input,
            self.curso_input,
        ):
            self._set_field_state(w, "")

    def _on_manual_input_edited(self, line_edit: QLineEdit) -> None:
        if self.imported_result is None:
            return
        if line_edit.text().strip():
            # Campo já preenchido pelo usuário -> remove o alerta vermelho
            if line_edit.property("fieldState") == "manual":
                self._set_field_state(line_edit, "")
        else:
            # Ficou vazio novamente após importação -> volta a sinalizar preenchimento manual
            self._set_field_state(line_edit, "manual")

    def _on_manual_combo_picked(self, combo: QComboBox) -> None:
        if combo.property("fieldState") == "manual":
            self._set_field_state(combo, "")

    def load_for_create(self) -> None:
        self.editing_turma_id = None
        self.imported_result = None
        self.working_alunos = []
        self.alunos_modified = False

        self.page_title.setText("Criar Nova Turma")
        self.submit_btn.setText("Criar")
        self.tipo_combo.setCurrentIndex(0)
        self.empresa_input.clear()
        self.evento_input.clear()
        self.turno_combo.setCurrentIndex(0)
        self.curso_input.clear()
        self._clear_all_field_states()
        self.manual_name_input.clear()
        self.file_name_label.setText("Nenhum arquivo selecionado")
        self.import_status_label.setVisible(False)
        self.students_tabs.setCurrentIndex(0)
        self._sync_tab_height(0)
        self._refresh_manual_list()
        self._update_preview()

    def load_for_edit(self, turma: dict[str, Any]) -> None:
        self.editing_turma_id = turma["id"]
        self.imported_result = None
        self.working_alunos = [dict(a) for a in turma.get("alunos", [])]
        self.alunos_modified = False

        self.page_title.setText("Editar Turma")
        self.submit_btn.setText("Salvar Alterações")

        tipo = turma.get("tipo_curso", "APRENDIZAGEM")
        idx_tipo = self.tipo_combo.findText(tipo, Qt.MatchFixedString)
        self.tipo_combo.setCurrentIndex(idx_tipo if idx_tipo >= 0 else 0)

        self.empresa_input.setText(turma.get("empresa", ""))
        self.evento_input.setText(turma.get("codigo_evento", ""))

        turno = turma.get("turno", "MATUTINO")
        idx_turno = self.turno_combo.findText(turno, Qt.MatchFixedString)
        self.turno_combo.setCurrentIndex(idx_turno if idx_turno >= 0 else 0)

        self.curso_input.setText(turma.get("nome_curso", ""))
        self._clear_all_field_states()
        self.manual_name_input.clear()

        origem = turma.get("arquivo_origem") or "Cadastro manual"
        self.file_name_label.setText(
            f"Atual: {origem} ({len(self.working_alunos)} estudantes)"
        )
        self.import_status_label.setText(
            "Você pode subir um novo PDF ou .xls (ex.: quando o diário oficial sair) ou usar a aba ao lado "
            "para adicionar alunos e gerenciar desistentes. As notas dos alunos existentes são preservadas!"
        )
        self.import_status_label.setObjectName("PillInfo")
        self.import_status_label.style().unpolish(self.import_status_label)
        self.import_status_label.style().polish(self.import_status_label)
        self.import_status_label.setVisible(True)
        self.students_tabs.setCurrentIndex(0)
        self._sync_tab_height(0)
        self._refresh_manual_list()
        self._update_preview()

    def _choose_file(self) -> None:
        start_dir = str(Path.home() / "Downloads")
        if not Path(start_dir).exists():
            start_dir = str(Path.home())

        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Selecionar Lista de Estudantes (PDF ou .xls)",
            start_dir,
            "PDF ou Planilha do Portal (*.pdf *.xls *.xlsx *.csv);;"
            "Arquivos PDF (*.pdf);;"
            "Planilhas Excel (*.xls *.xlsx *.csv);;"
            "Todos os arquivos (*.*)",
        )
        if not file_path:
            return
        self._apply_imported_file(file_path)

    def _apply_imported_file(self, file_path: str | Path) -> None:
        try:
            result = import_student_list(file_path)
        except Exception as exc:
            self.import_status_label.setText(f"Erro ao ler arquivo: {exc}")
            self.import_status_label.setObjectName("PillDanger")
            self.import_status_label.style().unpolish(self.import_status_label)
            self.import_status_label.style().polish(self.import_status_label)
            self.import_status_label.setVisible(True)
            QMessageBox.warning(self, "Erro ao importar lista", str(exc))
            return

        self.imported_result = result
        self.working_alunos = [dict(a) for a in result.alunos]
        self.alunos_modified = True
        self.file_name_label.setText(result.arquivo_origem)

        detectados: list[str] = []

        # Nome do Curso
        if result.nome_curso:
            self.curso_input.setText(result.nome_curso)
            self._set_field_state(self.curso_input, "auto")
            detectados.append("Nome do Curso")
        else:
            self._set_field_state(
                self.curso_input, "" if self.curso_input.text().strip() else "manual"
            )

        # Turno
        turno_ok = False
        if result.turno:
            idx = self.turno_combo.findText(result.turno, Qt.MatchFixedString)
            if idx >= 0:
                self.turno_combo.setCurrentIndex(idx)
                turno_ok = True
                detectados.append(f"Turno ({result.turno})")
        self._set_field_state(self.turno_combo, "auto" if turno_ok else "manual")

        # Tipo de Curso (Modalidade)
        tipo_ok = False
        if result.tipo_curso:
            idx_tc = self.tipo_combo.findText(result.tipo_curso, Qt.MatchFixedString)
            if idx_tc >= 0:
                self.tipo_combo.setCurrentIndex(idx_tc)
                tipo_ok = True
                detectados.append(f"Tipo ({result.tipo_curso})")
        self._set_field_state(self.tipo_combo, "auto" if tipo_ok else "manual")

        # Código do Evento (vem no PDF; no .xls fica para preencher manualmente)
        if result.codigo_evento:
            self.evento_input.setText(result.codigo_evento)
            self._set_field_state(self.evento_input, "auto")
            detectados.append(f"Evento ({result.codigo_evento})")
        else:
            self._set_field_state(
                self.evento_input, "" if self.evento_input.text().strip() else "manual"
            )

        # Empresa (nunca vem no arquivo do Portal -> sinaliza em vermelho clarinho se vazia)
        self._set_field_state(
            self.empresa_input, "" if self.empresa_input.text().strip() else "manual"
        )

        extra_info = (
            f"  •  Verde = preenchido automaticamente  |  Vermelho = preencher manualmente"
            if detectados
            else "  •  Verifique os campos destacados em vermelho abaixo."
        )

        self.import_status_label.setText(
            f"✓ {len(result.alunos)} estudantes identificados!{extra_info}"
        )
        self.import_status_label.setObjectName("PillSuccess")
        self.import_status_label.style().unpolish(self.import_status_label)
        self.import_status_label.style().polish(self.import_status_label)
        self.import_status_label.setVisible(True)
        self._sync_tab_height(self.students_tabs.currentIndex())
        QTimer.singleShot(0, lambda: self._sync_tab_height(self.students_tabs.currentIndex()))
        self._refresh_manual_list()
        self.status_changed.emit(
            f"Lista importada: {len(result.alunos)} estudantes encontrados."
        )
        self._update_preview()

    # ---- Gestão Manual de Alunos ----

    def _refresh_manual_list(self) -> None:
        self.students_list_widget.clear()
        qtd_ev = 0
        for idx, aluno in enumerate(self.working_alunos, start=1):
            is_ev = bool(aluno.get("evadido", False))
            if is_ev:
                qtd_ev += 1
                item = QListWidgetItem(f"{idx}.  [EVADIDO]  {aluno.get('nome', '')}")
                item.setForeground(QBrush(QColor("#DC2626")))
            else:
                item = QListWidgetItem(f"{idx}.  {aluno.get('nome', '')}")
            self.students_list_widget.addItem(item)

        qtd = len(self.working_alunos)
        if qtd_ev > 0:
            self.manual_count_label.setText(f"{qtd - qtd_ev} ativos • {qtd_ev} evad.")
        else:
            self.manual_count_label.setText(
                f"{qtd} aluno" if qtd == 1 else f"{qtd} alunos"
            )
        self.students_tabs.setTabText(1, f"✏  Adicionar / Gerenciar Alunos ({qtd})")
        self._update_form_evadido_btn(self.students_list_widget.currentRow())

    def _update_form_evadido_btn(self, row: int) -> None:
        if 0 <= row < len(self.working_alunos) and self.working_alunos[row].get("evadido"):
            self.form_evadido_btn.setText("↩  Restaurar")
        else:
            self.form_evadido_btn.setText("🚪  Evadido")

    def _toggle_evadido_selected_student(self) -> None:
        row = self.students_list_widget.currentRow()
        if row < 0 or row >= len(self.working_alunos):
            QMessageBox.information(
                self, "Selecione um aluno", "Clique em um estudante na lista primeiro."
            )
            return
        atual = bool(self.working_alunos[row].get("evadido", False))
        self.working_alunos[row]["evadido"] = not atual
        self.alunos_modified = True
        self._refresh_manual_list()
        self.students_list_widget.setCurrentRow(row)

    def _add_manual_student(self) -> None:
        nome = self.manual_name_input.text().strip().upper()
        if not nome:
            return
        if any(_sort_key(a.get("nome", "")) == _sort_key(nome) for a in self.working_alunos):
            QMessageBox.information(
                self, "Aluno já está na lista", f"\"{nome}\" já foi adicionado nesta turma."
            )
            self.manual_name_input.selectAll()
            return
        self.working_alunos.append({"matricula": "", "nome": nome, "email": ""})
        self.alunos_modified = True
        self.manual_name_input.clear()
        self._refresh_manual_list()
        self.students_list_widget.scrollToBottom()
        self.manual_name_input.setFocus()

    def _paste_manual_students(self) -> None:
        dlg = PasteStudentsDialog(self)
        if dlg.exec() != QDialog.Accepted:
            return
        novos = dlg.get_names()
        if not novos:
            return
        existentes = {_sort_key(a.get("nome", "")) for a in self.working_alunos}
        adicionados = 0
        for nome in novos:
            k = _sort_key(nome)
            if k not in existentes:
                existentes.add(k)
                self.working_alunos.append({"matricula": "", "nome": nome, "email": ""})
                adicionados += 1
        if adicionados > 0:
            self.alunos_modified = True
            self._refresh_manual_list()
            self.status_changed.emit(f"{adicionados} aluno(s) adicionado(s) manualmente!")

    def _sort_working_students(self) -> None:
        if len(self.working_alunos) < 2:
            return
        self.working_alunos.sort(key=lambda a: _sort_key(a.get("nome", "")))
        self.alunos_modified = True
        self._refresh_manual_list()

    def _rename_selected_student(self) -> None:
        row = self.students_list_widget.currentRow()
        if row < 0 or row >= len(self.working_alunos):
            QMessageBox.information(
                self, "Selecione um aluno", "Clique em um estudante na lista para renomear."
            )
            return
        atual = self.working_alunos[row]["nome"]
        novo, ok = QInputDialog.getText(
            self, "Renomear Estudante", "Nome completo do estudante:", QLineEdit.Normal, atual
        )
        if ok and novo.strip():
            self.working_alunos[row]["nome"] = novo.strip().upper()
            self.alunos_modified = True
            self._refresh_manual_list()
            self.students_list_widget.setCurrentRow(row)

    def _remove_selected_student(self) -> None:
        row = self.students_list_widget.currentRow()
        if row < 0 or row >= len(self.working_alunos):
            QMessageBox.information(
                self,
                "Selecione um aluno",
                "Clique no estudante desistente na lista antes de clicar em Remover.",
            )
            return
        nome = self.working_alunos[row]["nome"]
        resp = QMessageBox.question(
            self,
            "Remover aluno desistente",
            f"Tem certeza que deseja remover \"{nome}\" da turma?\n"
            "O estudante deixará de aparecer nas listas de notas ao salvar.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if resp != QMessageBox.Yes:
            return
        self.working_alunos.pop(row)
        self.alunos_modified = True
        self._refresh_manual_list()

    def _update_preview(self) -> None:
        curso = self.curso_input.text().strip() or "NOME DO CURSO"
        empresa = self.empresa_input.text().strip().upper() or "EMPRESA"
        turno = self.turno_combo.currentText().strip().upper() or "TURNO"
        self.preview_label.setText(f"{curso} / {empresa} / {turno}")

    def _on_submit(self) -> None:
        tipo = self.tipo_combo.currentText().strip()
        empresa = self.empresa_input.text().strip()
        codigo_evento = self.evento_input.text().strip()
        turno = self.turno_combo.currentText().strip()
        curso = self.curso_input.text().strip()

        if not self.working_alunos:
            QMessageBox.warning(
                self,
                "Lista de estudantes vazia",
                "Importe a lista em PDF ou .xls na primeira aba OU adicione pelo menos 1 estudante "
                "manualmente na aba \"Adicionar / Gerenciar Alunos\".",
            )
            return

        if not empresa:
            QMessageBox.warning(
                self,
                "Campo obrigatório",
                "Por favor, informe o nome da EMPRESA responsável pelos alunos.",
            )
            self.empresa_input.setFocus()
            return

        if not curso:
            QMessageBox.warning(
                self,
                "Nome do curso obrigatório",
                "Por favor, informe o NOME DO CURSO da turma.",
            )
            self.curso_input.setFocus()
            return

        origem = (
            self.imported_result.arquivo_origem
            if self.imported_result is not None
            else ("Cadastro manual" if self.editing_turma_id is None else None)
        )

        if self.editing_turma_id is None:
            turma = self.store.create_turma(
                nome_curso=curso,
                tipo_curso=tipo,
                empresa=empresa,
                turno=turno,
                alunos=self.working_alunos,
                codigo_evento=codigo_evento,
                docente=self.imported_result.docente if self.imported_result else "",
                escola=self.imported_result.escola if self.imported_result else "",
                arquivo_origem=origem or "Cadastro manual",
            )
            self.status_changed.emit(
                f"Turma criada com {len(turma['alunos'])} estudantes!"
            )
            self.saved.emit(turma["id"])
        else:
            novos_alunos = self.working_alunos if self.alunos_modified else None
            turma = self.store.update_turma(
                turma_id=self.editing_turma_id,
                nome_curso=curso,
                tipo_curso=tipo,
                empresa=empresa,
                turno=turno,
                codigo_evento=codigo_evento,
                novos_alunos=novos_alunos,
                docente=self.imported_result.docente if self.imported_result else None,
                escola=self.imported_result.escola if self.imported_result else None,
                arquivo_origem=origem,
            )
            if turma:
                self.status_changed.emit("Alterações da turma salvas com sucesso!")
                self.saved.emit(turma["id"])
