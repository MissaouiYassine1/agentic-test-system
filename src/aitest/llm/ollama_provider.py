"""Fournisseur local Ollama (modèle exécuté sur votre machine).

Ne propose pour l'instant que complete() (texte libre) : la génération
structurée (complete_structured, nécessaire à partir de la phase 4) sera
ajoutée séparément, via le mode JSON natif d'Ollama (format="json")
plutôt qu'en imitant le mécanisme d'outils forcés d'Anthropic -- la
fiabilité du "tool calling" chez les modèles locaux est inconsistante
selon le modèle et la version d'Ollama (JSON parfois renvoyé en texte
brut plutôt que dans une structure dédiée).
"""

import httpx

from aitest.llm.base import LLMResponse


class OllamaProvider:
    name = "ollama"

    def __init__(self, model: str, base_url: str | None = None) -> None:
        self.model = model
        self._base_url = base_url or "http://127.0.0.1:11434"

    def complete(
        self, prompt: str, system: str = "", max_tokens: int = 1000
    ) -> LLMResponse:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        response = httpx.post(
            f"{self._base_url}/api/chat",
            json={
                "model": self.model,
                "messages": messages,
                "stream": False,
                "options": {"num_predict": max_tokens},
            },
            timeout=120,
        )
        response.raise_for_status()
        data = response.json()
        return LLMResponse(
            text=data["message"]["content"],
            input_tokens=data.get("prompt_eval_count", 0),
            output_tokens=data.get("eval_count", 0),
        )