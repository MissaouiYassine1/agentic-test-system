"""Test d'intégration : un vrai appel à Ollama, par technique disponible."""

import pytest

from aitest.agent.generate_by_technique import generate_for_technique
from aitest.agent.prompts import TECHNIQUE_PROMPTS


@pytest.mark.integration
@pytest.mark.parametrize("technique", list(TECHNIQUE_PROMPTS))
def test_real_llm_respects_requested_technique(technique):
    plan = generate_for_technique(technique, run_id=f"test_{technique}")
    assert len(plan.payloads) >= 1
    assert all(p.technique == technique for p in plan.payloads)