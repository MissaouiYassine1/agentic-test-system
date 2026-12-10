"""Construit et exporte le rapport de vulnérabilités (Finding) produit par
l'agent, dans le MÊME format que celui de ZAP (phase 2.4) : comparables
directement en phase 8.

write_report accepte aussi bien les StepResult de la boucle linéaire
(loop.py) que les ReActIteration de la boucle ReAct (react.py, phase 10.7) :
les deux exposent un attribut `finding`, c'est la seule chose utilisée
ici (HasFinding, en bas de ce module). Pas besoin d'importer loop.py ni
react.py pour ça -- et ça évite un import circulaire avec react.py, qui
importe déjà des choses de agent/.
"""

import json
from dataclasses import asdict
from pathlib import Path
from typing import Protocol

from aitest.agent.config import AgentConfig
from aitest.findings import Finding

EXPORT_DIR = Path("data/agent")


class HasFinding(Protocol):
    finding: Finding | None


def _dedupe(findings: list[Finding]) -> list[Finding]:
    """Un agent qui essaie plusieurs variantes du même payload sur le même
    (catégorie, méthode, endpoint, paramètre) produit souvent le même
    Finding plusieurs fois (même preuve) : ça gonfle artificiellement le
    rapport sans ajouter d'information. On garde la première occurrence,
    qui porte la preuve la plus ancienne."""
    seen: dict[tuple, Finding] = {}
    for f in findings:
        key = (f.category, f.method, f.endpoint, f.parameter)
        seen.setdefault(key, f)
    return list(seen.values())


def write_report(step_results: list[HasFinding], run_id: str) -> Path:
    findings = [sr.finding for sr in step_results if sr.finding is not None]
    findings = _dedupe(findings)
    findings.sort(key=lambda f: (f.endpoint, f.method, f.parameter))

    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    out = EXPORT_DIR / f"{run_id}_findings.json"
    out.write_text(
        json.dumps([f.model_dump(mode="json") for f in findings], indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return out


def write_run_config(
    run_id: str, mode: str, model: str, provider: str,
    sampling: dict, config: AgentConfig, techniques: list[str],
) -> Path:
    """Enregistre comment ce run a été produit : mode (linear/react),
    modèle, profil de décodage effectivement utilisé (déjà résolu en
    dict par to_options(), jamais le profil nommé seul -- un profil peut
    changer de définition, ce qui est réellement envoyé à Ollama ne
    change pas rétroactivement), et la configuration de l'agent. Sans ce
    fichier, un rapport de findings ne dit rien de la façon dont il a été
    produit : impossible de comparer deux runs entre eux (phase 10.11)."""
    data = {
        "run_id": run_id,
        "mode": mode,
        "model": model,
        "provider": provider,
        "sampling": sampling,
        "agent_config": asdict(config),
        "techniques": techniques,
    }
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    out = EXPORT_DIR / f"{run_id}_config.json"
    out.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out