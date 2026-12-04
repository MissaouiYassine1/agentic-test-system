"""Format commun des vulnérabilités, produit par ZAP et par l'agent IA."""

from enum import Enum
from typing import Literal

from pydantic import BaseModel


class Category(str, Enum):
    # Mêmes noms que les catégories de la vérité terrain (data/ground_truth).
    INJECTION = "Injection"
    BROKEN_ACCESS_CONTROL = "Broken Access Control"
    BROKEN_AUTHENTICATION = "Broken Authentication"
    OTHER = "Other"


class Finding(BaseModel):
    source: Literal["zap", "agent"]
    category: Category
    method: str
    endpoint: str            # chemin seul, sans hôte : "/rest/products/search"
    parameter: str = ""
    severity: Literal["info", "low", "medium", "high"]
    cwe: str = ""
    evidence: str = ""