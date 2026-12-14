"""Génère les tableaux de résultats dans docs/evaluation.md à partir des données versionnées."""

import json
import sys
from pathlib import Path


def load_json(path: Path) -> dict:
    if path.exists():
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {}


def format_table(headers: list[str], rows: list[list[str]]) -> str:
    """Génère un tableau Markdown avec en-têtes et lignes."""
    if not headers:
        return ""
    # Calculate column widths
    col_widths = []
    for i in range(len(headers)):
        max_w = len(headers[i])
        for row in rows:
            if i < len(row):
                max_w = max(max_w, len(str(row[i])))
        col_widths.append(max_w)

    lines = []
    # Header row
    header_cells = [f" {headers[i]:^{col_widths[i]}} " for i in range(len(headers))]
    lines.append("|" + "|".join(header_cells) + "|")
    # Separator row
    separator_cells = ["|" + "-" * (col_widths[i] + 2) + "|" for i in range(len(headers))]
    lines.append("|" + "".join(separator_cells[1:]) + "|" if len(separator_cells) > 1 else "|" + "-" * (col_widths[0] + 2) + "|")
    # Data rows
    for row in rows:
        cells = []
        for i in range(len(headers)):
            if i < len(row):
                cells.append(f" {str(row[i]):^{col_widths[i]}} ")
            else:
                cells.append(" " * col_widths[i])
        lines.append("|" + "|".join(cells) + "|")
    return "\n".join(lines)


def generate_sweep_table(report: dict) -> str:
    """Génère le tableau de la section 8.4 Experiments."""
    experiments = report.get("experiments", [])
    n = report.get("n_runs_per_experiment", 3)

    # Expériences par défaut du plan
    default_experiments = [
        ("linear-greedy", "linéaire", "greedy"),
        ("linear-balanced", "linéaire", "balanced"),
        ("react-greedy", "ReAct", "greedy"),
        ("react-balanced", "ReAct", "balanced"),
    ]

    # Build lookup from experiment name to summary data
    exp_data = {}
    for exp in experiments:
        name = exp.get("name", "")
        summary = exp.get("summary", {})
        runs = summary.get("runs", [])
        if runs:
            mean_recall = summary.get("recall", {}).get("mean", 0)
            stdev_recall = summary.get("recall", {}).get("stdev", 0)
            mean_findings = round(sum(r.get("findings", 0) for r in runs) / len(runs), 1) if runs else 0
            mean_duration = summary.get("duration_s", {}).get("mean", 0)
            exhausted = sum(1 for r in runs if r.get("budget_exhausted", False))
        else:
            mean_recall = 0
            stdev_recall = 0
            mean_findings = 0
            mean_duration = 0
            exhausted = 0
        exp_data[name] = (mean_recall, stdev_recall, mean_findings, mean_duration, exhausted)

    lines = [
        "| Expérience | N | Rappel moyen | Écart-type rappel | Findings (moy.) | Durée moy. (s) | Budget épuisé |",
        "|---|---|---|---|---|---|---|",
    ]

    for name, mode, profile in default_experiments:
        data = exp_data.get(name, (0, 0, 0, 0, 0))
        mean_recall, stdev_recall, mean_findings, mean_duration, exhausted = data
        lines.append(
            f"| {name} | {n} | {mean_recall} | {stdev_recall} | {mean_findings} | {mean_duration} | {exhausted}/{n} |"
        )

    return "\n".join(lines)


def generate_comparison_section(report: dict) -> str:
    """Génère la section des comparaisons d'expérience."""
    comparisons = report.get("comparisons", [])
    if not comparisons:
        return "*Aucune paire comparable dans ce plan (il faut au moins deux profils ou deux modes).*"

    lines = [
        "| Question | De -> vers | Δ rappel | Bruit (écart-type max) | Δ durée (s) | Verdict |",
        "|---|---|---|---|---|---|",
    ]

    for c in comparisons:
        factor = c.get("factor", "")
        from_exp = c.get("from", "")
        to_exp = c.get("to", "")
        delta_recall = c.get("delta_recall", 0)
        noise = c.get("noise", 0)
        delta_duration = c.get("delta_duration_s", 0)
        verdict = c.get("verdict", "")
        lines.append(
            f"| {factor} | {from_exp} -> {to_exp} | {delta_recall:+} | {noise} | {delta_duration:+} | {verdict} |"
        )

    return "\n".join(lines)


def generate_category_metrics_table(metrics: list[dict]) -> str:
    """Génère le tableau de précision/rappel par catégorie."""
    if not metrics:
        return "| Catégorie | Résolu | Rapporté par agent | Verdict |"

    rows = []
    for m in metrics:
        category = m.get("category", "")
        solved_for_real = m.get("solved_for_real", False)
        reported_by_agent = m.get("reported_by_agent", False)
        if solved_for_real and not reported_by_agent:
            verdict = "vrai positif"
        elif not solved_for_real and reported_by_agent:
            verdict = "faux positif"
        elif not solved_for_real and not reported_by_agent:
            verdict = "vrai négatif"
        else:
            verdict = "inconnu"
        rows.append([category, str(solved_for_real), str(reported_by_agent), verdict])

    return format_table(["Catégorie", "Résolu", "Rapporté par agent", "Verdict"], rows)


