"""Contrat commun à tous les fournisseurs de LLM."""

from dataclasses import dataclass
from typing import Protocol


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
        self, prompt: str, system: str = "", max_tokens: int = 1000
    ) -> LLMResponse: ...

    def complete_structured(
        self, prompt: str, schema: dict, tool_name: str,
        system: str = "", max_tokens: int = 1000,
    ) -> StructuredResponse: ...