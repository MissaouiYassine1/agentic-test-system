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


def test_write_run_config_records_mode_model_sampling_and_agent_config(tmp_path, monkeypatch):
    import aitest.agent.report as report_module
    from aitest.agent.config import AgentConfig
    from aitest.agent.report import write_run_config
    monkeypatch.setattr(report_module, "EXPORT_DIR", tmp_path)

    config = AgentConfig(max_iterations=5, patience=2)
    out = write_run_config(
        "run1", mode="react", model="llama3.1:8b", provider="ollama",
        sampling={"temperature": 0.7, "top_k": 40}, config=config,
        techniques=["sql_injection"],
    )

    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["mode"] == "react"
    assert data["sampling"] == {"temperature": 0.7, "top_k": 40}
    assert data["agent_config"]["max_iterations"] == 5
    assert data["agent_config"]["patience"] == 2
    assert data["techniques"] == ["sql_injection"]


def test_write_report_exports_only_findings_sorted(tmp_path, monkeypatch):
    import aitest.agent.report as report_module
    monkeypatch.setattr(report_module, "EXPORT_DIR", tmp_path)

    steps = [
        make_step("/rest/products/search", with_finding=True),
        make_step("/api/Users", with_finding=False),
        make_step("/api/Feedbacks", with_finding=True),
    ]
    out = write_report(steps, run_id="run1")

    assert out == tmp_path / "run1_findings.json"
    data = json.loads(out.read_text(encoding="utf-8"))
    assert [f["endpoint"] for f in data] == ["/api/Feedbacks", "/rest/products/search"]


def test_write_report_dedupes_identical_findings(tmp_path, monkeypatch):
    """Plusieurs tentatives qui produisent le même (catégorie, méthode,
    endpoint, paramètre) ne doivent compter qu'une fois dans le rapport :
    constaté en pratique (8 findings 'SQLITE_ERROR' identiques sur le même
    endpoint dans un run réel, agent_run_findings.json)."""
    import aitest.agent.report as report_module
    monkeypatch.setattr(report_module, "EXPORT_DIR", tmp_path)

    steps = [
        make_step("/rest/products/search", with_finding=True),
        make_step("/rest/products/search", with_finding=True),
        make_step("/rest/products/search", with_finding=True),
    ]
    out = write_report(steps, run_id="run2")

    data = json.loads(out.read_text(encoding="utf-8"))
    assert len(data) == 1