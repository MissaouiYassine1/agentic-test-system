"""Sélection du mode (linear/react) et du profil de décodage par run.
Pas de Docker ni de vrai LLM : execute_run est testé avec un LLM et un
exécuteur simulés, Agent/ReActAgent étant déjà couverts (test_agent_loop.py,
test_react_loop.py, test_react_guard.py)."""

import json

import pytest

from aitest.agent.config import AgentConfig
from aitest.agent.run_all import execute_run, parse_args
from aitest.executor.execute import ExecutionResult
from aitest.llm.base import StructuredResponse
from aitest.llm.factory import create_llm, override_sampling


def test_parse_args_defaults_to_linear_with_no_profile():
    assert parse_args(["run_all"]) == ("linear", None)


def test_parse_args_reads_mode_and_profile():
    assert parse_args(["run_all", "react", "greedy"]) == ("react", "greedy")


def test_parse_args_rejects_an_unknown_mode():
    with pytest.raises(ValueError, match="linear, react"):
        parse_args(["run_all", "turbo"])


def test_cli_profile_is_actually_applied_to_the_llm(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "llama3.1:8b")
    monkeypatch.setenv("LLM_TEMPERATURE", "0.9")  # devrait être ignoré : le profil l'emporte

    llm = create_llm(run_id="t", override_sampling=override_sampling(profile="greedy"))

    assert llm.sampling.temperature == 0.0  # greedy, pas 0.9 (variable d'environnement ignorée)


class ScriptedLLM:
    """Un seul payload par technique puis finish (ReAct), ou un lot direct
    (linéaire selon ce qui est demandé)."""

    name = "scripted"
    model = "scripted-1"

    def __init__(self, plan_json: str | None = None, react_outputs: list[str] | None = None) -> None:
        self.sampling = None
        self._plan_json = plan_json
        self._react_outputs = react_outputs or []
        self._calls = 0

    def complete_structured(self, prompt, schema, tool_name, system="", max_tokens=1000,
                            sampling=None):
        if tool_name == "submit_attack_plan":
            return StructuredResponse(raw_json=self._plan_json, input_tokens=1, output_tokens=1)
        output = self._react_outputs[self._calls]
        self._calls += 1
        return StructuredResponse(raw_json=output, input_tokens=1, output_tokens=1)


class FakeExecutor:
    def execute(self, method, url, technique="", rationale="", **kwargs):
        return ExecutionResult(method=method, url=url, status_code=200, body="{}", latency_s=0.01)


def make_plan_json(technique: str) -> str:
    return json.dumps({"payloads": [{
        "technique": technique, "method": "GET",
        "endpoint": "/rest/products/search" if technique == "sql_injection" else "/rest/basket/{id}",
        "parameter": "q" if technique == "sql_injection" else "id",
        "payload_value": "x", "rationale": "r",
    }]})


def test_execute_run_linear_covers_every_technique(monkeypatch):
    from aitest.agent import loop as loop_module
    from aitest.agent.schema import AttackPlan

    monkeypatch.setattr(loop_module, "RecordedExecutor", lambda *a, **k: FakeExecutor())
    monkeypatch.setattr(
        loop_module, "generate_for_technique",
        lambda technique, run_id, llm=None, config=None: (
            AttackPlan.model_validate_json(make_plan_json(technique))
        ),
    )
    config = AgentConfig(max_steps=100)
    results, exhausted = execute_run("t", "linear", llm=None, config=config)

    assert exhausted is False
    assert len(results) == 3  # une par technique connue


def test_execute_run_react_shares_one_budget_across_techniques(monkeypatch):
    import aitest.agent.react as react_module
    monkeypatch.setattr(react_module, "RecordedExecutor", lambda *a, **k: FakeExecutor())
    monkeypatch.setattr(react_module, "Executor", lambda: FakeExecutor())

    finish_only = json.dumps({"thought": "t", "action": "finish", "conclusion": "rien"})
    llm = ScriptedLLM(react_outputs=[finish_only] * 3)
    config = AgentConfig(max_iterations=5)

    results, exhausted = execute_run("t", "react", llm=llm, config=config)

    assert exhausted is False
    # Chaque technique produit une itération "finish" (pensée + conclusion),
    # mais aucune exécution HTTP (observation=None) : rien à exécuter.
    assert len(results) == 3
    assert all(r.observation is None for r in results)