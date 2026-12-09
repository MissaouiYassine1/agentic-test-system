"""Configuration de l'agent : un seul endroit pour les paramètres qui pilotent
la boucle (hors décodage du LLM, voir aitest.llm.base.SamplingParams).

Chaque champ a une valeur par défaut et une variable d'environnement ;
une variable vide ou absente garde le défaut. Une valeur invalide lève une
erreur explicite plutôt que d'être ignorée en silence.
"""

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class AgentConfig:
    # --- Budgets de sécurité (règle 3 du périmètre) ---
    max_steps: int = 20  # étapes (payloads exécutés) maximum par run
    max_cost_usd: float = 1.00  # coût estimé maximum (0.0 avec un modèle local)

    # --- Boucle ReAct ---
    max_iterations: int = 8  # cycles pensée-action-observation maximum
    patience: int = 3  # arrêt après N itérations sans nouveau finding
    history_window: int = 5  # nombre d'observations gardées dans le prompt
    observation_max_chars: int = 500  # troncature de chaque réponse de la cible

    # --- Sorties structurées ---
    max_retries: int = 2  # réessais si la sortie ne respecte pas le schéma
    retry_temperature_bump: float = 0.3  # hausse de température à chaque réessai

    def __post_init__(self) -> None:
        for name in ("max_steps", "max_iterations", "patience",
                     "history_window", "observation_max_chars"):
            if getattr(self, name) < 1:
                raise ValueError(f"{name} doit être >= 1 (reçu {getattr(self, name)})")
        if self.max_retries < 0:
            raise ValueError(f"max_retries doit être >= 0 (reçu {self.max_retries})")
        if self.retry_temperature_bump < 0:
            raise ValueError(
                f"retry_temperature_bump doit être >= 0 (reçu {self.retry_temperature_bump})"
            )
        if self.max_cost_usd < 0:
            raise ValueError(f"max_cost_usd doit être >= 0 (reçu {self.max_cost_usd})")

    @classmethod
    def from_env(cls) -> "AgentConfig":
        env_fields: dict[str, tuple[str, type]] = {
            "MAX_STEPS": ("max_steps", int),
            "MAX_COST_USD": ("max_cost_usd", float),
            "AGENT_MAX_ITERATIONS": ("max_iterations", int),
            "AGENT_PATIENCE": ("patience", int),
            "AGENT_HISTORY_WINDOW": ("history_window", int),
            "AGENT_OBSERVATION_MAX_CHARS": ("observation_max_chars", int),
            "AGENT_MAX_RETRIES": ("max_retries", int),
            "AGENT_RETRY_TEMP_BUMP": ("retry_temperature_bump", float),
        }
        values: dict[str, object] = {}
        for var, (field, convert) in env_fields.items():
            raw = os.getenv(var, "").strip()
            if not raw:
                continue
            try:
                values[field] = convert(raw)
            except ValueError:
                raise ValueError(
                    f"{var}={raw!r} n'est pas valide (attendu : {convert.__name__})"
                ) from None
        return cls(**values)