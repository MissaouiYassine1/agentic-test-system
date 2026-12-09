"""Logique de l'interface graphique, SANS dépendance à Streamlit.

Pourquoi un module séparé : l'interface (app.py) est difficile à tester
automatiquement, alors que tout ce qu'elle décide -- quelles commandes
lancer, dans quel ordre, si les prérequis sont là, comment lire les
résultats -- peut l'être. Ici vit donc tout ce qui est testable ; app.py
ne fait que l'affichage.

Sécurité : l'interface ne lance QUE les commandes définies dans
build_steps() (listes d'arguments, jamais de chaîne passée à un shell).
Les seuls paramètres variables (mode ZAP, nombre de runs, réglages de
l'agent et du décodage : voir RunSettings) sont validés avant d'être
transmis, soit en arguments de commande, soit en variables d'environnement
du sous-processus.
"""

import json
import os
import shutil
import subprocess
import sys
from collections import Counter
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, fields
from pathlib import Path

import httpx
from dotenv import load_dotenv

from aitest.agent.config import AgentConfig
from aitest.agent.run_all import MODES
from aitest.llm.base import PROFILES
from aitest.llm.factory import override_sampling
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


# --- Réglages d'un run (phase 10.10) -----------------------------------------

# Réglage de l'interface -> variable d'environnement lue par le sous-processus.
# Les noms sont ceux de aitest.llm.factory (décodage) et de
# aitest.agent.config (agent) ; tests/test_ui_pipeline.py vérifie que cette
# table ne dérive pas de ces deux modules.
SAMPLING_ENV = {
    "temperature": "LLM_TEMPERATURE",
    "top_k": "LLM_TOP_K",
    "top_p": "LLM_TOP_P",
    "seed": "LLM_SEED",
}
AGENT_ENV = {
    "max_steps": "MAX_STEPS",
    "max_cost_usd": "MAX_COST_USD",
    "max_iterations": "AGENT_MAX_ITERATIONS",
    "patience": "AGENT_PATIENCE",
    "history_window": "AGENT_HISTORY_WINDOW",
    "observation_max_chars": "AGENT_OBSERVATION_MAX_CHARS",
    "max_retries": "AGENT_MAX_RETRIES",
    "retry_temperature_bump": "AGENT_RETRY_TEMP_BUMP",
}
# TOUTES les variables de décodage que le sous-processus lit. Dès que
# l'interface définit le décodage, elle les fixe toutes (vides sauf celles
# choisies) : load_dotenv() ne remplace jamais une variable déjà présente,
# donc une valeur vide protège le run contre un LLM_TEMPERATURE oublié dans
# le .env, qui fausserait silencieusement le profil choisi.
SAMPLING_ENV_VARS = (
    "LLM_PROFILE", "LLM_TEMPERATURE", "LLM_TOP_K", "LLM_TOP_P", "LLM_MIN_P", "LLM_SEED",
    "LLM_REPEAT_PENALTY", "LLM_PRESENCE_PENALTY", "LLM_FREQUENCY_PENALTY",
    "LLM_NUM_CTX", "LLM_STOP",
)


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


# champ -> (test de type, test de plage, description pour le message d'erreur)
_SAMPLING_RULES = {
    "temperature": (_is_number, lambda v: 0 <= v <= 2, "un nombre entre 0 et 2"),
    "top_k": (_is_int, lambda v: v >= 1, "un entier >= 1"),
    "top_p": (_is_number, lambda v: 0 < v <= 1, "un nombre dans ]0, 1]"),
    "seed": (_is_int, lambda v: v >= 0, "un entier >= 0"),
}


