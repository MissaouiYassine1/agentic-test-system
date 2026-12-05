"""Test de fumée minimal d'Ollama, SANS passer par notre abstraction
LLMProvider : juste confirmer qu'Ollama répond, avant de construire
quoi que ce soit dessus.

Usage :  python -m aitest.llm.ollama_hello
"""

import os
import sys

import httpx
from dotenv import load_dotenv

load_dotenv()

OLLAMA_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
MODEL = os.getenv("LLM_MODEL", "llama3.1:8b")


def main() -> int:
    response = httpx.post(
        f"{OLLAMA_URL}/api/chat",
        json={
            "model": MODEL,
            "messages": [{"role": "user", "content": "Réponds uniquement par le mot : OK"}],
            "stream": False,
        },
        timeout=120,  # un modèle local peut être lent au premier appel (chargement en mémoire)
    )
    response.raise_for_status()
    data = response.json()
    print(data["message"]["content"])
    print(f"tokens : {data.get('prompt_eval_count', '?')} entrée, {data.get('eval_count', '?')} sortie")
    return 0


if __name__ == "__main__":
    sys.exit(main())