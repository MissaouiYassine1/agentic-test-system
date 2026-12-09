import json

import pytest
from pydantic import ValidationError

from aitest.agent.schema import AttackPayload, AttackPlan, ReActStep
from aitest.agent.structured import generate_validated
from aitest.findings import Category
from aitest.llm.base import StructuredResponse


def make_payload(**overrides) -> dict:
    data = dict(
        technique="sql_injection", method="GET", endpoint="/rest/products/search",
        parameter="q", payload_value="' OR 1=1--", rationale="test",
    )
    return {**data, **overrides}


def test_valid_payload_maps_to_expected_category():
    payload = AttackPayload(**make_payload())
    assert payload.category is Category.INJECTION


def test_unknown_technique_is_rejected():
    with pytest.raises(ValidationError):
        AttackPayload(**make_payload(technique="port_scan"))


def test_plan_rejects_empty_list():
    with pytest.raises(ValidationError):
        AttackPlan(payloads=[])


def test_plan_rejects_more_than_ten_payloads():
    with pytest.raises(ValidationError):
        AttackPlan(payloads=[AttackPayload(**make_payload()) for _ in range(11)])


# --- ReActStep -------------------------------------------------------------


def test_react_attack_step_carries_the_payload():
    step = ReActStep(thought="Tester une injection", action="attack",
                     attack=make_payload())
    assert not step.is_finish
    assert step.attack.endpoint == "/rest/products/search"
    assert step.attack.category is Category.INJECTION


def test_react_finish_step_needs_a_conclusion():
    step = ReActStep(thought="Rien de plus à tenter", action="finish",
                     conclusion="Aucune faille confirmée sur la recherche.")
    assert step.is_finish
    assert step.attack is None


def test_react_attack_without_payload_is_rejected():
    with pytest.raises(ValidationError, match="attack"):
        ReActStep(thought="t", action="attack")


def test_react_finish_without_conclusion_is_rejected():
    with pytest.raises(ValidationError, match="conclusion"):
        ReActStep(thought="t", action="finish")
    with pytest.raises(ValidationError, match="conclusion"):
        ReActStep(thought="t", action="finish", conclusion="   ")


def test_react_finish_with_an_attack_is_rejected_not_guessed():
    with pytest.raises(ValidationError, match="finish"):
        ReActStep(thought="t", action="finish", conclusion="fini", attack=make_payload())


def test_react_stray_conclusion_with_attack_is_ignored():
    step = ReActStep(thought="t", action="attack", attack=make_payload(), conclusion="bla")
    assert not step.is_finish


def test_react_empty_thought_and_unknown_action_are_rejected():
    with pytest.raises(ValidationError):
        ReActStep(thought="", action="attack", attack=make_payload())
    with pytest.raises(ValidationError):
        ReActStep(thought="t", action="scan")


def test_react_json_schema_exposes_the_two_actions():
    schema = ReActStep.model_json_schema()
    assert schema["properties"]["action"]["enum"] == ["attack", "finish"]
    assert set(schema["required"]) == {"thought", "action"}


class ScriptedLLM:
    name = "scripted"
    model = "scripted-1"

    def __init__(self, outputs: list[str]) -> None:
        self._outputs = outputs
        self.calls = 0

    def complete_structured(self, prompt, schema, tool_name, system="", max_tokens=1000):
        output = self._outputs[self.calls]
        self.calls += 1
        return StructuredResponse(raw_json=output, input_tokens=1, output_tokens=1)


def test_react_step_goes_through_generate_validated_with_a_retry():
    contradictory = json.dumps({"thought": "t", "action": "finish"})
    valid = json.dumps({"thought": "t", "action": "attack", "attack": make_payload()})
    llm = ScriptedLLM([contradictory, valid])

    step = generate_validated(llm, ReActStep, "p", "s", "react_step", max_retries=2)

    assert llm.calls == 2
    assert step.attack.method == "GET"