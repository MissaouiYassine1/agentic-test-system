"""AgentConfig : défauts, variables d'environnement, validation."""

import pytest

from aitest.agent.config import AgentConfig

ENV_VARS = [
    "MAX_STEPS", "MAX_COST_USD", "AGENT_MAX_ITERATIONS", "AGENT_PATIENCE",
    "AGENT_HISTORY_WINDOW", "AGENT_OBSERVATION_MAX_CHARS", "AGENT_MAX_RETRIES",
    "AGENT_RETRY_TEMP_BUMP",
]


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for var in ENV_VARS:
        monkeypatch.delenv(var, raising=False)


def test_defaults_without_environment():
    config = AgentConfig.from_env()
    assert config == AgentConfig()
    assert (config.max_steps, config.max_cost_usd, config.max_retries) == (20, 1.0, 2)


def test_environment_overrides_each_field(monkeypatch):
    monkeypatch.setenv("MAX_STEPS", "5")
    monkeypatch.setenv("AGENT_MAX_ITERATIONS", "12")
    monkeypatch.setenv("AGENT_PATIENCE", "2")
    monkeypatch.setenv("AGENT_HISTORY_WINDOW", "3")
    monkeypatch.setenv("AGENT_OBSERVATION_MAX_CHARS", "200")
    monkeypatch.setenv("AGENT_MAX_RETRIES", "4")
    monkeypatch.setenv("AGENT_RETRY_TEMP_BUMP", "0.1")

    config = AgentConfig.from_env()

    assert (config.max_steps, config.max_iterations, config.patience) == (5, 12, 2)
    assert (config.history_window, config.observation_max_chars) == (3, 200)
    assert (config.max_retries, config.retry_temperature_bump) == (4, 0.1)


def test_blank_variable_keeps_default(monkeypatch):
    monkeypatch.setenv("MAX_STEPS", "")
    assert AgentConfig.from_env().max_steps == 20


def test_invalid_value_names_the_variable(monkeypatch):
    monkeypatch.setenv("AGENT_PATIENCE", "beaucoup")
    with pytest.raises(ValueError, match="AGENT_PATIENCE"):
        AgentConfig.from_env()


@pytest.mark.parametrize("field", [
    "max_steps", "max_iterations", "patience", "history_window", "observation_max_chars",
])
def test_counts_must_be_positive(field):
    with pytest.raises(ValueError, match=field):
        AgentConfig(**{field: 0})


def test_negative_retries_bump_or_cost_are_rejected():
    for bad in ({"max_retries": -1}, {"retry_temperature_bump": -0.1}, {"max_cost_usd": -1}):
        with pytest.raises(ValueError):
            AgentConfig(**bad)


def test_zero_retries_and_zero_bump_are_allowed():
    config = AgentConfig(max_retries=0, retry_temperature_bump=0.0)
    assert (config.max_retries, config.retry_temperature_bump) == (0, 0.0)