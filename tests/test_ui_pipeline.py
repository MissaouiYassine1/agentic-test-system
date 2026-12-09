import json
import sys
from dataclasses import fields

import pytest

from aitest.agent.config import AgentConfig
from aitest.llm import factory
from aitest.llm.base import PROFILES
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


# --- Réglages de l'agent et du décodage (phase 10.10) -------------------------


def test_default_settings_change_nothing_but_name_the_linear_mode():
    steps = pl.build_steps()
    assert steps["agent"].commands[0][-1] == "linear"
    assert steps["agent"].env == () and steps["repro"].env == ()
    assert pl.RunSettings().env() == {}
    assert pl.RunSettings().effective_sampling() is None


def test_mode_and_profile_reach_the_agent_and_repro_commands():
    settings = pl.RunSettings(mode="react", profile="greedy")
    steps = pl.build_steps(repro_runs=4, settings=settings)

    assert steps["agent"].commands[0][2:] == ("aitest.agent.run_all", "react")
    assert steps["repro"].commands[0][2:] == ("aitest.agent.run_n", "4", "react")
    assert dict(steps["agent"].env)["LLM_PROFILE"] == "greedy"
    assert steps["agent"].env == steps["repro"].env
    # les autres étapes ne sont pas touchées par les réglages de l'agent
    assert steps["zap"].env == () and steps["evaluate"].env == ()
    assert "react" in steps["agent"].label


def test_defining_the_decoding_neutralises_every_other_llm_variable():
    env = pl.RunSettings(profile="balanced", sampling={"seed": 7}).env()

    assert set(pl.SAMPLING_ENV_VARS) <= set(env)
    assert env["LLM_PROFILE"] == "balanced" and env["LLM_SEED"] == "7"
    assert all(env[var] == "" for var in pl.SAMPLING_ENV_VARS if var not in ("LLM_PROFILE", "LLM_SEED"))


def test_agent_overrides_are_exported_without_touching_the_decoding():
    env = pl.RunSettings(agent={"max_iterations": 12, "max_cost_usd": 0.5}).env()
    assert env == {"AGENT_MAX_ITERATIONS": "12", "MAX_COST_USD": "0.5"}


@pytest.mark.parametrize("kwargs", [
    {"mode": "x; rm -rf /"},
    {"profile": "inconnu"},
    {"sampling": {"temperature": -0.1}},
    {"sampling": {"temperature": 2.5}},
    {"sampling": {"temperature": float("nan")}},
    {"sampling": {"top_k": 0}},
    {"sampling": {"top_k": 1.5}},
    {"sampling": {"top_p": 0.0}},
    {"sampling": {"top_p": 1.5}},
    {"sampling": {"seed": -1}},
    {"sampling": {"seed": True}},
    {"sampling": {"num_ctx": 4096}},
    {"agent": {"max_steps": 0}},
    {"agent": {"max_steps": 2.5}},
    {"agent": {"patience": "3"}},
    {"agent": {"max_cost_usd": -1}},
    {"agent": {"inconnu": 1}},
])
def test_run_settings_reject_invalid_values(kwargs):
    with pytest.raises(ValueError):
        pl.RunSettings(**kwargs)


def test_agent_env_table_matches_agent_config(monkeypatch):
    assert set(pl.AGENT_ENV) == {f.name for f in fields(AgentConfig)}
    values = {"max_steps": 7, "max_cost_usd": 0.25, "max_iterations": 6, "patience": 2,
              "history_window": 4, "observation_max_chars": 300, "max_retries": 1,
              "retry_temperature_bump": 0.1}
    for name, value in values.items():
        monkeypatch.setenv(pl.AGENT_ENV[name], str(value))
    assert AgentConfig.from_env() == AgentConfig(**values)


def test_sampling_env_tables_match_the_llm_factory():
    assert set(pl.SAMPLING_ENV_VARS) == set(factory._ENV_FIELDS) | {"LLM_PROFILE", "LLM_STOP"}
    for name, var in pl.SAMPLING_ENV.items():
        assert factory._ENV_FIELDS[var][0] == name


def test_subprocess_env_overrides_a_stale_dotenv_exactly_like_effective_sampling(monkeypatch):
    """Le cas dangereux : le .env contient d'autres LLM_* que ceux du profil choisi.
    Ce que le sous-processus lira doit être ce que l'interface a annoncé."""
    monkeypatch.setenv("LLM_TEMPERATURE", "0.9")
    monkeypatch.setenv("LLM_TOP_P", "0.5")
    monkeypatch.setenv("LLM_STOP", "###")
    settings = pl.RunSettings(profile="greedy", sampling={"seed": 3})
    for name, value in settings.env().items():
        monkeypatch.setenv(name, value)

    read = factory._sampling_from_env()

    assert read is not None and read.to_options() == settings.effective_sampling()
    assert settings.effective_sampling() == {**PROFILES["greedy"].to_options(), "seed": 3}


def test_effective_sampling_overrides_apply_on_top_of_the_profile():
    settings = pl.RunSettings(profile="balanced", sampling={"temperature": 0.2})
    options = settings.effective_sampling()
    assert options["temperature"] == 0.2 and options["top_k"] == 40 and options["top_p"] == 0.9
    assert pl.RunSettings(sampling={"top_k": 5}).effective_sampling() == {"top_k": 5}


def test_agent_overrides_keeps_only_values_that_differ_from_the_base():
    base = AgentConfig()
    values = {"max_steps": base.max_steps, "patience": base.patience + 1}
    assert pl.agent_overrides(values, base) == {"patience": base.patience + 1}


def test_base_agent_config_falls_back_to_defaults_on_an_invalid_env(monkeypatch):
    monkeypatch.setenv("AGENT_PATIENCE", "beaucoup")
    assert pl.base_agent_config() == AgentConfig()


def test_describe_lists_what_was_chosen():
    text = pl.RunSettings(mode="react", profile="greedy", agent={"patience": 5}).describe()
    assert text == "mode=react, profil=greedy, patience=5"


def test_display_env_hides_the_neutralising_empty_variables():
    env = pl.RunSettings(profile="greedy").env()
    assert pl.display_env(env) == "LLM_PROFILE=greedy"
    assert pl.display_env((("A", "1"), ("B", ""))) == "A=1"


def test_command_run_passes_the_extra_environment_to_the_subprocess():
    code = "import os; print(os.environ['AITEST_UI_PROBE'])"
    run = pl.CommandRun((sys.executable, "-c", code), env={"AITEST_UI_PROBE": "ok"})
    assert list(run.lines()) == ["ok"] and run.returncode == 0


def test_load_results_exposes_how_the_agent_run_was_produced(tmp_path):
    write_json(tmp_path / "agent" / "agent_run_config.json", {"mode": "react", "sampling": {}})
    assert pl.load_results(tmp_path).run_config == {"mode": "react", "sampling": {}}
    assert pl.load_results(tmp_path / "vide").run_config is None

