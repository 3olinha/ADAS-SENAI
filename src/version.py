"""Informações de versão, critérios pedagógicos e caminhos de dados (Modo Híbrido) do ADAS."""

from __future__ import annotations

import ctypes
from pathlib import Path
import os
import sys

APP_NAME = "ADAS – Acompanhamento de Alunos do SENAI"
APP_SHORT_NAME = "ADAS"
APP_VERSION = "v1.2.2"

# Lista de colaboradores exibida no rodapé do programa (pronta para novos nomes)
APP_COLLABORATORS = [
    "Prof.ª Karen Hayron",
]

# Repositório oficial de atualizações (verificação única e opcional ao abrir)
GITHUB_OWNER = "3olinha"
GITHUB_REPO = "ADAS-SENAI"
GITHUB_REPO_URL = f"https://github.com/{GITHUB_OWNER}/{GITHUB_REPO}"
GITHUB_LATEST_RELEASE_API = (
    f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/releases/latest"
)

# Faixas de Situação do Aluno:
# 0 a 39,99 -> REPROVADO | 40 a 59,99 -> RECUPERAÇÃO | 60 a 100 -> APROVADO
RECOVERY_GRADE = 40.0
PASSING_GRADE = 60.0

SOFT_SKILLS_ID = "soft_skills"
SOFT_SKILLS_NAME = "SOFT SKILLS"
SOFT_SKILLS_MAX = 20.0
TOTAL_MAX_POINTS = 100.0
OTHER_EVALS_SCALE = 80.0

TIPOS_CURSO = ["APRENDIZAGEM", "QUALIFICAÇÃO", "TÉCNICO"]
TURNOS = ["MATUTINO", "VESPERTINO", "NOTURNO"]

# 4 modos de avaliação da coluna Soft Skills
SOFT_SKILLS_MODES = [
    ("manual", "Manual"),
    ("automatica", "Automática"),
    ("criteriosa", "Criteriosa"),
    ("continua", "Contínua"),
]

# 2 modos de cálculo da nota final da Unidade Curricular
CALC_MODES = [
    ("soma", "Soma Direta (100 pts)"),
    ("ponderada", "Média Ponderada (20% + 80%)"),
]

# 8 Capacidades Socioemocionais da avaliação Criteriosa (ex.: 20 pts / 8 = 2,5 pts cada)
SOFT_SKILLS_CRITERIA = [
    {
        "id": "assiduidade_pontualidade",
        "titulo": "Assiduidade e Pontualidade",
        "indicador": "Frequência, presença nas atividades e cumprimento de horários estabelecidos.",
    },
    {
        "id": "responsabilidade",
        "titulo": "Responsabilidade",
        "indicador": "Cumprimento de prazos e execução de tarefas designadas.",
    },
    {
        "id": "postura_etica",
        "titulo": "Postura Ética, Respeito e Confiança",
        "indicador": "Honestidade, integridade e respeito às normas.",
    },
    {
        "id": "seguranca",
        "titulo": "Segurança",
        "indicador": "Cumprir normas de segurança do trabalho e utilizar corretamente os EPIs.",
    },
    {
        "id": "comunicacao",
        "titulo": "Comunicação",
        "indicador": "Clareza e eficácia na transmissão de ideias (Verbal e Escrita).",
    },
    {
        "id": "trabalho_equipe_lideranca",
        "titulo": "Trabalho em Equipe e Liderança",
        "indicador": "Capacidade de colaborar com colegas e contribuir para o sucesso coletivo.",
    },
    {
        "id": "planejamento_organizacao",
        "titulo": "Planejamento, Organização, Gestão do Recurso e Gestão de Tempo",
        "indicador": "Estruturação eficiente de tarefas e cumprimento de prazos.",
    },
    {
        "id": "tomada_decisao_iniciativa",
        "titulo": "Tomada de Decisão, Iniciativa e Criatividade",
        "indicador": "Análise de situações e escolhas acertadas; Proatividade para solucionar problemas e pensamento inovador.",
    },
]

# Conceitos da Soft Skills Criteriosa (3 opções)
CRITERIO_OPTIONS = [
    ("pleno", "Atendeu Plenamente", 1.0),
    ("parcial", "Atendeu Parcialmente", 0.5),
    ("nao_atendeu", "Não Atendeu", 0.0),
]

# Conceitos da Avaliação Contínua por aula (4 opções)
CONTINUA_OPTIONS = [
    ("", "—", None),
    ("pleno", "Atendeu Plenamente", 1.0),
    ("parcial", "Atendeu Parcialmente", 0.5),
    ("nao_atendeu", "Não Atendeu", 0.0),
    ("ausente", "Ausente", 0.0),
]

CONTINUA_SHORT_LABELS = {
    "": "—",
    "pleno": "Plenamente",
    "parcial": "Parcialmente",
    "nao_atendeu": "Não Atendeu",
    "ausente": "Ausente",
}

CONCEPT_MULTIPLIER = {
    "pleno": 1.0,
    "parcial": 0.5,
    "nao_atendeu": 0.0,
    "ausente": 0.0,
}


def get_base_dir() -> Path:
    """Retorna o diretório base de recursos (funciona no código-fonte e no .exe)."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent.parent


def get_asset_path(filename: str) -> Path:
    """Retorna o caminho completo de uma imagem dentro da pasta assets."""
    return get_base_dir() / "assets" / filename


def is_on_removable_drive(path: Path) -> bool:
    """Detecta no Windows se o caminho está em um pendrive / unidade removível."""
    if sys.platform != "win32":
        return False
    try:
        drive = path.resolve().anchor
        if not drive:
            return False
        DRIVE_REMOVABLE = 2
        drive_type = ctypes.windll.kernel32.GetDriveTypeW(str(drive))
        return drive_type == DRIVE_REMOVABLE
    except Exception:
        return False


def is_portable_mode() -> bool:
    """True se o .exe estiver rodando de um pendrive ou com pasta 'dados_adas' ao lado."""
    if not getattr(sys, "frozen", False):
        return False
    exe_dir = Path(sys.executable).resolve().parent
    if is_on_removable_drive(exe_dir):
        return True
    if (exe_dir / "dados_adas" / "adas_data.json").exists():
        return True
    return False


def get_data_dir() -> Path:
    """
    Modo Híbrido de armazenamento:
    - Pendrive: salva em 'dados_adas' no próprio pendrive (zero rastro no PC da escola).
    - Computador: salva em %LOCALAPPDATA%\\ADAS (mantém a pasta do .exe 100% limpa).
    """
    if getattr(sys, "frozen", False):
        if is_portable_mode():
            candidate = Path(sys.executable).resolve().parent / "dados_adas"
            try:
                candidate.mkdir(parents=True, exist_ok=True)
                test_file = candidate / ".write_test"
                test_file.write_text("ok", encoding="utf-8")
                test_file.unlink(missing_ok=True)
                return candidate
            except OSError:
                pass
        app_data = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ADAS"
        app_data.mkdir(parents=True, exist_ok=True)
        return app_data

    dev_data = Path(__file__).resolve().parent.parent / "dados_adas"
    dev_data.mkdir(parents=True, exist_ok=True)
    return dev_data


def get_storage_mode_label() -> str:
    """Rótulo amigável exibido no rodapé indicando onde os dados estão sendo salvos."""
    if getattr(sys, "frozen", False) and is_portable_mode():
        return "Modo Pendrive (Portátil)"
    return "Modo Computador (Local)"
