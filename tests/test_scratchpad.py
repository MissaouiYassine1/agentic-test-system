"""Scratchpad : fenêtre d'historique, troncature des observations, patience."""

from aitest.agent.judge import Observation
from aitest.agent.schema import AttackPayload
from aitest.agent.scratchpad import NO_HISTORY_TEXT, Scratchpad
from aitest.executor.execute import ExecutionResult
from aitest.findings import Category, Finding


def make_observation(payload_value="' OR 1=1--", status_code=200, body="ok") -> Observation:
    payload = AttackPayload(
        technique="sql_injection", method="GET", endpoint="/rest/products/search",
        parameter="q", payload_value=payload_value, rationale="r",
    )
    result = ExecutionResult(method="GET", url="http://x/rest/products/search",
                             status_code=status_code, body=body, latency_s=0.01)
    return Observation(payload=payload, result=result)


def make_finding() -> Finding:
    return Finding(source="agent", category=Category.INJECTION, method="GET",
                   endpoint="/rest/products/search", parameter="q", severity="high",
                   cwe="", evidence="SQLITE_ERROR")


def test_empty_scratchpad_renders_the_placeholder_text():
    pad = Scratchpad(history_window=5, observation_max_chars=500)
    assert pad.render() == NO_HISTORY_TEXT
    assert pad.findings == []
    assert pad.iterations_since_last_finding() == 0


def test_record_without_finding_keeps_the_observation_but_no_finding():
    pad = Scratchpad(history_window=5, observation_max_chars=500)
    pad.record(make_observation(), finding=None)
    assert len(pad.entries) == 1
    assert pad.findings == []
    assert "pas de vulnérabilité détectée" in pad.render()


def test_record_with_finding_shows_the_evidence():
    pad = Scratchpad(history_window=5, observation_max_chars=500)
    pad.record(make_observation(status_code=500, body="SQLITE_ERROR: ..."), make_finding())
    rendered = pad.render()
    assert "VULNÉRABILITÉ CONFIRMÉE" in rendered
    assert "SQLITE_ERROR" in rendered
    assert pad.findings == [make_finding()]


def test_history_window_keeps_only_the_most_recent_entries():
    pad = Scratchpad(history_window=2, observation_max_chars=500)
    for i in range(4):
        pad.record(make_observation(payload_value=f"p{i}"), finding=None)

    rendered = pad.render()

    assert "p0" not in rendered and "p1" not in rendered
    assert "p2" in rendered and "p3" in rendered
    assert "2 tentative(s) plus ancienne(s)" in rendered
    assert len(pad.entries) == 4  # rien n'est perdu, seul l'affichage est borné


def test_no_omitted_notice_when_everything_fits():
    pad = Scratchpad(history_window=5, observation_max_chars=500)
    pad.record(make_observation(), finding=None)
    assert "plus ancienne" not in pad.render()


def test_observation_body_is_truncated_past_max_chars():
    pad = Scratchpad(history_window=5, observation_max_chars=10)
    pad.record(make_observation(body="x" * 50), finding=None)
    rendered = pad.render()
    assert "x" * 10 in rendered
    assert "x" * 11 not in rendered
    assert "tronqué" in rendered


def test_short_body_is_not_marked_truncated():
    pad = Scratchpad(history_window=5, observation_max_chars=500)
    pad.record(make_observation(body="court"), finding=None)
    assert "tronqué" not in pad.render()


def test_iterations_since_last_finding_counts_from_the_end():
    pad = Scratchpad(history_window=5, observation_max_chars=500)
    pad.record(make_observation(), make_finding())
    pad.record(make_observation(), finding=None)
    pad.record(make_observation(), finding=None)
    assert pad.iterations_since_last_finding() == 2


def test_iterations_since_last_finding_is_total_length_without_any_finding():
    pad = Scratchpad(history_window=5, observation_max_chars=500)
    pad.record(make_observation(), finding=None)
    pad.record(make_observation(), finding=None)
    assert pad.iterations_since_last_finding() == 2