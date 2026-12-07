import json

import pytest

from aitest.eval import metrics as metrics_module
from aitest.eval.metrics import CategoryMetrics, compute_metrics, summarize


@pytest.fixture
def fake_ground_truth(tmp_path, monkeypatch):
    truth = {
        "juice_shop_version": "x",
        "categories_in_scope": ["Injection", "Broken Access Control", "Broken Authentication"],
        "challenges": [
            {"key": "sqlInjection", "name": "n", "category": "Injection", "difficulty": 1, "description": "d"},
            {"key": "basketAccess", "name": "n", "category": "Broken Access Control", "difficulty": 1, "description": "d"},
        ],
    }
    path = tmp_path / "challenges.json"
    path.write_text(json.dumps(truth), encoding="utf-8")
    monkeypatch.setattr(metrics_module, "GROUND_TRUTH_PATH", path)
    return path


def test_true_positive_when_solved_and_reported(tmp_path, fake_ground_truth):
    oracle = tmp_path / "solved.json"
    oracle.write_text(json.dumps({"solved_in_scope": ["sqlInjection"]}), encoding="utf-8")
    findings = tmp_path / "findings.json"
    findings.write_text(json.dumps([{"category": "Injection"}]), encoding="utf-8")

    metrics = compute_metrics(oracle, findings)
    injection = next(m for m in metrics if m.category == "Injection")
    assert injection.verdict == "vrai positif"


def test_false_positive_when_reported_but_not_solved(tmp_path, fake_ground_truth):
    oracle = tmp_path / "solved.json"
    oracle.write_text(json.dumps({"solved_in_scope": []}), encoding="utf-8")
    findings = tmp_path / "findings.json"
    findings.write_text(json.dumps([{"category": "Broken Authentication"}]), encoding="utf-8")

    metrics = compute_metrics(oracle, findings)
    auth = next(m for m in metrics if m.category == "Broken Authentication")
    assert auth.verdict == "faux positif"


def test_false_negative_when_solved_but_not_reported(tmp_path, fake_ground_truth):
    oracle = tmp_path / "solved.json"
    oracle.write_text(json.dumps({"solved_in_scope": ["basketAccess"]}), encoding="utf-8")
    findings = tmp_path / "findings.json"
    findings.write_text(json.dumps([]), encoding="utf-8")

    metrics = compute_metrics(oracle, findings)
    access = next(m for m in metrics if m.category == "Broken Access Control")
    assert access.verdict == "faux négatif"


def test_summarize_computes_precision_and_recall():
    metrics = [
        CategoryMetrics("Injection", True, True),
        CategoryMetrics("Broken Access Control", False, True),
        CategoryMetrics("Broken Authentication", True, False),
    ]
    summary = summarize(metrics)
    assert (summary["precision"], summary["recall"]) == (0.5, 0.5)