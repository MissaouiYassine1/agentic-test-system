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
    # Sous-ensemble atteignable avec les endpoints actuels (voir
    # ground_truth.REACHABLE_KEYS et targets.py). "reachable" est absent
    # sur un fichier de vérité terrain généré avant ce correctif -> False
    # par défaut, jamais une exception.
    reachable = {c["key"] for c in truth["challenges"] if c.get("reachable", False)}

    solved = solved_keys(BASE_URL)
    found_all = sorted(solved & in_scope)
    found_reachable = sorted(solved & reachable)

    # "recall"/"solved_in_scope"/"total_in_scope" restent le nom historique
    # utilisé par run_n.py et sweep.py, mais portent maintenant la mesure
    # pertinente (sur le sous-ensemble atteignable) : sur les 37 challenges
    # du périmètre large, la plupart demandent un autre mécanisme (CSRF,
    # 2FA, chatbot, NoSQL...) que nos 7 endpoints ne peuvent pas résoudre,
    # ce qui écrasait le rappel à ~0 quelle que soit la qualité de l'IA.
    # Le détail du calcul brut sur les 37 reste disponible sous les clés
    # *_all pour mémoire/traçabilité.
    recall = round(len(found_reachable) / len(reachable), 3) if reachable else None
    recall_all = round(len(found_all) / len(in_scope), 3) if in_scope else None

    result = {
        "label": label,
        "juice_shop_version": truth["juice_shop_version"],
        "solved_in_scope": found_reachable,
        "total_in_scope": len(reachable),
        "recall": recall,
        "solved_all_in_scope": found_all,
        "total_all_in_scope": len(in_scope),
        "recall_all": recall_all,
    }
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    out = EXPORT_DIR / f"{label}_solved.json"
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"{len(found_reachable)}/{len(reachable)} challenges atteignables résolus "
        f"(rappel {recall}) ; {len(found_all)}/{len(in_scope)} sur le périmètre large "
        f"(rappel brut {recall_all}) -> {out}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))