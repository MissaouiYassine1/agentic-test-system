"""Compare les findings de l'agent à ceux de ZAP : recoupements et
différences, à la granularité (catégorie, endpoint) — pas du paramètre ni
de la sévérité, pour rester robuste à de petites différences de
formulation entre les deux sources.

Usage :  python -m aitest.eval.compare_agent_to_zap <run_id> [zap_mode]
"""

import json
import sys
from pathlib import Path

EXPORT_DIR = Path("data/eval")


def load_keys(path: Path) -> set[tuple[str, str]]:
    findings = json.loads(path.read_text(encoding="utf-8"))
    return {(f["category"], f["endpoint"]) for f in findings}


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("Usage : python -m aitest.eval.compare_agent_to_zap <run_id> [zap_mode]")
        return 2

    run_id = argv[1]
    zap_mode = argv[2] if len(argv) > 2 else "full"
    agent_path = Path("data/agent") / f"{run_id}_findings.json"
    zap_path = Path("data/baseline") / f"zap_{zap_mode}_findings.json"
    if not agent_path.exists() or not zap_path.exists():
        print(f"Fichiers manquants : {agent_path} et/ou {zap_path}")
        return 1

    agent_keys = load_keys(agent_path)
    zap_keys = load_keys(zap_path)
    common = sorted(agent_keys & zap_keys)
    agent_only = sorted(agent_keys - zap_keys)
    zap_only = sorted(zap_keys - agent_keys)

    print(f"Communs    : {len(common)}")
    print(f"Agent seul : {len(agent_only)}")
    print(f"ZAP seul   : {len(zap_only)}")

    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    out = EXPORT_DIR / f"{run_id}_vs_zap.json"
    out.write_text(
        json.dumps({"common": common, "agent_only": agent_only, "zap_only": zap_only}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"-> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))