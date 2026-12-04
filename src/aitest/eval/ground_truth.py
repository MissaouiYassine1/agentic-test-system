"""Extrait la vérité terrain (challenges Juice Shop) dans un JSON versionné.

Usage :  python -m aitest.eval.ground_truth
"""

import json
import os
import sys
from collections import Counter
from pathlib import Path

import httpx
from dotenv import load_dotenv
from pydantic import BaseModel

load_dotenv()

BASE_URL = os.getenv("TARGET_BASE_URL", "http://127.0.0.1:3000")
OUTPUT = Path("data/ground_truth/challenges.json")

# Catégories de notre périmètre (voir docs/scope.md, section 4).
# Les noms exacts sont affichés à l'exécution : les ajuster si besoin.
IN_SCOPE_CATEGORIES = {
    "Injection",
    "Broken Access Control",
    "Broken Authentication",
}


class Challenge(BaseModel):
    """Vue réduite d'un challenge : seuls les champs utiles à l'évaluation.

    Pydantic ignore les champs en trop renvoyés par l'API : on ne dépend
    que de ce qu'on déclare ici.
    """

    key: str
    name: str
    category: str
    difficulty: int
    description: str


def fetch_version(base_url: str) -> str:
    response = httpx.get(f"{base_url}/rest/admin/application-version", timeout=10)
    response.raise_for_status()
    return response.json()["version"]


def fetch_challenges(base_url: str) -> list[Challenge]:
    response = httpx.get(f"{base_url}/api/Challenges/", timeout=10)
    response.raise_for_status()
    return [Challenge(**item) for item in response.json()["data"]]


def main() -> int:
    challenges = fetch_challenges(BASE_URL)

    print("Catégories trouvées sur la cible :")
    for category, count in sorted(Counter(c.category for c in challenges).items()):
        print(f"  - {category}: {count}")

    selected = sorted(
        (c for c in challenges if c.category in IN_SCOPE_CATEGORIES),
        key=lambda c: c.key,  # tri stable : diffs Git lisibles
    )
    if not selected:
        print("Aucun challenge dans le périmètre : vérifier IN_SCOPE_CATEGORIES.")
        return 1

    payload = {
        "juice_shop_version": fetch_version(BASE_URL),
        "categories_in_scope": sorted(IN_SCOPE_CATEGORIES),
        "challenges": [c.model_dump() for c in selected],
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"{len(selected)} challenges enregistrés dans {OUTPUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())