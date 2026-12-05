import pytest

from aitest.executor.security import OutOfScopeError, validate_target


def test_allowed_host_and_method_pass(monkeypatch):
    monkeypatch.setenv("TARGET_BASE_URL", "http://127.0.0.1:3000")
    validate_target("GET", "http://127.0.0.1:3000/rest/products/search")  # ne lève rien


def test_localhost_and_127_0_0_1_are_interchangeable(monkeypatch):
    monkeypatch.setenv("TARGET_BASE_URL", "http://localhost:3000")
    validate_target("GET", "http://127.0.0.1:3000/rest/products/search")


def test_unknown_method_is_rejected(monkeypatch):
    monkeypatch.setenv("TARGET_BASE_URL", "http://127.0.0.1:3000")
    with pytest.raises(OutOfScopeError, match="Méthode"):
        validate_target("TRACE", "http://127.0.0.1:3000/rest/products/search")


def test_missing_target_base_url_rejects_everything(monkeypatch):
    monkeypatch.delenv("TARGET_BASE_URL", raising=False)
    with pytest.raises(OutOfScopeError, match="Aucun hôte"):
        validate_target("GET", "http://127.0.0.1:3000/rest/products/search")