"""Décorateur : journalise tout appel à un LLMProvider, quel que soit le fournisseur.

Il porte aussi les paramètres de décodage PAR DÉFAUT du run : un appel qui
fournit son propre `sampling` l'emporte, sinon le défaut du décorateur
s'applique. C'est ce défaut qui relie la configuration (variables d'environnement
ou réglage de l'interface) à la requête réellement envoyée au fournisseur.
"""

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
        sampling: SamplingParams | None = None,
    ) -> None:
        self._provider = provider
        self._run_id = run_id
        self._journal_path = journal_path
        self._sampling = sampling

    @property
    def name(self) -> str:
        return self._provider.name

    @property
    def model(self) -> str:
        return self._provider.model

    @property
    def sampling(self) -> SamplingParams | None:
        """Paramètres de décodage par défaut de ce LLM (None = défauts d'Ollama)."""
        return self._sampling

    def _resolve(self, sampling: SamplingParams | None) -> SamplingParams | None:
        return sampling if sampling is not None else self._sampling

    def complete(
        self, prompt: str, system: str = "", max_tokens: int = 1000,
        sampling: SamplingParams | None = None,
    ) -> LLMResponse:
        sampling = self._resolve(sampling)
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
        sampling = self._resolve(sampling)
        start = time.monotonic()
        try:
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
        # Seuls les paramètres effectivement envoyés (non-None) sont journalisés.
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