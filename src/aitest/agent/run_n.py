"""Lance l'agent N fois (cible remise à zéro à chaque fois) pour mesurer
coût, durée et reproductibilité : un LLM n'est pas déterministe, un seul
run ne prouve donc rien.

Usage :  python -m aitest.agent.run_n <n>
"""

import json
import statistics
import sys
import time
from pathlib import Path

from aitest.agent.budget import cost_so_far
from aitest.agent.loop import Agent
from aitest.agent.prompts import TECHNIQUE_PROMPTS
from aitest.agent.report import write_report
from aitest.baseline.run_zap import reset_target
from aitest.eval.oracle import main as oracle_main

EXPORT_DIR = Path("data/eval")


def run_once(index: int) -> dict:
    run_id = f"agent_repro_{index}"
    reset_target()
    agent = Agent(run_id=run_id)

    started = time.monotonic()
    step_results, budget_exhausted = agent.run(list(TECHNIQUE_PROMPTS))
    duration = time.monotonic() - started

    write_report(step_results, run_id=run_id)
    oracle_main(["oracle", run_id])
    solved = json.loads((Path("data/baseline") / f"{run_id}_solved.json").read_text(encoding="utf-8"))

    return {
        "run_id": run_id,
        "duration_s": round(duration, 1),
        "cost_usd": round(cost_so_far(run_id), 4),
        "findings": sum(1 for r in step_results if r.finding is not None),
        "recall": solved["recall"],
        "budget_exhausted": budget_exhausted,
    }


def summarize_runs(runs: list[dict]) -> dict:
    """Pure : agrège des résultats de runs déjà obtenus. Testable sans
    Docker ni LLM (voir tests/test_run_n.py)."""
    n = len(runs)
    durations = [r["duration_s"] for r in runs]
    recalls = [r["recall"] for r in runs]
    return {
        "n_runs": n,
        "runs": runs,
        "duration_s": {
            "mean": round(statistics.mean(durations), 1),
            "stdev": round(statistics.stdev(durations), 1) if n > 1 else 0.0,
        },
        "recall": {
            "mean": round(statistics.mean(recalls), 3),
            "stdev": round(statistics.stdev(recalls), 3) if n > 1 else 0.0,
        },
        "total_cost_usd": round(sum(r["cost_usd"] for r in runs), 4),
    }


def main(argv: list[str]) -> int:
    n = int(argv[1]) if len(argv) > 1 else 3
    runs = [run_once(i) for i in range(1, n + 1)]
    summary = summarize_runs(runs)

    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    out = EXPORT_DIR / "reproducibility.json"
    out.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"{n} exécution(s) -> {out}")
    print(f"Rappel : moyenne {summary['recall']['mean']}, écart-type {summary['recall']['stdev']}")
    print(f"Durée  : moyenne {summary['duration_s']['mean']}s, écart-type {summary['duration_s']['stdev']}s")
    print(f"Coût total estimé : ${summary['total_cost_usd']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))