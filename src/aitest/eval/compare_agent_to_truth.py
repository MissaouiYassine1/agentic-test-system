"""Compare les findings de l'agent à la vérité terrain réelle (oracle).

Usage :  python -m aitest.eval.compare_agent_to_truth <run_id>
"""

import json
import sys
from pathlib import Path

from aitest.eval.metrics import compute_metrics, summarize

EXPORT_DIR = Path("data/eval")


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("Usage : python -m aitest.eval.compare_agent_to_truth <run_id>")
        return 2

    run_id = argv[1]
    oracle_path = Path("data/baseline") / f"{run_id}_solved.json"
    findings_path = Path("data/agent") / f"{run_id}_findings.json"
    if not oracle_path.exists() or not findings_path.exists():
        print(f"Fichiers manquants : {oracle_path} et/ou {findings_path} (lancer run_all d'abord)")
        return 1

    metrics = compute_metrics(oracle_path, findings_path)
    summary = summarize(metrics)

    for m in metrics:
        print(f"{m.category:<25} résolu réellement={m.solved_for_real!s:<5} "
              f"signalé par l'agent={m.reported_by_agent!s:<5} -> {m.verdict}")
    print(f"TP={summary['tp']} FP={summary['fp']} FN={summary['fn']} TN={summary['tn']} "
          f"precision={summary['precision']} recall={summary['recall']}")

    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    out = EXPORT_DIR / f"{run_id}_category_metrics.json"
    out.write_text(
        json.dumps(
            {"metrics": [m.__dict__ | {"verdict": m.verdict} for m in metrics], "summary": summary},
            indent=2, ensure_ascii=False,
        ) + "\n",
        encoding="utf-8",
    )
    print(f"-> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))