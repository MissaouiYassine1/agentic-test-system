from aitest.agent.loop import Agent, build_request
from aitest.agent.schema import AttackPayload
from aitest.executor.execute import ExecutionResult


def make_payload(**overrides) -> AttackPayload:
    data = dict(
        technique="broken_access_control", method="GET",
        endpoint="/rest/basket/{id}", parameter="id",
        payload_value="2", rationale="test",
    )
    return AttackPayload(**{**data, **overrides})


def test_build_request_substitutes_path_placeholder():
    method, url, kwargs = build_request(make_payload(), "http://127.0.0.1:3000")
    assert (method, url, kwargs) == ("GET", "http://127.0.0.1:3000/rest/basket/2", {})


def test_build_request_uses_query_param_for_get():
    payload = make_payload(endpoint="/rest/products/search", parameter="q", payload_value="x")
    _, url, kwargs = build_request(payload, "http://127.0.0.1:3000")
    assert url == "http://127.0.0.1:3000/rest/products/search"
    assert kwargs == {"params": {"q": "x"}}


def test_build_request_uses_json_body_for_post():
    payload = make_payload(method="POST", endpoint="/rest/user/login", parameter="email", payload_value="a@b.c")
    _, _, kwargs = build_request(payload, "http://127.0.0.1:3000")
    assert kwargs == {"json": {"email": "a@b.c"}}


class FakeExecutor:
    def __init__(self):
        self.calls = []

    def execute(self, method, url, technique="", rationale="", **kwargs):
        self.calls.append((method, url, technique, rationale, kwargs))
        return ExecutionResult(method=method, url=url, status_code=200, body="{}", latency_s=0.01)


def test_act_passes_technique_and_rationale_to_executor():
    fake_executor = FakeExecutor()
    agent = Agent(run_id="t", executor=fake_executor)

    obs = agent.act(make_payload())

    assert obs.result.status_code == 200
    method, url, technique, rationale, _ = fake_executor.calls[0]
    assert (technique, rationale) == ("broken_access_control", "test")


def test_run_technique_plans_then_acts_on_every_payload(monkeypatch):
    fake_executor = FakeExecutor()
    agent = Agent(run_id="t", executor=fake_executor)
    fake_plan = type("Plan", (), {"payloads": [make_payload(), make_payload(payload_value="3")]})()
    monkeypatch.setattr(agent, "plan", lambda technique: fake_plan)

    observations = agent.run_technique("broken_access_control")

    assert len(observations) == 2
    assert len(fake_executor.calls) == 2