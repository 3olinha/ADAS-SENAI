"""Ponto de entrada principal do ADAS – Acompanhamento de Alunos do SENAI."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import sys

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QMainWindow,
    QMessageBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from storage import DataStore
from styles import build_stylesheet
from ui_class_form import ClassFormPage
from ui_grades import GradesPage
from ui_header import BottomFooter, TopHeader
from ui_home import HomePage
from ui_uc_list import UCListPage
from updater import UpdateCheckWorker, UpdateDialog, UpdateInfo
from version import APP_NAME, APP_VERSION, get_asset_path


class MainWindow(QMainWindow):
    """Janela principal: Turmas -> Unidades Curriculares -> Lista de Notas."""

    def __init__(self) -> None:
        super().__init__()
        self.store = DataStore()
        self.current_theme = self.store.get_theme()
        self.active_turma_id: str | None = None
        self.available_update: UpdateInfo | None = None
        self._update_worker: UpdateCheckWorker | None = None

        self.setWindowTitle(f"{APP_NAME} ({APP_VERSION})")
        self.resize(1260, 780)
        self.setMinimumSize(960, 640)

        icon_path = get_asset_path("adas_icon.ico")
        if not icon_path.exists():
            icon_path = get_asset_path("adas_icon.png")
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        root = QWidget()
        root.setObjectName("AppRoot")
        self.setCentralWidget(root)

        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Cabeçalho presente em TODAS as páginas
        self.header = TopHeader()
        self.header.theme_toggled.connect(self._toggle_theme)
        self.header.export_backup_requested.connect(self._export_backup)
        self.header.import_backup_requested.connect(self._import_backup)
        self.header.clear_data_requested.connect(self._clear_local_data)
        self.header.update_clicked.connect(self._open_update_dialog)
        root_layout.addWidget(self.header)

        # Pilha de páginas
        self.stack = QStackedWidget()
        self.home_page = HomePage(self.store)
        self.form_page = ClassFormPage(self.store)
        self.uc_list_page = UCListPage(self.store)
        self.grades_page = GradesPage(self.store)

        self.stack.addWidget(self.home_page)     # 0
        self.stack.addWidget(self.form_page)     # 1
        self.stack.addWidget(self.uc_list_page)  # 2
        self.stack.addWidget(self.grades_page)   # 3
        root_layout.addWidget(self.stack, 1)

        # Rodapé com loop de 10 segundos presente em TODAS as páginas
        self.footer = BottomFooter()
        root_layout.addWidget(self.footer)

        # Conexões de navegação
        self.home_page.create_requested.connect(self._go_to_create)
        self.home_page.edit_turma_requested.connect(self._go_to_edit)
        self.home_page.open_turma_requested.connect(self._go_to_uc_list)
        self.home_page.status_changed.connect(self.footer.set_status)

        self.form_page.cancelled.connect(self._go_to_home)
        self.form_page.saved.connect(lambda _tid: self._go_to_home())
        self.form_page.status_changed.connect(self.footer.set_status)

        self.uc_list_page.back_requested.connect(self._go_to_home)
        self.uc_list_page.open_uc_requested.connect(self._go_to_grades)
        self.uc_list_page.status_changed.connect(self.footer.set_status)

        self.grades_page.back_requested.connect(self._back_to_uc_list)
        self.grades_page.status_changed.connect(self.footer.set_status)

        self._apply_theme(self.current_theme)
        self._go_to_home()

        # Verifica atualização UMA única vez ao abrir (silencioso se estiver offline)
        QTimer.singleShot(1200, self._check_updates_once)

    def _check_updates_once(self) -> None:
        if self._update_worker is not None:
            return
        self._update_worker = UpdateCheckWorker(self)
        self._update_worker.update_found.connect(self._on_update_found)
        self._update_worker.start()

    def _on_update_found(self, info: UpdateInfo) -> None:
        self.available_update = info
        self.header.show_update_available(info.version)
        self.footer.set_status(
            f"Nova versão disponível ({info.version}) — clique no botão verde acima para ver as novidades."
        )

    def _open_update_dialog(self) -> None:
        if self.available_update is None:
            return
        dlg = UpdateDialog(self.available_update, self)
        dlg.exec()

    def _toggle_theme(self) -> None:
        new_theme = "dark" if self.current_theme == "light" else "light"
        self.current_theme = new_theme
        self.store.set_theme(new_theme)
        self._apply_theme(new_theme)
        self.footer.set_status(
            "Tema alterado para Modo Escuro"
            if new_theme == "dark"
            else "Tema alterado para Modo Claro"
        )

    def _apply_theme(self, theme: str) -> None:
        app = QApplication.instance()
        if app is not None:
            # Impede o tema escuro/claro do Windows 11 de invadir o tema escolhido no ADAS
            hints = app.styleHints()
            if hasattr(hints, "setColorScheme"):
                hints.setColorScheme(
                    Qt.ColorScheme.Dark if theme == "dark" else Qt.ColorScheme.Light
                )
            app.setStyleSheet(build_stylesheet(theme))
        self.header.apply_theme(theme)
        self.footer.apply_theme(theme)
        self.grades_page.apply_theme(theme)

    def _go_to_home(self) -> None:
        self.active_turma_id = None
        self.home_page.refresh()
        self.stack.setCurrentWidget(self.home_page)

    def _go_to_create(self) -> None:
        self.form_page.load_for_create()
        self.stack.setCurrentWidget(self.form_page)
        self.footer.set_status("Criando nova turma...")

    def _go_to_edit(self, turma_id: str) -> None:
        turma = self.store.get_turma(turma_id)
        if turma is None:
            return
        self.form_page.load_for_edit(turma)
        self.stack.setCurrentWidget(self.form_page)
        self.footer.set_status("Editando informações da turma...")

    def _go_to_uc_list(self, turma_id: str) -> None:
        self.active_turma_id = turma_id
        self.uc_list_page.load_turma(turma_id)
        self.stack.setCurrentWidget(self.uc_list_page)
        self.footer.set_status("Selecione ou crie uma Unidade Curricular.")

    def _back_to_uc_list(self) -> None:
        if self.active_turma_id:
            self._go_to_uc_list(self.active_turma_id)
        else:
            self._go_to_home()

    def _go_to_grades(self, turma_id: str, uc_id: str) -> None:
        self.active_turma_id = turma_id
        self.grades_page.load_uc(turma_id, uc_id)
        self.stack.setCurrentWidget(self.grades_page)
        self.footer.set_status("Lista de notas carregada.")

    # ---- Ações de Backup (Exportar / Importar / Limpar) ----

    def _export_backup(self) -> None:
        turmas = self.store.list_turmas()
        if not turmas:
            QMessageBox.information(
                self,
                "Nenhum dado para exportar",
                "Você ainda não tem nenhuma turma cadastrada para salvar em backup.",
            )
            return

        hoje = datetime.now().strftime("%Y-%m-%d")
        default_dir = Path.home() / "Desktop"
        if not default_dir.exists():
            default_dir = Path.home()
        suggested = str(default_dir / f"backup_ADAS_{hoje}.adas")

        dest, _ = QFileDialog.getSaveFileName(
            self,
            "Exportar meus dados do ADAS",
            suggested,
            "Backup ADAS (*.adas);;Arquivo JSON (*.json)",
        )
        if not dest:
            return

        try:
            qtd = self.store.export_backup(dest)
        except Exception as exc:
            QMessageBox.warning(
                self,
                "Erro ao exportar backup",
                f"Não foi possível salvar o arquivo de backup:\n{exc}",
            )
            return

        self.footer.set_status(f"Backup exportado com {qtd} turma(s)!")
        QMessageBox.information(
            self,
            "Backup salvo com sucesso",
            f"Foram salvas {qtd} turma(s) em:\n{dest}\n\n"
            "Você pode guardar esse arquivo no pendrive ou no seu e-mail/OneDrive "
            "para carregar suas turmas em outro computador!",
        )

    def _import_backup(self) -> None:
        src, _ = QFileDialog.getOpenFileName(
            self,
            "Importar dados do ADAS",
            str(Path.home()),
            "Backup ADAS (*.adas *.json);;Todos os arquivos (*.*)",
        )
        if not src:
            return

        mode = "replace"
        if self.store.list_turmas():
            box = QMessageBox(self)
            box.setWindowTitle("Como deseja importar o backup?")
            box.setText(
                "Já existem turmas cadastradas neste computador.\n"
                "Escolha o que deseja fazer com as turmas do arquivo de backup:"
            )
            btn_merge = box.addButton("Juntar com as atuais", QMessageBox.AcceptRole)
            btn_replace = box.addButton("Substituir tudo", QMessageBox.DestructiveRole)
            btn_cancel = box.addButton("Cancelar", QMessageBox.RejectRole)
            box.setDefaultButton(btn_merge)
            box.exec()

            clicked = box.clickedButton()
            if clicked == btn_cancel:
                return
            mode = "merge" if clicked == btn_merge else "replace"

        try:
            importadas, total = self.store.import_backup(src, mode=mode)
        except Exception as exc:
            QMessageBox.warning(self, "Erro ao importar backup", str(exc))
            return

        self._go_to_home()
        self.footer.set_status(
            f"Backup carregado: {importadas} turma(s) importada(s) ({total} no total)."
        )
        QMessageBox.information(
            self,
            "Backup importado com sucesso",
            f"{importadas} turma(s) carregada(s) com sucesso!\n"
            f"Total atual no ADAS: {total} turma(s).",
        )

    def _clear_local_data(self) -> None:
        qtd = len(self.store.list_turmas())
        if qtd == 0:
            QMessageBox.information(
                self,
                "Programa já está limpo",
                "Não há nenhuma turma salva neste computador.",
            )
            return

        resp = QMessageBox.warning(
            self,
            "Limpar dados deste computador",
            f"Tem certeza que deseja apagar todas as {qtd} turma(s) e notas salvas neste computador?\n\n"
            "Use esta opção se você utilizou o ADAS em um computador compartilhado e quer "
            "deixá-lo zerado para o próximo professor.\n\n"
            "Dica: se quiser guardar seus dados antes, clique em 'Não' e use 'Exportar meus dados'.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if resp != QMessageBox.Yes:
            return

        removidas = self.store.clear_all_data()
        self._go_to_home()
        self.footer.set_status(
            f"Dados locais limpos ({removidas} turma(s) removida(s))."
        )
        QMessageBox.information(
            self,
            "Dados limpos com sucesso",
            "Todas as turmas deste computador foram removidas.\n"
            "O ADAS está completamente zerado!",
        )


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setStyle("Fusion")

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
