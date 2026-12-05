import json

import pytest
from pydantic import BaseModel

from aitest.agent.structured import StructuredGenerationError, generate_validated
from aitest.llm.base import StructuredResponse


class Item(BaseModel):
    value: int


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


def test_succeeds_on_first_try():
    llm = ScriptedLLM([json.dumps({"value": 1})])
    result = generate_validated(llm, Item, "p", "s", "tool", max_retries=2)
    assert result.value == 1
    assert llm.calls == 1


def test_recovers_after_one_invalid_attempt():
    llm = ScriptedLLM(["pas du json", json.dumps({"value": 2})])
    result = generate_validated(llm, Item, "p", "s", "tool", max_retries=2)
    assert result.value == 2
    assert llm.calls == 2


def test_gives_up_after_max_retries():
    llm = ScriptedLLM(["invalide 1", "invalide 2", "invalide 3"])
    with pytest.raises(StructuredGenerationError) as exc_info:
        generate_validated(llm, Item, "p", "s", "tool", max_retries=2)
    assert llm.calls == 3
    assert exc_info.value.attempts == 3