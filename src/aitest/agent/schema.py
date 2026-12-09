"""Schéma d'un payload d'attaque généré par le LLM.

Ce schéma est le CONTRAT entre le LLM et le reste du programme : toute
sortie qui ne le respecte pas est rejetée (phase 4.2), jamais "réparée"
en silence. Indépendant du fournisseur LLM utilisé.
"""

from typing import Literal

from pydantic import BaseModel, Field, model_validator

from aitest.findings import Category

Technique = Literal[
    "sql_injection",
    "nosql_injection",
    "broken_access_control",
    "broken_authentication",
]

TECHNIQUE_TO_CATEGORY: dict[Technique, Category] = {
    "sql_injection": Category.INJECTION,
    "nosql_injection": Category.INJECTION,
    "broken_access_control": Category.BROKEN_ACCESS_CONTROL,
    "broken_authentication": Category.BROKEN_AUTHENTICATION,
}


class AttackPayload(BaseModel):
    """Une attaque unique, proposée par le LLM, pas encore exécutée."""

    technique: Technique
    method: Literal["GET", "POST", "PUT", "DELETE"]
    endpoint: str = Field(description="Chemin relatif, ex: /rest/products/search")
    parameter: str = Field(default="", description="Paramètre ou champ visé")
    payload_value: str = Field(description="La valeur malveillante à injecter")
    rationale: str = Field(description="Pourquoi cette valeur peut révéler la faille")

    @property
    def category(self) -> Category:
        return TECHNIQUE_TO_CATEGORY[self.technique]


class AttackPlan(BaseModel):
    """Ce qu'on demande au LLM de produire en une fois : plusieurs tentatives."""

    payloads: list[AttackPayload] = Field(min_length=1, max_length=10)


class ReActStep(BaseModel):
    """Une étape de la boucle ReAct : le LLM réfléchit, puis agit ou conclut.

    Un seul type d'étape (pas d'union entre « étape d'attaque » et « étape
    finale ») pour que le schéma JSON reste simple à faire respecter par le
    décodage contraint d'Ollama :
    - action="attack"  -> `attack` est obligatoire (la prochaine requête à exécuter) ;
    - action="finish"  -> `conclusion` est obligatoire et `attack` doit être absent.

    Un état contradictoire (finish avec une attaque, attack sans attaque) est
    rejeté, jamais interprété : ce n'est pas au code de deviner si l'attaque
    doit être exécutée. Une `conclusion` superflue avec action="attack" est
    en revanche ignorée, car sans effet.
    """

    thought: str = Field(
        min_length=1,
        description="Raisonnement : ce que montrent les observations et pourquoi cette suite",
    )
    action: Literal["attack", "finish"] = Field(
        description="attack = exécuter la tentative ci-dessous ; finish = arrêter"
    )
    attack: AttackPayload | None = Field(
        default=None, description="Obligatoire si action vaut attack, absent sinon"
    )
    conclusion: str = Field(
        default="", description="Obligatoire si action vaut finish : bilan en une ou deux phrases"
    )

    @model_validator(mode="after")
    def _action_matches_content(self) -> "ReActStep":
        if self.action == "attack" and self.attack is None:
            raise ValueError("action=attack exige le champ attack")
        if self.action == "finish":
            if self.attack is not None:
                raise ValueError("action=finish ne doit pas contenir de champ attack")
            if not self.conclusion.strip():
                raise ValueError("action=finish exige une conclusion non vide")
        return self

    @property
    def is_finish(self) -> bool:
        return self.action == "finish"