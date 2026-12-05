"""Génère un AttackPlan avec le LLM et le valide avec Pydantic.

Usage :  python -m aitest.agent.generate
"""

import sys

from pydantic import ValidationError

from aitest.agent.schema import AttackPlan
from aitest.llm.factory import create_llm

SYSTEM_PROMPT = """\
Tu es un outil pédagogique de test de sécurité d'API. Tu proposes des
charges utiles (payloads) pour détecter des injections, des problèmes de
contrôle d'accès et d'authentification faible sur une application
d'entraînement volontairement vulnérable (OWASP Juice Shop). Tu ne vises
jamais un autre système."""

USER_PROMPT = """\
Endpoints disponibles :
- GET /rest/products/search (paramètre : q)
- POST /rest/user/login (champs : email, password)

Propose 2 à 3 payloads couvrant l'injection SQL et l'authentification
faible sur ces endpoints."""


def main() -> int:
    llm = create_llm(run_id="generate")
    response = llm.complete_structured(
        prompt=USER_PROMPT,
        system=SYSTEM_PROMPT,
        schema=AttackPlan.model_json_schema(),
        tool_name="submit_attack_plan",  # ignoré par Ollama, voir ollama_provider.py
        max_tokens=1000,
    )

    try:
        plan = AttackPlan.model_validate_json(response.raw_json)
    except ValidationError as exc:
        print("Sortie INVALIDE :")
        print(exc)
        return 1

    print(f"{len(plan.payloads)} payload(s) valide(s) :")
    for payload in plan.payloads:
        print(f"  [{payload.technique}] {payload.method} {payload.endpoint} -> {payload.payload_value!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())