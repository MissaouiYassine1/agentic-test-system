import json

import pytest

from aitest.agent.run_n import summarize_runs
from aitest.eval import sweep


def make_run(recall: float, duration: float = 10.0, findings: int = 2, exhausted: bool = False) -> dict:
    return {
        "run_id": "r", "mode": "linear", "duration_s": duration, "cost_usd": 0.0,
        "findings": findings, "recall": recall, "budget_exhausted": exhausted,
    }


def make_experiment(mode: str, profile: str, recalls: list[float], duration: float = 10.0) -> dict:
    runs = [make_run(r, duration) for r in recalls]
    return {"name": f"{mode}-{profile}", "mode": mode, "profile": profile,
            "summary": summarize_runs(runs)}


# --- plan et lecture de la ligne de commande -------------------------------


def test_plan_is_the_cross_product_with_modes_in_the_outer_loop():
    experiments = sweep.plan(["linear", "react"], ["greedy", "balanced"])
    assert [e.name for e in experiments] == [
        "linear-greedy", "linear-balanced", "react-greedy", "react-balanced",
    ]


def test_parse_args_defaults_to_the_documented_plan():
    n, modes, profiles = sweep.parse_args(["sweep"])
    assert (n, modes, profiles) == (3, ["linear", "react"], ["greedy", "balanced"])


def test_parse_args_reads_values_and_drops_duplicates():
    n, modes, profiles = sweep.parse_args(["sweep", "5", "react", "greedy,creative,greedy"])
    assert (n, modes, profiles) == (5, ["react"], ["greedy", "creative"])


@pytest.mark.parametrize("argv", [
    ["sweep", "0"], ["sweep", "11"], ["sweep", "trois"],
    ["sweep", "3", "turbo"], ["sweep", "3", "linear", "froid"], ["sweep", "3", ",", "greedy"],
])
def test_parse_args_rejects_invalid_input(argv):
    with pytest.raises(ValueError):
        sweep.parse_args(argv)


# --- exécution (run_fn factice : ni Docker ni LLM) ----------------------------


def test_run_sweep_runs_n_times_per_experiment_with_its_mode_and_profile():
    calls = []

    def fake_run(index, mode="linear", profile=None):
        calls.append((index, mode, profile))
        return make_run(0.1 * index)

    results = sweep.run_sweep(sweep.plan(["linear", "react"], ["greedy"]), 2, run_fn=fake_run)

    assert calls == [(1, "linear", "greedy"), (2, "linear", "greedy"),
                     (1, "react", "greedy"), (2, "react", "greedy")]
    assert [r["name"] for r in results] == ["linear-greedy", "react-greedy"]
    assert results[0]["summary"]["n_runs"] == 2


def test_run_sweep_reports_progress_after_every_experiment():
    seen = []
    sweep.run_sweep(
        sweep.plan(["linear"], ["greedy", "balanced"]), 1,
        run_fn=lambda i, mode="linear", profile=None: make_run(0.0),
        on_experiment_done=lambda results: seen.append([r["name"] for r in results]),
    )
    assert seen == [["linear-greedy"], ["linear-greedy", "linear-balanced"]]


# --- analyse -------------------------------------------------------------------


def summary_of(recalls: list[float], duration: float = 10.0) -> dict:
    return summarize_runs([make_run(r, duration) for r in recalls])


def test_compare_metric_identical_runs():
    result = sweep.compare_metric(summary_of([0.027] * 3), summary_of([0.027] * 3))
    assert result["verdict"] == "identique" and result["delta_recall"] == 0


def test_compare_metric_difference_above_the_noise_is_called_better_or_worse():
    low, high = summary_of([0.027, 0.027, 0.027]), summary_of([0.108, 0.108, 0.108])
    assert sweep.compare_metric(low, high)["verdict"] == "meilleur"
    assert sweep.compare_metric(high, low)["verdict"] == "moins bon"


def test_compare_metric_difference_inside_the_noise_is_not_a_finding():
    a = summary_of([0.027, 0.108, 0.054])   # moyenne 0.063, écart-type ~0.04
    b = summary_of([0.054, 0.081, 0.108])   # moyenne 0.081, écart-type ~0.027
    result = sweep.compare_metric(a, b)
    assert result["verdict"] == "dans le bruit"
    assert abs(result["delta_recall"]) <= result["noise"]


