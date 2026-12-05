"""Preuve que le garde-fou de périmètre bloque toute cible non autorisée,
AVANT qu'une requête ne parte réellement (règle 1 de docs/scope.md)."""

from unittest.mock import MagicMock

import pytest

from aitest.executor.execute import Executor
from aitest.executor.security import OutOfScopeError, validate_target


@pytest.mark.parametrize("url", [
    "http://example.com/rest/products/search",
    "http://10.0.0.5:3000/rest/products/search",
    # Confusion de domaine : cette chaîne CONTIENT "127.0.0.1" mais son
    # hôte réel est "127.0.0.1.evil.com", un domaine différent.
    "https://127.0.0.1.evil.com/rest/products/search",
])
def test_out_of_scope_hosts_are_rejected(monkeypatch, url):
    monkeypatch.setenv("TARGET_BASE_URL", "http://127.0.0.1:3000")
    with pytest.raises(OutOfScopeError):
        validate_target("GET", url)


def test_executor_never_calls_httpx_for_an_out_of_scope_target(monkeypatch):
    """La preuve qui compte : AUCUNE requête réseau n'est tentée."""
    fake_request = MagicMock()
    monkeypatch.setattr("aitest.executor.execute.httpx.request", fake_request)
    monkeypatch.setenv("TARGET_BASE_URL", "http://127.0.0.1:3000")

    executor = Executor(min_interval_s=0, timeout_s=1)
    with pytest.raises(OutOfScopeError):
        executor.execute("GET", "http://example.com/anything")

    fake_request.assert_not_called()