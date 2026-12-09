from aitest.agent.budget import Budget
from aitest.agent.loop import Agent, build_request
from aitest.agent.schema import AttackPayload, AttackPlan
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


def make_plan(n: int) -> AttackPlan:
    return AttackPlan(payloads=[make_payload(payload_value=str(i)) for i in range(n)])


def test_act_passes_technique_and_rationale_and_judges_the_response():
    fake_executor = FakeExecutor()
    budget = Budget(max_steps=100, max_cost_usd=100, run_id="test-act")
    agent = Agent(run_id="t", executor=fake_executor, budget=budget)

    step = agent.act(make_payload())

    method, url, technique, rationale, _ = fake_executor.calls[0]
    assert (technique, rationale) == ("broken_access_control", "test")
    assert step.finding is not None


def test_run_technique_plans_then_acts_on_every_payload(monkeypatch):
    fake_executor = FakeExecutor()
    budget = Budget(max_steps=100, max_cost_usd=100, run_id="test-run-technique")
    agent = Agent(run_id="t", executor=fake_executor, budget=budget)
    monkeypatch.setattr(
        "aitest.agent.loop.generate_for_technique", lambda technique, run_id, **kwargs: make_plan(2)
    )

    steps = agent.run_technique("broken_access_control")

    assert len(steps) == 2
    assert len(fake_executor.calls) == 2


def test_run_stops_when_step_budget_is_exhausted(monkeypatch):
    fake_executor = FakeExecutor()
    budget = Budget(max_steps=2, max_cost_usd=100, run_id="test-budget-stop")
    agent = Agent(run_id="t", executor=fake_executor, budget=budget)
    monkeypatch.setattr(
        "aitest.agent.loop.generate_for_technique", lambda technique, run_id, **kwargs: make_plan(2)
    )

    results, exhausted = agent.run(["broken_access_control", "sql_injection"])

    assert exhausted is True
    assert len(results) == 1
    assert len(fake_executor.calls) == 1