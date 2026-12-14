"""Lance l'agent sur toutes les techniques connues, contre une cible
neuve, exporte le rapport de vulnérabilités, puis relève les challenges
résolus avec l'oracle.

Usage :  python -m aitest.agent.run_all [linear|react] [greedy|balanced|creative]

- mode (défaut react) : react = observe-pense-agis, un payload à la
  fois (react.py, phase 10.7), avec ses garde-fous (react_guard.py, phase 10.8) ;
  linear propose un lot de payloads par technique (loop.py), conservé pour la
  comparaison.
- profil (optionnel) : surcharge le décodage pour tout le run, quelles
  que soient les variables LLM_* du .env (voir aitest.llm.base.PROFILES).
  Sans profil, le décodage vient de l'environnement comme avant (phase 3.2).
"""

import sys
import time

from aitest.agent.budget import Budget
from aitest.agent.config import AgentConfig
from aitest.agent.loop import Agent
from aitest.agent.prompts import TECHNIQUE_PROMPTS
from aitest.agent.react import ReActAgent
from aitest.agent.report import HasFinding, write_report, write_run_config
from aitest.baseline.run_zap import reset_target
from aitest.eval.oracle import main as oracle_main
from aitest.llm.factory import create_llm, override_sampling

MODES = ("linear", "react")


def parse_args(argv: list[str]) -> tuple[str, str | None]:
    """mode (linear|react, défaut linear) et profil de décodage optionnel
    (greedy|balanced|creative), lus dans l'ordre depuis la ligne de
    commande. Un mode inconnu lève ici une erreur explicite plutôt que de
    tomber plus loin dans un endroit moins clair du code."""
    mode = argv[1] if len(argv) > 1 else "react"
    if mode not in MODES:
        raise ValueError(f"Mode inconnu : {mode!r}. Choix : {', '.join(MODES)}")
    profile = argv[2] if len(argv) > 2 else None
    return mode, profile


def execute_run(run_id: str, mode: str, llm, config: AgentConfig) -> tuple[list[HasFinding], bool]:
    """Lance l'agent sur toutes les techniques connues, dans le mode
    demandé, avec un LLM et une configuration déjà construits (partagés
    entre les deux modes et entre toutes les techniques d'un run -- c'est
    ce qui permet au profil de décodage choisi en ligne de commande de
    s'appliquer partout). Renvoie les résultats (StepResult en linéaire,
    ReActIteration en ReAct -- les deux exposent .finding, voir
    report.HasFinding) et un drapeau d'arrêt par budget épuisé.

    Réutilisé tel quel par run_n.py (phase 10.9) : la logique de "quel
    mode fait quoi" ne doit exister qu'à un seul endroit."""
    techniques = list(TECHNIQUE_PROMPTS)

    if mode == "linear":
        agent = Agent(run_id=run_id, llm=llm, config=config)
        return agent.run(techniques)

    # mode == "react" : une ReActAgent par technique, chacune avec son
    # propre scratchpad (les attaques de deux techniques différentes ne
    # sont pas comparables dans un même historique). Le budget, lui, EST
    # partagé entre les techniques : c'est un budget de RUN, pas un
    # budget par technique, comme en mode linéaire.
    budget = Budget.from_config(config, run_id=run_id)
    results: list[HasFinding] = []
    for technique in techniques:
        react_agent = ReActAgent(
            technique=technique, run_id=run_id, llm=llm, budget=budget, config=config,
        )
        react_result = react_agent.run()
        results.extend(react_result.iterations)
        if react_result.stop_reason == "budget":
            return results, True
    return results, False


def main(argv: list[str]) -> int:
    try:
        mode, profile = parse_args(argv)
    except ValueError as exc:
        print(exc)
        print("Usage : python -m aitest.agent.run_all [linear|react] [greedy|balanced|creative]")
        return 2

    run_id = "agent_run"
    print("Remise à zéro de la cible (docker compose down puis up)...", flush=True)
    reset_target()
    suffix = f", profil={profile}" if profile else ""
    print(f"Cible prête. Démarrage de l'agent (mode={mode}{suffix})...", flush=True)

    config = AgentConfig.from_env()
    sampling = override_sampling(profile=profile) if profile else None
    llm = create_llm(run_id=run_id, override_sampling=sampling)

    started = time.monotonic()
    step_results, budget_exhausted = execute_run(run_id, mode, llm, config)
    duration = time.monotonic() - started

    out = write_report(step_results, run_id=run_id)
    write_run_config(
        run_id, mode=mode, model=llm.model, provider=llm.name,
        sampling=(llm.sampling.to_options() if llm.sampling else {}),
        config=config, techniques=list(TECHNIQUE_PROMPTS),
    )
    findings = [sr.finding for sr in step_results if sr.finding is not None]
    print(f"Run terminé en {duration:.0f} s : {len(step_results)} étape(s), {len(findings)} finding(s) -> {out}")
    if budget_exhausted:
        print("ATTENTION : arrêt par épuisement du budget, pas par fin naturelle.")

    return oracle_main(["oracle", run_id])


if __name__ == "__main__":
    sys.exit(main(sys.argv))