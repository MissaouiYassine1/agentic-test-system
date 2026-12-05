from aitest.executor.evidence import ExecutionRecord, append_record, read_records, utc_now


def make_record(**overrides) -> ExecutionRecord:
    data = dict(
        timestamp=utc_now(), run_id="r1", method="GET",
        url="http://127.0.0.1:3000/x", status_code=200,
        response_body="ok", latency_s=0.1,
    )
    return ExecutionRecord(**{**data, **overrides})


def test_append_then_read_keeps_order(tmp_path):
    path = tmp_path / "requests.jsonl"
    append_record(make_record(url="/a"), path)
    append_record(make_record(url="/b"), path)
    assert [r.url for r in read_records(path)] == ["/a", "/b"]


def test_read_missing_file_returns_empty(tmp_path):
    assert read_records(tmp_path / "absent.jsonl") == []