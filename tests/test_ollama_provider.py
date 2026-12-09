"""Vérifie la construction de l'appel Ollama, sans joindre un vrai serveur."""

from unittest.mock import MagicMock

from aitest.llm.base import SamplingParams
from aitest.llm.ollama_provider import OllamaProvider


def make_response(content: str, prompt_tokens: int = 10, eval_tokens: int = 5):
    return MagicMock(
        status_code=200,
        json=lambda: {
            "message": {"content": content},
            "prompt_eval_count": prompt_tokens,
            "eval_count": eval_tokens,
        },
        raise_for_status=lambda: None,
    )


def test_complete_sends_system_and_user_messages(monkeypatch):
    provider = OllamaProvider(model="llama3.1:8b")
    fake_post = MagicMock(return_value=make_response("OK"))
    monkeypatch.setattr("aitest.llm.ollama_provider.httpx.post", fake_post)

    response = provider.complete("bonjour", system="tu es un assistant")

    _, kwargs = fake_post.call_args
    messages = kwargs["json"]["messages"]
    assert messages[0] == {"role": "system", "content": "tu es un assistant"}
    assert messages[1] == {"role": "user", "content": "bonjour"}
    assert response.text == "OK"


def test_complete_omits_system_message_when_empty(monkeypatch):
    provider = OllamaProvider(model="llama3.1:8b")
    fake_post = MagicMock(return_value=make_response("OK"))
    monkeypatch.setattr("aitest.llm.ollama_provider.httpx.post", fake_post)

    provider.complete("bonjour")

    _, kwargs = fake_post.call_args
    assert len(kwargs["json"]["messages"]) == 1


def test_complete_maps_token_counts(monkeypatch):
    provider = OllamaProvider(model="llama3.1:8b")
    fake_post = MagicMock(return_value=make_response("OK", prompt_tokens=42, eval_tokens=7))
    monkeypatch.setattr("aitest.llm.ollama_provider.httpx.post", fake_post)

    response = provider.complete("bonjour")

    assert (response.input_tokens, response.output_tokens) == (42, 7)


def test_complete_sends_only_defined_sampling_options(monkeypatch):
    provider = OllamaProvider(model="llama3.1:8b")
    fake_post = MagicMock(return_value=make_response("OK"))
    monkeypatch.setattr("aitest.llm.ollama_provider.httpx.post", fake_post)

    provider.complete(
        "bonjour",
        max_tokens=50,
        sampling=SamplingParams(temperature=0.2, min_p=0.05, num_ctx=4096, stop=("###",)),
    )

    _, kwargs = fake_post.call_args
    assert kwargs["json"]["options"] == {
        "num_predict": 50,
        "temperature": 0.2,
        "min_p": 0.05,
        "num_ctx": 4096,
        "stop": ["###"],
    }


def test_complete_without_sampling_sends_only_num_predict(monkeypatch):
    provider = OllamaProvider(model="llama3.1:8b")
    fake_post = MagicMock(return_value=make_response("OK"))
    monkeypatch.setattr("aitest.llm.ollama_provider.httpx.post", fake_post)

    provider.complete("bonjour", max_tokens=50)

    _, kwargs = fake_post.call_args
    assert kwargs["json"]["options"] == {"num_predict": 50}