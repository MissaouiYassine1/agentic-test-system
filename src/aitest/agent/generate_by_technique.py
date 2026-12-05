"""Génère un AttackPlan pour UNE technique, avec son prompt dédié.

Usage :  python -m aitest.agent.generate_by_technique <technique>
"""

import sys

from aitest.agent.prompts import TECHNIQUE_PROMPTS
from aitest.agent.schema import AttackPlan
from aitest.agent.structured import StructuredGenerationError, generate_validated
from aitest.agent.targets import TECHNIQUE_TARGETS, format_targets
from aitest.llm.factory import create_llm


def generate_for_technique(technique: str, run_id: str | None = None) -> AttackPlan:
    if technique not in TECHNIQUE_PROMPTS:
        raise ValueError(
            f"Technique inconnue : {technique!r}. Choix : {', '.join(TECHNIQUE_PROMPTS)}"
        )

    template = TECHNIQUE_PROMPTS[technique]
    targets_text = format_targets(TECHNIQUE_TARGETS[technique])
    user_prompt = template.user_template.format(targets=targets_text)

    llm = create_llm(run_id=run_id or f"generate_{technique}")
    plan = generate_validated(
        llm, AttackPlan, user_prompt, template.system, "submit_attack_plan"
    )

    # Garde-fou : le LLM doit respecter la technique demandée, pas en mélanger
    # une autre (le schéma seul ne peut pas l'imposer : plusieurs techniques
    # sont valides dans l'absolu, juste pas pour CE prompt).
    off_technique = [p.technique for p in plan.payloads if p.technique != technique]
    if off_technique:
        raise ValueError(
            f"{len(off_technique)} payload(s) hors technique demandée "
            f"({technique}) : {off_technique}"
        )
    return plan


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("Usage : python -m aitest.agent.generate_by_technique <technique>")
        print(f"Techniques disponibles : {', '.join(TECHNIQUE_PROMPTS)}")
        return 2

    try:
        plan = generate_for_technique(argv[1])
    except (ValueError, StructuredGenerationError) as exc:
        print(exc)
        return 1

    print(f"{len(plan.payloads)} payload(s) pour {argv[1]} :")
    for payload in plan.payloads:
        print(f"  {payload.method} {payload.endpoint} -> {payload.payload_value!r}")
        print(f"    raison : {payload.rationale}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))