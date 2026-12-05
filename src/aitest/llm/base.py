"""Contrat commun à tous les fournisseurs de LLM."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class LLMResponse:
    text: str
    input_tokens: int
    output_tokens: int


class LLMProvider(Protocol):
    name: str
    model: str

    def complete(
        self, prompt: str, system: str = "", max_tokens: int = 1000
    ) -> LLMResponse: ...