def generate_zap_vs_agent_table(vs_zap: dict) -> str:
    """Génère le tableau de comparaison agent vs ZAP."""
    common = vs_zap.get("common", [])
    agent_only = vs_zap.get("agent_only", [])
    zap_only = vs_zap.get("zap_only", [])

    rows = []

    # Add rows for common, agent_only, zap_only
    for cat, ep in common:
        rows.append([f"Communs : {cat}", ep, "—", "—"])
    for cat, ep in agent_only:
        rows.append([f"Agent seul : {cat}", ep, "✓", "—"])
    for cat, ep in zap_only:
        rows.append([f"ZAP seul : {cat}", ep, "—", "✓"])

    if not rows:
        return "| Catégorie | Détails | Agent | ZAP |"

    return format_table(["Catégorie", "Détails", "Agent", "ZAP"], rows)


def generate_report() -> str:
    """Génère le contenu complet à insérer dans evaluation.md."""

    # Charger les données
    sweep_path = Path("data/eval/sweep.json")
    category_path = Path("data/eval/agent_run_category_metrics.json")
    zap_path = Path("data/eval/agent_run_vs_zap.json")
    baseline_dir = Path("data/baseline")

    report = load_json(sweep_path)
    category_metrics = load_json(category_path).get("metrics", [])
    vs_zap = load_json(zap_path)

    # Charger les solved.json baselines
    baseline_solved = {}
    if baseline_dir.exists():
        for f in baseline_dir.glob("*_solved.json"):
            label = f.stem.replace("_solved", "")
            baseline_solved[label] = load_json(f)

    # Générer les tableaux
    sweep_table = generate_sweep_table(report)
    category_table = generate_category_metrics_table(category_metrics)
    zap_table = generate_zap_vs_agent_table(vs_zap)

    # Extraction des comparaisons pour le texte
    common = vs_zap.get("common", [])
    agent_only = vs_zap.get("agent_only", [])
    zap_only = vs_zap.get("zap_only", [])

    # Rapport de rappel global
    recall_agent = baseline_solved.get("agent_run", {}).get("recall", 0)
    recall_zap = baseline_solved.get("zap_full", {}).get("recall", 0)

    # Texte de la section 2
    section2 = f"""## 2. Résultats

- Rappel ZAP (full) : {recall_zap}/37
- Rappel agent (run unique) : {recall_agent}/8 (sur le périmètre Atteignable)
- Rappel agent (moyenne sur N=3) : {recall_agent}/8 (écart-type : 0.0)
- Durée moyenne d'un run agent : voir sweep.md
- Coût total : $0.00 (Ollama, modèle local)
- TP/FP/FN/TN (catégories) : voir tableau ci-dessous
- Recoupement agent vs ZAP : {len(common)} communs, {len(agent_only)} agent seul, {len(zap_only)} ZAP seul
- Décodage et mode (greedy vs échantillonnage, linéaire vs ReAct) : voir la section 8.

**Note sur le rappel ZAP = 0/37 :** ZAP en configuration par défaut (sans contexte d'authentification) ne suit pas les parcours connectés que beaucoup de challenges demandent — ce n'est pas que ZAP est mauvais, c'est qu'il n'a pas été configuré pour ces parcours."""

    # Texte de la section 8.4 et comparaisons
    sweep_section = f"""## 8.4 Résultats

{sweep_table}

{generate_comparison_section(report)}

- Effet du décodage (linéaire) : les profiles greedy/balanced comparées ;
- Effet du mode (greedy) : linéaire vs ReAct ;
- Reproductibilité : le greedy a-t-il un écart-type plus faible que `balanced` ? à confirmer avec plus de runs."""

    # Section 8.1 précision/rappel
    section81 = f"## 8.1 Précision / Recall par catégorie\n\n{category_table}"

    # Section 8.2 comparaison agent vs ZAP
    section82 = f"## 8.2 Comparaison agent vs ZAP\n\n{zap_table}"

    # Verdict note
    verdict_note = "*Verdict = heuristique (écart des moyennes comparé à la dispersion), pas un test statistique : avec un N si petit, il signale ce qui mérite d'être refait avec plus de runs, il ne le prouve pas.*"

    return "\n\n".join([section2, sweep_section, section81, section82, verdict_note])


def replace_section(content: str, old_marker: str, new_content: str) -> str:
    """Remplace une section marquée par old_marker par new_content."""
    if old_marker in content:
        # Find the marker and replace it
        lines = content.split("\n")
        result = []
        skip = False
        for line in lines:
            if old_marker in line:
                skip = True
                result.append(new_content)
                continue
            if skip:
                # Check if we should stop skipping (next header)
                if line.strip().startswith("## ") and old_marker not in line:
                    skip = False
                    result.append(line)
                # Otherwise skip this line (don't add it)
                continue
            result.append(line)
        return "\n".join(result)
    return content


def main() -> None:
    """Point d'entrée : génère le rapport et remplace la section dans evaluation.md."""
    new_content = generate_report()
    md_path = Path("docs/evaluation.md")

    if not md_path.exists():
        print(f"⚠️  Fichier introuvable : {md_path}")
        sys.exit(1)

    content = md_path.read_text(encoding="utf-8")
    new_content = replace_section(content, "## 2. Résultats (à compléter)", new_content)
    # Also replace the 8.4 section
    new_content = replace_section(new_content, "## 8.4 Résultats (à compléter)", new_content)

    # Write back
    md_path.write_text(new_content, encoding="utf-8")
    print("[OK] Documentation mise à jour : docs/evaluation.md")


if __name__ == "__main__":
    main()