def test_compare_metric_needs_at_least_two_runs_on_each_side():
    result = sweep.compare_metric(summary_of([0.027]), summary_of([0.108, 0.108]))
    assert result["verdict"] == "indéterminé (N < 2)"


def test_compare_metric_reports_the_duration_gap():
    result = sweep.compare_metric(summary_of([0.1] * 2, 10.0), summary_of([0.1] * 2, 25.5))
    assert result["delta_duration_s"] == 15.5


def test_build_comparisons_asks_the_two_questions_of_the_plan():
    experiments = [
        make_experiment("linear", "greedy", [0.027, 0.027]),
        make_experiment("linear", "balanced", [0.054, 0.054]),
        make_experiment("react", "greedy", [0.081, 0.081]),
        make_experiment("react", "balanced", [0.027, 0.027]),
    ]
    got = [(c["factor"], c["from"], c["to"]) for c in sweep.build_comparisons(experiments)]
    assert got == [
        ("décodage", "linear-greedy", "linear-balanced"),
        ("décodage", "react-greedy", "react-balanced"),
        ("mode", "linear-greedy", "react-greedy"),
        ("mode", "linear-balanced", "react-balanced"),
    ]


def test_build_comparisons_skips_pairs_that_were_not_measured():
    only_linear = [make_experiment("linear", "greedy", [0.1]), make_experiment("linear", "balanced", [0.1])]
    assert [c["factor"] for c in sweep.build_comparisons(only_linear)] == ["décodage"]
    only_greedy = [make_experiment("linear", "greedy", [0.1]), make_experiment("react", "greedy", [0.1])]
    assert [c["factor"] for c in sweep.build_comparisons(only_greedy)] == ["mode"]
    assert sweep.build_comparisons([make_experiment("linear", "greedy", [0.1])]) == []


# --- présentation et sauvegarde ----------------------------------------------


def make_report() -> dict:
    results = [
        make_experiment("linear", "greedy", [0.027, 0.027]),
        make_experiment("react", "greedy", [0.05, 0.07], duration=40.0),
    ]
    return sweep.build_report(results, 2, model="llama3.1:8b")


def test_format_table_has_one_row_per_experiment():
    table = sweep.format_table(make_report())
    rows = table.splitlines()[2:]
    assert len(rows) == 2
    assert rows[0].startswith("| linear-greedy | 2 | 0.027 | 0.0 |")
    assert rows[1].startswith("| react-greedy | 2 | 0.06 |")


def test_format_comparisons_without_any_pair_says_so():
    report = sweep.build_report([make_experiment("linear", "greedy", [0.1])], 1)
    assert "Aucune paire comparable" in sweep.format_comparisons(report)


def test_save_writes_json_and_markdown(tmp_path, monkeypatch):
    monkeypatch.setattr(sweep, "EXPORT_DIR", tmp_path)
    out = sweep.save(make_report())

    assert out == tmp_path / "sweep.json"
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["model"] == "llama3.1:8b" and len(data["experiments"]) == 2
    assert data["comparisons"][0]["factor"] == "mode"
    markdown = (tmp_path / "sweep.md").read_text(encoding="utf-8")
    assert "react-greedy" in markdown and "heuristique" in markdown


def test_main_end_to_end_with_a_fake_runner(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sweep, "EXPORT_DIR", tmp_path)
    monkeypatch.setattr(
        sweep, "run_once",
        lambda index, mode="linear", profile=None: make_run(0.027 if mode == "linear" else 0.081),
    )

    assert sweep.main(["sweep", "2", "linear,react", "greedy"]) == 0

    data = json.loads((tmp_path / "sweep.json").read_text(encoding="utf-8"))
    assert [e["name"] for e in data["experiments"]] == ["linear-greedy", "react-greedy"]
    assert data["comparisons"][0]["verdict"] == "meilleur"
    assert "2 expérience(s) x 2 run(s) = 4" in capsys.readouterr().out


def test_main_rejects_bad_arguments_without_running_anything(monkeypatch, capsys):
    monkeypatch.setattr(sweep, "run_once", lambda *a, **k: pytest.fail("ne doit rien lancer"))
    assert sweep.main(["sweep", "3", "turbo"]) == 2
    assert "Usage" in capsys.readouterr().out