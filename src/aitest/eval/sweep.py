"""Plan d'expériences (phase 10.11) : décodage greedy vs échantillonnage,
mode linéaire vs ReAct, N runs par combinaison, puis analyse.

Usage :  python -m aitest.eval.sweep [n] [modes] [profils]

- n (défaut 3, de 1 à 10) : runs par combinaison. Un LLM n'est pas
  déterministe : une seule exécution ne dit rien de l'écart entre deux
  réglages, on mesure donc la moyenne ET la dispersion (écart-type).
- modes (défaut linear,react) : liste séparée par des virgules.
- profils (défaut greedy,balanced) : liste séparée par des virgules, parmi
  les profils nommés de aitest.llm.base.PROFILES. Seuls des profils nommés
  sont acceptés : une combinaison doit pouvoir être rejouée à l'identique.

Chaque combinaison (mode, profil) est une « expérience » : N runs
indépendants, cible remise à zéro avant chacun (run_n.run_once). Le plan
par défaut compte 2 x 2 x 3 = 12 runs complets : compter plusieurs heures
avec un modèle local, d'où l'écriture du résultat après CHAQUE expérience
(un arrêt en cours de route ne perd pas ce qui est déjà mesuré).

Résultats : data/eval/sweep.json (données) et data/eval/sweep.md (tableau
et comparaisons prêts à coller dans docs/evaluation.md).

Les fichiers par run (data/agent/agent_repro_<i>_*.json, data/baseline/
agent_repro_<i>_solved.json) sont réécrits par chaque expérience : seul
sweep.json garde la trace de toutes les expériences.
"""

import json
import os
import statistics
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from aitest.agent.run_all import MODES
from aitest.agent.run_n import run_once, summarize_runs
from aitest.llm.base import PROFILES

EXPORT_DIR = Path("data/eval")

DEFAULT_N = 3
MAX_N = 10
DEFAULT_MODES = ("linear", "react")
DEFAULT_PROFILES = ("greedy", "balanced")
REFERENCE_PROFILE = "greedy"  # référence de la comparaison « effet du décodage »
REFERENCE_MODE = "linear"     # référence de la comparaison « effet du mode »

USAGE = "Usage : python -m aitest.eval.sweep [n] [linear,react] [greedy,balanced,creative]"


@dataclass(frozen=True)
class Experiment:
    mode: str
    profile: str

    @property
    def name(self) -> str:
        return f"{self.mode}-{self.profile}"


def _split(raw: str, allowed: tuple[str, ...], what: str) -> list[str]:
    values = [v.strip() for v in raw.split(",") if v.strip()]
    if not values:
        raise ValueError(f"Aucun {what} indiqué.")
    for value in values:
        if value not in allowed:
            raise ValueError(f"{what.capitalize()} inconnu : {value!r}. Choix : {', '.join(allowed)}")
    return list(dict.fromkeys(values))  # sans doublon, ordre conservé


def parse_args(argv: list[str]) -> tuple[int, list[str], list[str]]:
    """(n, modes, profils) lus depuis la ligne de commande ; ValueError si invalide."""
    raw_n = argv[1] if len(argv) > 1 else str(DEFAULT_N)
    try:
        n = int(raw_n)
    except ValueError:
        raise ValueError(f"n doit être un entier (reçu {raw_n!r})") from None
    if not 1 <= n <= MAX_N:
        raise ValueError(f"n doit être compris entre 1 et {MAX_N} (reçu {n})")
    modes = _split(argv[2] if len(argv) > 2 else ",".join(DEFAULT_MODES), MODES, "mode")
    profiles = _split(
        argv[3] if len(argv) > 3 else ",".join(DEFAULT_PROFILES), tuple(PROFILES), "profil",
    )
    return n, modes, profiles


def plan(modes: list[str], profiles: list[str]) -> list[Experiment]:
    """Produit cartésien modes x profils, les modes en boucle externe."""
    return [Experiment(mode, profile) for mode in modes for profile in profiles]


# --- Analyse (pure : testable sans Docker ni LLM) -----------------------------


def compare_metric(a: dict, b: dict) -> dict:
    """Compare le rappel de l'expérience b à celui de l'expérience a (a = référence).

    a et b sont des résumés produits par run_n.summarize_runs. Le verdict
    est une HEURISTIQUE, pas un test statistique : avec N de l'ordre de 3,
    aucune différence ne peut être déclarée significative au sens strict.
    - « indéterminé » : moins de 2 runs d'un côté, pas de dispersion mesurable ;
    - « identique » : mêmes moyennes ;
    - « dans le bruit » : l'écart des moyennes ne dépasse pas la plus grande
      des deux dispersions, il pourrait venir du hasard du LLM ;
    - « meilleur » / « moins bon » : l'écart dépasse cette dispersion.
    """
    delta = round(b["recall"]["mean"] - a["recall"]["mean"], 3)
    noise = max(a["recall"]["stdev"], b["recall"]["stdev"])
    if min(a["n_runs"], b["n_runs"]) < 2:
        verdict = "indéterminé (N < 2)"
    elif delta == 0:
        verdict = "identique"
    elif abs(delta) <= noise:
        verdict = "dans le bruit"
    else:
        verdict = "meilleur" if delta > 0 else "moins bon"
    return {
        "delta_recall": delta,
        "noise": noise,
        "verdict": verdict,
        "delta_duration_s": round(b["duration_s"]["mean"] - a["duration_s"]["mean"], 1),
    }


