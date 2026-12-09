"""Génère une sortie structurée validée, avec un nombre de réessais limité."""

from dataclasses import replace

from pydantic import BaseModel, ValidationError

from aitest.llm.base import SamplingParams
from aitest.llm.logged import LoggedLLM

# Plafond de la température lors des réessais : au-delà, la sortie dérive
# et a moins de chances de respecter le schéma.
MAX_RETRY_TEMPERATURE = 1.2

RETRY_TEMPLATE = """\
Ta réponse précédente ne respecte pas le schéma attendu. Erreur de
validation :
{error}

Corrige et renvoie un résultat complet et valide."""


class StructuredGenerationError(Exception):
    """Levée quand aucun essai, parmi max_retries, n'a produit une sortie valide."""

    def __init__(self, attempts: int, last_error: str) -> None:
        self.attempts = attempts
        self.last_error = last_error
        super().__init__(f"Échec après {attempts} essai(s) : {last_error}")


def bump_sampling(
    base: SamplingParams | None, bump: float, attempt: int
) -> SamplingParams | None:
    """Paramètres de décodage de l'essai n° `attempt` (1 = premier essai).

    En greedy (température 0, top_k=1), réessayer redonne exactement la même
    sortie invalide : chaque réessai augmente donc la température de `bump`
    (plafonnée), et lève top_k=1 qui, sinon, garderait le décodage greedy
    quelle que soit la température. Sans température définie (défaut d'Ollama,
    inconnu ici), il n'y a rien à augmenter : base est renvoyé tel quel.
    """
    if bump <= 0 or attempt <= 1 or base is None or base.temperature is None:
        return base
    raised = min(base.temperature + bump * (attempt - 1), MAX_RETRY_TEMPERATURE)
    return replace(
        base,
        temperature=max(base.temperature, raised),
        top_k=None if base.top_k == 1 else base.top_k,
    )


def generate_validated(
    llm: LoggedLLM,
    model_cls: type[BaseModel],
    prompt: str,
    system: str,
    tool_name: str,
    max_retries: int = 2,
    sampling: SamplingParams | None = None,
    retry_temperature_bump: float = 0.0,
) -> BaseModel:
    """Appelle le LLM et valide la sortie, en renvoyant l'erreur au modèle
    jusqu'à max_retries fois.

    `sampling` (sinon le décodage par défaut du LLM) est le point de départ ;
    avec retry_temperature_bump > 0, chaque réessai augmente la température
    (voir bump_sampling). La valeur par défaut 0.0 garde le comportement
    historique : tous les essais utilisent le même décodage."""
    schema = model_cls.model_json_schema()
    current_prompt = prompt
    last_error = ""
    base_sampling = sampling if sampling is not None else getattr(llm, "sampling", None)

    for attempt in range(1, max_retries + 2):
        # sampling n'est transmis que s'il est défini : un LLM sans décodage
        # configuré garde son comportement par défaut.
        kwargs = {}
        attempt_sampling = bump_sampling(base_sampling, retry_temperature_bump, attempt)
        if attempt_sampling is not None:
            kwargs["sampling"] = attempt_sampling
        response = llm.complete_structured(
            prompt=current_prompt, system=system, schema=schema, tool_name=tool_name,
            **kwargs,
        )
        try:
            return model_cls.model_validate_json(response.raw_json)
        except ValidationError as exc:
            last_error = str(exc)
            current_prompt = f"{prompt}\n\n{RETRY_TEMPLATE.format(error=last_error)}"

    raise StructuredGenerationError(attempt, last_error)