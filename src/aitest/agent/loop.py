"""Boucle agentique : observer -> planifier -> agir, avec jugement et budget.

planifier : générer un AttackPlan via le LLM (une étape budgétée)
agir      : exécuter un payload contre la cible (une étape budgétée)
observer  : juger si la réponse prouve une vulnérabilité (aitest.agent.judge)

Observation est importé depuis judge.py, pas défini ici, pour éviter un
import circulaire (voir la note en tête de judge.py).

Les print() ci-dessous ne sont pas décoratifs : sans eux, un run complet
(plusieurs appels LLM séquentiels, potentiellement lents sur un modèle
local sans GPU) ne donne AUCUN signe de vie avant la toute fin, ce qui a
déjà causé plusieurs fausses alertes de blocage pendant ce projet.
"""

import os
import sys
from dataclasses import dataclass

from dotenv import load_dotenv

from aitest.agent.budget import Budget, BudgetExceeded
from aitest.agent.config import AgentConfig
from aitest.agent.generate_by_technique import generate_for_technique
from aitest.agent.judge import Observation, judge
from aitest.agent.schema import AttackPayload, AttackPlan
from aitest.executor.execute import Executor
from aitest.executor.recorded import RecordedExecutor
from aitest.findings import Finding

load_dotenv()


@dataclass(frozen=True)
class StepResult:
    observation: Observation
    finding: Finding | None


def build_request(payload: AttackPayload, base_url: str) -> tuple[str, str, dict]:
    """Traduit un AttackPayload en (method, url, kwargs httpx).

    Lève ValueError plutôt que d'envoyer silencieusement une requête vide
    quand un placeholder de chemin (ex: "{id}" dans "/rest/basket/{id}")
    n'est résolu par aucun parameter -- c'est exactement le bug observé en
    production (le payload partait littéralement vers ".../basket/{id}",
    résultat 401 qui ne prouvait rien). generate_for_technique garantit
    normalement que parameter est toujours correctement renseigné ; ce
    contrôle est un filet de sécurité pour tout appelant qui ne passerait
    pas par là (tests, usage manuel, évolutions futures)."""
    endpoint = payload.endpoint
    kwargs: dict = {}
    placeholder = f"{{{payload.parameter}}}" if payload.parameter else ""

    if placeholder and placeholder in endpoint:
        endpoint = endpoint.replace(placeholder, payload.payload_value)
    elif payload.parameter:
        key = "params" if payload.method == "GET" else "json"
        kwargs[key] = {payload.parameter: payload.payload_value}
    elif "{" in endpoint:
        raise ValueError(
            f"Placeholder non résolu dans l'endpoint {endpoint!r} : "
            f"payload.parameter est vide. Envoyer cette requête telle quelle "
            f"viserait littéralement cette URL au lieu de tester quoi que ce "
            f"soit (bug déjà observé en production, voir docs/evaluation.md)."
        )
    # Sinon (pas de placeholder, pas de parameter) : requête sans paramètre
    # ni corps, légitime pour un endpoint comme /api/Feedbacks.

    url = base_url.rstrip("/") + endpoint
    return payload.method, url, kwargs


class Agent:
    def __init__(
        self, run_id: str, executor=None, budget: Budget | None = None,
        llm=None, config: AgentConfig | None = None, verbose: bool = True,
    ) -> None:
        self._run_id = run_id
        self._base_url = os.getenv("TARGET_BASE_URL", "http://127.0.0.1:3000")
        self._executor = executor or RecordedExecutor(Executor(), run_id=run_id)
        self._config = config or AgentConfig.from_env()
        # llm reste None par défaut : generate_for_technique construit alors
        # son propre LLM par appel (comportement historique, inchangé). Un
        # llm explicite (run_all.py, phase 10.9) applique le même profil de
        # décodage à toutes les techniques d'un run.
        self._llm = llm
        self._budget = budget or Budget.from_config(self._config, run_id=run_id)
        self._verbose = verbose

    def _log(self, message: str) -> None:
        if self._verbose:
            print(message, flush=True)

    def plan(self, technique: str) -> AttackPlan:
        """Planifier : demande au LLM un lot de payloads. Une étape budgétée."""
        self._budget.check_before_step()
        self._log(f"[{technique}] génération des payloads (appel LLM)...")
        plan = generate_for_technique(
            technique, run_id=self._run_id, llm=self._llm, config=self._config,
        )
        self._budget.record_step()
        self._log(f"[{technique}] {len(plan.payloads)} payload(s) généré(s)")
        return plan

    def act(self, payload: AttackPayload) -> StepResult:
        """Agir puis observer. Une étape budgétée."""
        self._budget.check_before_step()
        method, url, kwargs = build_request(payload, self._base_url)
        self._log(f"  -> {method} {url}")
        result = self._executor.execute(
            method, url, technique=payload.technique, rationale=payload.rationale, **kwargs
        )
        self._budget.record_step()
        self._log(f"     {result.status_code} ({result.latency_s}s)")

        observation = Observation(payload=payload, result=result)
        step = StepResult(observation=observation, finding=judge(observation))
        if step.finding:
            self._log(f"     -> finding : {step.finding.category.value} ({step.finding.severity})")
        return step

    def run_technique(self, technique: str) -> list[StepResult]:
        """Une itération complète (debug/manuel) : lève BudgetExceeded telle
        quelle si le budget s'épuise en cours de route. Pour un run complet
        qui préserve les résultats partiels, voir run()."""
        plan = self.plan(technique)
        return [self.act(payload) for payload in plan.payloads]

    def run(self, techniques: list[str]) -> tuple[list[StepResult], bool]:
        """Boucle complète sur plusieurs techniques. Retourne les résultats
        déjà obtenus et un drapeau d'arrêt par budget épuisé."""
        results: list[StepResult] = []
        for technique in techniques:
            try:
                plan = self.plan(technique)
            except BudgetExceeded as exc:
                self._log(f"ARRÊT (budget) : {exc}")
                return results, True
            for payload in plan.payloads:
                try:
                    results.append(self.act(payload))
                except BudgetExceeded as exc:
                    self._log(f"ARRÊT (budget) : {exc}")
                    return results, True
        return results, False


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("Usage : python -m aitest.agent.loop <technique>")
        return 2
    agent = Agent(run_id=f"loop_{argv[1]}")
    for step in agent.run_technique(argv[1]):
        obs = step.observation
        print(f"{obs.result.status_code} {obs.result.method} {obs.result.url}")
        if step.finding:
            print(f"  -> finding : {step.finding.category.value} ({step.finding.severity})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))