def build_comparisons(experiments: list[dict]) -> list[dict]:
    """Les deux questions du plan, sur les paires effectivement mesurées :

    1. effet du décodage : à mode fixé, greedy -> chaque autre profil ;
    2. effet du mode : à profil fixé, linear -> react.
    """
    by_key = {(e["mode"], e["profile"]): e for e in experiments}
    modes = list(dict.fromkeys(e["mode"] for e in experiments))
    profiles = list(dict.fromkeys(e["profile"] for e in experiments))
    pairs: list[tuple[str, dict, dict]] = []

    for mode in modes:
        ref = by_key.get((mode, REFERENCE_PROFILE))
        for profile in profiles:
            other = by_key.get((mode, profile))
            if ref and other and profile != REFERENCE_PROFILE:
                pairs.append(("décodage", ref, other))
    for profile in profiles:
        ref = by_key.get((REFERENCE_MODE, profile))
        for mode in modes:
            other = by_key.get((mode, profile))
            if ref and other and mode != REFERENCE_MODE:
                pairs.append(("mode", ref, other))

    return [
        {
            "factor": factor, "from": a["name"], "to": b["name"],
            **compare_metric(a["summary"], b["summary"]),
        }
        for factor, a, b in pairs
    ]


def build_report(results: list[dict], n: int, model: str = "") -> dict:
    return {
        "n_runs_per_experiment": n,
        "model": model,
        "experiments": results,
        "comparisons": build_comparisons(results),
    }


def run_sweep(
    experiments: list[Experiment], n: int,
    run_fn: Callable[..., dict] | None = None,
    on_experiment_done: Callable[[list[dict]], None] | None = None,
) -> list[dict]:
    """Lance N runs par expérience, les unes après les autres. `run_fn`
    (défaut : run_n.run_once) est injectable pour tester sans LLM.
    `on_experiment_done` reçoit les résultats cumulés après CHAQUE expérience."""
    run_fn = run_fn or run_once
    results: list[dict] = []
    for experiment in experiments:
        runs = [
            run_fn(index, mode=experiment.mode, profile=experiment.profile)
            for index in range(1, n + 1)
        ]
        results.append({
            "name": experiment.name, "mode": experiment.mode, "profile": experiment.profile,
            "summary": summarize_runs(runs),
        })
        if on_experiment_done:
            on_experiment_done(results)
    return results


# --- Présentation -------------------------------------------------------------


def format_table(report: dict) -> str:
    lines = [
        "| Expérience | N | Rappel moyen | Écart-type rappel | Findings (moy.) "
        "| Durée moy. (s) | Budget épuisé |",
        "|---|---|---|---|---|---|---|",
    ]
    for exp in report["experiments"]:
        summary = exp["summary"]
        runs = summary["runs"]
        findings = round(statistics.mean(r["findings"] for r in runs), 1)
        exhausted = sum(1 for r in runs if r["budget_exhausted"])
        lines.append(
            f"| {exp['name']} | {summary['n_runs']} | {summary['recall']['mean']} "
            f"| {summary['recall']['stdev']} | {findings} | {summary['duration_s']['mean']} "
            f"| {exhausted}/{summary['n_runs']} |"
        )
    return "\n".join(lines)


def format_comparisons(report: dict) -> str:
    if not report["comparisons"]:
        return "Aucune paire comparable dans ce plan (il faut au moins deux profils ou deux modes)."
    lines = [
        "| Question | De -> vers | Δ rappel | Bruit (écart-type max) | Δ durée (s) | Verdict |",
        "|---|---|---|---|---|---|",
    ]
    for c in report["comparisons"]:
        lines.append(
            f"| {c['factor']} | {c['from']} -> {c['to']} | {c['delta_recall']:+} "
            f"| {c['noise']} | {c['delta_duration_s']:+} | {c['verdict']} |"
        )
    return "\n".join(lines)


def format_markdown(report: dict) -> str:
    return "\n".join([
        f"Modèle : `{report['model'] or 'non renseigné'}` ; "
        f"{report['n_runs_per_experiment']} run(s) par expérience.",
        "",
        format_table(report),
        "",
        format_comparisons(report),
        "",
        "Verdict = heuristique (écart des moyennes comparé à la dispersion), pas un test "
        "statistique : avec un N si petit, il signale ce qui mérite d'être refait avec plus "
        "de runs, il ne le prouve pas.",
    ]) + "\n"


def save(report: dict) -> Path:
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    out = EXPORT_DIR / "sweep.json"
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (EXPORT_DIR / "sweep.md").write_text(format_markdown(report), encoding="utf-8")
    return out


def main(argv: list[str]) -> int:
    try:
        n, modes, profiles = parse_args(argv)
    except ValueError as exc:
        print(exc)
        print(USAGE)
        return 2

    experiments = plan(modes, profiles)
    model = os.getenv("LLM_MODEL", "")
    print(
        f"{len(experiments)} expérience(s) x {n} run(s) = {len(experiments) * n} run(s) complet(s) "
        f"(modes : {', '.join(modes)} ; profils : {', '.join(profiles)}).",
        flush=True,
    )

    def checkpoint(results: list[dict]) -> None:
        save(build_report(results, n, model))
        print(f"  expérience {results[-1]['name']} terminée ({len(results)}/{len(experiments)})",
              flush=True)

    results = run_sweep(experiments, n, on_experiment_done=checkpoint)
    report = build_report(results, n, model)
    out = save(report)

    print()
    print(format_table(report))
    print()
    print(format_comparisons(report))
    print(f"\nRésultats : {out} (et sweep.md dans le même dossier)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))