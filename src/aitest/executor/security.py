"""Garde-fou de périmètre : seule la cible autorisée peut être visée.

Implémente la règle 1 de docs/scope.md : liste blanche d'hôtes (dérivée de
TARGET_BASE_URL) et de méthodes, appliquée AVANT l'envoi de toute requête.
"""

import os
from urllib.parse import urlparse

from dotenv import load_dotenv

load_dotenv()

ALLOWED_METHODS = {"GET", "POST", "PUT", "DELETE"}
# 127.0.0.1 et localhost désignent la même machine : on accepte les deux,
# quelle que soit la forme écrite dans .env.
_LOCAL_ALIASES = {"127.0.0.1", "localhost"}


class OutOfScopeError(Exception):
    """Levée quand une requête sortirait du périmètre autorisé."""


def _allowed_hosts() -> set[str]:
    host = urlparse(os.getenv("TARGET_BASE_URL", "")).hostname
    if not host:
        return set()
    return _LOCAL_ALIASES if host in _LOCAL_ALIASES else {host}


def validate_target(method: str, url: str) -> None:
    """Lève OutOfScopeError si method/url sort du périmètre autorisé."""
    if method.upper() not in ALLOWED_METHODS:
        raise OutOfScopeError(f"Méthode non autorisée : {method}")

    allowed = _allowed_hosts()
    if not allowed:
        raise OutOfScopeError("Aucun hôte autorisé configuré (TARGET_BASE_URL manquant)")

    host = urlparse(url).hostname
    if host not in allowed:
        raise OutOfScopeError(f"Hôte hors périmètre : {host!r} (autorisé : {sorted(allowed)})")