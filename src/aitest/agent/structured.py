"""Génère une sortie structurée validée, avec un nombre de réessais limité."""

from pydantic import BaseModel, ValidationError

from aitest.llm.logged import LoggedLLM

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


def generate_validated(
    llm: LoggedLLM,
    model_cls: type[BaseModel],
    prompt: str,
    system: str,
    tool_name: str,
    max_retries: int = 2,
) -> BaseModel:
    """Appelle le LLM et valide la sortie, en renvoyant l'erreur au modèle
    jusqu'à max_retries fois."""
    schema = model_cls.model_json_schema()
    current_prompt = prompt
    last_error = ""

    for attempt in range(1, max_retries + 2):
        response = llm.complete_structured(
            prompt=current_prompt, system=system, schema=schema, tool_name=tool_name,
        )
        try:
            return model_cls.model_validate_json(response.raw_json)
        except ValidationError as exc:
            last_error = str(exc)
            current_prompt = f"{prompt}\n\n{RETRY_TEMPLATE.format(error=last_error)}"

    raise StructuredGenerationError(attempt, last_error)