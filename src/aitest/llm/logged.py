"""Décorateur : journalise tout appel à un LLMProvider, quel que soit le fournisseur."""

import time
from pathlib import Path

from aitest.llm.base import LLMProvider, LLMResponse, SamplingParams, StructuredResponse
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
        self, prompt: str, system: str = "", max_tokens: int = 1000,
        sampling: SamplingParams | None = None,
    ) -> LLMResponse:
        start = time.monotonic()
        try:
            # Ne passer sampling au provider que s'il n'est pas None ;
            # ainsi les faux providers de test qui n'acceptent pas ce
            # paramètre ne cassent pas.
            provider_kwargs = {}
            if sampling is not None:
                provider_kwargs["sampling"] = sampling
            response = self._provider.complete(prompt, system, max_tokens, **provider_kwargs)
        except Exception as exc:
            self._record(prompt, system, start, status="error",
                         error=f"{type(exc).__name__}: {exc}"[:500],
                         sampling=sampling)
            raise
        self._record(prompt, system, start, text=response.text,
                     input_tokens=response.input_tokens,
                     output_tokens=response.output_tokens,
                     sampling=sampling)
        return response

    def complete_structured(
        self, prompt: str, schema: dict, tool_name: str,
        system: str = "", max_tokens: int = 1000,
        sampling: SamplingParams | None = None,
    ) -> StructuredResponse:
        start = time.monotonic()
        try:
            # Ne passer sampling au provider que s'il n'est pas None ;
            # ainsi les faux providers de test qui n'acceptent pas ce
            # paramètre ne cassent pas.
            provider_kwargs = {}
            if sampling is not None:
                provider_kwargs["sampling"] = sampling
            response = self._provider.complete_structured(
                prompt, schema, tool_name, system, max_tokens, **provider_kwargs
            )
        except Exception as exc:
            self._record(prompt, system, start, status="error",
                         error=f"{type(exc).__name__}: {exc}"[:500],
                         sampling=sampling)
            raise
        self._record(prompt, system, start, text=response.raw_json,
                     input_tokens=response.input_tokens,
                     output_tokens=response.output_tokens,
                     sampling=sampling)
        return response

    def _record(
        self, prompt: str, system: str, start: float,
        text: str = "", input_tokens: int = 0, output_tokens: int = 0,
        status: str = "ok", error: str = "",
        sampling: SamplingParams | None = None,
    ) -> None:
        # Extraire les paramètres effectivement utilisés (non-None) pour le journal.
        # Les anciens journaux n'auront pas ce champ ; sampling aura une valeur
        # par défaut {} pour compatibilité lecture ascendante via read_calls().
        sampling_used = {}
        if sampling is not None:
            sampling_used = {
                k: v for k, v in {
                    "temperature": sampling.temperature,
                    "top_k": sampling.top_k,
                    "top_p": sampling.top_p,
                    "min_p": sampling.min_p,
                    "seed": sampling.seed,
                    "repeat_penalty": sampling.repeat_penalty,
                }.items() if v is not None
            }
        append_call(
            LLMCall(
                timestamp=utc_now(), run_id=self._run_id, provider=self.name,
                model=self.model, system=system, prompt=prompt, response=text,
                input_tokens=input_tokens, output_tokens=output_tokens,
                latency_s=round(time.monotonic() - start, 3),
                status=status, error=error,
                sampling=sampling_used,
            ),
            self._journal_path,
        )