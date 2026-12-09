"""Contrat commun à tous les fournisseurs de LLM."""

from dataclasses import dataclass, fields
from typing import Any, Protocol


@dataclass(frozen=True)
class SamplingParams:
    """Paramètres de décodage. Tous optionnels : None = laisser Ollama
    utiliser sa valeur par défaut, pas une valeur inventée par ce projet.

    Les noms sont ceux des options Ollama (clé "options" de /api/chat) :
    to_options() est donc la SEULE traduction entre ce projet, le journal
    et la requête HTTP.
    """

    temperature: float | None = None
    top_k: int | None = None
    top_p: float | None = None
    min_p: float | None = None
    seed: int | None = None
    repeat_penalty: float | None = None
    presence_penalty: float | None = None
    frequency_penalty: float | None = None
    num_ctx: int | None = None  # taille du contexte (en tokens)
    stop: tuple[str, ...] | None = None  # séquences qui arrêtent la génération

    def to_options(self) -> dict[str, Any]:
        """Les seuls champs définis (non-None), prêts pour Ollama et le journal."""
        options: dict[str, Any] = {}
        for f in fields(self):
            value = getattr(self, f.name)
            if value is None:
                continue
            options[f.name] = list(value) if f.name == "stop" else value
        return options


GREEDY = SamplingParams(temperature=0.0, top_k=1)

# Profils nommés : points de départ réutilisables pour les expériences de la
# phase 8 (greedy vs échantillonnage). Ce sont des CHOIX du projet, pas les
# défauts d'Ollama ; chaque champ reste surchargeable (voir factory.py).
PROFILES: dict[str, SamplingParams] = {
    # Déterministe : toujours le token le plus probable.
    "greedy": GREEDY,
    # Compromis : un peu de variété, sans dérive.
    "balanced": SamplingParams(temperature=0.7, top_k=40, top_p=0.9),
    # Exploratoire : plus de diversité, répétitions pénalisées.
    "creative": SamplingParams(temperature=1.0, top_k=100, top_p=0.95, repeat_penalty=1.1),
}


def get_profile(name: str) -> SamplingParams:
    try:
        return PROFILES[name]
    except KeyError:
        raise ValueError(
            f"Profil de décodage inconnu : {name!r}. Choix : {', '.join(PROFILES)}"
        ) from None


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
        self, prompt: str, system: str = "", max_tokens: int = 1000,
        sampling: SamplingParams | None = None,
    ) -> LLMResponse: ...

    def complete_structured(
        self, prompt: str, schema: dict, tool_name: str,
        system: str = "", max_tokens: int = 1000,
        sampling: SamplingParams | None = None,
    ) -> StructuredResponse: ...