"""Construit le LLM Ollama, déjà enveloppé par le journal.

Un seul fournisseur : Ollama (local). Pas de fournisseur cloud, pas de
clé d'API à protéger — c'est un choix de projet assumé, pas une
limitation technique de l'architecture (voir aitest.llm.base.LLMProvider :
rien n'empêcherait d'en ajouter un autre plus tard de la même façon).

Décodage : on part d'un profil nommé (LLM_PROFILE : greedy, balanced,
creative) ou de rien (défauts d'Ollama), puis chaque variable LLM_*
surcharge UN champ du profil.
"""

import os
from dataclasses import replace

from dotenv import load_dotenv

from aitest.llm.base import SamplingParams, get_profile
from aitest.llm.logged import LoggedLLM
from aitest.llm.ollama_provider import OllamaProvider

load_dotenv()

# Variable d'environnement -> (champ de SamplingParams, conversion).
_ENV_FIELDS: dict[str, tuple[str, type]] = {
    "LLM_TEMPERATURE": ("temperature", float),
    "LLM_TOP_K": ("top_k", int),
    "LLM_TOP_P": ("top_p", float),
    "LLM_MIN_P": ("min_p", float),
    "LLM_SEED": ("seed", int),
    "LLM_REPEAT_PENALTY": ("repeat_penalty", float),
    "LLM_PRESENCE_PENALTY": ("presence_penalty", float),
    "LLM_FREQUENCY_PENALTY": ("frequency_penalty", float),
    "LLM_NUM_CTX": ("num_ctx", int),
}


def _or_none(params: SamplingParams) -> SamplingParams | None:
    """None si aucun champ n'est défini : aucun paramètre n'est alors envoyé."""
    return params if params.to_options() else None


def override_sampling(
    temperature: float | None = None,
    top_k: int | None = None,
    top_p: float | None = None,
    seed: int | None = None,
    repeat_penalty: float | None = None,
    *,
    min_p: float | None = None,
    presence_penalty: float | None = None,
    frequency_penalty: float | None = None,
    num_ctx: int | None = None,
    stop: tuple[str, ...] | None = None,
    profile: str | None = None,
) -> SamplingParams | None:
    """SamplingParams construit depuis des valeurs UI/arguments, en ignorant
    les variables d'environnement. Un profil donne la base ; les valeurs
    non-None la surchargent. Renvoie None si rien n'est défini."""
    base = get_profile(profile) if profile else SamplingParams()
    given = {
        "temperature": temperature, "top_k": top_k, "top_p": top_p, "seed": seed,
        "repeat_penalty": repeat_penalty, "min_p": min_p,
        "presence_penalty": presence_penalty, "frequency_penalty": frequency_penalty,
        "num_ctx": num_ctx, "stop": stop,
    }
    return _or_none(replace(base, **{k: v for k, v in given.items() if v is not None}))


def _sampling_from_env() -> SamplingParams | None:
    profile = os.getenv("LLM_PROFILE", "").strip()
    params = get_profile(profile) if profile else SamplingParams()

    overrides: dict[str, object] = {}
    for var, (field, convert) in _ENV_FIELDS.items():
        raw = os.getenv(var, "").strip()
        if not raw:
            continue
        try:
            overrides[field] = convert(raw)
        except ValueError:
            raise ValueError(
                f"{var}={raw!r} n'est pas valide (attendu : {convert.__name__})"
            ) from None

    # LLM_STOP : séquences séparées par "|" (ex. "###|FIN").
    stop_raw = os.getenv("LLM_STOP", "").strip()
    if stop_raw:
        overrides["stop"] = tuple(s for s in stop_raw.split("|") if s)

    return _or_none(replace(params, **overrides))


def create_llm(run_id: str = "dev", override_sampling: SamplingParams | None = None) -> LoggedLLM:
    model = os.getenv("LLM_MODEL", "")
    if not model:
        raise ValueError("LLM_MODEL doit être défini dans .env")

    base_url = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    provider = OllamaProvider(model=model, base_url=base_url)
    # Si un override de sampling est fourni (via l'UI), on l'utilise à la place
    # des paramètres lus dans les variables d'environnement. Le résultat devient
    # le décodage PAR DÉFAUT du LLM : LoggedLLM le transmet à Ollama et le journalise.
    sampling = override_sampling if override_sampling is not None else _sampling_from_env()
    return LoggedLLM(provider, run_id=run_id, sampling=sampling)