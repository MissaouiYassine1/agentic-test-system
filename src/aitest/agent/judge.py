"""Jugement heuristique : une réponse prouve-t-elle une vulnérabilité ?

Chaque juge repose sur UN signal explicite, documenté avec sa limite. La
phase 8 confrontera ces jugements à l'oracle réel (challenges Juice Shop
résolus) pour mesurer leurs faux positifs et faux négatifs.

Observation est défini ICI (pas dans loop.py) : loop.py a besoin du
jugement, donc si Observation restait dans loop.py, judge.py devrait
importer loop.py, qui importe judge.py -> import circulaire.
"""

from dataclasses import dataclass

from aitest.agent.schema import AttackPayload
from aitest.executor.execute import ExecutionResult
from aitest.findings import Category, Finding


@dataclass(frozen=True)
class Observation:
    payload: AttackPayload
    result: ExecutionResult


SQL_ERROR_SIGNATURES = ("SQLITE_ERROR", "SqliteError", "sqlite3.OperationalError")

# Endpoint où une injection SQL réussie ne produit PAS d'erreur visible :
# une syntaxe comme `' OR 1=1--` dans le champ email renvoie un HTTP 200
# avec un jeton de session, exactement comme un login légitime. Sans ce
# second signal, ce juge ratait le cas le plus classique (loginAdminChallenge
# et consorts), et ne reconnaissait que les erreurs SQL fuitées sur la
# recherche produits.
SQLI_LOGIN_ENDPOINT = "/rest/user/login"


def judge_sql_injection(observation: Observation) -> Finding | None:
    """Deux signaux distincts, documentés séparément :
    1. Une erreur SQL a fuité dans la réponse (ex : recherche produits).
    2. Sur l'endpoint de connexion, un HTTP 200 avec un jeton pour un
       payload de technique `sql_injection` : la requête a été construite
       comme une tentative d'injection (voir prompts.py), donc un succès
       ici signifie un contournement d'authentification par injection,
       pas une connexion légitime.
    Limite : une injection booléenne silencieuse sur un AUTRE endpoint
    (sans erreur et sans jeton) n'est détectée par aucun des deux
    signaux."""
    body = observation.result.body

    match = next((s for s in SQL_ERROR_SIGNATURES if s in body), None)
    if match is not None:
        return _to_finding(observation, Category.INJECTION, evidence=match)

    if (
        observation.payload.endpoint == SQLI_LOGIN_ENDPOINT
        and observation.result.status_code == 200
        and '"token"' in body
    ):
        evidence = (
            f"HTTP 200 avec jeton via injection SQL sur le login "
            f"({observation.payload.payload_value!r}) : contournement d'authentification"
        )
        return _to_finding(observation, Category.INJECTION, evidence=evidence)

    return None


def judge_broken_access_control(observation: Observation) -> Finding | None:
    """Signal : un accès à une ressource protégée réussit (200) sans
    authentification. Limite assumée : le payload ne simule aucune
    session authentifiée au préalable -- un vrai test d'IDOR (se
    connecter en tant qu'utilisateur A, puis tenter d'accéder aux
    ressources de l'utilisateur B) dépasse le périmètre actuel. Un 401
    ici prouve seulement que CETTE tentative-là a échoué, pas l'absence
    de faille."""
    if observation.result.status_code != 200:
        return None
    evidence = f"HTTP 200 sans authentification sur {observation.payload.endpoint}"
    return _to_finding(observation, Category.BROKEN_ACCESS_CONTROL, evidence)


def judge_broken_authentication(observation: Observation) -> Finding | None:
    """Deux signaux distincts, documentés séparément :
    1. HTTP 200 avec un jeton -> connexion réussie avec des identifiants
       faibles/par défaut.
    2. HTTP 201 sur une création de compte -> l'inscription a été
       acceptée SANS que l'API ne rejette un mot de passe trop permissif
       (règle testée par le payload lui-même, voir prompts.py).
    Limite : ne couvre toujours pas l'absence de limitation du nombre
    d'essais (brute force)."""
    status = observation.result.status_code
    body = observation.result.body

    if status == 200 and '"token"' in body:
        evidence = f"HTTP 200 avec jeton pour {observation.payload.payload_value!r}"
        return _to_finding(observation, Category.BROKEN_AUTHENTICATION, evidence)

    if status == 201 and observation.payload.endpoint == "/api/Users":
        evidence = f"HTTP 201 : compte créé sans rejet du mot de passe ({observation.payload.payload_value!r})"
        return _to_finding(observation, Category.BROKEN_AUTHENTICATION, evidence, severity="low")

    return None


JUDGES = {
    "sql_injection": judge_sql_injection,
    "broken_access_control": judge_broken_access_control,
    "broken_authentication": judge_broken_authentication,
}


def judge(observation: Observation) -> Finding | None:
    judge_fn = JUDGES.get(observation.payload.technique)
    return judge_fn(observation) if judge_fn else None


def _to_finding(observation: Observation, category: Category, evidence: str, severity: str | None = None) -> Finding:
    if severity is None:
        severity = "high" if observation.result.status_code == 500 else "medium"
    return Finding(
        source="agent",
        category=category,
        method=observation.payload.method,
        endpoint=observation.payload.endpoint,
        parameter=observation.payload.parameter,
        severity=severity,
        cwe="",
        evidence=evidence[:200],
    )