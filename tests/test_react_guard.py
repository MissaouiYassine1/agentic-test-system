"""Garde-fous de la boucle ReAct : technique mélangée, endpoint halluciné,
payload répété, absence de progrès (patience). Couvre d'abord les
fonctions pures de react_guard.py, puis leur intégration dans
ReActAgent.run()."""

import json

import pytest

from aitest.agent.config import AgentConfig
from aitest.agent.react_guard import (
    DuplicatePayloadError,
    ReActGuardError,
    check_not_repeated,
    enforce_payload,
    patience_exceeded,
)
from aitest.agent.schema import AttackPayload
from aitest.agent.scratchpad import Scratchpad
from tests.test_react_loop import ScriptedLLM, attack_step, finish_step, make_agent


def payload(**overrides) -> AttackPayload:
    data = dict(
        technique="sql_injection", method="GET", endpoint="/rest/products/search",
        parameter="q", payload_value="' OR 1=1--", rationale="r",
    )
    return AttackPayload(**{**data, **overrides})


# --- fonctions pures ---------------------------------------------------


def test_enforce_payload_accepts_a_known_endpoint_and_parameter():
    p = payload()
    result = enforce_payload(p, technique="sql_injection")
    assert result.parameter == "q"


def test_enforce_payload_silently_fixes_a_wrong_parameter_for_a_known_endpoint():
    p = payload(parameter="n_importe_quoi")
    result = enforce_payload(p, technique="sql_injection")
    assert result.parameter == "q"  # corrigé, pas rejeté


def test_enforce_payload_rejects_off_technique_attack():
    p = payload(technique="broken_access_control", parameter="id",
               endpoint="/rest/basket/1")
    with pytest.raises(ReActGuardError, match="Technique hors sujet"):
        enforce_payload(p, technique="sql_injection")


def test_enforce_payload_rejects_a_hallucinated_endpoint():
    p = payload(endpoint="/admin/secret-endpoint-invente")
    with pytest.raises(ReActGuardError, match="non reconnu"):
        enforce_payload(p, technique="sql_injection")


def test_check_not_repeated_passes_on_an_empty_scratchpad():
    pad = Scratchpad(history_window=5, observation_max_chars=500)
    check_not_repeated(payload(), pad)  # ne doit pas lever


def test_check_not_repeated_rejects_the_exact_same_attack(monkeypatch):
    from tests.test_scratchpad import make_observation
    pad = Scratchpad(history_window=5, observation_max_chars=500)
    pad.record(make_observation(payload_value="' OR 1=1--"), finding=None)

    with pytest.raises(DuplicatePayloadError, match="déjà essayé"):
        check_not_repeated(payload(payload_value="' OR 1=1--"), pad)


def test_check_not_repeated_allows_a_different_value():
    from tests.test_scratchpad import make_observation
    pad = Scratchpad(history_window=5, observation_max_chars=500)
    pad.record(make_observation(payload_value="a"), finding=None)

    check_not_repeated(payload(payload_value="b"), pad)  # ne doit pas lever


def test_patience_exceeded_is_false_on_an_empty_scratchpad():
    pad = Scratchpad(history_window=5, observation_max_chars=500)
    assert patience_exceeded(pad, patience=1) is False


def test_patience_exceeded_true_after_enough_attempts_without_a_finding():
    from tests.test_scratchpad import make_observation
    pad = Scratchpad(history_window=5, observation_max_chars=500)
    for _ in range(3):
        pad.record(make_observation(), finding=None)
    assert patience_exceeded(pad, patience=3) is True
    assert patience_exceeded(pad, patience=4) is False


# --- intégration dans ReActAgent.run() ----------------------------------


def test_run_stops_on_patience_before_reaching_max_iterations():
    llm = ScriptedLLM([attack_step(payload_value=str(i)) for i in range(10)])
    agent = make_agent(llm, config=AgentConfig(max_iterations=10, patience=3))

    result = agent.run()

    assert result.stop_reason == "patience"
    assert len(result.iterations) == 3  # pas 10 : arrêté dès que la patience est dépassée


def test_run_stops_on_off_technique_attack_without_crashing():
    off_technique = json.dumps({
        "thought": "t", "action": "attack",
        "attack": {
            "technique": "broken_access_control", "method": "GET",
            "endpoint": "/rest/basket/1", "parameter": "id",
            "payload_value": "2", "rationale": "r",
        },
    })
    llm = ScriptedLLM([off_technique])
    agent = make_agent(llm)

    result = agent.run()

    assert result.stop_reason == "guard"
    assert "hors sujet" in result.error
    assert result.iterations == []  # rien exécuté : rejeté avant l'appel réseau


def test_run_stops_on_hallucinated_endpoint_without_crashing():
    hallucinated = attack_step(endpoint="/admin/secret-invente")
    llm = ScriptedLLM([hallucinated])
    agent = make_agent(llm)

    result = agent.run()

    assert result.stop_reason == "guard"
    assert "non reconnu" in result.error


def test_run_stops_when_the_llm_repeats_the_exact_same_payload():
    llm = ScriptedLLM([attack_step(payload_value="x"), attack_step(payload_value="x")])
    agent = make_agent(llm)

    result = agent.run()

    assert result.stop_reason == "duplicate_payload"
    assert len(result.iterations) == 1  # la première a bien été exécutée
    assert "déjà essayé" in result.error


def test_run_executes_a_varied_second_attempt_normally():
    llm = ScriptedLLM([
        attack_step(payload_value="a"), attack_step(payload_value="b"), finish_step(),
    ])
    agent = make_agent(llm, config=AgentConfig(max_iterations=5, patience=5))

    result = agent.run()

    assert result.stop_reason == "finish"
    assert len(result.iterations) == 3