import json

import pytest

from aitest.agent.generate_by_technique import generate_for_technique
from aitest.llm.base import StructuredResponse


class ScriptedLLM:
    name = "scripted"
    model = "scripted-1"

    def __init__(self, raw_json: str) -> None:
        self._raw_json = raw_json

    def complete_structured(self, prompt, schema, tool_name, system="", max_tokens=1000):
        return StructuredResponse(raw_json=self._raw_json, input_tokens=1, output_tokens=1)


def make_plan_json(technique: str) -> str:
    return json.dumps({
        "payloads": [{
            "technique": technique, "method": "GET",
            "endpoint": "/rest/products/search", "parameter": "q",
            "payload_value": "x", "rationale": "r",
        }]
    })


def test_unknown_technique_raises_before_any_llm_call():
    with pytest.raises(ValueError, match="inconnue"):
        generate_for_technique("port_scan")


def test_off_technique_payload_is_rejected(monkeypatch):
    monkeypatch.setattr(
        "aitest.agent.generate_by_technique.create_llm",
        lambda run_id=None: ScriptedLLM(make_plan_json("broken_authentication")),
    )
    with pytest.raises(ValueError, match="hors technique"):
        generate_for_technique("sql_injection")


def test_matching_technique_is_accepted(monkeypatch):
    monkeypatch.setattr(
        "aitest.agent.generate_by_technique.create_llm",
        lambda run_id=None: ScriptedLLM(make_plan_json("sql_injection")),
    )
    plan = generate_for_technique("sql_injection")
    assert plan.payloads[0].technique == "sql_injection"