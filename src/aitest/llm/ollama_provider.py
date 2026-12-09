"""Fournisseur local Ollama (modèle exécuté sur votre machine).

complete_structured utilise le mode JSON Schema natif d'Ollama (le
paramètre "format" reçoit le schéma directement) : le serveur contraint
le décodage token par token pour qu'il respecte le schéma -- une
technique plus robuste que le "tool calling" (peu fiable selon le modèle
et la version d'Ollama, voir la note de la phase 3.3). tool_name est
ignoré : Ollama n'a pas de notion d'outil nommé, mais le paramètre est
conservé pour respecter le contrat LLMProvider commun à tous les
fournisseurs.

Les paramètres de décodage (température, top-k, top-p, num_ctx, stop, etc.)
sont transmis via la clé "options" du payload JSON envoyé à /api/chat,
exactement comme num_predict ; SamplingParams.to_options() fait la traduction.
"""
from typing import Any

import httpx

from aitest.llm.base import LLMResponse, SamplingParams, StructuredResponse


class OllamaProvider:
    name = "ollama"

    def __init__(self, model: str, base_url: str | None = None) -> None:
        self.model = model
        self._base_url = base_url or "http://127.0.0.1:11434"

    def complete(
        self, prompt: str, system: str = "", max_tokens: int = 1000,
        sampling: SamplingParams | None = None,
    ) -> LLMResponse:
        response = self._post(prompt, system, max_tokens, sampling=sampling)
        data = response.json()
        return LLMResponse(
            text=data["message"]["content"],
            input_tokens=data.get("prompt_eval_count", 0),
            output_tokens=data.get("eval_count", 0),
        )

    def complete_structured(
        self, prompt: str, schema: dict, tool_name: str,
        system: str = "", max_tokens: int = 1000,
        sampling: SamplingParams | None = None,
    ) -> StructuredResponse:
        response = self._post(prompt, system, max_tokens, format_schema=schema, sampling=sampling)
        data = response.json()
        return StructuredResponse(
            raw_json=data["message"]["content"],
            input_tokens=data.get("prompt_eval_count", 0),
            output_tokens=data.get("eval_count", 0),
        )

    def _post(
        self, prompt: str, system: str, max_tokens: int, format_schema: dict | None = None,
        sampling: SamplingParams | None = None,
    ) -> httpx.Response:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        # Construire le dict "options" : seuls les champs définis (non-None)
        # sont envoyés, de sorte que sampling=None ne modifie rien (non-régression).
        options: dict[str, Any] = {"num_predict": max_tokens}
        if sampling is not None:
            options.update(sampling.to_options())

        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": options,
        }
        if format_schema is not None:
            payload["format"] = format_schema

        response = httpx.post(f"{self._base_url}/api/chat", json=payload, timeout=120)
        response.raise_for_status()
        return response