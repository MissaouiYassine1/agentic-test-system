"""Lance l'agent N fois (cible remise à zéro à chaque fois) pour mesurer
coût, durée et reproductibilité : un LLM n'est pas déterministe, un seul
run ne prouve donc rien.

Usage :  python -m aitest.agent.run_n <n> [linear|react] [greedy|balanced|creative]

Mode et profil s'appliquent identiquement aux N runs -- comparer un mode
ou un profil à un autre se fait en lançant cette commande une fois par
valeur à comparer (phase 10.11), pas en les mélangeant dans un seul lot.
"""

import json
import statistics
import sys
import time
from pathlib import Path

from aitest.agent.budget import cost_so_far
from aitest.agent.config import AgentConfig
from aitest.agent.prompts import TECHNIQUE_PROMPTS
from aitest.agent.report import write_report, write_run_config
from aitest.agent.run_all import MODES, execute_run
from aitest.baseline.run_zap import reset_target
from aitest.eval.oracle import main as oracle_main
from aitest.llm.factory import create_llm, override_sampling

EXPORT_DIR = Path("data/eval")


def run_once(index: int, mode: str = "linear", profile: str | None = None) -> dict:
    run_id = f"agent_repro_{index}"
    reset_target()

    config = AgentConfig.from_env()
    sampling = override_sampling(profile=profile) if profile else None
    llm = create_llm(run_id=run_id, override_sampling=sampling)

    started = time.monotonic()
    step_results, budget_exhausted = execute_run(run_id, mode, llm, config)
    duration = time.monotonic() - started

    write_report(step_results, run_id=run_id)
    write_run_config(
        run_id, mode=mode, model=llm.model, provider=llm.name,
        sampling=(llm.sampling.to_options() if llm.sampling else {}),
        config=config, techniques=list(TECHNIQUE_PROMPTS),
    )
    oracle_main(["oracle", run_id])
    solved = json.loads((Path("data/baseline") / f"{run_id}_solved.json").read_text(encoding="utf-8"))

    return {
        "run_id": run_id,
        "mode": mode,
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
    mode = argv[2] if len(argv) > 2 else "linear"
    if mode not in MODES:
        print(f"Mode inconnu : {mode!r}. Choix : {', '.join(MODES)}")
        return 2
    profile = argv[3] if len(argv) > 3 else None

    runs = [run_once(i, mode=mode, profile=profile) for i in range(1, n + 1)]
    summary = summarize_runs(runs)
    summary["mode"] = mode
    summary["profile"] = profile or ""

    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    out = EXPORT_DIR / "reproducibility.json"
    out.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"{n} exécution(s) (mode={mode}) -> {out}")
    print(f"Rappel : moyenne {summary['recall']['mean']}, écart-type {summary['recall']['stdev']}")
    print(f"Durée  : moyenne {summary['duration_s']['mean']}s, écart-type {summary['duration_s']['stdev']}s")
    print(f"Coût total estimé : ${summary['total_cost_usd']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))