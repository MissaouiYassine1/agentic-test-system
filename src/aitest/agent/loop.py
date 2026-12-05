"""Boucle agentique : observer -> planifier -> agir, technique par technique.

planifier : générer un AttackPlan via le LLM (phase 5)
agir      : exécuter chaque payload contre la cible (phase 6)
observer  : collecter la réponse (le jugement arrive en 7.2, le budget en 7.3)
"""

import os
import sys
from dataclasses import dataclass

from dotenv import load_dotenv

from aitest.agent.generate_by_technique import generate_for_technique
from aitest.agent.schema import AttackPayload, AttackPlan
from aitest.executor.execute import Executor, ExecutionResult
from aitest.executor.recorded import RecordedExecutor

load_dotenv()


@dataclass(frozen=True)
class Observation:
    payload: AttackPayload
    result: ExecutionResult


def build_request(payload: AttackPayload, base_url: str) -> tuple[str, str, dict]:
    """Traduit un AttackPayload en (method, url, kwargs httpx)."""
    endpoint = payload.endpoint
    kwargs: dict = {}
    placeholder = f"{{{payload.parameter}}}" if payload.parameter else ""

    if placeholder and placeholder in endpoint:
        endpoint = endpoint.replace(placeholder, payload.payload_value)
    elif payload.parameter:
        key = "params" if payload.method == "GET" else "json"
        kwargs[key] = {payload.parameter: payload.payload_value}

    url = base_url.rstrip("/") + endpoint
    return payload.method, url, kwargs


class Agent:
    def __init__(self, run_id: str, executor=None) -> None:
        self._run_id = run_id
        self._base_url = os.getenv("TARGET_BASE_URL", "http://127.0.0.1:3000")
        self._executor = executor or RecordedExecutor(Executor(), run_id=run_id)

    def plan(self, technique: str) -> AttackPlan:
        """Planifier : demande au LLM un lot de payloads pour une technique."""
        return generate_for_technique(technique, run_id=self._run_id)

    def act(self, payload: AttackPayload) -> Observation:
        """Agir : envoie le payload à la cible, via l'exécuteur sécurisé."""
        method, url, kwargs = build_request(payload, self._base_url)
        result = self._executor.execute(
            method, url, technique=payload.technique, rationale=payload.rationale, **kwargs
        )
        return Observation(payload=payload, result=result)

    def run_technique(self, technique: str) -> list[Observation]:
        """Une itération complète : planifier puis agir sur chaque payload."""
        plan = self.plan(technique)
        return [self.act(payload) for payload in plan.payloads]


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("Usage : python -m aitest.agent.loop <technique>")
        return 2
    agent = Agent(run_id=f"loop_{argv[1]}")
    for obs in agent.run_technique(argv[1]):
        print(f"{obs.result.status_code} {obs.result.method} {obs.result.url}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))