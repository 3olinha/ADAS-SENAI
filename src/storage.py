"""Gerenciamento local dos dados: Turmas, Unidades Curriculares, Avaliações, Soft Skills e Backup."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path
from typing import Any
import unicodedata
import uuid

from version import (
    APP_VERSION,
    CONCEPT_MULTIPLIER,
    OTHER_EVALS_SCALE,
    PASSING_GRADE,
    RECOVERY_GRADE,
    SOFT_SKILLS_CRITERIA,
    SOFT_SKILLS_ID,
    SOFT_SKILLS_MAX,
    SOFT_SKILLS_NAME,
    TOTAL_MAX_POINTS,
    get_data_dir,
)


def arredondar_nota(val: float) -> int:
    """Arredondamento escolar tradicional sem casas decimais (,5 arredonda para cima)."""
    return int(Decimal(str(round(float(val), 6))).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def create_default_evaluations() -> list[dict[str, Any]]:
    """Toda Unidade Curricular inicia com Soft Skills fixa valendo 20 pontos."""
    return [
        {
            "id": SOFT_SKILLS_ID,
            "nome": SOFT_SKILLS_NAME,
            "valor": SOFT_SKILLS_MAX,
            "fixa": True,
            "continua": False,
            "aulas": [],
        }
    ]


def ensure_uc_structure(uc: dict[str, Any]) -> None:
    """Garante todos os campos esperados dentro de uma Unidade Curricular."""
    uc.setdefault("id", f"uc_{uuid.uuid4().hex[:8]}")
    uc.setdefault("nome", "Unidade Curricular")
    uc.setdefault("criado_em", datetime.now().isoformat(timespec="seconds"))
    if uc.get("soft_skills_mode") not in ("manual", "automatica", "criteriosa", "continua"):
        uc["soft_skills_mode"] = "manual"
    if uc.get("calc_mode") not in ("soma", "ponderada"):
        uc["calc_mode"] = "soma"
    uc.setdefault("notas", {})
    criterios_all = uc.setdefault("soft_skills_criterios", {})
    # Migração suave dos 5 critérios antigos para os 8 critérios oficiais (preserva avaliações já feitas)
    legacy_crit_map = {
        "responsabilidade_organizacao": "responsabilidade",
        "seguranca_etica": "seguranca",
        "comunicacao_tecnica": "comunicacao",
        "trabalho_equipe": "trabalho_equipe_lideranca",
        "proatividade_autonomia": "tomada_decisao_iniciativa",
    }
    if isinstance(criterios_all, dict):
        for aluno_crit in criterios_all.values():
            if not isinstance(aluno_crit, dict):
                continue
            for old_k, new_k in legacy_crit_map.items():
                if old_k in aluno_crit:
                    val = aluno_crit.pop(old_k)
                    if new_k not in aluno_crit and val:
                        aluno_crit[new_k] = val
    uc.setdefault("notas_continuas", {})
    if not isinstance(uc.get("cont_expanded"), dict):
        uc["cont_expanded"] = {}
    if not isinstance(uc.get("hidden_lessons"), list):
        uc["hidden_lessons"] = []

    avaliacoes = uc.setdefault("avaliacoes", [])
    existing = next((av for av in avaliacoes if av.get("id") == SOFT_SKILLS_ID), None)
    if existing is None:
        avaliacoes.insert(0, create_default_evaluations()[0])
    else:
        existing["nome"] = SOFT_SKILLS_NAME
        if uc.get("calc_mode") == "ponderada":
            try:
                v = float(existing.get("valor", SOFT_SKILLS_MAX))
                existing["valor"] = round(v, 2) if v > 0 else SOFT_SKILLS_MAX
            except (TypeError, ValueError):
                existing["valor"] = SOFT_SKILLS_MAX
        else:
            existing["valor"] = SOFT_SKILLS_MAX
        existing["fixa"] = True
        existing["continua"] = False
        existing.setdefault("aulas", [])

    for av in avaliacoes:
        av.setdefault("fixa", av.get("id") == SOFT_SKILLS_ID)
        av.setdefault("continua", False)
        av.setdefault("aulas", [])


def migrate_turma(turma: dict[str, Any]) -> None:
    """
    Garante compatibilidade total com turmas antigas (v0.1.0 / v0.2.0):
    - Atribui IDs estáveis aos alunos;
    - Migra avaliações/notas antigas que estavam na raiz da turma para 'Unidade Curricular 1'.
    """
    turma.setdefault("id", str(uuid.uuid4()))
    turma.setdefault("codigo_evento", "")
    alunos = turma.setdefault("alunos", [])
    for idx, aluno in enumerate(alunos):
        if not aluno.get("id"):
            mat = str(aluno.get("matricula", "")).strip()
            aluno["id"] = f"al_{mat}" if mat else f"al_{idx + 1}_{uuid.uuid4().hex[:6]}"
        aluno["evadido"] = bool(aluno.get("evadido", False))

    if "ucs" not in turma:
        turma["ucs"] = []
        legacy_avs = turma.pop("avaliacoes", None)
        has_legacy_grades = any(bool(a.get("notas")) for a in alunos)
        has_custom_avs = bool(legacy_avs and len(legacy_avs) > 1)

        if has_legacy_grades or has_custom_avs:
            uc_notas: dict[str, dict[str, float]] = {}
            for aluno in alunos:
                old_notas = aluno.pop("notas", None)
                if isinstance(old_notas, dict) and old_notas:
                    uc_notas[aluno["id"]] = dict(old_notas)

            uc = {
                "id": f"uc_{uuid.uuid4().hex[:8]}",
                "nome": "Unidade Curricular 1",
                "criado_em": turma.get("criado_em")
                or datetime.now().isoformat(timespec="seconds"),
                "soft_skills_mode": "manual",
                "avaliacoes": legacy_avs or create_default_evaluations(),
                "notas": uc_notas,
                "soft_skills_criterios": {},
                "notas_continuas": {},
            }
            ensure_uc_structure(uc)
            turma["ucs"].append(uc)
        else:
            for aluno in alunos:
                aluno.pop("notas", None)
    else:
        for uc in turma["ucs"]:
            ensure_uc_structure(uc)


def _norm_name(text: str) -> str:
    """Normaliza nome para comparação inteligente (sem acentos, espaços extras ou diferença de maiúsculas)."""
    nfkd = unicodedata.normalize("NFKD", text or "")
    sem_acento = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return " ".join(sem_acento.upper().split())


def format_turma_title(turma: dict[str, Any]) -> str:
    """Monta o rótulo centralizado: CURSO / EMPRESA / TURNO."""
    partes = [
        (turma.get("nome_curso") or "").strip(),
        (turma.get("empresa") or "").strip(),
        (turma.get("turno") or "").strip(),
    ]
    partes = [p for p in partes if p]
    return " / ".join(partes) if partes else "Turma sem nome"


def is_ponderada(uc: dict[str, Any]) -> bool:
    """Retorna True se a Unidade Curricular utiliza o cálculo por Média Ponderada (20% Soft + 80% Hard)."""
    return uc.get("calc_mode", "soma") == "ponderada"


def get_soft_skills_max(uc: dict[str, Any]) -> float:
    """Retorna o Total Máximo de pontos de Soft Skills (20 na Soma Direta; editável na Média Ponderada)."""
    ensure_uc_structure(uc)
    if not is_ponderada(uc):
        return SOFT_SKILLS_MAX
    ss = next((av for av in uc["avaliacoes"] if av.get("id") == SOFT_SKILLS_ID), None)
    if ss is None:
        return SOFT_SKILLS_MAX
    try:
        v = float(ss.get("valor", SOFT_SKILLS_MAX))
        return round(v, 2) if v > 0 else SOFT_SKILLS_MAX
    except (TypeError, ValueError):
        return SOFT_SKILLS_MAX


def total_hardskills_max(uc: dict[str, Any]) -> float:
    """Soma dos valores máximos das avaliações técnicas (todas exceto Soft Skills)."""
    ensure_uc_structure(uc)
    return round(
        sum(
            float(av.get("valor", 0.0))
            for av in uc["avaliacoes"]
            if av.get("id") != SOFT_SKILLS_ID
        ),
        2,
    )


def total_pontos_configurados(uc: dict[str, Any]) -> float:
    """Soma dos valores máximos das avaliações configuradas na Unidade Curricular."""
    ensure_uc_structure(uc)
    return round(sum(float(av.get("valor", 0.0)) for av in uc["avaliacoes"]), 2)


def pontos_restantes(uc: dict[str, Any]) -> float:
    """Quantos pontos ainda faltam distribuir até completar 100."""
    return round(TOTAL_MAX_POINTS - total_pontos_configurados(uc), 2)


def valor_por_aula(av: dict[str, Any]) -> float:
    """Retorna quantos pontos vale cada aula de uma avaliação contínua."""
    aulas = av.get("aulas", [])
    if not aulas:
        return 0.0
    return round(float(av.get("valor", 0.0)) / len(aulas), 4)


def calcular_nota_continua(
    uc: dict[str, Any], aluno_id: str, av: dict[str, Any]
) -> float | None:
    """
    Calcula a nota de uma avaliação contínua dividindo o valor total pela quantidade de aulas:
    - Atendeu Plenamente: 100% da aula
    - Atendeu Parcialmente: 50% da aula
    - Não Atendeu / Ausente: 0% da aula
    """
    aulas = av.get("aulas", [])
    if not aulas:
        return None
    av_notas = uc.get("notas_continuas", {}).get(aluno_id, {}).get(av["id"], {})
    if not any(av_notas.get(aula["id"]) for aula in aulas):
        return None

    peso_aula = float(av.get("valor", 0.0)) / len(aulas)
    soma = 0.0
    for aula in aulas:
        conceito = av_notas.get(aula["id"], "")
        mult = CONCEPT_MULTIPLIER.get(conceito, 0.0)
        soma += peso_aula * mult
    return round(soma, 2)


def calcular_nota_avaliacao_normal(
    uc: dict[str, Any], aluno_id: str, av: dict[str, Any]
) -> float | None:
    """Calcula a nota de qualquer avaliação que NÃO seja Soft Skills."""
    if av.get("continua"):
        return calcular_nota_continua(uc, aluno_id, av)
    val = uc.get("notas", {}).get(aluno_id, {}).get(av["id"])
    if val is None or val == "":
        return None
    try:
        return round(float(val), 2)
    except (TypeError, ValueError):
        return None


def calcular_soft_skills(uc: dict[str, Any], aluno_id: str) -> float | None:
    """
    Calcula a nota de Soft Skills (0 até Máx. Soft) conforme o modo selecionado na UC:
    - manual: valor digitado diretamente pelo professor.
    - automatica: proporcional às Hard Skills sobre o Máx. Soft.
    - criteriosa: 5 critérios dividindo o Máx. Soft igualmente (100% / 50% / 0%).
    - continua: proporcional ao percentual obtido pelo aluno nas avaliações contínuas.
    """
    mode = uc.get("soft_skills_mode", "manual")
    soft_max = get_soft_skills_max(uc)

    if mode == "manual":
        val = uc.get("notas", {}).get(aluno_id, {}).get(SOFT_SKILLS_ID)
        if val is None or val == "":
            return None
        try:
            return round(float(val), 2)
        except (TypeError, ValueError):
            return None

    if mode == "automatica":
        outras_avs = [av for av in uc.get("avaliacoes", []) if av["id"] != SOFT_SKILLS_ID]
        soma_outras = 0.0
        tem_alguma = False
        for av in outras_avs:
            n = calcular_nota_avaliacao_normal(uc, aluno_id, av)
            if n is not None:
                soma_outras += n
                tem_alguma = True
        if not tem_alguma:
            return 0.0
        if is_ponderada(uc):
            max_hard = total_hardskills_max(uc)
            if max_hard <= 0:
                return 0.0
            nota = (soma_outras / max_hard) * soft_max
        else:
            nota = (soma_outras / OTHER_EVALS_SCALE) * soft_max
        return min(soft_max, round(nota, 2))

    if mode == "criteriosa":
        crit_map = uc.get("soft_skills_criterios", {}).get(aluno_id, {})
        if not crit_map:
            return None
        peso_item = soft_max / len(SOFT_SKILLS_CRITERIA)
        soma = 0.0
        avaliado = False
        for c in SOFT_SKILLS_CRITERIA:
            conceito = crit_map.get(c["id"], "")
            if conceito in CONCEPT_MULTIPLIER:
                soma += peso_item * CONCEPT_MULTIPLIER[conceito]
                avaliado = True
        return round(soma, 2) if avaliado else None

    if mode == "continua":
        cont_avs = [av for av in uc.get("avaliacoes", []) if av.get("continua")]
        if not cont_avs:
            return 0.0
        max_total = sum(float(av.get("valor", 0.0)) for av in cont_avs)
        if max_total <= 0:
            return 0.0
        obtido = 0.0
        for av in cont_avs:
            n = calcular_nota_continua(uc, aluno_id, av)
            if n is not None:
                obtido += n
        nota = (obtido / max_total) * soft_max
        return min(soft_max, round(nota, 2))

    return None


def calcular_nota_avaliacao(
    uc: dict[str, Any], aluno_id: str, av: dict[str, Any]
) -> float | None:
    """Retorna a nota efetiva do aluno em qualquer coluna de avaliação (incluindo Soft Skills)."""
    if av["id"] == SOFT_SKILLS_ID:
        return calcular_soft_skills(uc, aluno_id)
    return calcular_nota_avaliacao_normal(uc, aluno_id, av)


def calcular_total_aluno_uc(uc: dict[str, Any], aluno_id: str) -> float:
    """
    Calcula a Nota Final (0 a 100, arredondada sem casas decimais) do aluno na Unidade Curricular:
    - Soma Direta (padrão): soma todas as avaliações e arredonda para inteiro (,5 para cima).
    - Média Ponderada normalizada:
      ((Pontos Soft / Máximo Soft) * 20) + ((Pontos Hard / Máximo Hard) * 80), arredondada para inteiro.
    """
    if is_ponderada(uc):
        soft_max = get_soft_skills_max(uc)
        soft_obt = calcular_soft_skills(uc, aluno_id) or 0.0
        soft_20 = (soft_obt / soft_max) * SOFT_SKILLS_MAX if soft_max > 0 else 0.0

        outras_avs = [av for av in uc.get("avaliacoes", []) if av["id"] != SOFT_SKILLS_ID]
        max_hard = sum(float(av.get("valor", 0.0)) for av in outras_avs)
        if max_hard > 0:
            soma_hard = 0.0
            for av in outras_avs:
                n = calcular_nota_avaliacao_normal(uc, aluno_id, av)
                if n is not None:
                    soma_hard += n
            hard_80 = (soma_hard / max_hard) * OTHER_EVALS_SCALE
        else:
            hard_80 = 0.0
        return float(min(int(TOTAL_MAX_POINTS), max(0, arredondar_nota(soft_20 + hard_80))))

    total = 0.0
    for av in uc.get("avaliacoes", []):
        n = calcular_nota_avaliacao(uc, aluno_id, av)
        if n is not None:
            total += n
    return float(min(int(TOTAL_MAX_POINTS), max(0, arredondar_nota(total))))


def calcular_situacao(total: float) -> str:
    """
    Regras oficiais definidas pelo professor:
    - 0 a 39,99  -> REPROVADO
    - 40 a 59,99 -> RECUPERAÇÃO
    - 60 a 100   -> APROVADO
    """
    if total >= PASSING_GRADE:
        return "APROVADO"
    if total >= RECOVERY_GRADE:
        return "RECUPERAÇÃO"
    return "REPROVADO"


def alunos_ativos(turma: dict[str, Any]) -> list[dict[str, Any]]:
    """Retorna apenas os alunos ativos (não evadidos) da turma."""
    return [a for a in turma.get("alunos", []) if not a.get("evadido")]


def alunos_evadidos(turma: dict[str, Any]) -> list[dict[str, Any]]:
    """Retorna apenas os alunos marcados como evadidos."""
    return [a for a in turma.get("alunos", []) if a.get("evadido")]


def contar_situacoes_uc(turma: dict[str, Any], uc: dict[str, Any]) -> dict[str, int]:
    """
    Conta APROVADO, RECUPERAÇÃO e REPROVADO apenas entre os alunos ativos,
    e conta EVADIDO separadamente para não distorcer a reprovação da turma.
    """
    res = {"APROVADO": 0, "RECUPERAÇÃO": 0, "REPROVADO": 0, "EVADIDO": 0}
    for aluno in turma.get("alunos", []):
        if aluno.get("evadido"):
            res["EVADIDO"] += 1
            continue
        tot = calcular_total_aluno_uc(uc, aluno["id"])
        sit = calcular_situacao(tot)
        res[sit] = res.get(sit, 0) + 1
    return res


class DataStore:
    """Responsável por carregar, migrar, salvar e fazer backup dos dados do ADAS."""

    def __init__(self, file_path: Path | None = None) -> None:
        self.file_path = file_path or (get_data_dir() / "adas_data.json")
        self.data: dict[str, Any] = {
            "app_version": APP_VERSION,
            "settings": {"theme": "light"},
            "turmas": [],
        }
        self._undo_stack: list[tuple[str, list[dict[str, Any]]]] = []
        self._redo_stack: list[tuple[str, list[dict[str, Any]]]] = []
        self._max_undo = 30
        self.load()

    # ---- Histórico de Desfazer (Undo) e Avançar (Redo) ----

    def _push_undo(self, description: str) -> None:
        """Guarda uma fotografia dos dados antes de uma alteração para permitir Desfazer (Ctrl+Z)."""
        snap = json.loads(json.dumps(self.data.get("turmas", [])))
        self._undo_stack.append((description, snap))
        if len(self._undo_stack) > self._max_undo:
            self._undo_stack.pop(0)
        # Nova ação limpa o histórico de Avançar (comportamento padrão Word/Excel)
        self._redo_stack.clear()

    def can_undo(self) -> bool:
        return bool(self._undo_stack)

    def undo_label(self) -> str:
        return self._undo_stack[-1][0] if self._undo_stack else ""

    def can_redo(self) -> bool:
        return bool(self._redo_stack)

    def redo_label(self) -> str:
        return self._redo_stack[-1][0] if self._redo_stack else ""

    def undo(self) -> tuple[bool, str]:
        """Desfaz a última alteração realizada e guarda o estado atual na pilha de Avançar."""
        if not self._undo_stack:
            return False, "Não há alterações recentes para desfazer."
        desc, prev_snap = self._undo_stack.pop()
        curr_snap = json.loads(json.dumps(self.data.get("turmas", [])))
        self._redo_stack.append((desc, curr_snap))
        if len(self._redo_stack) > self._max_undo:
            self._redo_stack.pop(0)
        self.data["turmas"] = prev_snap
        for turma in self.data["turmas"]:
            migrate_turma(turma)
        self.save()
        return True, desc

    def redo(self) -> tuple[bool, str]:
        """Refaz (avança) a última alteração desfeita e restaura o estado anterior."""
        if not self._redo_stack:
            return False, "Não há ações para avançar."
        desc, next_snap = self._redo_stack.pop()
        curr_snap = json.loads(json.dumps(self.data.get("turmas", [])))
        self._undo_stack.append((desc, curr_snap))
        if len(self._undo_stack) > self._max_undo:
            self._undo_stack.pop(0)
        self.data["turmas"] = next_snap
        for turma in self.data["turmas"]:
            migrate_turma(turma)
        self.save()
        return True, desc

    def count_grades_above(
        self, turma_id: str, uc_id: str, av_id: str, novo_valor: float
    ) -> int:
        """Conta quantos alunos possuem nota manual maior que o novo teto da avaliação."""
        uc = self.get_uc(turma_id, uc_id)
        if uc is None:
            return 0
        count = 0
        for aluno_notas in uc.get("notas", {}).values():
            val = aluno_notas.get(av_id)
            if val is not None:
                try:
                    if float(val) > novo_valor + 1e-6:
                        count += 1
                except (TypeError, ValueError):
                    pass
        return count

    def load(self) -> None:
        if self.file_path.exists():
            try:
                raw = json.loads(self.file_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    self.data["settings"] = raw.get("settings", {"theme": "light"})
                    self.data["turmas"] = raw.get("turmas", [])
                    for turma in self.data["turmas"]:
                        migrate_turma(turma)
            except (OSError, json.JSONDecodeError):
                backup = self.file_path.with_suffix(".bak")
                try:
                    self.file_path.replace(backup)
                except OSError:
                    pass
        self.data["app_version"] = APP_VERSION

    def save(self) -> None:
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        self.data["app_version"] = APP_VERSION
        tmp_path = self.file_path.with_suffix(".tmp")
        tmp_path.write_text(
            json.dumps(self.data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        tmp_path.replace(self.file_path)

    # ---- Configurações ----

    def get_theme(self) -> str:
        theme = self.data.setdefault("settings", {}).get("theme", "light")
        return theme if theme in ("light", "dark") else "light"

    def set_theme(self, theme: str) -> None:
        if theme in ("light", "dark"):
            self.data.setdefault("settings", {})["theme"] = theme
            self.save()

    # ---- Turmas ----

    def list_turmas(self) -> list[dict[str, Any]]:
        return self.data.get("turmas", [])

    def get_turma(self, turma_id: str) -> dict[str, Any] | None:
        for turma in self.data.get("turmas", []):
            if turma.get("id") == turma_id:
                migrate_turma(turma)
                return turma
        return None

    def create_turma(
        self,
        nome_curso: str,
        tipo_curso: str,
        empresa: str,
        turno: str,
        alunos: list[dict[str, Any]],
        codigo_evento: str = "",
        docente: str = "",
        escola: str = "",
        arquivo_origem: str = "",
    ) -> dict[str, Any]:
        alunos_norm = []
        for idx, a in enumerate(alunos):
            mat = str(a.get("matricula", "")).strip()
            alunos_norm.append(
                {
                    "id": f"al_{mat}" if mat else f"al_{idx + 1}_{uuid.uuid4().hex[:6]}",
                    "matricula": mat,
                    "nome": str(a.get("nome", "")).strip(),
                    "email": str(a.get("email", "")).strip(),
                    "evadido": bool(a.get("evadido", False)),
                }
            )
        turma = {
            "id": str(uuid.uuid4()),
            "nome_curso": nome_curso.strip(),
            "tipo_curso": tipo_curso.strip().upper(),
            "empresa": empresa.strip().upper(),
            "turno": turno.strip().upper(),
            "codigo_evento": codigo_evento.strip(),
            "docente": docente.strip(),
            "escola": escola.strip(),
            "arquivo_origem": arquivo_origem,
            "criado_em": datetime.now().isoformat(timespec="seconds"),
            "alunos": alunos_norm,
            "ucs": [],
        }
        self.data.setdefault("turmas", []).append(turma)
        self.save()
        return turma

    def update_turma(
        self,
        turma_id: str,
        nome_curso: str,
        tipo_curso: str,
        empresa: str,
        turno: str,
        codigo_evento: str = "",
        novos_alunos: list[dict[str, Any]] | None = None,
        docente: str | None = None,
        escola: str | None = None,
        arquivo_origem: str | None = None,
    ) -> dict[str, Any] | None:
        turma = self.get_turma(turma_id)
        if turma is None:
            return None

        turma["nome_curso"] = nome_curso.strip()
        turma["tipo_curso"] = tipo_curso.strip().upper()
        turma["empresa"] = empresa.strip().upper()
        turma["turno"] = turno.strip().upper()
        turma["codigo_evento"] = codigo_evento.strip()

        if docente is not None and docente.strip():
            turma["docente"] = docente.strip()
        if escola is not None and escola.strip():
            turma["escola"] = escola.strip()
        if arquivo_origem is not None and arquivo_origem.strip():
            turma["arquivo_origem"] = arquivo_origem.strip()

        if novos_alunos is not None:
            old_by_id = {
                a.get("id", ""): a
                for a in turma.get("alunos", [])
                if a.get("id")
            }
            old_by_mat = {
                a.get("matricula", "").strip(): a
                for a in turma.get("alunos", [])
                if a.get("matricula", "").strip()
            }
            old_by_name = {
                _norm_name(a.get("nome", "")): a
                for a in turma.get("alunos", [])
                if a.get("nome", "").strip()
            }
            merged: list[dict[str, Any]] = []
            for idx, a in enumerate(novos_alunos):
                existing_id = str(a.get("id", "")).strip()
                mat = str(a.get("matricula", "")).strip()
                nome = str(a.get("nome", "")).strip()
                old_rec = None
                if existing_id and existing_id in old_by_id:
                    old_rec = old_by_id[existing_id]
                elif mat and mat in old_by_mat:
                    old_rec = old_by_mat[mat]
                elif _norm_name(nome) in old_by_name:
                    old_rec = old_by_name[_norm_name(nome)]

                if old_rec is not None:
                    aid = old_rec["id"]
                    evadido_val = (
                        bool(a["evadido"])
                        if "evadido" in a
                        else bool(old_rec.get("evadido", False))
                    )
                else:
                    aid = f"al_{mat}" if mat else f"al_{idx + 1}_{uuid.uuid4().hex[:6]}"
                    evadido_val = bool(a.get("evadido", False))

                merged.append(
                    {
                        "id": aid,
                        "matricula": mat,
                        "nome": nome,
                        "email": str(a.get("email", "")).strip(),
                        "evadido": evadido_val,
                    }
                )
            turma["alunos"] = merged

        self.save()
        return turma

    # ---- Gestão Individual de Alunos (Adicionar / Renomear / Evadido / Excluir) ----

    def add_aluno(
        self, turma_id: str, nome: str, matricula: str = "", email: str = ""
    ) -> dict[str, Any] | None:
        turma = self.get_turma(turma_id)
        if turma is None or not nome.strip():
            return None
        mat = matricula.strip()
        aluno = {
            "id": f"al_{mat}" if mat else f"al_{uuid.uuid4().hex[:8]}",
            "matricula": mat,
            "nome": nome.strip().upper(),
            "email": email.strip(),
            "evadido": False,
        }
        self._push_undo("Adicionar estudante")
        turma.setdefault("alunos", []).append(aluno)
        self.save()
        return aluno

    def set_aluno_evadido(
        self, turma_id: str, aluno_id: str, evadido: bool
    ) -> bool:
        """Marca o aluno como Evadido (ou restaura para ativo), preservando suas notas."""
        turma = self.get_turma(turma_id)
        if turma is None:
            return False
        for aluno in turma.get("alunos", []):
            if aluno.get("id") == aluno_id:
                self._push_undo(
                    f"Marcar {aluno.get('nome', 'aluno')} como evadido"
                    if evadido
                    else f"Restaurar {aluno.get('nome', 'aluno')}"
                )
                aluno["evadido"] = bool(evadido)
                self.save()
                return True
        return False

    def rename_aluno(self, turma_id: str, aluno_id: str, novo_nome: str) -> bool:
        turma = self.get_turma(turma_id)
        if turma is None or not novo_nome.strip():
            return False
        for aluno in turma.get("alunos", []):
            if aluno.get("id") == aluno_id:
                self._push_undo("Renomear estudante")
                aluno["nome"] = novo_nome.strip().upper()
                self.save()
                return True
        return False

    def remove_aluno(self, turma_id: str, aluno_id: str) -> bool:
        """Remove um aluno desistente/evadido da turma e limpa suas notas em todas as UCs."""
        turma = self.get_turma(turma_id)
        if turma is None:
            return False
        alunos = turma.get("alunos", [])
        alvo = next((a for a in alunos if a.get("id") == aluno_id), None)
        if alvo is None:
            return False
        self._push_undo(f"Excluir estudante {alvo.get('nome', '')}".strip())
        turma["alunos"] = [a for a in alunos if a.get("id") != aluno_id]
        for uc in turma.get("ucs", []):
            uc.get("notas", {}).pop(aluno_id, None)
            uc.get("soft_skills_criterios", {}).pop(aluno_id, None)
            uc.get("notas_continuas", {}).pop(aluno_id, None)
        self.save()
        return True

    def sort_alunos_az(self, turma_id: str) -> bool:
        turma = self.get_turma(turma_id)
        if turma is None:
            return False
        turma["alunos"] = sorted(
            turma.get("alunos", []), key=lambda a: _norm_name(a.get("nome", ""))
        )
        self.save()
        return True

    def delete_turma(self, turma_id: str) -> bool:
        turmas = self.data.get("turmas", [])
        before = len(turmas)
        self.data["turmas"] = [t for t in turmas if t.get("id") != turma_id]
        if len(self.data["turmas"]) != before:
            self.save()
            return True
        return False

    # ---- Unidades Curriculares (Matérias) ----

    def get_uc(self, turma_id: str, uc_id: str) -> dict[str, Any] | None:
        turma = self.get_turma(turma_id)
        if turma is None:
            return None
        for uc in turma.get("ucs", []):
            if uc.get("id") == uc_id:
                ensure_uc_structure(uc)
                return uc
        return None

    def create_uc(self, turma_id: str, nome: str) -> dict[str, Any] | None:
        turma = self.get_turma(turma_id)
        if turma is None:
            return None
        uc = {
            "id": f"uc_{uuid.uuid4().hex[:8]}",
            "nome": nome.strip(),
            "criado_em": datetime.now().isoformat(timespec="seconds"),
            "soft_skills_mode": "manual",
            "calc_mode": "soma",
            "avaliacoes": create_default_evaluations(),
            "notas": {},
            "soft_skills_criterios": {},
            "notas_continuas": {},
            "cont_expanded": {},
            "hidden_lessons": [],
        }
        turma.setdefault("ucs", []).append(uc)
        self.save()
        return uc

    def rename_uc(self, turma_id: str, uc_id: str, novo_nome: str) -> bool:
        uc = self.get_uc(turma_id, uc_id)
        if uc is None or not novo_nome.strip():
            return False
        uc["nome"] = novo_nome.strip()
        self.save()
        return True

    def delete_uc(self, turma_id: str, uc_id: str) -> bool:
        turma = self.get_turma(turma_id)
        if turma is None:
            return False
        before = len(turma.get("ucs", []))
        turma["ucs"] = [u for u in turma.get("ucs", []) if u.get("id") != uc_id]
        if len(turma["ucs"]) != before:
            self.save()
            return True
        return False

    # ---- Soft Skills (Modo e Critérios) ----

    def set_soft_skills_mode(self, turma_id: str, uc_id: str, mode: str) -> bool:
        uc = self.get_uc(turma_id, uc_id)
        if uc is None or mode not in ("manual", "automatica", "criteriosa", "continua"):
            return False
        if uc.get("soft_skills_mode") != mode:
            self._push_undo("Mudar modo de Soft Skills")
        uc["soft_skills_mode"] = mode
        self.save()
        return True

    def set_calc_mode(self, turma_id: str, uc_id: str, mode: str) -> tuple[bool, str]:
        """Alterna entre Soma Direta (100 pts) e Média Ponderada (20% Soft + 80% Hard)."""
        uc = self.get_uc(turma_id, uc_id)
        if uc is None or mode not in ("soma", "ponderada"):
            return False, "Unidade Curricular ou modo de cálculo inválido."
        if mode == "soma":
            max_h = total_hardskills_max(uc)
            if max_h > OTHER_EVALS_SCALE + 1e-6:
                return (
                    False,
                    f"As avaliações técnicas (Hard Skills) desta matéria somam {max_h:g} pontos.\n\n"
                    f"Para voltar ao modo Soma Direta (100 pts), reduza as avaliações técnicas "
                    f"para no máximo 80 pontos em \"Gerenciar Avaliações\".",
                )
        if uc.get("calc_mode") != mode:
            self._push_undo("Mudar modo de cálculo da nota")
        uc["calc_mode"] = mode
        if mode == "soma":
            # No modo Soma Direta, Soft Skills volta para o padrão fixo de 20 pontos
            ss = next((a for a in uc.get("avaliacoes", []) if a["id"] == SOFT_SKILLS_ID), None)
            if ss is not None:
                ss["valor"] = SOFT_SKILLS_MAX
                for aluno_notas in uc.get("notas", {}).values():
                    nota_ss = aluno_notas.get(SOFT_SKILLS_ID)
                    if nota_ss is not None and float(nota_ss) > SOFT_SKILLS_MAX:
                        aluno_notas[SOFT_SKILLS_ID] = SOFT_SKILLS_MAX
        self.save()
        return True, "Modo de cálculo atualizado."

    def set_soft_skills_max(
        self, turma_id: str, uc_id: str, novo_valor: float
    ) -> tuple[bool, str]:
        """Permite editar o Total Máximo de Soft Skills quando a UC usa Média Ponderada."""
        uc = self.get_uc(turma_id, uc_id)
        if uc is None:
            return False, "Unidade Curricular não encontrada."
        if not is_ponderada(uc):
            return (
                False,
                "No modo Soma Direta (100 pts), Soft Skills sempre vale 20 pontos.",
            )
        if novo_valor <= 0:
            return False, "O valor máximo de Soft Skills deve ser maior que zero."
        ss = next((a for a in uc.get("avaliacoes", []) if a["id"] == SOFT_SKILLS_ID), None)
        if ss is None:
            return False, "Coluna Soft Skills não encontrada."
        novo_val_clean = round(float(novo_valor), 2)
        if abs(float(ss.get("valor", SOFT_SKILLS_MAX)) - novo_val_clean) < 1e-6:
            return True, "Valor mantido."
        self._push_undo(f"Alterar Máx. Soft Skills ({novo_val_clean:g} pts)")
        ss["valor"] = novo_val_clean
        # Ajusta notas manuais de Soft Skills que ultrapassem o novo teto
        for aluno_notas in uc.get("notas", {}).values():
            nota_ss = aluno_notas.get(SOFT_SKILLS_ID)
            if nota_ss is not None and float(nota_ss) > novo_val_clean:
                aluno_notas[SOFT_SKILLS_ID] = novo_val_clean
        self.save()
        return True, "Total máximo de Soft Skills atualizado."

    def set_soft_skills_criterios(
        self, turma_id: str, uc_id: str, aluno_id: str, criterios: dict[str, str]
    ) -> None:
        uc = self.get_uc(turma_id, uc_id)
        if uc is None:
            return
        self._push_undo("Avaliar Soft Skills (Criteriosa)")
        uc.setdefault("soft_skills_criterios", {})[aluno_id] = dict(criterios)
        self.save()

    # ---- Avaliações e Aulas Contínuas ----

    def add_avaliacao(
        self,
        turma_id: str,
        uc_id: str,
        nome: str,
        valor: float,
        continua: bool = False,
        primeira_aula: str = "",
    ) -> tuple[bool, str]:
        uc = self.get_uc(turma_id, uc_id)
        if uc is None:
            return False, "Unidade Curricular não encontrada."

        nome_clean = nome.strip().upper()
        if not nome_clean:
            return False, "Informe o nome do tipo de avaliação."
        if valor <= 0:
            return False, "O valor da avaliação deve ser maior que zero."

        if not is_ponderada(uc):
            restante = pontos_restantes(uc)
            if round(valor, 2) > round(restante + 1e-6, 2):
                return (
                    False,
                    f"O total das avaliações não pode ultrapassar {int(TOTAL_MAX_POINTS)} pontos.\n"
                    f"Você ainda tem {restante:g} pontos disponíveis.",
                )

        aulas: list[dict[str, str]] = []
        if continua:
            titulo_aula = primeira_aula.strip() or "Aula 1"
            aulas.append({"id": f"aula_{uuid.uuid4().hex[:8]}", "nome": titulo_aula})

        self._push_undo(f"Adicionar avaliação {nome_clean}")
        nova_av = {
            "id": f"av_{uuid.uuid4().hex[:8]}",
            "nome": nome_clean,
            "valor": round(float(valor), 2),
            "fixa": False,
            "continua": bool(continua),
            "aulas": aulas,
        }
        uc["avaliacoes"].append(nova_av)
        self.save()
        return True, "Avaliação adicionada com sucesso."

    def update_avaliacao(
        self,
        turma_id: str,
        uc_id: str,
        av_id: str,
        novo_nome: str,
        novo_valor: float,
        continua: bool | None = None,
        primeira_aula: str = "",
    ) -> tuple[bool, str]:
        uc = self.get_uc(turma_id, uc_id)
        if uc is None:
            return False, "Unidade Curricular não encontrada."

        av = next((a for a in uc["avaliacoes"] if a["id"] == av_id), None)
        if av is None:
            return False, "Avaliação não encontrada."
        if av.get("fixa"):
            return False, "A coluna Soft Skills é fixa e sempre vale 20 pontos."

        nome_clean = novo_nome.strip().upper()
        if not nome_clean:
            return False, "Informe o nome do tipo de avaliação."
        if novo_valor <= 0:
            return False, "O valor da avaliação deve ser maior que zero."

        if not is_ponderada(uc):
            outros_total = sum(
                float(a["valor"]) for a in uc["avaliacoes"] if a["id"] != av_id
            )
            if round(outros_total + novo_valor, 2) > TOTAL_MAX_POINTS + 1e-6:
                disp = round(TOTAL_MAX_POINTS - outros_total, 2)
                return (
                    False,
                    f"O total das avaliações não pode ultrapassar {int(TOTAL_MAX_POINTS)} pontos.\n"
                    f"Valor máximo disponível para esta avaliação: {disp:g} pontos.",
                )

        self._push_undo(f"Editar avaliação {av['nome']}")
        av["nome"] = nome_clean
        av["valor"] = round(float(novo_valor), 2)
        if continua is not None:
            av["continua"] = bool(continua)
            if av["continua"] and not av.get("aulas"):
                titulo_aula = primeira_aula.strip() or "Aula 1"
                av["aulas"] = [{"id": f"aula_{uuid.uuid4().hex[:8]}", "nome": titulo_aula}]

        # Ajusta notas manuais caso ultrapassem o novo teto
        for aluno_notas in uc.get("notas", {}).values():
            nota_atual = aluno_notas.get(av_id)
            if nota_atual is not None and float(nota_atual) > av["valor"]:
                aluno_notas[av_id] = av["valor"]

        self.save()
        return True, "Avaliação atualizada."

    def remove_avaliacao(
        self, turma_id: str, uc_id: str, av_id: str
    ) -> tuple[bool, str]:
        uc = self.get_uc(turma_id, uc_id)
        if uc is None:
            return False, "Unidade Curricular não encontrada."

        av = next((a for a in uc["avaliacoes"] if a["id"] == av_id), None)
        if av is None:
            return False, "Avaliação não encontrada."
        if av.get("fixa"):
            return False, "A coluna Soft Skills é obrigatória e não pode ser removida."

        self._push_undo(f"Excluir avaliação {av['nome']}")
        uc["avaliacoes"] = [a for a in uc["avaliacoes"] if a["id"] != av_id]
        for aluno_notas in uc.get("notas", {}).values():
            aluno_notas.pop(av_id, None)
        for aluno_cont in uc.get("notas_continuas", {}).values():
            aluno_cont.pop(av_id, None)
        if isinstance(uc.get("cont_expanded"), dict):
            uc["cont_expanded"].pop(av_id, None)
        aula_ids = {a.get("id") for a in av.get("aulas", [])}
        if isinstance(uc.get("hidden_lessons"), list):
            uc["hidden_lessons"] = [
                lid for lid in uc["hidden_lessons"] if lid not in aula_ids
            ]

        self.save()
        return True, "Avaliação removida."

    def add_aula_continua(
        self, turma_id: str, uc_id: str, av_id: str, nome_aula: str
    ) -> tuple[bool, str]:
        uc = self.get_uc(turma_id, uc_id)
        if uc is None:
            return False, "Unidade Curricular não encontrada."
        av = next((a for a in uc["avaliacoes"] if a["id"] == av_id), None)
        if av is None or not av.get("continua"):
            return False, "Avaliação contínua não encontrada."
        nome_clean = nome_aula.strip()
        if not nome_clean:
            return False, "Informe o nome, data ou tema da aula."
        self._push_undo(f"Adicionar aula em {av['nome']}")
        av.setdefault("aulas", []).append(
            {"id": f"aula_{uuid.uuid4().hex[:8]}", "nome": nome_clean}
        )
        self.save()
        return True, "Aula adicionada."

    def rename_aula_continua(
        self, turma_id: str, uc_id: str, av_id: str, aula_id: str, novo_nome: str
    ) -> bool:
        uc = self.get_uc(turma_id, uc_id)
        if uc is None or not novo_nome.strip():
            return False
        av = next((a for a in uc["avaliacoes"] if a["id"] == av_id), None)
        if av is None:
            return False
        for aula in av.get("aulas", []):
            if aula["id"] == aula_id:
                self._push_undo(f"Renomear aula em {av['nome']}")
                aula["nome"] = novo_nome.strip()
                self.save()
                return True
        return False

    def remove_aula_continua(
        self, turma_id: str, uc_id: str, av_id: str, aula_id: str
    ) -> tuple[bool, str]:
        uc = self.get_uc(turma_id, uc_id)
        if uc is None:
            return False, "Unidade Curricular não encontrada."
        av = next((a for a in uc["avaliacoes"] if a["id"] == av_id), None)
        if av is None:
            return False, "Avaliação não encontrada."
        aulas = av.get("aulas", [])
        if len(aulas) <= 1:
            return False, "Uma avaliação contínua precisa ter pelo menos 1 aula."
        self._push_undo(f"Excluir aula em {av['nome']}")
        av["aulas"] = [a for a in aulas if a["id"] != aula_id]
        for aluno_cont in uc.get("notas_continuas", {}).values():
            if av_id in aluno_cont:
                aluno_cont[av_id].pop(aula_id, None)
        if isinstance(uc.get("hidden_lessons"), list):
            uc["hidden_lessons"] = [
                lid for lid in uc["hidden_lessons"] if lid != aula_id
            ]
        self.save()
        return True, "Aula removida."

    def set_cont_view_state(
        self,
        turma_id: str,
        uc_id: str,
        expanded_map: dict[str, bool],
        hidden_lessons: set[str] | list[str],
    ) -> None:
        """Memoriza no arquivo de dados o estado expandido/recolhido das avaliações contínuas."""
        uc = self.get_uc(turma_id, uc_id)
        if uc is None:
            return
        valid_cont_ids = {
            av["id"] for av in uc.get("avaliacoes", []) if av.get("continua")
        }
        valid_aula_ids = {
            aula["id"]
            for av in uc.get("avaliacoes", [])
            if av.get("continua")
            for aula in av.get("aulas", [])
        }
        uc["cont_expanded"] = {
            k: bool(v) for k, v in expanded_map.items() if k in valid_cont_ids
        }
        uc["hidden_lessons"] = sorted(
            lid for lid in set(hidden_lessons) if lid in valid_aula_ids
        )
        self.save()

    # ---- Lançamento de Notas ----

    def set_nota(
        self,
        turma_id: str,
        uc_id: str,
        aluno_id: str,
        av_id: str,
        nota: float | None,
    ) -> None:
        uc = self.get_uc(turma_id, uc_id)
        if uc is None:
            return
        self._push_undo("Alterar nota")
        notas_aluno = uc.setdefault("notas", {}).setdefault(aluno_id, {})
        if nota is None:
            notas_aluno.pop(av_id, None)
        else:
            notas_aluno[av_id] = round(float(nota), 2)
        self.save()

    def set_nota_continua(
        self,
        turma_id: str,
        uc_id: str,
        aluno_id: str,
        av_id: str,
        aula_id: str,
        conceito: str,
    ) -> None:
        uc = self.get_uc(turma_id, uc_id)
        if uc is None:
            return
        self._push_undo("Alterar conceito de aula")
        cont_av = (
            uc.setdefault("notas_continuas", {})
            .setdefault(aluno_id, {})
            .setdefault(av_id, {})
        )
        if not conceito:
            cont_av.pop(aula_id, None)
        else:
            cont_av[aula_id] = conceito
        self.save()

    # ---- Backup (Exportar / Importar / Limpar) ----

    def export_backup(self, dest_path: str | Path) -> int:
        path = Path(dest_path)
        turmas = self.list_turmas()
        payload = {
            "format": "ADAS_BACKUP",
            "app_version": APP_VERSION,
            "exported_at": datetime.now().isoformat(timespec="seconds"),
            "settings": dict(self.data.get("settings", {"theme": "light"})),
            "turmas": turmas,
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return len(turmas)

    def import_backup(
        self, src_path: str | Path, mode: str = "replace"
    ) -> tuple[int, int]:
        path = Path(src_path)
        if not path.exists():
            raise FileNotFoundError("Arquivo de backup não encontrado.")

        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Arquivo inválido ou corrompido: {exc}") from exc

        if not isinstance(raw, dict) or not isinstance(raw.get("turmas"), list):
            raise ValueError("Este arquivo não é um backup válido do ADAS.")

        incoming: list[dict[str, Any]] = []
        for item in raw["turmas"]:
            if not isinstance(item, dict):
                continue
            turma_copy = json.loads(json.dumps(item))
            migrate_turma(turma_copy)
            incoming.append(turma_copy)

        if mode == "merge":
            existing_by_id = {
                t.get("id"): idx
                for idx, t in enumerate(self.data.get("turmas", []))
                if t.get("id")
            }
            for turma in incoming:
                tid = turma["id"]
                if tid in existing_by_id:
                    self.data["turmas"][existing_by_id[tid]] = turma
                else:
                    self.data.setdefault("turmas", []).append(turma)
        else:
            self.data["turmas"] = incoming

        self._undo_stack.clear()
        self._redo_stack.clear()
        self.save()
        return len(incoming), len(self.data.get("turmas", []))

    def clear_all_data(self) -> int:
        count = len(self.data.get("turmas", []))
        if count > 0:
            self._push_undo("Limpar dados locais")
        self.data["turmas"] = []
        self.save()
        return count
