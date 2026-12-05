"""Schéma d'un payload d'attaque généré par le LLM.

Ce schéma est le CONTRAT entre le LLM et le reste du programme : toute
sortie qui ne le respecte pas est rejetée (phase 4.2), jamais "réparée"
en silence. Indépendant du fournisseur LLM utilisé.
"""

from typing import Literal

from pydantic import BaseModel, Field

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