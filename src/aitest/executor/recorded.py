"""Décorateur : enregistre chaque exécution comme preuve (requête + réponse)."""

from pathlib import Path

from aitest.executor.evidence import (
    EVIDENCE_PATH,
    MAX_BODY_CHARS,
    ExecutionRecord,
    append_record,
    utc_now,
)
from aitest.executor.execute import ExecutionResult


class RecordedExecutor:
    def __init__(self, executor, run_id: str, evidence_path: Path = EVIDENCE_PATH) -> None:
        self._executor = executor
        self._run_id = run_id
        self._evidence_path = evidence_path

    def execute(
        self, method: str, url: str, technique: str = "", rationale: str = "", **kwargs,
    ) -> ExecutionResult:
        result = self._executor.execute(method, url, **kwargs)
        append_record(
            ExecutionRecord(
                timestamp=utc_now(), run_id=self._run_id,
                technique=technique, rationale=rationale,
                method=result.method, url=result.url,
                status_code=result.status_code,
                response_body=result.body[:MAX_BODY_CHARS],
                latency_s=result.latency_s,
            ),
            self._evidence_path,
        )
        return result