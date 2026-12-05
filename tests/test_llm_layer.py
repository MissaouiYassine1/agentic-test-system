import pytest

from aitest.llm.base import LLMResponse
from aitest.llm.factory import create_llm
from aitest.llm.journal import read_calls
from aitest.llm.logged import LoggedLLM


class FakeProvider:
    name = "fake"
    model = "fake-1"

    def complete(self, prompt, system="", max_tokens=1000):
        return LLMResponse(text=f"echo:{prompt}", input_tokens=3, output_tokens=2)


class FailingProvider:
    name = "fake"
    model = "fake-1"

    def complete(self, prompt, system="", max_tokens=1000):
        raise TimeoutError("réseau coupé")


def test_logged_llm_records_a_successful_call(tmp_path):
    path = tmp_path / "calls.jsonl"
    llm = LoggedLLM(FakeProvider(), run_id="r1", journal_path=path)

    response = llm.complete("bonjour")

    assert response.text == "echo:bonjour"
    call = read_calls(path)[0]
    assert (call.run_id, call.provider, call.status) == ("r1", "fake", "ok")
    assert (call.input_tokens, call.output_tokens) == (3, 2)


def test_logged_llm_records_then_reraises_errors(tmp_path):
    path = tmp_path / "calls.jsonl"
    llm = LoggedLLM(FailingProvider(), run_id="r1", journal_path=path)

    with pytest.raises(TimeoutError):
        llm.complete("bonjour")

    call = read_calls(path)[0]
    assert call.status == "error"
    assert "TimeoutError" in call.error


def test_factory_requires_model(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "")
    with pytest.raises(ValueError, match="LLM_MODEL"):
        create_llm()


def test_factory_builds_ollama_provider_without_network_call(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "llama3.1:8b")
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)

    llm = create_llm(run_id="t")

    assert (llm.name, llm.model) == ("ollama", "llama3.1:8b")