"""Construit le LLM Ollama, déjà enveloppé par le journal.

Un seul fournisseur : Ollama (local). Pas de fournisseur cloud, pas de
clé d'API à protéger — c'est un choix de projet assumé, pas une
limitation technique de l'architecture (voir aitest.llm.base.LLMProvider :
rien n'empêcherait d'en ajouter un autre plus tard de la même façon).
"""

import os

from dotenv import load_dotenv

from aitest.llm.base import SamplingParams
from aitest.llm.logged import LoggedLLM
from aitest.llm.ollama_provider import OllamaProvider

load_dotenv()


def override_sampling(
    temperature: float | None = None,
    top_k: int | None = None,
    top_p: float | None = None,
    seed: int | None = None,
    repeat_penalty: float | None = None,
) -> SamplingParams | None:
    """Construction de SamplingParams depuis des valeurs UI/arguments,
    en ignorant les env vars. Renvoie None si toutes les valeurs sont None."""
    params = SamplingParams(
        temperature=temperature,
        top_k=top_k,
        top_p=top_p,
        seed=seed,
        repeat_penalty=repeat_penalty,
    )
    # Vérifier si au moins un paramètre est défini (non-None)
    defined_fields = ["temperature", "top_k", "top_p", "seed", "repeat_penalty"]
    if all(getattr(params, f) is None for f in defined_fields):
        return None
    return params


def _sampling_from_env() -> SamplingParams | None:
    def _maybe(val: str | None) -> float | int | None:
        if val is None or val.strip() == "":
            return None
        try:
            return float(val) if "." in val else int(val)
        except ValueError:
            return None

    params = SamplingParams(
        temperature=_maybe(os.getenv("LLM_TEMPERATURE")),
        top_k=_maybe(os.getenv("LLM_TOP_K")),
        top_p=_maybe(os.getenv("LLM_TOP_P")),
        seed=_maybe(os.getenv("LLM_SEED")),
    )
    # Si tous les champs sont None, renvoyer None pour garder le comportement
    # par défaut (aucun paramètre de décodage envoyé à Ollama).
    if all(getattr(params, f) is None for f in ["temperature", "top_k", "top_p", "seed"]):
        return None
    return params


def create_llm(run_id: str = "dev", override_sampling: SamplingParams | None = None) -> LoggedLLM:
    model = os.getenv("LLM_MODEL", "")
    if not model:
        raise ValueError("LLM_MODEL doit être défini dans .env")

    base_url = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    provider = OllamaProvider(model=model, base_url=base_url)
    # Si un override de sampling est fourni (via l'UI), on l'utilise à la place
    # des paramètres lus dans les env vars. Le résultat devient le décodage
    # PAR DÉFAUT du LLM : LoggedLLM le transmet à Ollama et le journalise.
    if override_sampling is not None:
        sampling = override_sampling
    else:
        # Lire depuis les env vars (comportement précédent)
        sampling = _sampling_from_env()
    return LoggedLLM(provider, run_id=run_id, sampling=sampling)