@dataclass(frozen=True)
class RunSettings:
    """Réglages choisis dans l'interface pour un run de l'agent.

    - mode : linear ou react (argument de run_all / run_n).
    - profile : profil de décodage nommé, ou None = décodage du .env.
    - sampling : surcharges de décodage (temperature, top_k, top_p, seed)
      posées par-dessus le profil. Un champ absent n'est pas envoyé à
      Ollama, qui garde alors sa propre valeur.
    - agent : surcharges de AgentConfig ; ce qui n'est pas cité vient du .env.

    Tout est validé à la construction : une valeur invalide lève une
    ValueError explicite, jamais un run lancé avec une valeur ignorée.
    """

    mode: str = "linear"
    profile: str | None = None
    sampling: dict[str, float | int] = field(default_factory=dict)
    agent: dict[str, float | int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.mode not in MODES:
            raise ValueError(f"Mode inconnu : {self.mode!r}. Choix : {', '.join(MODES)}")
        if self.profile is not None and self.profile not in PROFILES:
            raise ValueError(
                f"Profil de décodage inconnu : {self.profile!r}. Choix : {', '.join(PROFILES)}"
            )
        for name, value in self.sampling.items():
            if name not in _SAMPLING_RULES:
                raise ValueError(
                    f"Paramètre de décodage non réglable : {name!r}. "
                    f"Choix : {', '.join(_SAMPLING_RULES)}"
                )
            is_type, in_range, expected = _SAMPLING_RULES[name]
            if not (is_type(value) and in_range(value)):
                raise ValueError(f"{name} doit être {expected} (reçu {value!r})")
        agent_types = {f.name: f.type for f in fields(AgentConfig)}
        for name, value in self.agent.items():
            if name not in AGENT_ENV:
                raise ValueError(
                    f"Paramètre d'agent non réglable : {name!r}. Choix : {', '.join(AGENT_ENV)}"
                )
            is_type = _is_int if agent_types[name] is int else _is_number
            if not is_type(value):
                raise ValueError(
                    f"{name} doit être de type {agent_types[name].__name__} (reçu {value!r})"
                )
        AgentConfig(**self.agent)  # les règles de plage vivent dans AgentConfig, pas ici

    def env(self) -> dict[str, str]:
        """Variables d'environnement à ajouter au sous-processus ({} = rien à changer)."""
        env: dict[str, str] = {}
        if self.profile or self.sampling:
            env.update({var: "" for var in SAMPLING_ENV_VARS})
            if self.profile:
                env["LLM_PROFILE"] = self.profile
            for name, value in self.sampling.items():
                env[SAMPLING_ENV[name]] = str(value)
        for name, value in self.agent.items():
            env[AGENT_ENV[name]] = str(value)
        return env

    def effective_sampling(self) -> dict | None:
        """Ce qui sera réellement envoyé à Ollama (options), ou None quand le
        décodage vient du .env (inconnu d'ici : il est lu par le sous-processus)."""
        if not (self.profile or self.sampling):
            return None
        params = override_sampling(profile=self.profile, **self.sampling)
        return params.to_options() if params else {}

    def describe(self) -> str:
        parts = [f"mode={self.mode}"]
        if self.profile:
            parts.append(f"profil={self.profile}")
        parts += [f"{name}={value}" for name, value in self.sampling.items()]
        parts += [f"{name}={value}" for name, value in self.agent.items()]
        return ", ".join(parts)


def base_agent_config() -> AgentConfig:
    """Configuration de l'agent avant surcharge par l'interface : le .env s'il
    est valide, sinon les défauts (l'erreur du .env sera de toute façon levée
    par le run lui-même, avec un message précis)."""
    try:
        return AgentConfig.from_env()
    except ValueError:
        return AgentConfig()


def agent_overrides(values: Mapping[str, float | int], base: AgentConfig) -> dict[str, float | int]:
    """Ne garde que les valeurs différentes de la base : le reste continue de
    venir du .env, et la commande affichée ne liste que ce qui a changé."""
    return {name: value for name, value in values.items() if value != getattr(base, name)}


@dataclass(frozen=True)
class Step:
    key: str
    label: str
    description: str
    commands: tuple[tuple[str, ...], ...]
    needs: tuple[str, ...] = ()       # parmi : docker, ollama, target
    wait_for_target: bool = False     # attendre que la cible réponde après la commande
    env: tuple[tuple[str, str], ...] = ()  # variables ajoutées à l'environnement des commandes


def build_steps(
    zap_mode: str = "full", repro_runs: int = 3, settings: RunSettings | None = None,
) -> dict[str, Step]:
    if zap_mode not in ZAP_MODES:
        raise ValueError(f"Mode ZAP inconnu : {zap_mode!r}. Choix : {', '.join(ZAP_MODES)}")
    if not isinstance(repro_runs, int) or not 1 <= repro_runs <= 10:
        raise ValueError("Le nombre de runs de reproductibilité doit être un entier de 1 à 10.")

    settings = settings or RunSettings()
    agent_env = tuple(sorted(settings.env().items()))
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
            "agent", f"Lancer l'agent IA (mode {settings.mode})",
            "Remet la cible à zéro, puis le LLM génère les attaques, elles sont exécutées et "
            "jugées. Les résultats sont exportés. Mode, décodage et paramètres de l'agent : "
            "voir « Réglages de l'agent » dans la barre latérale.",
            (mod("aitest.agent.run_all", settings.mode),),
            needs=("docker", "ollama"),
            env=agent_env,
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
            (mod("aitest.agent.run_n", str(repro_runs), settings.mode),),
            needs=("docker", "ollama"),
            env=agent_env,
        ),
    ]
    return {s.key: s for s in steps}


# Ordre de la démonstration complète (la reproductibilité reste à part : trop longue).
DEMO_SEQUENCE = ("target_up", "ground_truth", "zap", "agent", "evaluate")


def display_command(cmd: tuple[str, ...] | list[str]) -> str:
    """Commande lisible : l'interpréteur Python complet devient simplement 'python'."""
    parts = ["python" if part == sys.executable else part for part in cmd]
    return " ".join(parts)


def display_env(env: Mapping[str, str] | tuple[tuple[str, str], ...]) -> str:
    """Variables ajoutées à la commande, sans celles laissées vides à dessein
    (elles ne servent qu'à neutraliser le .env)."""
    items = env.items() if isinstance(env, Mapping) else env
    return " ".join(f"{name}={value}" for name, value in items if value)


class CommandRun:
    """Exécute une commande et en diffuse la sortie ligne par ligne.

    Usage : run = CommandRun(cmd, env) ; for line in run.lines(): ... ; run.returncode
    (returncode vaut None tant que la sortie n'est pas entièrement lue).
    `env` : variables ajoutées à l'environnement hérité (jamais passées à un shell).
    """

    def __init__(
        self, cmd: tuple[str, ...] | list[str], env: Mapping[str, str] | None = None,
    ) -> None:
        self.cmd = list(cmd)
        self.extra_env = dict(env or {})
        self.returncode: int | None = None

    def lines(self) -> Iterator[str]:
        env = {
            **os.environ, **self.extra_env,
            "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8",
        }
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
    run_config: dict | None = None  # comment le run de l'agent a été produit (phase 10.11)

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
        run_config=_load_json(data_dir / "agent" / f"{run_id}_config.json"),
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
