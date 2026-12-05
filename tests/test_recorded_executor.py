from aitest.executor.evidence import MAX_BODY_CHARS, read_records
from aitest.executor.execute import ExecutionResult
from aitest.executor.recorded import RecordedExecutor


class FakeExecutor:
    def execute(self, method, url, **kwargs):
        return ExecutionResult(
            method=method, url=url, status_code=200, body="x" * 1000, latency_s=0.2
        )


def test_recorded_executor_writes_truncated_evidence(tmp_path):
    path = tmp_path / "requests.jsonl"
    recorded = RecordedExecutor(FakeExecutor(), run_id="r1", evidence_path=path)

    result = recorded.execute(
        "GET", "http://127.0.0.1:3000/rest/products/search",
        technique="sql_injection", rationale="test",
    )

    assert result.status_code == 200
    record = read_records(path)[0]
    assert (record.run_id, record.technique, record.rationale) == ("r1", "sql_injection", "test")
    assert len(record.response_body) == MAX_BODY_CHARS