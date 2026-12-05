"""Construit et exporte le rapport de vulnérabilités (Finding) produit par
l'agent, dans le MÊME format que celui de ZAP (phase 2.4) : comparables
directement en phase 8."""

import json
from pathlib import Path

from aitest.agent.loop import StepResult

EXPORT_DIR = Path("data/agent")


def write_report(step_results: list[StepResult], run_id: str) -> Path:
    findings = [sr.finding for sr in step_results if sr.finding is not None]
    findings.sort(key=lambda f: (f.endpoint, f.method, f.parameter))

    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    out = EXPORT_DIR / f"{run_id}_findings.json"
    out.write_text(
        json.dumps([f.model_dump(mode="json") for f in findings], indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return out