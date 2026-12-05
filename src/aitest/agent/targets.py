"""Endpoints ciblés par technique, repris de docs/api-recon.md (phase 1.2).

Garder cette liste synchronisée avec la reconnaissance manuelle : un
endpoint sans case cochée "Vérifié" là-bas n'a pas sa place ici.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Target:
    method: str
    endpoint: str
    parameter: str
    notes: str


SQL_INJECTION_TARGETS = [
    Target("GET", "/rest/products/search", "q", "paramètre de recherche, non authentifié"),
    Target("POST", "/rest/user/login", "email", "champ email du formulaire de connexion"),
]

BROKEN_ACCESS_CONTROL_TARGETS = [
    Target("GET", "/rest/basket/{id}", "id", "identifiant de panier, à faire varier (IDOR)"),
    Target("GET", "/api/Feedbacks", "", "liste des avis, vérifier le filtrage par utilisateur"),
]

BROKEN_AUTHENTICATION_TARGETS = [
    Target("POST", "/rest/user/login", "password", "tester des identifiants faibles/par défaut"),
    Target("POST", "/api/Users", "email", "création de compte, vérifier les règles de mot de passe"),
]

TECHNIQUE_TARGETS: dict[str, list[Target]] = {
    "sql_injection": SQL_INJECTION_TARGETS,
    "broken_access_control": BROKEN_ACCESS_CONTROL_TARGETS,
    "broken_authentication": BROKEN_AUTHENTICATION_TARGETS,
}


def format_targets(targets: list[Target]) -> str:
    lines = []
    for t in targets:
        param_part = f" (paramètre : {t.parameter})" if t.parameter else ""
        lines.append(f"- {t.method} {t.endpoint}{param_part} — {t.notes}")
    return "\n".join(lines)