"""Paramètres de décodage : profils, variables d'environnement, surcharges."""

import pytest

from aitest.llm.base import GREEDY, PROFILES, SamplingParams, get_profile
from aitest.llm.factory import _sampling_from_env, override_sampling

ENV_VARS = [
    "LLM_PROFILE", "LLM_TEMPERATURE", "LLM_TOP_K", "LLM_TOP_P", "LLM_MIN_P",
    "LLM_SEED", "LLM_REPEAT_PENALTY", "LLM_PRESENCE_PENALTY",
    "LLM_FREQUENCY_PENALTY", "LLM_NUM_CTX", "LLM_STOP",
]


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for var in ENV_VARS:
        monkeypatch.delenv(var, raising=False)


def test_to_options_keeps_only_defined_fields():
    assert SamplingParams().to_options() == {}
    assert SamplingParams(temperature=0.5, stop=("a", "b")).to_options() == {
        "temperature": 0.5,
        "stop": ["a", "b"],
    }


def test_temperature_zero_is_kept_not_dropped():
    # 0.0 est une vraie valeur (greedy) : elle ne doit pas être confondue avec None.
    assert GREEDY.to_options() == {"temperature": 0.0, "top_k": 1}


def test_known_profiles():
    assert set(PROFILES) == {"greedy", "balanced", "creative"}
    assert get_profile("greedy") == GREEDY
    assert get_profile("creative").temperature > get_profile("balanced").temperature


def test_unknown_profile_lists_choices():
    with pytest.raises(ValueError, match="greedy"):
        get_profile("turbo")


def test_env_without_variables_means_no_sampling():
    assert _sampling_from_env() is None


def test_env_profile_is_the_base(monkeypatch):
    monkeypatch.setenv("LLM_PROFILE", "greedy")
    assert _sampling_from_env() == GREEDY


def test_env_variable_overrides_profile_field(monkeypatch):
    monkeypatch.setenv("LLM_PROFILE", "balanced")
    monkeypatch.setenv("LLM_TEMPERATURE", "0.2")
    params = _sampling_from_env()
    assert params.temperature == 0.2
    assert params.top_k == get_profile("balanced").top_k


def test_env_integer_like_temperature_is_a_float(monkeypatch):
    monkeypatch.setenv("LLM_TEMPERATURE", "1")
    assert _sampling_from_env().temperature == 1.0


def test_env_new_parameters_and_stop(monkeypatch):
    monkeypatch.setenv("LLM_MIN_P", "0.05")
    monkeypatch.setenv("LLM_NUM_CTX", "8192")
    monkeypatch.setenv("LLM_STOP", "###|FIN")
    params = _sampling_from_env()
    assert (params.min_p, params.num_ctx, params.stop) == (0.05, 8192, ("###", "FIN"))


def test_env_invalid_value_is_an_explicit_error(monkeypatch):
    monkeypatch.setenv("LLM_TOP_K", "beaucoup")
    with pytest.raises(ValueError, match="LLM_TOP_K"):
        _sampling_from_env()


def test_override_without_values_is_none():
    assert override_sampling() is None


def test_override_profile_then_field():
    params = override_sampling(profile="creative", temperature=0.4)
    assert params.temperature == 0.4
    assert params.top_k == get_profile("creative").top_k