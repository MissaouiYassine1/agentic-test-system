"""Lance l'agent sur toutes les techniques connues, contre une cible
neuve, exporte le rapport de vulnérabilités, puis relève les challenges
résolus avec l'oracle.

Usage :  python -m aitest.agent.run_all
"""

import sys
import time

from aitest.agent.loop import Agent
from aitest.agent.prompts import TECHNIQUE_PROMPTS
from aitest.agent.report import write_report
from aitest.baseline.run_zap import reset_target
from aitest.eval.oracle import main as oracle_main


def main(argv: list[str]) -> int:
    run_id = "agent_run"
    print("Remise à zéro de la cible (docker compose down puis up)...", flush=True)
    reset_target()
    print("Cible prête. Démarrage de l'agent...", flush=True)

    agent = Agent(run_id=run_id)
    started = time.monotonic()
    step_results, budget_exhausted = agent.run(list(TECHNIQUE_PROMPTS))
    duration = time.monotonic() - started

    out = write_report(step_results, run_id=run_id)
    findings = [sr.finding for sr in step_results if sr.finding is not None]
    print(f"Run terminé en {duration:.0f} s : {len(step_results)} étape(s), {len(findings)} finding(s) -> {out}")
    if budget_exhausted:
        print("ATTENTION : arrêt par épuisement du budget, pas par fin naturelle.")

    return oracle_main(["oracle", run_id])


if __name__ == "__main__":
    sys.exit(main(sys.argv))