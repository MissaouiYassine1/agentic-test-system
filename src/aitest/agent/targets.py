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

# Index (technique, method, endpoint) -> paramètre attendu, construit à partir
# de la reconnaissance ci-dessus. C'est la SOURCE DE VÉRITÉ pour le paramètre
# à utiliser : on ne fait plus confiance au champ "parameter" renvoyé par le
# LLM pour ça (voir generate_by_technique.expected_parameter / bug observé en
# production : runs/llm/calls.jsonl contient des sorties "sql_injection" sans
# aucun champ "parameter", ce qui produisait silencieusement une requête sans
# injection dans build_request).
#
# Une valeur "" signifie "cet endpoint est connu et ne prend aucun paramètre"
# (ex: /api/Feedbacks) ; None (valeur de retour par défaut de .get) signifie
# "ce triplet est inconnu" -- les deux cas doivent être distingués par
# l'appelant, d'où le typage "str | None" plutôt qu'un simple "str".
_PARAMETER_INDEX: dict[tuple[str, str, str], str] = {
    (technique, target.method, target.endpoint): target.parameter
    for technique, targets in TECHNIQUE_TARGETS.items()
    for target in targets
}


def expected_parameter(technique: str, method: str, endpoint: str) -> str | None:
    """Paramètre attendu pour ce (technique, method, endpoint), d'après la
    reconnaissance (docs/api-recon.md). Renvoie "" si l'endpoint est connu
    mais ne prend aucun paramètre, et None si le triplet est inconnu."""
    return _PARAMETER_INDEX.get((technique, method, endpoint))


def format_targets(targets: list[Target]) -> str:
    lines = []
    for t in targets:
        param_part = f" (paramètre : {t.parameter})" if t.parameter else ""
        lines.append(f"- {t.method} {t.endpoint}{param_part} — {t.notes}")
    return "\n".join(lines)