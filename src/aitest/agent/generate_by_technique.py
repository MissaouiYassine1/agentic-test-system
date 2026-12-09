"""Génère un AttackPlan pour UNE technique, avec son prompt dédié.

Usage :  python -m aitest.agent.generate_by_technique <technique>
"""

import sys

from aitest.agent.config import AgentConfig
from aitest.agent.prompts import TECHNIQUE_PROMPTS
from aitest.agent.schema import AttackPlan
from aitest.agent.structured import StructuredGenerationError, generate_validated
from aitest.agent.targets import TECHNIQUE_TARGETS, expected_parameter, format_targets
from aitest.llm.factory import create_llm


def generate_for_technique(
    technique: str, run_id: str | None = None,
    llm=None, config: AgentConfig | None = None,
) -> AttackPlan:
    """llm et config sont optionnels, pour ne rien changer par défaut
    (un nouveau LLM via create_llm(), max_retries/bump par défaut) :
    run_all.py (phase 10.9) les fournit pour que le profil de décodage et
    la configuration de l'agent choisis pour tout le run s'appliquent
    aussi à la génération de plans, pas seulement à la boucle ReAct."""
    if technique not in TECHNIQUE_PROMPTS:
        raise ValueError(
            f"Technique inconnue : {technique!r}. Choix : {', '.join(TECHNIQUE_PROMPTS)}"
        )

    template = TECHNIQUE_PROMPTS[technique]
    targets_text = format_targets(TECHNIQUE_TARGETS[technique])
    user_prompt = template.user_template.format(targets=targets_text)

    config = config or AgentConfig.from_env()
    llm = llm or create_llm(run_id=run_id or f"generate_{technique}")
    plan = generate_validated(
        llm, AttackPlan, user_prompt, template.system, "submit_attack_plan",
        max_retries=config.max_retries,
        retry_temperature_bump=config.retry_temperature_bump,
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

    # Garde-fou : le champ "parameter" est fréquemment omis par le LLM (bug
    # observé en production -- voir runs/llm/calls.jsonl : des sorties
    # "sql_injection" entières sans aucun champ "parameter"). Un parameter
    # vide fait que build_request (loop.py) envoie silencieusement une
    # requête sans le payload -- aucune erreur, aucun signe, juste un test
    # qui n'a jamais eu lieu. Le paramètre attendu est connu d'avance (c'est
    # la reconnaissance, docs/api-recon.md) : on le restaure systématiquement
    # plutôt que de faire confiance à la sortie du LLM pour ce champ-là, et
    # on échoue bruyamment si l'endpoint ne correspond à aucune cible connue
    # (mieux vaut un run qui s'arrête qu'un run qui teste autre chose que ce
    # qu'on croit tester).
    for payload in plan.payloads:
        known = expected_parameter(technique, payload.method, payload.endpoint)
        if known is None:
            raise ValueError(
                f"Endpoint non reconnu pour {technique} : "
                f"{payload.method} {payload.endpoint} "
                f"(absent de aitest.agent.targets.TECHNIQUE_TARGETS -- "
                f"le LLM a peut-être halluciné un endpoint)"
            )
        if payload.parameter != known:
            payload.parameter = known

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