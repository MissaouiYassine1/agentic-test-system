"""Métriques de l'agent face à la vérité terrain, à la granularité de la
CATÉGORIE (Injection / Broken Access Control / Broken Authentication).

Le rappel "réel" (proportion de challenges du périmètre effectivement
résolus) est déjà calculé par l'oracle (phases 1.3b/2.5) et repose sur
l'état réel de l'application : c'est la mesure la plus fiable. Ce module
la combine aux findings de l'agent pour évaluer son JUGEMENT heuristique
(phase 7.2), à la granularité de la catégorie — un Finding ne peut pas
être relié de façon fiable à UN challenge précis sans cartographie
manuelle (un challenge n'a pas d'endpoint dans l'API Juice Shop)."""

import json
from dataclasses import dataclass
from pathlib import Path

from aitest.findings import Category

GROUND_TRUTH_PATH = Path("data/ground_truth/challenges.json")


@dataclass(frozen=True)
class CategoryMetrics:
    category: str
    solved_for_real: bool    # d'après l'oracle (phase 2.5)
    reported_by_agent: bool  # d'après le rapport de findings (phase 7.4)

    @property
    def verdict(self) -> str:
        if self.solved_for_real and self.reported_by_agent:
            return "vrai positif"
        if not self.solved_for_real and self.reported_by_agent:
            return "faux positif"
        if self.solved_for_real and not self.reported_by_agent:
            return "faux négatif"
        return "vrai négatif"


def load_solved_categories(oracle_result_path: Path) -> set[str]:
    """Catégories dont AU MOINS UN challenge du périmètre a été résolu."""
    data = json.loads(oracle_result_path.read_text(encoding="utf-8"))
    truth = json.loads(GROUND_TRUTH_PATH.read_text(encoding="utf-8"))
    solved_keys = set(data["solved_in_scope"])
    by_key = {c["key"]: c["category"] for c in truth["challenges"]}
    return {by_key[k] for k in solved_keys if k in by_key}


def load_reported_categories(findings_path: Path) -> set[str]:
    findings = json.loads(findings_path.read_text(encoding="utf-8"))
    return {f["category"] for f in findings}


def compute_metrics(oracle_result_path: Path, findings_path: Path) -> list[CategoryMetrics]:
    solved = load_solved_categories(oracle_result_path)
    reported = load_reported_categories(findings_path)
    categories = [c.value for c in Category if c is not Category.OTHER]
    return [
        CategoryMetrics(category=c, solved_for_real=c in solved, reported_by_agent=c in reported)
        for c in categories
    ]


def summarize(metrics: list[CategoryMetrics]) -> dict:
    tp = sum(m.verdict == "vrai positif" for m in metrics)
    fp = sum(m.verdict == "faux positif" for m in metrics)
    fn = sum(m.verdict == "faux négatif" for m in metrics)
    tn = sum(m.verdict == "vrai négatif" for m in metrics)
    return {
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "precision": round(tp / (tp + fp), 3) if (tp + fp) else None,
        "recall": round(tp / (tp + fn), 3) if (tp + fn) else None,
    }