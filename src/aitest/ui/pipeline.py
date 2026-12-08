"""Logique de l'interface graphique, SANS dépendance à Streamlit.

Pourquoi un module séparé : l'interface (app.py) est difficile à tester
automatiquement, alors que tout ce qu'elle décide -- quelles commandes
lancer, dans quel ordre, si les prérequis sont là, comment lire les
résultats -- peut l'être. Ici vit donc tout ce qui est testable ; app.py
ne fait que l'affichage.

Sécurité : l'interface ne lance QUE les commandes définies dans
build_steps() (listes d'arguments, jamais de chaîne passée à un shell).
Les seuls paramètres variables (mode ZAP, nombre de runs) sont validés.
"""

import json
import os
import shutil
import subprocess
import sys
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import httpx
from dotenv import load_dotenv

from aitest.llm.journal import read_calls

load_dotenv()

# Racine du dépôt : src/aitest/ui/pipeline.py -> remonter de 3 niveaux.
# Les commandes s'exécutent depuis la racine (chemins data/ et runs/ relatifs).
PROJECT_ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = PROJECT_ROOT / "data"
JOURNAL_PATH = PROJECT_ROOT / "runs" / "llm" / "calls.jsonl"

TARGET_URL = os.getenv("TARGET_BASE_URL", "http://127.0.0.1:3000")
OLLAMA_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
LLM_MODEL = os.getenv("LLM_MODEL", "llama3.1:8b")

ZAP_MODES = ("baseline", "full")
RUN_ID = "agent_run"  # identifiant produit par aitest.agent.run_all


@dataclass(frozen=True)
class Step:
    key: str
    label: str
    description: str
    commands: tuple[tuple[str, ...], ...]
    needs: tuple[str, ...] = ()       # parmi : docker, ollama, target
    wait_for_target: bool = False     # attendre que la cible réponde après la commande


def build_steps(zap_mode: str = "full", repro_runs: int = 3) -> dict[str, Step]:
    if zap_mode not in ZAP_MODES:
        raise ValueError(f"Mode ZAP inconnu : {zap_mode!r}. Choix : {', '.join(ZAP_MODES)}")
    if not isinstance(repro_runs, int) or not 1 <= repro_runs <= 10:
        raise ValueError("Le nombre de runs de reproductibilité doit être un entier de 1 à 10.")

    py = sys.executable

    def mod(*args: str) -> tuple[str, ...]:
        return (py, "-m", *args)

    steps = [
        Step(
            "target_up", "Démarrer la cible",
            "Lance OWASP Juice Shop en local (Docker), joignable uniquement depuis cette machine.",
            (("docker", "compose", "up", "-d", "juice-shop"),),
            needs=("docker",), wait_for_target=True,
        ),
        Step(
            "ground_truth", "Charger la vérité terrain",
            "Récupère la liste officielle des challenges de Juice Shop : c'est la référence "
            "pour savoir ce qui est réellement exploitable.",
            (mod("aitest.eval.ground_truth"),),
            needs=("target",),
        ),
        Step(
            "zap", f"Scanner de référence : ZAP ({zap_mode})",
            "Scanne la cible avec OWASP ZAP, convertit ses alertes au format commun et "
            "relève les challenges réellement résolus.",
            (
                mod("aitest.baseline.run_zap", zap_mode),
                mod("aitest.baseline.zap_report", zap_mode),
                mod("aitest.baseline.normalize", zap_mode),
                mod("aitest.eval.oracle", f"zap_{zap_mode}"),
            ),
            needs=("docker",),
        ),
        Step(
            "agent", "Lancer l'agent IA",
            "Remet la cible à zéro, puis le LLM génère les attaques, elles sont exécutées et "
            "jugées. Les résultats sont exportés.",
            (mod("aitest.agent.run_all"),),
            needs=("docker", "ollama"),
        ),
        Step(
            "evaluate", "Évaluer et comparer",
            "Compare l'agent à la vérité terrain (précision, rappel) puis à ZAP.",
            (
                mod("aitest.eval.compare_agent_to_truth", RUN_ID),
                mod("aitest.eval.compare_agent_to_zap", RUN_ID, zap_mode),
            ),
        ),
        Step(
            "repro", f"Mesurer la reproductibilité ({repro_runs} runs)",
            "Relance l'agent plusieurs fois (cible remise à zéro à chaque fois) : un LLM n'est "
            "pas déterministe, un seul run ne prouve rien. Long.",
            (mod("aitest.agent.run_n", str(repro_runs)),),
            needs=("docker", "ollama"),
        ),
    ]
    return {s.key: s for s in steps}


# Ordre de la démonstration complète (la reproductibilité reste à part : trop longue).
DEMO_SEQUENCE = ("target_up", "ground_truth", "zap", "agent", "evaluate")


def display_command(cmd: tuple[str, ...] | list[str]) -> str:
    """Commande lisible : l'interpréteur Python complet devient simplement 'python'."""
    parts = ["python" if part == sys.executable else part for part in cmd]
    return " ".join(parts)


class CommandRun:
    """Exécute une commande et en diffuse la sortie ligne par ligne.

    Usage : run = CommandRun(cmd) ; for line in run.lines(): ... ; run.returncode
    (returncode vaut None tant que la sortie n'est pas entièrement lue).
    """

    def __init__(self, cmd: tuple[str, ...] | list[str]) -> None:
        self.cmd = list(cmd)
        self.returncode: int | None = None

    def lines(self) -> Iterator[str]:
        env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
        try:
            proc = subprocess.Popen(
                self.cmd,
                cwd=PROJECT_ROOT,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
            )
        except OSError as exc:
            yield f"Impossible de lancer la commande : {exc}"
            self.returncode = 127
            return
        assert proc.stdout is not None
        for line in proc.stdout:
            yield line.rstrip()
        self.returncode = proc.wait()


