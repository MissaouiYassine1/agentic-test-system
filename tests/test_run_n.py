from aitest.agent.run_n import summarize_runs


def make_run(duration: float, recall: float, cost: float) -> dict:
    return {"run_id": "r", "duration_s": duration, "cost_usd": cost, "findings": 0, "recall": recall, "budget_exhausted": False}


def test_summarize_runs_computes_mean_and_stdev():
    runs = [make_run(10, 0.2, 0.0), make_run(12, 0.4, 0.0), make_run(14, 0.3, 0.0)]
    summary = summarize_runs(runs)

    assert summary["n_runs"] == 3
    assert summary["duration_s"]["mean"] == 12.0
    assert summary["recall"]["mean"] == 0.3
    assert summary["total_cost_usd"] == 0.0


def test_summarize_runs_handles_a_single_run_without_stdev_error():
    summary = summarize_runs([make_run(10, 0.2, 0.0)])
    assert (summary["duration_s"]["stdev"], summary["recall"]["stdev"]) == (0.0, 0.0)