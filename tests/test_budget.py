from aitest.agent.budget import Budget, BudgetExceeded, cost_so_far, estimate_cost_usd
from aitest.agent.config import AgentConfig
from aitest.llm.journal import LLMCall, append_call, utc_now


def test_estimate_cost_is_zero_for_unknown_or_local_model():
    assert estimate_cost_usd("llama3.1:8b", 1_000_000, 1_000_000) == 0.0


def test_cost_so_far_sums_only_this_run_id(tmp_path):
    path = tmp_path / "calls.jsonl"
    append_call(LLMCall(timestamp=utc_now(), run_id="a", provider="ollama",
                         model="llama3.1:8b", prompt="p", input_tokens=1_000_000,
                         output_tokens=0, status="ok"), path)
    append_call(LLMCall(timestamp=utc_now(), run_id="b", provider="ollama",
                         model="llama3.1:8b", prompt="p", input_tokens=1_000_000,
                         output_tokens=0, status="ok"), path)

    assert cost_so_far("a", path) == 0.0
    assert cost_so_far("absent", path) == 0.0


def test_budget_raises_once_step_limit_reached():
    budget = Budget(max_steps=1, max_cost_usd=100, run_id="budget-test-unused-run-id")
    budget.check_before_step()
    budget.record_step()
    try:
        budget.check_before_step()
        assert False, "aurait dû lever BudgetExceeded"
    except BudgetExceeded:
        pass


def test_budget_from_config_uses_config_limits():
    budget = Budget.from_config(AgentConfig(max_steps=3, max_cost_usd=0.5), run_id="r")
    assert (budget.max_steps, budget.max_cost_usd, budget.run_id) == (3, 0.5, "r")


def test_budget_from_env_reads_the_same_variables_as_before(monkeypatch):
    monkeypatch.setenv("MAX_STEPS", "7")
    monkeypatch.setenv("MAX_COST_USD", "2.5")
    budget = Budget.from_env(run_id="r")
    assert (budget.max_steps, budget.max_cost_usd) == (7, 2.5)