"""Oracle : relève les challenges Juice Shop résolus (preuves d'exploitation).

Usage :  python -m aitest.eval.oracle <étiquette>      ex. zap_full
À lancer juste après un run, SANS réinitialiser la cible entre-temps.
"""

import json
import os
import sys
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv()

BASE_URL = os.getenv("TARGET_BASE_URL", "http://127.0.0.1:3000")
GROUND_TRUTH = Path("data/ground_truth/challenges.json")
EXPORT_DIR = Path("data/baseline")


def solved_keys(base_url: str) -> set[str]:
    response = httpx.get(f"{base_url}/api/Challenges/", timeout=10)
    response.raise_for_status()
    return {c["key"] for c in response.json()["data"] if c["solved"]}


def main(argv: list[str]) -> int:
    label = argv[1] if len(argv) > 1 else "run"
    truth = json.loads(GROUND_TRUTH.read_text(encoding="utf-8"))
    in_scope = {c["key"] for c in truth["challenges"]}

    found = sorted(solved_keys(BASE_URL) & in_scope)
    result = {
        "label": label,
        "juice_shop_version": truth["juice_shop_version"],
        "solved_in_scope": found,
        "total_in_scope": len(in_scope),
        "recall": round(len(found) / len(in_scope), 3),
    }
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    out = EXPORT_DIR / f"{label}_solved.json"
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(found)}/{len(in_scope)} challenges du périmètre résolus (rappel {result['recall']}) -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))