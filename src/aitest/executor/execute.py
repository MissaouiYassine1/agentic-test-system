"""Exécuteur HTTP : envoie une requête vers la cible, avec garde-fous.

Toute requête passe par validate_target AVANT d'être envoyée (règle 1 du
périmètre). Un délai minimal entre deux requêtes limite le débit, pour ne
pas marteler la cible pendant les essais de l'agent.
"""

import os
import time
from dataclasses import dataclass

import httpx
from dotenv import load_dotenv

from aitest.executor.security import validate_target

load_dotenv()


@dataclass(frozen=True)
class ExecutionResult:
    method: str
    url: str
    status_code: int
    body: str
    latency_s: float


class RateLimiter:
    """Impose un délai minimal entre deux requêtes successives."""

    def __init__(self, min_interval_s: float) -> None:
        self._min_interval_s = min_interval_s
        self._last_request_at: float | None = None

    def wait(self) -> None:
        if self._last_request_at is not None:
            remaining = self._min_interval_s - (time.monotonic() - self._last_request_at)
            if remaining > 0:
                time.sleep(remaining)
        self._last_request_at = time.monotonic()


class Executor:
    def __init__(self, min_interval_s: float | None = None, timeout_s: float | None = None) -> None:
        self._rate_limiter = RateLimiter(
            min_interval_s if min_interval_s is not None
            else float(os.getenv("EXECUTOR_MIN_INTERVAL_S", "0.5"))
        )
        self._timeout_s = (
            timeout_s if timeout_s is not None
            else float(os.getenv("EXECUTOR_TIMEOUT_S", "10"))
        )

    def execute(self, method: str, url: str, **kwargs) -> ExecutionResult:
        """Envoie une requête HTTP après validation de périmètre et respect
        du débit minimal. kwargs est transmis tel quel à httpx (params,
        json, data, headers...)."""
        validate_target(method, url)
        self._rate_limiter.wait()

        start = time.monotonic()
        response = httpx.request(method, url, timeout=self._timeout_s, **kwargs)
        latency = time.monotonic() - start

        return ExecutionResult(
            method=method, url=url, status_code=response.status_code,
            body=response.text, latency_s=round(latency, 3),
        )