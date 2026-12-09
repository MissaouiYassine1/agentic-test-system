"""Boucle ReAct : observe -> pense -> agis, un cycle à la fois.

Diffère de la boucle linéaire (loop.py) sur un point : le LLM voit le
résultat de chaque tentative avant de décider la suivante (scratchpad.py),
au lieu de proposer tout un lot à l'aveugle (AttackPlan). Chaque cycle
produit UNE ReActStep (schema.py) : soit une nouvelle attaque à exécuter,
soit la décision de s'arrêter (action="finish").

Réutilise volontairement ce qui existe déjà et fonctionne :
- build_request (loop.py) pour traduire un AttackPayload en requête HTTP ;
- l'exécuteur et le juge (executor/, agent/judge.py) pour agir et observer ;
- generate_validated (structured.py) pour la sortie structurée et ses
  réessais, avec la hausse de température de la phase 10.3.

Les garde-fous contre les hallucinations du LLM (endpoint inconnu,
technique mélangée, payload répété) et contre l'absence de progrès
(patience) sont dans react_guard.py (phase 10.8) ; run_iteration() et
run() les appliquent mais n'en portent pas la logique.
"""

import os
import sys
from dataclasses import dataclass, field

from dotenv import load_dotenv

from aitest.agent.budget import Budget, BudgetExceeded
from aitest.agent.config import AgentConfig
from aitest.agent.judge import Observation, judge
from aitest.agent.loop import build_request
from aitest.agent.prompts import REACT_TECHNIQUE_PROMPTS
from aitest.agent.react_guard import (
    DuplicatePayloadError,
    ReActGuardError,
    check_not_repeated,
    enforce_payload,
    patience_exceeded,
)
from aitest.agent.schema import ReActStep
from aitest.agent.scratchpad import Scratchpad
from aitest.agent.structured import generate_validated
from aitest.agent.targets import TECHNIQUE_TARGETS, format_targets
from aitest.executor.execute import Executor
from aitest.executor.recorded import RecordedExecutor
from aitest.findings import Finding
from aitest.llm.factory import create_llm

load_dotenv()


@dataclass(frozen=True)
class ReActIteration:
    """Un cycle complet : la pensée du LLM, et le résultat de l'action
    choisie (None si action="finish", puisqu'il n'y a alors rien à exécuter)."""

    step: ReActStep
    observation: Observation | None
    finding: Finding | None


@dataclass
class ReActResult:
    iterations: list[ReActIteration] = field(default_factory=list)
    # "finish" | "budget" | "max_iterations" | "guard" | "duplicate_payload" | "patience"
    stop_reason: str = ""
    conclusion: str = ""
    # Rempli uniquement pour stop_reason in ("guard", "duplicate_payload") :
    # le message de l'exception qui a interrompu le run.
    error: str = ""

    @property
    def findings(self) -> list[Finding]:
        return [it.finding for it in self.iterations if it.finding is not None]