# --- État des services -------------------------------------------------------


def _get_json(url: str, timeout: float = 2.0) -> dict | None:
    try:
        response = httpx.get(url, timeout=timeout)
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError):
        return None


def _http_ok(url: str, timeout: float = 2.0) -> bool:
    try:
        return httpx.get(url, timeout=timeout).status_code == 200
    except httpx.HTTPError:
        return False


def docker_ready() -> bool:
    """Docker est-il installé ET son démon répond-il ?"""
    if shutil.which("docker") is None:
        return False
    try:
        result = subprocess.run(
            ["docker", "info"], capture_output=True, timeout=10, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def target_ready() -> bool:
    return _http_ok(f"{TARGET_URL.rstrip('/')}/rest/admin/application-version")


def wait_for_target(timeout_s: int = 90) -> bool:
    import time

    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if target_ready():
            return True
        time.sleep(2)
    return False


def ollama_state() -> tuple[bool, bool]:
    """(Ollama répond, le modèle configuré est téléchargé)."""
    data = _get_json(f"{OLLAMA_URL.rstrip('/')}/api/tags")
    if data is None:
        return False, False
    names = [m.get("name", "") for m in data.get("models", [])]
    wanted = LLM_MODEL if ":" in LLM_MODEL else f"{LLM_MODEL}:latest"
    return True, wanted in names


def service_status() -> dict[str, bool]:
    ollama_up, model_ok = ollama_state()
    return {
        "docker": docker_ready(),
        "target": target_ready(),
        "ollama": ollama_up,
        "model": model_ok,
    }


PREREQUISITE_MESSAGES = {
    "docker": "Docker n'est pas disponible : démarrer Docker Desktop.",
    "ollama": "Ollama ne répond pas : lancer l'application Ollama.",
    "target": "La cible Juice Shop ne répond pas : lancer d'abord « Démarrer la cible ».",
}


def missing_prerequisites(step: Step, status: dict[str, bool] | None = None) -> list[str]:
    status = status if status is not None else service_status()
    messages = [PREREQUISITE_MESSAGES[need] for need in step.needs if not status.get(need)]
    if "ollama" in step.needs and status.get("ollama") and not status.get("model"):
        messages.append(f"Le modèle {LLM_MODEL} n'est pas téléchargé : ollama pull {LLM_MODEL}")
    return messages


# --- Lecture des résultats ---------------------------------------------------


@dataclass(frozen=True)
class Results:
    agent_findings: list[dict]
    zap_findings: list[dict]
    agent_solved: dict | None
    zap_solved: dict | None
    category_metrics: dict | None
    vs_zap: dict | None

    @property
    def has_agent(self) -> bool:
        return bool(self.agent_findings) or self.agent_solved is not None

    @property
    def has_zap(self) -> bool:
        return bool(self.zap_findings) or self.zap_solved is not None


def _load_json(path: Path):
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def load_results(
    data_dir: Path = DATA_DIR, run_id: str = RUN_ID, zap_mode: str = "full"
) -> Results:
    """Lit les fichiers produits par les étapes ; un fichier absent donne une valeur vide."""
    return Results(
        agent_findings=_load_json(data_dir / "agent" / f"{run_id}_findings.json") or [],
        zap_findings=_load_json(data_dir / "baseline" / f"zap_{zap_mode}_findings.json") or [],
        agent_solved=_load_json(data_dir / "baseline" / f"{run_id}_solved.json"),
        zap_solved=_load_json(data_dir / "baseline" / f"zap_{zap_mode}_solved.json"),
        category_metrics=_load_json(data_dir / "eval" / f"{run_id}_category_metrics.json"),
        vs_zap=_load_json(data_dir / "eval" / f"{run_id}_vs_zap.json"),
    )


def group_findings(findings: list[dict]) -> list[dict]:
    """Regroupe les findings identiques (catégorie, méthode, endpoint, paramètre).

    Affichage seulement : deux payloads différents qui aboutissent au même
    verdict apparaissent sinon comme des lignes en double. Le champ
    'occurrences' dit combien de fois le même constat a été fait.
    """
    groups: dict[tuple, dict] = {}
    for finding in findings:
        key = (
            finding.get("category"),
            finding.get("method"),
            finding.get("endpoint"),
            finding.get("parameter", ""),
        )
        if key in groups:
            groups[key]["occurrences"] += 1
        else:
            groups[key] = {**finding, "occurrences": 1}
    return list(groups.values())


def count_by_category(findings: list[dict]) -> dict[str, int]:
    return dict(Counter(f.get("category", "?") for f in findings))


def comparison_counts(vs_zap: dict | None) -> dict[str, int]:
    vs_zap = vs_zap or {}
    return {
        "communs": len(vs_zap.get("common", [])),
        "agent_seul": len(vs_zap.get("agent_only", [])),
        "zap_seul": len(vs_zap.get("zap_only", [])),
    }


def llm_journal_summary(path: Path = JOURNAL_PATH) -> dict[str, int]:
    """Nombre d'appels au LLM et tokens consommés, d'après le journal JSONL."""
    try:
        calls = read_calls(path)
    except ValueError:
        calls = []
    return {
        "appels": len(calls),
        "erreurs": sum(1 for c in calls if c.status != "ok"),
        "tokens_entree": sum(c.input_tokens for c in calls),
        "tokens_sortie": sum(c.output_tokens for c in calls),
    }
