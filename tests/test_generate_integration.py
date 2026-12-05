"""Test d'intégration : un vrai appel à Ollama doit produire un
AttackPlan valide (nécessite Ollama lancé et le modèle téléchargé)."""

import pytest
from pydantic import ValidationError

from aitest.agent.generate import SYSTEM_PROMPT, USER_PROMPT
from aitest.agent.schema import AttackPlan
from aitest.llm.factory import create_llm


@pytest.mark.integration
def test_real_llm_produces_a_valid_attack_plan():
    llm = create_llm(run_id="test_generate")
    response = llm.complete_structured(
        prompt=USER_PROMPT, system=SYSTEM_PROMPT,
        schema=AttackPlan.model_json_schema(), tool_name="submit_attack_plan",
    )
    try:
        plan = AttackPlan.model_validate_json(response.raw_json)
    except ValidationError as exc:
        pytest.fail(f"Sortie du LLM invalide : {exc}")
    assert len(plan.payloads) >= 1