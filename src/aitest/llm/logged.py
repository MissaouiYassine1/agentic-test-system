"""Décorateur : journalise tout appel à un LLMProvider, quel que soit le fournisseur."""

import time
from pathlib import Path

from aitest.llm.base import LLMProvider, LLMResponse, StructuredResponse
from aitest.llm.journal import JOURNAL_PATH, LLMCall, append_call, utc_now


class LoggedLLM:
    def __init__(
        self,
        provider: LLMProvider,
        run_id: str,
        journal_path: Path = JOURNAL_PATH,
    ) -> None:
        self._provider = provider
        self._run_id = run_id
        self._journal_path = journal_path

    @property
    def name(self) -> str:
        return self._provider.name

    @property
    def model(self) -> str:
        return self._provider.model

    def complete(
        self, prompt: str, system: str = "", max_tokens: int = 1000
    ) -> LLMResponse:
        start = time.monotonic()
        try:
            response = self._provider.complete(prompt, system, max_tokens)
        except Exception as exc:
            self._record(prompt, system, start, status="error",
                         error=f"{type(exc).__name__}: {exc}"[:500])
            raise
        self._record(prompt, system, start, text=response.text,
                     input_tokens=response.input_tokens,
                     output_tokens=response.output_tokens)
        return response

    def complete_structured(
        self, prompt: str, schema: dict, tool_name: str,
        system: str = "", max_tokens: int = 1000,
    ) -> StructuredResponse:
        start = time.monotonic()
        try:
            response = self._provider.complete_structured(
                prompt, schema, tool_name, system, max_tokens
            )
        except Exception as exc:
            self._record(prompt, system, start, status="error",
                         error=f"{type(exc).__name__}: {exc}"[:500])
            raise
        self._record(prompt, system, start, text=response.raw_json,
                     input_tokens=response.input_tokens,
                     output_tokens=response.output_tokens)
        return response

    def _record(
        self, prompt: str, system: str, start: float,
        text: str = "", input_tokens: int = 0, output_tokens: int = 0,
        status: str = "ok", error: str = "",
    ) -> None:
        append_call(
            LLMCall(
                timestamp=utc_now(), run_id=self._run_id, provider=self.name,
                model=self.model, system=system, prompt=prompt, response=text,
                input_tokens=input_tokens, output_tokens=output_tokens,
                latency_s=round(time.monotonic() - start, 3),
                status=status, error=error,
            ),
            self._journal_path,
        )