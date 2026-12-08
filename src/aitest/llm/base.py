"""Contrat commun à tous les fournisseurs de LLM."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class SamplingParams:
    """Paramètres de décodage. Tous optionnels : None = laisser Ollama
    utiliser sa valeur par défaut (voir tableau de la section 2 du guide de
    phase 9.5), pas une valeur inventée par ce projet."""
    temperature: float | None = None
    top_k: int | None = None
    top_p: float | None = None
    min_p: float | None = None
    seed: int | None = None
    repeat_penalty: float | None = None


GREEDY = SamplingParams(temperature=0.0, top_k=1)


@dataclass(frozen=True)
class LLMResponse:
    text: str
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class StructuredResponse:
    raw_json: str
    input_tokens: int
    output_tokens: int


class LLMProvider(Protocol):
    name: str
    model: str

    def complete(
        self, prompt: str, system: str = "", max_tokens: int = 1000,
        sampling: SamplingParams | None = None,
    ) -> LLMResponse: ...

    def complete_structured(
        self, prompt: str, schema: dict, tool_name: str,
        system: str = "", max_tokens: int = 1000,
        sampling: SamplingParams | None = None,
    ) -> StructuredResponse: ...