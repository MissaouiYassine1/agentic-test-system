"""Vérifie la construction de l'appel structuré Ollama, sans serveur réel."""

from unittest.mock import MagicMock

from aitest.llm.ollama_provider import OllamaProvider


def make_response(content: str):
    return MagicMock(
        status_code=200,
        json=lambda: {"message": {"content": content}, "prompt_eval_count": 10, "eval_count": 5},
        raise_for_status=lambda: None,
    )


def test_complete_structured_sends_schema_as_format(monkeypatch):
    provider = OllamaProvider(model="llama3.1:8b")
    fake_post = MagicMock(return_value=make_response('{"payloads": []}'))
    monkeypatch.setattr("aitest.llm.ollama_provider.httpx.post", fake_post)
    schema = {"type": "object", "properties": {"payloads": {"type": "array"}}}

    provider.complete_structured(
        prompt="p", schema=schema, tool_name="ignoré_par_ollama"
    )

    _, kwargs = fake_post.call_args
    assert kwargs["json"]["format"] == schema


def test_complete_has_no_format_key(monkeypatch):
    """complete() (texte libre) ne doit jamais envoyer de "format"."""
    provider = OllamaProvider(model="llama3.1:8b")
    fake_post = MagicMock(return_value=make_response("OK"))
    monkeypatch.setattr("aitest.llm.ollama_provider.httpx.post", fake_post)

    provider.complete("bonjour")

    _, kwargs = fake_post.call_args
    assert "format" not in kwargs["json"]


def test_complete_structured_returns_raw_json_string(monkeypatch):
    provider = OllamaProvider(model="llama3.1:8b")
    fake_post = MagicMock(return_value=make_response('{"payloads": [{"technique": "sql_injection"}]}'))
    monkeypatch.setattr("aitest.llm.ollama_provider.httpx.post", fake_post)

    result = provider.complete_structured(prompt="p", schema={}, tool_name="x")

    assert isinstance(result.raw_json, str)
    assert "sql_injection" in result.raw_json