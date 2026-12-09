"""Scratchpad ReAct : l'historique des observations passées, formaté pour
le placeholder {history} des prompts REACT_* (phase 10.5).

Deux bornes distinctes, toutes deux depuis AgentConfig (phase 10.3) :
- history_window : nombre d'ENTRÉES gardées dans le prompt (les plus
  récentes). Les entrées plus anciennes existent toujours dans l'objet
  (pour le rapport final), mais ne sont plus montrées au LLM -- sinon le
  prompt grossirait sans fin sur un run long (num_ctx est fini, voir
  aitest.llm.base.SamplingParams.num_ctx) ;
- observation_max_chars : nombre de CARACTÈRES gardés du corps de chaque
  réponse. Un corps HTML ou JSON volumineux noierait le signal utile
  (message d'erreur SQL, jeton...) et gonflerait chaque tour pour rien.
"""

from dataclasses import dataclass, field

from aitest.agent.judge import Observation
from aitest.findings import Finding

NO_HISTORY_TEXT = "(aucune tentative pour l'instant)"


@dataclass(frozen=True)
class ScratchpadEntry:
    observation: Observation
    finding: Finding | None

    def format(self, max_chars: int) -> str:
        payload = self.observation.payload
        result = self.observation.result
        body = result.body
        truncated = body if len(body) <= max_chars else body[:max_chars] + "... (tronqué)"
        verdict = (
            f"VULNÉRABILITÉ CONFIRMÉE ({self.finding.evidence})"
            if self.finding is not None
            else "pas de vulnérabilité détectée"
        )
        return (
            f"- {payload.method} {payload.endpoint} "
            f"(paramètre={payload.parameter!r}, valeur={payload.payload_value!r}) "
            f"-> HTTP {result.status_code} : {truncated!r} => {verdict}"
        )


@dataclass
class Scratchpad:
    """Accumule les observations d'un run ReAct, dans l'ordre chronologique."""

    history_window: int
    observation_max_chars: int
    entries: list[ScratchpadEntry] = field(default_factory=list)

    def record(self, observation: Observation, finding: Finding | None) -> None:
        self.entries.append(ScratchpadEntry(observation, finding))

    @property
    def findings(self) -> list[Finding]:
        return [e.finding for e in self.entries if e.finding is not None]

    def iterations_since_last_finding(self) -> int:
        """Nombre d'entrées depuis la dernière trouvaille (ou depuis le
        début s'il n'y en a aucune) : base du critère de patience
        (AgentConfig.patience, phase 10.8)."""
        for offset, entry in enumerate(reversed(self.entries)):
            if entry.finding is not None:
                return offset
        return len(self.entries)

    def render(self) -> str:
        """Le texte du placeholder {history}, borné par history_window et
        observation_max_chars. Les entrées les plus anciennes au-delà de
        history_window sont omises, jamais résumées : un résumé perdrait
        justement les détails (valeur essayée, code HTTP) qui permettent
        au LLM de ne pas répéter un payload déjà essayé."""
        if not self.entries:
            return NO_HISTORY_TEXT
        visible = self.entries[-self.history_window :]
        lines = [e.format(self.observation_max_chars) for e in visible]
        omitted = len(self.entries) - len(visible)
        if omitted > 0:
            lines.insert(0, f"({omitted} tentative(s) plus ancienne(s) non montrée(s))")
        return "\n".join(lines)