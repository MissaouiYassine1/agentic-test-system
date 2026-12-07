import json

from aitest.agent.judge import Observation
from aitest.agent.loop import StepResult
from aitest.agent.report import write_report
from aitest.agent.schema import AttackPayload
from aitest.executor.execute import ExecutionResult
from aitest.findings import Category, Finding


def make_step(endpoint: str, with_finding: bool) -> StepResult:
    payload = AttackPayload(
        technique="sql_injection", method="GET", endpoint=endpoint,
        parameter="q", payload_value="x", rationale="r",
    )
    result = ExecutionResult(method="GET", url=f"http://127.0.0.1:3000{endpoint}", status_code=200, body="{}", latency_s=0.1)
    observation = Observation(payload=payload, result=result)
    finding = None
    if with_finding:
        finding = Finding(
            source="agent", category=Category.INJECTION, method="GET",
            endpoint=endpoint, parameter="q", severity="medium", evidence="x",
        )
    return StepResult(observation=observation, finding=finding)


def test_write_report_keeps_only_findings_and_sorts_them(tmp_path, monkeypatch):
    import aitest.agent.report as report_module
    monkeypatch.setattr(report_module, "EXPORT_DIR", tmp_path)

    steps = [make_step("/b", with_finding=True), make_step("/a", with_finding=True), make_step("/c", with_finding=False)]
    out = write_report(steps, run_id="test_run")

    data = json.loads(out.read_text(encoding="utf-8"))
    assert [f["endpoint"] for f in data] == ["/a", "/b"]