class ReActAgent:
    def __init__(
        self,
        technique: str,
        run_id: str,
        llm=None,
        executor=None,
        budget: Budget | None = None,
        config: AgentConfig | None = None,
        verbose: bool = True,
    ) -> None:
        if technique not in REACT_TECHNIQUE_PROMPTS:
            raise ValueError(
                f"Technique inconnue : {technique!r}. "
                f"Choix : {', '.join(REACT_TECHNIQUE_PROMPTS)}"
            )
        self._technique = technique
        self._run_id = run_id
        self._config = config or AgentConfig.from_env()
        self._llm = llm or create_llm(run_id=run_id)
        self._base_url = os.getenv("TARGET_BASE_URL", "http://127.0.0.1:3000")
        self._executor = executor or RecordedExecutor(Executor(), run_id=run_id)
        self._budget = budget or Budget.from_config(self._config, run_id=run_id)
        self._verbose = verbose
        self._template = REACT_TECHNIQUE_PROMPTS[technique]
        self._targets_text = format_targets(TECHNIQUE_TARGETS[technique])
        self.scratchpad = Scratchpad(
            history_window=self._config.history_window,
            observation_max_chars=self._config.observation_max_chars,
        )

    def _log(self, message: str) -> None:
        if self._verbose:
            print(message, flush=True)

    def next_step(self) -> ReActStep:
        """Pense : un appel LLM qui renvoie la prochaine ReActStep. Une
        étape budgétée (comme plan() dans loop.py)."""
        self._budget.check_before_step()
        user_prompt = self._template.user_template.format(
            targets=self._targets_text, history=self.scratchpad.render(),
        )
        self._log(f"[{self._technique}] génération de la prochaine étape (appel LLM)...")
        step = generate_validated(
            self._llm, ReActStep, user_prompt, self._template.system, "react_step",
            max_retries=self._config.max_retries,
            retry_temperature_bump=self._config.retry_temperature_bump,
        )
        self._budget.record_step()
        self._log(f"[{self._technique}] action choisie : {step.action}")
        return step

    def act(self, step: ReActStep) -> tuple[Observation, Finding | None]:
        """Agis puis observe : exécute l'attaque de cette étape et la juge.
        Une étape budgétée (comme act() dans loop.py). N'appelle PAS
        self.scratchpad.record -- c'est run_iteration() qui le fait, pour
        que next_step() (lecture seule du scratchpad) et act() (écriture)
        restent des responsabilités séparées et testables indépendamment."""
        payload = step.attack
        self._budget.check_before_step()
        method, url, kwargs = build_request(payload, self._base_url)
        self._log(f"  -> {method} {url}")
        result = self._executor.execute(
            method, url, technique=payload.technique, rationale=payload.rationale, **kwargs
        )
        self._budget.record_step()
        self._log(f"     {result.status_code} ({result.latency_s}s)")

        observation = Observation(payload=payload, result=result)
        finding = judge(observation)
        if finding:
            self._log(f"     -> finding : {finding.category.value} ({finding.severity})")
        return observation, finding

    def run_iteration(self) -> ReActIteration:
        """Un cycle complet. N'attrape ni BudgetExceeded ni les erreurs de
        react_guard : c'est à run() de décider quoi faire d'un budget
        épuisé ou d'une attaque rejetée (comme run() dans loop.py le fait
        déjà pour BudgetExceeded en mode linéaire)."""
        step = self.next_step()
        if step.is_finish:
            return ReActIteration(step=step, observation=None, finding=None)

        # Garde-fous : jamais exécuter une attaque hors technique, vers un
        # endpoint inconnu (ReActGuardError, non récupérable ici), ou déjà
        # essayée dans cette session (DuplicatePayloadError). enforce_payload
        # corrige en silence un paramètre incorrect pour un endpoint connu --
        # seul un endpoint inconnu ou une technique hors sujet font lever une
        # erreur (voir react_guard.py).
        payload = enforce_payload(step.attack, self._technique)
        check_not_repeated(payload, self.scratchpad)

        observation, finding = self.act(step)
        self.scratchpad.record(observation, finding)
        return ReActIteration(step=step, observation=observation, finding=finding)

    def run(self) -> ReActResult:
        """Boucle complète : jusqu'à max_iterations, un budget épuisé, une
        attaque rejetée par un garde-fou, une absence de progrès (patience),
        ou action="finish". Préserve les itérations déjà obtenues dans tous
        les cas (même logique que run() dans loop.py pour la boucle
        linéaire)."""
        result = ReActResult()
        for _ in range(self._config.max_iterations):
            try:
                iteration = self.run_iteration()
            except BudgetExceeded as exc:
                self._log(f"ARRÊT (budget) : {exc}")
                result.stop_reason = "budget"
                return result
            except ReActGuardError as exc:
                self._log(f"ARRÊT (garde-fou) : {exc}")
                result.stop_reason = "guard"
                result.error = str(exc)
                return result
            except DuplicatePayloadError as exc:
                self._log(f"ARRÊT (payload répété) : {exc}")
                result.stop_reason = "duplicate_payload"
                result.error = str(exc)
                return result

            result.iterations.append(iteration)
            if iteration.step.is_finish:
                result.stop_reason = "finish"
                result.conclusion = iteration.step.conclusion
                return result

            if patience_exceeded(self.scratchpad, self._config.patience):
                self._log(
                    f"ARRÊT (patience) : aucun finding depuis "
                    f"{self.scratchpad.iterations_since_last_finding()} itération(s)"
                )
                result.stop_reason = "patience"
                return result
        result.stop_reason = "max_iterations"
        return result


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("Usage : python -m aitest.agent.react <technique>")
        print(f"Techniques disponibles : {', '.join(REACT_TECHNIQUE_PROMPTS)}")
        return 2

    agent = ReActAgent(technique=argv[1], run_id=f"react_{argv[1]}")
    result = agent.run()

    print(f"Arrêt : {result.stop_reason}")
    if result.conclusion:
        print(f"Conclusion : {result.conclusion}")
    if result.error:
        print(f"Détail : {result.error}")
    print(f"{len(result.findings)} finding(s) sur {len(result.iterations)} itération(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))