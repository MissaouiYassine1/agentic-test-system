"""Budget de l'agent : nombre d'étapes et coût estimé, bornés (règle 3 du
périmètre, docs/scope.md). Dès qu'une limite est atteinte, la boucle
s'arrête proprement.

Le coût n'est pas compté à part : il est recalculé à partir du journal
LLM (runs/llm/calls.jsonl), déjà rempli par LoggedLLM (phase 3.2). Avec
Ollama (modèle local), aucun prix n'est connu : l'estimation vaut 0.0,
ce qui reflète honnêtement l'absence de coût par appel d'un modèle local.
"""

from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from aitest.agent.config import AgentConfig
from aitest.llm.journal import JOURNAL_PATH, read_calls

load_dotenv()

# Table vide par défaut : un modèle local n'a pas de prix par token.
APPROX_PRICING_PER_MTOK: dict[str, dict[str, float]] = {}


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    prices = APPROX_PRICING_PER_MTOK.get(model)
    if prices is None:
        return 0.0
    return (input_tokens * prices["input"] + output_tokens * prices["output"]) / 1_000_000


def cost_so_far(run_id: str, journal_path: Path = JOURNAL_PATH) -> float:
    calls = [c for c in read_calls(journal_path) if c.run_id == run_id and c.status == "ok"]
    return sum(estimate_cost_usd(c.model, c.input_tokens, c.output_tokens) for c in calls)


class BudgetExceeded(Exception):
    """Levée quand une nouvelle étape dépasserait le budget autorisé."""


@dataclass
class Budget:
    max_steps: int
    max_cost_usd: float
    run_id: str
    steps_used: int = 0

    @classmethod
    def from_config(cls, config: AgentConfig, run_id: str) -> "Budget":
        return cls(max_steps=config.max_steps, max_cost_usd=config.max_cost_usd, run_id=run_id)

    @classmethod
    def from_env(cls, run_id: str) -> "Budget":
        # AgentConfig est la source unique de MAX_STEPS et MAX_COST_USD.
        return cls.from_config(AgentConfig.from_env(), run_id)

    def check_before_step(self) -> None:
        if self.steps_used >= self.max_steps:
            raise BudgetExceeded(f"Budget d'étapes épuisé ({self.max_steps})")
        spent = cost_so_far(self.run_id)
        if spent >= self.max_cost_usd:
            raise BudgetExceeded(f"Budget de coût épuisé (${spent:.4f} / ${self.max_cost_usd:.2f})")

    def record_step(self) -> None:
        self.steps_used += 1