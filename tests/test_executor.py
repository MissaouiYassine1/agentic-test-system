"""Tests de l'exécuteur : limitation de débit et requête réussie (mockée).
Aucun de ces tests n'envoie de vraie requête réseau."""

import time
from types import SimpleNamespace
from unittest.mock import MagicMock

from aitest.executor.execute import Executor, RateLimiter


def test_rate_limiter_waits_the_remaining_time(monkeypatch):
    limiter = RateLimiter(min_interval_s=1.0)
    clock = [0.0]
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    slept = []
    monkeypatch.setattr(time, "sleep", lambda s: slept.append(s))

    limiter.wait()       # premier appel : aucune attente (rien avant)
    clock[0] = 0.3
    limiter.wait()       # 0.3 s écoulées sur 1.0 s requis -> attend 0.7 s

    assert slept == [0.7]


def test_execute_returns_result_with_configured_timeout(monkeypatch):
    fake_response = SimpleNamespace(status_code=200, text="ok")
    fake_request = MagicMock(return_value=fake_response)
    monkeypatch.setattr("aitest.executor.execute.httpx.request", fake_request)
    monkeypatch.setenv("TARGET_BASE_URL", "http://127.0.0.1:3000")

    executor = Executor(min_interval_s=0, timeout_s=5)
    result = executor.execute("GET", "http://127.0.0.1:3000/rest/products/search")

    assert (result.status_code, result.body) == (200, "ok")
    _, kwargs = fake_request.call_args
    assert kwargs["timeout"] == 5