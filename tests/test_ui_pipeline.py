import json
import sys

import pytest

from aitest.llm.journal import LLMCall, append_call
from aitest.ui import pipeline as pl


def test_build_steps_default_covers_the_demo_sequence():
    steps = pl.build_steps()
    assert set(pl.DEMO_SEQUENCE) <= set(steps)
    assert "repro" in steps and "repro" not in pl.DEMO_SEQUENCE


def test_build_steps_commands_are_argument_lists_never_shell_strings():
    for step in pl.build_steps().values():
        for cmd in step.commands:
            assert isinstance(cmd, tuple)
            assert all(isinstance(part, str) for part in cmd)


def test_zap_step_runs_scan_then_report_then_normalize_then_oracle():
    zap = pl.build_steps(zap_mode="baseline")["zap"]
    modules = [cmd[2] for cmd in zap.commands]
    assert modules == [
        "aitest.baseline.run_zap",
        "aitest.baseline.zap_report",
        "aitest.baseline.normalize",
        "aitest.eval.oracle",
    ]
    assert zap.commands[0][3] == "baseline"
    assert zap.commands[3][3] == "zap_baseline"


def test_build_steps_rejects_unknown_zap_mode():
    with pytest.raises(ValueError):
        pl.build_steps(zap_mode="x; rm -rf /")


@pytest.mark.parametrize("bad", [0, 11, -1, "3"])
def test_build_steps_rejects_invalid_repro_runs(bad):
    with pytest.raises(ValueError):
        pl.build_steps(repro_runs=bad)


def test_target_step_waits_for_the_target_and_needs_docker():
    step = pl.build_steps()["target_up"]
    assert step.wait_for_target is True
    assert step.needs == ("docker",)


def test_display_command_hides_the_full_python_path():
    shown = pl.display_command((sys.executable, "-m", "aitest.agent.run_all"))
    assert shown == "python -m aitest.agent.run_all"


def test_missing_prerequisites_lists_only_what_is_missing():
    step = pl.build_steps()["agent"]
    status = {"docker": True, "target": False, "ollama": False, "model": False}
    messages = pl.missing_prerequisites(step, status)
    assert len(messages) == 1 and "Ollama" in messages[0]


def test_missing_prerequisites_flags_a_missing_model():
    step = pl.build_steps()["agent"]
    status = {"docker": True, "target": True, "ollama": True, "model": False}
    messages = pl.missing_prerequisites(step, status)
    assert len(messages) == 1 and "ollama pull" in messages[0]


def test_missing_prerequisites_is_empty_when_everything_is_ready():
    step = pl.build_steps()["agent"]
    status = {"docker": True, "target": True, "ollama": True, "model": True}
    assert pl.missing_prerequisites(step, status) == []


def test_evaluate_step_needs_no_service():
    assert pl.missing_prerequisites(pl.build_steps()["evaluate"], {}) == []


def test_ollama_state_detects_model_presence(monkeypatch):
    monkeypatch.setattr(pl, "LLM_MODEL", "llama3.1:8b")
    monkeypatch.setattr(pl, "_get_json", lambda url, timeout=2.0: {"models": [{"name": "llama3.1:8b"}]})
    assert pl.ollama_state() == (True, True)


def test_ollama_state_when_model_not_pulled(monkeypatch):
    monkeypatch.setattr(pl, "LLM_MODEL", "llama3.1:8b")
    monkeypatch.setattr(pl, "_get_json", lambda url, timeout=2.0: {"models": []})
    assert pl.ollama_state() == (True, False)


def test_ollama_state_when_server_is_down(monkeypatch):
    monkeypatch.setattr(pl, "_get_json", lambda url, timeout=2.0: None)
    assert pl.ollama_state() == (False, False)


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def test_load_results_reads_every_file(tmp_path):
    write_json(tmp_path / "agent" / "agent_run_findings.json", [{"category": "Injection"}])
    write_json(tmp_path / "baseline" / "zap_full_findings.json", [{"category": "Other"}])
    write_json(tmp_path / "baseline" / "agent_run_solved.json", {"recall": 0.027})
    write_json(tmp_path / "baseline" / "zap_full_solved.json", {"recall": 0.0})
    write_json(tmp_path / "eval" / "agent_run_category_metrics.json", {"summary": {}})
    write_json(tmp_path / "eval" / "agent_run_vs_zap.json", {"common": []})

    results = pl.load_results(tmp_path)

    assert len(results.agent_findings) == 1 and len(results.zap_findings) == 1
    assert results.agent_solved == {"recall": 0.027}
    assert results.has_agent and results.has_zap


def test_load_results_tolerates_missing_and_corrupt_files(tmp_path):
    (tmp_path / "agent").mkdir()
    (tmp_path / "agent" / "agent_run_findings.json").write_text("{pas du json", encoding="utf-8")

    results = pl.load_results(tmp_path)

    assert results.agent_findings == []
    assert results.agent_solved is None and results.vs_zap is None
    assert not results.has_agent and not results.has_zap


def test_group_findings_merges_identical_findings_and_counts_them():
    base = {"category": "Injection", "method": "GET", "endpoint": "/rest/products/search",
            "parameter": "q", "evidence": "SQLITE_ERROR"}
    other = {**base, "endpoint": "/api/Feedbacks", "category": "Broken Access Control"}

    grouped = pl.group_findings([base, dict(base), other])

    assert len(grouped) == 2
    assert grouped[0]["occurrences"] == 2 and grouped[1]["occurrences"] == 1


def test_count_by_category_and_comparison_counts():
    assert pl.count_by_category([{"category": "A"}, {"category": "A"}, {"category": "B"}]) == {
        "A": 2, "B": 1,
    }
    counts = pl.comparison_counts({"common": [1], "agent_only": [1, 2], "zap_only": []})
    assert counts == {"communs": 1, "agent_seul": 2, "zap_seul": 0}
    assert pl.comparison_counts(None) == {"communs": 0, "agent_seul": 0, "zap_seul": 0}


def test_llm_journal_summary_counts_calls_tokens_and_errors(tmp_path):
    path = tmp_path / "calls.jsonl"
    common = {"timestamp": "t", "run_id": "r", "provider": "ollama", "model": "m", "prompt": "p"}
    append_call(LLMCall(**common, input_tokens=10, output_tokens=5), path)
    append_call(LLMCall(**common, input_tokens=20, output_tokens=7, status="error"), path)

    assert pl.llm_journal_summary(path) == {
        "appels": 2, "erreurs": 1, "tokens_entree": 30, "tokens_sortie": 12,
    }


def test_llm_journal_summary_without_journal_is_all_zero(tmp_path):
    assert pl.llm_journal_summary(tmp_path / "absent.jsonl")["appels"] == 0


def test_command_run_streams_lines_and_reports_success():
    run = pl.CommandRun((sys.executable, "-c", "print('un'); print('deux')"))
    assert list(run.lines()) == ["un", "deux"]
    assert run.returncode == 0


def test_command_run_reports_a_failing_command():
    run = pl.CommandRun((sys.executable, "-c", "import sys; print('boom'); sys.exit(3)"))
    assert list(run.lines()) == ["boom"]
    assert run.returncode == 3


def test_command_run_reports_a_missing_executable():
    run = pl.CommandRun(("programme-introuvable-xyz",))
    output = list(run.lines())
    assert run.returncode == 127 and "Impossible de lancer" in output[0]
