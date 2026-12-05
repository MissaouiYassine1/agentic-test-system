"""Preuve d'exécution : chaque requête envoyée et sa réponse, journalisées.

Même logique que le journal de prompts (phase 3.2) : une ligne JSONL par
exécution. Les corps de réponse volumineux sont tronqués.
"""

from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel

EVIDENCE_PATH = Path("runs/executor/requests.jsonl")
MAX_BODY_CHARS = 500


class ExecutionRecord(BaseModel):
    timestamp: str
    run_id: str
    technique: str = ""
    rationale: str = ""
    method: str
    url: str
    status_code: int
    response_body: str
    latency_s: float


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def append_record(record: ExecutionRecord, path: Path = EVIDENCE_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(record.model_dump_json() + "\n")


def read_records(path: Path = EVIDENCE_PATH) -> list[ExecutionRecord]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return [ExecutionRecord.model_validate_json(line) for line in f if line.strip()]