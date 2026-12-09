"""Journal des appels au LLM (JSONL) : un appel = une ligne.

Le journal de prompts est un livrable du projet et la base de l'évaluation
(coût, durée, erreurs, paramètres de décodage). Il ne contient JAMAIS de
clé d'API.
"""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel

JOURNAL_PATH = Path("runs/llm/calls.jsonl")


class LLMCall(BaseModel):
    timestamp: str
    run_id: str
    provider: str
    model: str
    system: str = ""
    prompt: str
    response: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    latency_s: float = 0.0
    status: str = "ok"  # "ok" | "error"
    error: str = ""
    # Paramètres de décodage réellement envoyés (seulement les non-None).
    # Valeur par défaut {} : les anciennes lignes du journal, écrites avant
    # ce champ, restent lisibles par read_calls().
    sampling: dict[str, Any] = {}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def append_call(call: LLMCall, path: Path = JOURNAL_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(call.model_dump_json() + "\n")


def read_calls(path: Path = JOURNAL_PATH) -> list[LLMCall]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return [LLMCall.model_validate_json(line) for line in f if line.strip()]