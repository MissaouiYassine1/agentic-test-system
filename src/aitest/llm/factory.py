"""Construit le LLM Ollama, déjà enveloppé par le journal.

Un seul fournisseur : Ollama (local). Pas de fournisseur cloud, pas de
clé d'API à protéger — c'est un choix de projet assumé, pas une
limitation technique de l'architecture (voir aitest.llm.base.LLMProvider :
rien n'empêcherait d'en ajouter un autre plus tard de la même façon).
"""

import os

from dotenv import load_dotenv

from aitest.llm.logged import LoggedLLM
from aitest.llm.ollama_provider import OllamaProvider

load_dotenv()


def create_llm(run_id: str = "dev") -> LoggedLLM:
    model = os.getenv("LLM_MODEL", "")
    if not model:
        raise ValueError("LLM_MODEL doit être défini dans .env")

    base_url = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    provider = OllamaProvider(model=model, base_url=base_url)
    return LoggedLLM(provider, run_id=run_id)