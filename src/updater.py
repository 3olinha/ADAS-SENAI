"""Verificador e instalador opcional de atualizações via GitHub Releases (verificação única ao abrir)."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import webbrowser
import zipfile

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from version import APP_VERSION, GITHUB_LATEST_RELEASE_API, GITHUB_REPO_URL


@dataclass
class UpdateInfo:
    """Metadados de uma nova versão encontrada nas Releases do GitHub."""

    version: str
    title: str
    notes: str
    download_url: str
    asset_name: str
    html_url: str


def parse_version(tag: str) -> tuple[int, ...]:
    """Converte 'v0.7.0' ou '1.2.3' em tupla numérica comparável (0, 7, 0)."""
    nums = re.findall(r"\d+", tag or "")
    if not nums:
        return (0, 0, 0)
    parts = [int(n) for n in nums[:3]]
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)


def is_newer_version(remote_tag: str, current_tag: str = APP_VERSION) -> bool:
    """Retorna True somente se a versão remota for estritamente mais nova que a atual."""
    return parse_version(remote_tag) > parse_version(current_tag)


def fetch_latest_release(timeout: float = 5.0) -> UpdateInfo | None:
    """
    Faz uma única consulta leve à API pública de Releases do GitHub.
    Retorna UpdateInfo se houver versão mais nova, ou None se já estiver atualizado/offline.
    """
    req = urllib.request.Request(
        GITHUB_LATEST_RELEASE_API,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"ADAS-SENAI/{APP_VERSION}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return None
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        # Sem internet, bloqueio de firewall ou repositório ainda sem release -> ignora silenciosamente
        return None

    if not isinstance(data, dict) or data.get("draft"):
        return None

    tag = str(data.get("tag_name") or "").strip()
    if not tag or not is_newer_version(tag, APP_VERSION):
        return None

    assets = data.get("assets") or []
    zip_asset = None
    exe_asset = None
    for asset in assets:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name") or "")
        url = str(asset.get("browser_download_url") or "")
        low = name.lower()
        if low.endswith(".zip") and "adas" in low and url:
            zip_asset = (name, url)
        elif low.endswith(".exe") and "adas" in low and url:
            exe_asset = (name, url)

    chosen = zip_asset or exe_asset
    asset_name = chosen[0] if chosen else ""
    download_url = chosen[1] if chosen else ""

    notes = str(data.get("body") or "").strip()
    if not notes:
        notes = "Melhorias gerais, correções e ajustes de desempenho no ADAS."

    return UpdateInfo(
        version=tag,
        title=str(data.get("name") or f"ADAS {tag}").strip(),
        notes=notes,
        download_url=download_url,
        asset_name=asset_name,
        html_url=str(data.get("html_url") or f"{GITHUB_REPO_URL}/releases/latest"),
    )


class UpdateCheckWorker(QThread):
    """Thread única executada na abertura do programa — zero consumo contínuo de internet."""

    update_found = Signal(object)  # UpdateInfo

    def run(self) -> None:
        info = fetch_latest_release(timeout=5.0)
        if info is not None:
            self.update_found.emit(info)


class UpdateDownloadWorker(QThread):
    """Baixa a nova versão (.zip ou .exe) com barra de progresso e valida o executável."""

    progress = Signal(int)
    status_text = Signal(str)
    finished_ok = Signal(str)  # caminho do novo ADAS.exe pronto para troca
    failed = Signal(str)

    def __init__(self, info: UpdateInfo) -> None:
        super().__init__()
        self.info = info

    def run(self) -> None:
        if not self.info.download_url:
            self.failed.emit("Nenhum arquivo de instalação foi encontrado nesta versão.")
            return

        try:
            temp_dir = Path(tempfile.mkdtemp(prefix="adas_update_"))
            raw_path = temp_dir / (self.info.asset_name or "ADAS_update.zip")

            self.status_text.emit("Conectando ao GitHub e baixando atualização...")
            req = urllib.request.Request(
                self.info.download_url,
                headers={"User-Agent": f"ADAS-SENAI/{APP_VERSION}"},
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                total = int(resp.headers.get("Content-Length") or 0)
                downloaded = 0
                chunk_size = 65536
                with raw_path.open("wb") as out:
                    while True:
                        chunk = resp.read(chunk_size)
                        if not chunk:
                            break
                        out.write(chunk)
                        downloaded += len(chunk)
                        if total > 0:
                            pct = min(95, int((downloaded * 95) / total))
                            self.progress.emit(pct)

            if raw_path.suffix.lower() == ".zip":
                self.status_text.emit("Extraindo novo executável ADAS.exe...")
                extracted_exe: Path | None = None
                with zipfile.ZipFile(raw_path, "r") as zf:
                    for member in zf.namelist():
                        if Path(member).name.lower() == "adas.exe":
                            dest_exe = temp_dir / "ADAS_new.exe"
                            with zf.open(member) as src, dest_exe.open("wb") as dst:
                                dst.write(src.read())
                            extracted_exe = dest_exe
                            break
                if extracted_exe is None:
                    self.failed.emit(
                        "O arquivo .zip baixado não contém o executável ADAS.exe."
                    )
                    return
                final_exe = extracted_exe
            else:
                final_exe = raw_path

            # Validação básica de integridade (cabeçalho PE de executável Windows 'MZ' + tamanho)
            if not final_exe.exists() or final_exe.stat().st_size < 1_000_000:
                self.failed.emit("O arquivo baixado parece incompleto. Tente novamente.")
                return
            with final_exe.open("rb") as f:
                if f.read(2) != b"MZ":
                    self.failed.emit("O arquivo baixado não é um executável Windows válido.")
                    return

            self.progress.emit(100)
            self.status_text.emit("Download concluído! Preparando atualização...")
            self.finished_ok.emit(str(final_exe))
        except Exception as exc:
            self.failed.emit(f"Não foi possível concluir o download:\n{exc}")


def apply_windows_self_update(new_exe_path: Path) -> tuple[bool, str]:
    """
    Agenda a substituição segura do ADAS.exe atual após o encerramento do programa
    e reabre a nova versão automaticamente (funciona na Área de Trabalho ou Pendrive).
    """
    if not getattr(sys, "frozen", False):
        return (
            False,
            "O ADAS está rodando em modo de desenvolvimento (código Python). "
            "A troca automática do .exe ocorre na versão executável instalada.",
        )

    current_exe = Path(sys.executable).resolve()
    target_dir = current_exe.parent

    # Testa permissão de escrita na pasta do executável
    try:
        probe = target_dir / ".adas_update_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
    except OSError:
        return (
            False,
            f"Sem permissão de escrita na pasta:\n{target_dir}\n\n"
            "Você pode baixar a nova versão manualmente pelo navegador.",
        )

    bat_path = new_exe_path.parent / "aplicar_atualizacao_adas.bat"
    old_backup = current_exe.with_suffix(".exe.old")

    bat_content = f"""@echo off
