"""Export du journal des appels LLM vers data/prompts/journal.jsonl.

Lit runs/llm/calls.jsonl, filtre les champs utiles et écrit un fichier
versionné en data/prompts/journal.jsonl.
"""

import json
import sys
from pathlib import Path

INPUT_FILE = Path("runs/llm/calls.jsonl")
OUTPUT_FILE = Path("data/prompts/journal.jsonl")

# Techniques connues extraites des prompts du projet
KNOWN_TECHNIQUES = [
    "sql_injection",
    "broken_access_control",
    "broken_authentication",
]

# Extraction du nom de technique depuis le prompt
def extract_technique(prompt: str) -> str | None:
    """Essaie de trouver le nom de technique dans le prompt."""
    prompt_lower = prompt.lower()
    for tech in KNOWN_TECHNIQUES:
        if tech in prompt_lower:
            return tech
    return None


def _compute_valid_first_try(entry: dict) -> bool:
    """Détermine si le premier essai a été valide.

    Priority :
    1. champ `status` existant (ok = valide)
    2. champ `valid_first_try` existant
    3. False par défaut
    """
    status = entry.get("status")
    if status is not None:
        return status == "ok"
    return bool(entry.get("valid_first_try", False))


def main() -> None:
    input_path = Path(INPUT_FILE)
    output_path = Path(OUTPUT_FILE)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    calls: list[dict] = []
    valid_count = 0
    total_count = 0

    if not input_path.exists():
        print(f"⚠️  Fichier introuvable : {input_path}", file=sys.stderr)
        sys.exit(1)

    with open(input_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            total_count += 1

            # Extraire la technique depuis le prompt
            technique = extract_technique(entry.get("prompt", ""))

            # Déterminer valid_first_try (depuis status ou champ existant)
            valid_first_try = _compute_valid_first_try(entry)

            # Filtrer les champs souhaités
            filtered = {
                "timestamp": entry.get("timestamp"),
                "technique": technique,
                "mode": entry.get("run_id", ""),
                "system": entry.get("system", ""),
                "prompt": entry.get("prompt", ""),
                "response": entry.get("response", ""),
                "valid_first_try": valid_first_try,
            }
            calls.append(filtered)

            if valid_first_try:
                valid_count += 1

    with open(output_path, "w", encoding="utf-8") as f:
        for call in calls:
            f.write(json.dumps(call, ensure_ascii=False) + "\n")

    invalid_count = total_count - valid_count
    print(f"[OK] Export terminé : {total_count} appels lus, {valid_count} sorties valides "
          f"au premier essai, {invalid_count} invalides.")
    print(f"[OK] Journal écrit dans {output_path}")


if __name__ == "__main__":
    main()