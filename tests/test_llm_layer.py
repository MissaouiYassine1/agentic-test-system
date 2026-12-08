import pytest

from aitest.llm.base import GREEDY, LLMResponse, SamplingParams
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


class SamplingProvider:
    """Faux fournisseur qui mémorise les paramètres de décodage reçus."""

    name = "fake"
    model = "fake-1"

    def __init__(self) -> None:
        self.received = "non appelé"

    def complete(self, prompt, system="", max_tokens=1000, sampling=None):
        self.received = sampling
        return LLMResponse(text="ok", input_tokens=1, output_tokens=1)


def test_default_sampling_reaches_provider_and_journal(tmp_path):
    path = tmp_path / "calls.jsonl"
    provider = SamplingProvider()
    params = SamplingParams(temperature=0.7, top_k=40)
    llm = LoggedLLM(provider, run_id="r1", journal_path=path, sampling=params)

    llm.complete("bonjour")

    assert provider.received == params
    assert read_calls(path)[0].sampling == {"temperature": 0.7, "top_k": 40}


def test_per_call_sampling_overrides_default(tmp_path):
    path = tmp_path / "calls.jsonl"
    provider = SamplingProvider()
    llm = LoggedLLM(provider, run_id="r1", journal_path=path,
                    sampling=SamplingParams(temperature=0.7))

    llm.complete("bonjour", sampling=GREEDY)

    assert provider.received == GREEDY
    assert read_calls(path)[0].sampling == {"temperature": 0.0, "top_k": 1}


def test_no_sampling_keeps_provider_defaults(tmp_path):
    path = tmp_path / "calls.jsonl"
    provider = SamplingProvider()
    llm = LoggedLLM(provider, run_id="r1", journal_path=path)

    llm.complete("bonjour")

    assert provider.received is None
    assert read_calls(path)[0].sampling == {}


def test_factory_passes_env_sampling_to_llm(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "llama3.1:8b")
    monkeypatch.setenv("LLM_TEMPERATURE", "0.3")
    monkeypatch.setenv("LLM_TOP_K", "20")

    llm = create_llm(run_id="t")

    assert llm.sampling == SamplingParams(temperature=0.3, top_k=20)


def test_factory_override_beats_env(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "llama3.1:8b")
    monkeypatch.setenv("LLM_TEMPERATURE", "0.3")

    llm = create_llm(run_id="t", override_sampling=GREEDY)

    assert llm.sampling == GREEDY


def test_old_journal_lines_without_sampling_stay_readable(tmp_path):
    path = tmp_path / "calls.jsonl"
    path.write_text(
        '{"timestamp":"t","run_id":"r","provider":"ollama","model":"m",'
        '"prompt":"p","response":"x","input_tokens":1,"output_tokens":1,'
        '"latency_s":0.1,"status":"ok","error":""}\n',
        encoding="utf-8",
    )

    assert read_calls(path)[0].sampling == {}