"""Jugement heuristique : une réponse prouve-t-elle une vulnérabilité ?

Chaque juge repose sur UN signal explicite, documenté avec sa limite. La
phase 8 confrontera ces jugements à l'oracle réel (challenges Juice Shop
résolus) pour mesurer leurs faux positifs et faux négatifs.

Observation est défini ICI (pas dans loop.py) : loop.py a besoin du
jugement, donc si Observation restait dans loop.py, judge.py devrait
importer loop.py, qui importe judge.py -> import circulaire. En la
plaçant dans le module le plus "bas" de la dépendance (judge ne dépend
que du schéma, de l'exécuteur et des findings, jamais de loop), le cycle
disparaît. loop.py importe Observation depuis ici.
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


def judge_sql_injection(observation: Observation) -> Finding | None:
    """Signal : une erreur SQL a fuité dans la réponse. Limite : une
    injection réussie SANS erreur visible n'est pas détectée."""
    body = observation.result.body
    match = next((s for s in SQL_ERROR_SIGNATURES if s in body), None)
    if match is None:
        return None
    return _to_finding(observation, Category.INJECTION, evidence=match)


def judge_broken_access_control(observation: Observation) -> Finding | None:
    """Signal : un accès à une ressource protégée réussit (200) sans
    authentification. Limite : ne distingue pas un 200 légitime d'un 200
    qui expose vraiment les données d'un autre utilisateur."""
    if observation.result.status_code != 200:
        return None
    evidence = f"HTTP 200 sans authentification sur {observation.payload.endpoint}"
    return _to_finding(observation, Category.BROKEN_ACCESS_CONTROL, evidence)


def judge_broken_authentication(observation: Observation) -> Finding | None:
    """Signal : une tentative de connexion renvoie 200 avec un jeton.
    Limite : ne couvre pas l'absence de limitation du nombre d'essais."""
    if observation.result.status_code != 200 or '"token"' not in observation.result.body:
        return None
    evidence = f"HTTP 200 avec jeton pour {observation.payload.payload_value!r}"
    return _to_finding(observation, Category.BROKEN_AUTHENTICATION, evidence)


JUDGES = {
    "sql_injection": judge_sql_injection,
    "broken_access_control": judge_broken_access_control,
    "broken_authentication": judge_broken_authentication,
}


def judge(observation: Observation) -> Finding | None:
    judge_fn = JUDGES.get(observation.payload.technique)
    return judge_fn(observation) if judge_fn else None


def _to_finding(observation: Observation, category: Category, evidence: str) -> Finding:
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