chcp 65001 >nul
set "CUR={current_exe}"
set "NEW={new_exe_path}"
set "BAK={old_backup}"

for /L %%i in (1,1,20) do (
    timeout /t 1 /nobreak >nul
    del /f /q "%BAK%" >nul 2>&1
    move /y "%CUR%" "%BAK%" >nul 2>&1
    if exist "%BAK%" goto DO_COPY
)
goto END

:DO_COPY
copy /y "%NEW%" "%CUR%" >nul 2>&1
if exist "%CUR%" (
    del /f /q "%BAK%" >nul 2>&1
    start "" "%CUR%"
) else (
    move /y "%BAK%" "%CUR%" >nul 2>&1
    start "" "%CUR%"
)

:END
del /f /q "%NEW%" >nul 2>&1
(goto) 2>nul & del "%~f0"
"""
    bat_path.write_text(bat_content, encoding="utf-8")

    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    subprocess.Popen(
        ["cmd.exe", "/c", str(bat_path)],
        creationflags=creation_flags,
        close_fds=True,
    )
    return True, "Atualização iniciada!"


class UpdateDialog(QDialog):
    """Janela amigável mostrando o que mudou na nova versão antes de o usuário decidir atualizar."""

    def __init__(self, info: UpdateInfo, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.info = info
        self._worker: UpdateDownloadWorker | None = None

        self.setWindowTitle("Nova Versão Disponível — ADAS")
        self.setModal(True)
        self.setMinimumWidth(520)
        self.setMinimumHeight(380)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(12)

        title = QLabel(f"✨  Nova versão disponível: {info.version}")
        title.setStyleSheet("font-size: 18px; font-weight: 700;")
        layout.addWidget(title)

        ver_pill = QLabel(f"Versão instalada: {APP_VERSION}   →   Nova versão: {info.version}")
        ver_pill.setObjectName("PillSuccess")
        layout.addWidget(ver_pill)

        lbl_notes = QLabel("O QUE HÁ DE NOVO NESTA VERSÃO:")
        lbl_notes.setObjectName("FieldLabel")
        layout.addWidget(lbl_notes)

        self.notes_box = QTextBrowser()
        self.notes_box.setOpenExternalLinks(True)
        self.notes_box.setMarkdown(info.notes)
        self.notes_box.setObjectName("UpdateNotesBox")
        # Força fundo e texto do viewport conforme o tema ativo do ADAS (evita conflito com Windows Dark Mode)
        theme = getattr(parent, "current_theme", "light") if parent is not None else "light"
        if theme == "dark":
            box_bg, box_fg, box_border = "#111C2E", "#E2E8F0", "#334155"
        else:
            box_bg, box_fg, box_border = "#FFFFFF", "#102A43", "#CBD5E1"
        self.notes_box.setStyleSheet(
            f"QTextBrowser {{ background-color: {box_bg}; color: {box_fg}; "
            f"border: 1px solid {box_border}; border-radius: 8px; padding: 10px 12px; font-size: 13px; }}"
        )
        self.notes_box.viewport().setStyleSheet(
            f"background-color: {box_bg}; color: {box_fg};"
        )
        layout.addWidget(self.notes_box, 1)

        safe_note = QLabel(
            "Atualizar é opcional. Todas as suas turmas, Unidades Curriculares e notas "
            "serão 100% preservadas."
        )
        safe_note.setObjectName("SectionHint")
        safe_note.setWordWrap(True)
        layout.addWidget(safe_note)

        # Barra de progresso (oculta até o usuário clicar em Atualizar agora)
        self.progress_frame = QFrame()
        pf_lay = QVBoxLayout(self.progress_frame)
        pf_lay.setContentsMargins(0, 4, 0, 4)
        pf_lay.setSpacing(6)
        self.progress_label = QLabel("Preparando download...")
        self.progress_label.setObjectName("SectionHint")
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        pf_lay.addWidget(self.progress_label)
        pf_lay.addWidget(self.progress_bar)
        self.progress_frame.setVisible(False)
        layout.addWidget(self.progress_frame)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        self.browser_btn = QPushButton("Ver no GitHub")
        self.browser_btn.setObjectName("SmallSecondaryButton")
        self.browser_btn.setCursor(Qt.PointingHandCursor)
        self.browser_btn.clicked.connect(lambda: webbrowser.open(self.info.html_url))
        btn_row.addWidget(self.browser_btn)

        btn_row.addStretch(1)

        self.later_btn = QPushButton("Agora não")
        self.later_btn.setCursor(Qt.PointingHandCursor)
        self.later_btn.clicked.connect(self.reject)
        btn_row.addWidget(self.later_btn)

        self.install_btn = QPushButton("Atualizar agora")
        self.install_btn.setObjectName("PrimaryButton")
        self.install_btn.setCursor(Qt.PointingHandCursor)
        self.install_btn.setStyleSheet(
            "background-color: #16A34A; color: #FFFFFF; font-weight: 700; "
            "border: none; border-radius: 8px; padding: 10px 20px;"
        )
        self.install_btn.clicked.connect(self._start_update)
        btn_row.addWidget(self.install_btn)

        layout.addLayout(btn_row)

    def _start_update(self) -> None:
        if not self.info.download_url:
            webbrowser.open(self.info.html_url)
            self.accept()
            return

        self.install_btn.setEnabled(False)
        self.later_btn.setEnabled(False)
        self.progress_frame.setVisible(True)
        self.progress_bar.setValue(5)

        self._worker = UpdateDownloadWorker(self.info)
        self._worker.progress.connect(self.progress_bar.setValue)
        self._worker.status_text.connect(self.progress_label.setText)
        self._worker.finished_ok.connect(self._on_download_ready)
        self._worker.failed.connect(self._on_download_failed)
        self._worker.start()

    def _on_download_ready(self, exe_path_str: str) -> None:
        ok, msg = apply_windows_self_update(Path(exe_path_str))
        if not ok:
            self.install_btn.setEnabled(True)
            self.later_btn.setEnabled(True)
            self.progress_frame.setVisible(False)
            resp = QMessageBox.warning(
                self,
                "Atualização manual necessária",
                f"{msg}\n\nDeseja abrir a página de download no navegador?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.Yes,
            )
            if resp == QMessageBox.Yes:
                webbrowser.open(self.info.html_url)
            return

        QMessageBox.information(
            self,
            "Aplicando atualização",
            f"O ADAS será fechado por 2 segundos para instalar a versão {self.info.version} "
            "e reabrirá automaticamente!",
        )
        self.accept()
        QApplication.quit()

    def _on_download_failed(self, error_msg: str) -> None:
        self.install_btn.setEnabled(True)
        self.later_btn.setEnabled(True)
        self.progress_frame.setVisible(False)
        QMessageBox.warning(self, "Erro na atualização", error_msg)
