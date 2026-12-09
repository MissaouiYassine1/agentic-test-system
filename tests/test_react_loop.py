"""Boucle ReAct : enchaîne pensée -> action -> observation, avec un LLM
simulé (aucun appel réseau). Les garde-fous contre les hallucinations du
LLM (endpoint inconnu, technique mélangée, payload répété) arrivent en
phase 10.8 : ce fichier couvre le mécanisme de base."""

import json

import pytest

from aitest.agent.budget import Budget
from aitest.agent.config import AgentConfig
from aitest.agent.react import ReActAgent
from aitest.executor.execute import ExecutionResult
from aitest.llm.base import StructuredResponse


def attack(payload_value="' OR 1=1--", **overrides) -> dict:
    data = dict(
        technique="sql_injection", method="GET", endpoint="/rest/products/search",
        parameter="q", payload_value=payload_value, rationale="r",
    )
    return {**data, **overrides}


def attack_step(**overrides) -> str:
    return json.dumps({"thought": "t", "action": "attack", "attack": attack(**overrides)})


def finish_step(conclusion="Terminé.") -> str:
    return json.dumps({"thought": "t", "action": "finish", "conclusion": conclusion})


class ScriptedLLM:
    """Renvoie les sorties JSON fournies, une par appel, dans l'ordre."""

    name = "scripted"
    model = "scripted-1"

    def __init__(self, outputs: list[str]) -> None:
        self._outputs = outputs
        self.calls = 0

    def complete_structured(self, prompt, schema, tool_name, system="", max_tokens=1000,
                            sampling=None):
        output = self._outputs[self.calls]
        self.calls += 1
        return StructuredResponse(raw_json=output, input_tokens=1, output_tokens=1)


class FakeExecutor:
    def __init__(self, status_code: int = 200, body: str = "{}") -> None:
        self.calls = []
        self._status_code = status_code
        self._body = body

    def execute(self, method, url, technique="", rationale="", **kwargs):
        self.calls.append((method, url, technique, rationale, kwargs))
        return ExecutionResult(method=method, url=url, status_code=self._status_code,
                               body=self._body, latency_s=0.01)


def make_agent(llm, executor=None, config=None, budget=None) -> ReActAgent:
    config = config or AgentConfig(max_iterations=5)
    budget = budget or Budget.from_config(config, run_id="react-test")
    return ReActAgent(
        technique="sql_injection", run_id="react-test", llm=llm,
        executor=executor or FakeExecutor(), budget=budget, config=config, verbose=False,
    )


def test_unknown_technique_is_rejected_at_construction():
    with pytest.raises(ValueError, match="broken_access_control|sql_injection"):
        ReActAgent(technique="port_scan", run_id="t", llm=ScriptedLLM([]))


def test_single_attack_then_finish():
    llm = ScriptedLLM([attack_step(), finish_step("Rien d'autre à tenter.")])
    executor = FakeExecutor(status_code=500, body="SQLITE_ERROR: syntax error")
    agent = make_agent(llm, executor=executor)

    result = agent.run()

    assert result.stop_reason == "finish"
    assert result.conclusion == "Rien d'autre à tenter."
    assert len(result.iterations) == 2
    assert len(executor.calls) == 1  # la seconde itération (finish) n'exécute rien
    assert len(result.findings) == 1  # 500 + signature SQL -> finding


def test_executed_payload_is_recorded_in_the_scratchpad():
    llm = ScriptedLLM([attack_step(payload_value="x"), finish_step()])
    agent = make_agent(llm)

    agent.run()

    assert len(agent.scratchpad.entries) == 1
    assert "x" in agent.scratchpad.render()


def test_scratchpad_feeds_the_next_prompt():
    """Le prompt du deuxième appel doit contenir ce qui a été observé au
    premier -- sinon le LLM ne peut pas éviter de répéter un payload."""
    llm = ScriptedLLM([attack_step(payload_value="premier_essai"), finish_step()])
    agent = make_agent(llm)

    agent.run()

    # On ne peut observer le prompt envoyé qu'indirectement : on vérifie
    # que le scratchpad, qui alimente ce prompt, contient bien la trace.
    assert "premier_essai" in agent.scratchpad.render()


def test_stops_at_max_iterations_without_a_finish_step():
    # patience > max_iterations : on isole bien l'arrêt par max_iterations
    # de l'arrêt par patience (voir test_react_guard.py pour ce dernier).
    llm = ScriptedLLM([attack_step(payload_value=str(i)) for i in range(3)])
    agent = make_agent(llm, config=AgentConfig(max_iterations=3, patience=10))

    result = agent.run()

    assert result.stop_reason == "max_iterations"
    assert len(result.iterations) == 3
    assert result.conclusion == ""
    
def test_stops_when_budget_is_exhausted_mid_run():
    llm = ScriptedLLM([attack_step(payload_value=str(i)) for i in range(5)])
    # 1 appel LLM déjà budgété ne laisse plus de place pour l'exécution qui suit.
    budget = Budget(max_steps=1, max_cost_usd=100, run_id="t")
    agent = make_agent(llm, budget=budget, config=AgentConfig(max_iterations=5))

    result = agent.run()

    assert result.stop_reason == "budget"
    assert result.iterations == []  # épuisé avant la fin de la première itération


def test_run_preserves_partial_results_when_budget_is_exhausted_after_one_full_iteration():
    llm = ScriptedLLM([attack_step(payload_value=str(i)) for i in range(5)])
    # 2 étapes par itération (next_step + act) : budget=2 laisse passer une
    # itération complète puis coupe net au début de la seconde.
    budget = Budget(max_steps=2, max_cost_usd=100, run_id="t")
    agent = make_agent(llm, budget=budget, config=AgentConfig(max_iterations=5))

    result = agent.run()

    assert result.stop_reason == "budget"
    assert len(result.iterations) == 1


def test_finish_without_any_attack_executes_nothing():
    llm = ScriptedLLM([finish_step("Aucune cible intéressante.")])
    executor = FakeExecutor()
    agent = make_agent(llm, executor=executor)

    result = agent.run()

    assert result.stop_reason == "finish"
    assert executor.calls == []
    assert result.iterations[0].observation is None


def test_act_passes_technique_and_rationale_to_the_executor():
    llm = ScriptedLLM([attack_step(), finish_step()])
    executor = FakeExecutor()
    agent = make_agent(llm, executor=executor)

    agent.run()

    method, url, technique, rationale, _ = executor.calls[0]
    assert (technique, rationale) == ("sql_injection", "r")


def test_findings_property_collects_only_confirmed_ones():
    llm = ScriptedLLM([
        attack_step(payload_value="a"), attack_step(payload_value="b"), finish_step(),
    ])
    # Une seule des deux exécutions renvoie une signature SQL -> un seul finding.
    class TwoFacedExecutor(FakeExecutor):
        def execute(self, method, url, technique="", rationale="", **kwargs):
            self.calls.append((method, url, technique, rationale, kwargs))
            body = "SQLITE_ERROR" if len(self.calls) == 1 else "ok"
            status = 500 if len(self.calls) == 1 else 200
            return ExecutionResult(method=method, url=url, status_code=status,
                                   body=body, latency_s=0.01)

    agent = make_agent(llm, executor=TwoFacedExecutor())
    result = agent.run()

    assert len(result.findings) == 1
    assert result.findings == agent.scratchpad.findings