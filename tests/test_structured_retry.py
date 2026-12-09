import json

import pytest
from pydantic import BaseModel

from aitest.agent.structured import (
    MAX_RETRY_TEMPERATURE,
    StructuredGenerationError,
    bump_sampling,
    generate_validated,
)
from aitest.llm.base import GREEDY, SamplingParams, StructuredResponse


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


class RecordingLLM:
    """Faux LLM qui échoue n fois puis réussit, en notant le décodage de chaque essai."""

    name = "recording"
    model = "recording-1"

    def __init__(self, failures: int, sampling: SamplingParams | None = None) -> None:
        self.sampling = sampling
        self._failures = failures
        self.seen: list[SamplingParams | None] = []

    def complete_structured(self, prompt, schema, tool_name, system="", max_tokens=1000,
                            sampling=None):
        self.seen.append(sampling)
        if len(self.seen) <= self._failures:
            return StructuredResponse(raw_json="invalide", input_tokens=1, output_tokens=1)
        return StructuredResponse(raw_json='{"value": 1}', input_tokens=1, output_tokens=1)


def test_retry_raises_temperature_each_attempt():
    llm = RecordingLLM(failures=2, sampling=SamplingParams(temperature=0.2, top_p=0.9))

    generate_validated(llm, Item, "p", "s", "tool", max_retries=2, retry_temperature_bump=0.3)

    temperatures = [s.temperature for s in llm.seen]
    assert temperatures == pytest.approx([0.2, 0.5, 0.8])
    assert all(s.top_p == 0.9 for s in llm.seen)  # le reste du décodage est conservé


def test_retry_leaves_greedy_by_lifting_top_k():
    llm = RecordingLLM(failures=1, sampling=GREEDY)

    generate_validated(llm, Item, "p", "s", "tool", max_retries=2, retry_temperature_bump=0.3)

    first, second = llm.seen
    assert first == GREEDY
    assert second.temperature == pytest.approx(0.3)
    assert second.top_k is None  # sinon top_k=1 garderait le décodage greedy


def test_retry_temperature_is_capped():
    base = SamplingParams(temperature=1.0)
    assert bump_sampling(base, bump=0.5, attempt=3).temperature == MAX_RETRY_TEMPERATURE


def test_default_bump_zero_keeps_same_decoding_on_every_attempt():
    llm = RecordingLLM(failures=2, sampling=GREEDY)

    generate_validated(llm, Item, "p", "s", "tool", max_retries=2)

    assert llm.seen == [GREEDY, GREEDY, GREEDY]


def test_explicit_sampling_wins_over_llm_default():
    llm = RecordingLLM(failures=0, sampling=GREEDY)
    explicit = SamplingParams(temperature=0.9)

    generate_validated(llm, Item, "p", "s", "tool", sampling=explicit)

    assert llm.seen == [explicit]


def test_no_temperature_defined_means_nothing_to_raise():
    base = SamplingParams(top_p=0.9)
    assert bump_sampling(base, bump=0.3, attempt=2) == base
    assert bump_sampling(None, bump=0.3, attempt=2) is None


def test_llm_without_sampling_support_is_still_called_without_the_argument():
    # ScriptedLLM n'accepte pas `sampling` : rien ne doit lui être transmis.
    llm = ScriptedLLM(["invalide", json.dumps({"value": 3})])

    result = generate_validated(llm, Item, "p", "s", "tool", retry_temperature_bump=0.3)

    assert result.value == 3