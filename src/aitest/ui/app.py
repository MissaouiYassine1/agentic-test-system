"""Interface graphique : lancer et montrer le pipeline sans taper de commandes.

Lancement :  python -m aitest.ui

Ce fichier ne fait QUE de l'affichage. Toute la logique (quelles commandes,
quels prérequis, comment lire les résultats) est dans aitest.ui.pipeline,
qui est testée automatiquement.
"""

import streamlit as st

from aitest.agent.prompts import TECHNIQUE_PROMPTS
from aitest.ui import pipeline as pl

LOG_TAIL = 200  # nombre de dernières lignes de journal affichées

st.set_page_config(page_title="AI-Test : sécurité d'API assistée par IA", page_icon="🛡️", layout="wide")


@st.cache_data(ttl=10, show_spinner=False)
def cached_status() -> dict[str, bool]:
    return pl.service_status()


def badge(ok: bool, label: str) -> str:
    return f"{'✅' if ok else '❌'} {label}"


def solved_label(solved: dict | None) -> str:
    if not solved:
        return "—"
    return f"{len(solved.get('solved_in_scope', []))} / {solved.get('total_in_scope', '?')}"


def percent(value: float | None) -> str:
    return "—" if value is None else f"{value:.0%}"


def execute_step(step: pl.Step) -> bool:
    """Exécute les commandes d'une étape en affichant leur sortie en direct."""
    with st.status(f"{step.label}…", expanded=True) as status:
        log = st.empty()
        lines: list[str] = []
        for cmd in step.commands:
            st.caption(f"Commande : `{pl.display_command(cmd)}`")
            run = pl.CommandRun(cmd)
            for line in run.lines():
                lines.append(line)
                log.code("\n".join(lines[-LOG_TAIL:]) or " ")
            if run.returncode != 0:
                status.update(label=f"{step.label} : échec (code {run.returncode})", state="error")
                return False
        if step.wait_for_target:
            st.write("Attente de la réponse de la cible…")
            if not pl.wait_for_target():
                status.update(label=f"{step.label} : la cible ne répond pas", state="error")
                return False
        status.update(label=f"{step.label} : terminé", state="complete", expanded=False)
    return True


def run_sequence(container, steps: dict[str, pl.Step], keys: tuple[str, ...]) -> None:
    with container:
        for key in keys:
            step = steps[key]
            missing = pl.missing_prerequisites(step)  # état réel, pas le cache
            if missing:
                for message in missing:
                    st.error(f"{step.label} : {message}")
                return
            if not execute_step(step):
                st.error("Étape en échec : lire le journal ci-dessus. Les étapes suivantes sont annulées.")
                return
        st.success("Terminé. Les résultats sont dans l'onglet « Résultats ».")
    cached_status.clear()


# --- En-tête et barre latérale ----------------------------------------------

st.title("🛡️ Tests de sécurité d'API assistés par IA")
st.caption("Un LLM local génère des attaques contre OWASP Juice Shop ; les résultats sont comparés à OWASP ZAP.")
st.warning(
    "Usage pédagogique uniquement : toutes les requêtes visent la cible locale "
    f"`{pl.TARGET_URL}` (liste blanche codée et testée)."
)

with st.sidebar:
    st.header("État du système")
    status_now = cached_status()
    st.markdown(badge(status_now["docker"], "Docker"))
    st.markdown(badge(status_now["target"], "Cible Juice Shop"))
    st.markdown(badge(status_now["ollama"], "Ollama"))
    st.markdown(badge(status_now["model"], f"Modèle {pl.LLM_MODEL}"))
    if st.button("Actualiser"):
        cached_status.clear()
        st.rerun()

    with st.expander("Paramètres avancés"):
        zap_mode = st.selectbox(
            "Mode du scan ZAP", pl.ZAP_MODES, index=pl.ZAP_MODES.index("full"),
            help="« baseline » : passif et rapide. « full » : scan actif, plus long.",
        )
        repro_runs = st.number_input("Runs de reproductibilité", min_value=1, max_value=10, value=3)

steps = pl.build_steps(zap_mode=zap_mode, repro_runs=int(repro_runs))

tab_demo, tab_results, tab_about = st.tabs(["🚀 Démonstration", "📊 Résultats", "ℹ️ Comment ça marche"])

# --- Onglet démonstration ----------------------------------------------------

with tab_demo:
    st.write(
        "Chaque bouton lance les vraies commandes du projet : vous n'avez rien à taper. "
        "Les étapes peuvent durer plusieurs minutes (LLM local, scan ZAP)."
    )
    output = st.container()  # les journaux s'affichent ici, au-dessus des boutons
    if st.button("▶️ Lancer la démonstration complète", type="primary"):
        run_sequence(output, steps, pl.DEMO_SEQUENCE)

    st.divider()
    st.subheader("Étape par étape")
    for key in (*pl.DEMO_SEQUENCE, "repro"):
        step = steps[key]
        text_col, button_col = st.columns([5, 1])
        text_col.markdown(f"**{step.label}**  \n{step.description}")
        if button_col.button("Lancer", key=f"run_{key}"):
            run_sequence(output, steps, (key,))

# --- Onglet résultats --------------------------------------------------------

with tab_results:
    results = pl.load_results(zap_mode=zap_mode)
    if not (results.has_agent or results.has_zap):
        st.info("Aucun résultat pour l'instant : lancez la démonstration (dossier data/ vide ou absent).")
    else:
        st.caption(
            "Ces résultats sont lus dans le dossier data/ : cet onglet fonctionne même sans "
            "Docker ni Ollama (plan de repli pour une soutenance)."
        )
        agent_col, zap_col = st.columns(2)
        with agent_col:
            st.subheader("🤖 Agent IA")
            grouped = pl.group_findings(results.agent_findings)
            m1, m2 = st.columns(2)
            m1.metric("Constats distincts", len(grouped))
            m2.metric("Challenges résolus", solved_label(results.agent_solved))
        with zap_col:
            st.subheader(f"🕷️ ZAP ({zap_mode})")
            m1, m2 = st.columns(2)
            m1.metric("Constats", len(results.zap_findings))
            m2.metric("Challenges résolus", solved_label(results.zap_solved))
        st.caption(
            "« Challenges résolus » = failles réellement exploitées, d'après l'état de Juice Shop "
            "(la mesure la plus fiable)."
        )

        if results.category_metrics:
            st.subheader("Le jugement de l'agent face à la réalité")
            summary = results.category_metrics.get("summary", {})
            p1, p2 = st.columns(2)
            p1.metric("Précision", percent(summary.get("precision")))
            p2.metric("Rappel", percent(summary.get("recall")))
            st.dataframe([
                {
                    "Catégorie": m["category"],
                    "Réellement exploitée": "oui" if m["solved_for_real"] else "non",
                    "Signalée par l'agent": "oui" if m["reported_by_agent"] else "non",
                    "Verdict": m["verdict"],
                }
                for m in results.category_metrics.get("metrics", [])
            ])
            st.caption(
                "Faux positif : l'agent signale une faille que Juice Shop ne confirme pas comme "
                "exploitée. Granularité : la catégorie."
            )

        if grouped:
            st.subheader("Constats de l'agent")
            st.dataframe([
                {
                    "Catégorie": f["category"], "Méthode": f["method"], "Endpoint": f["endpoint"],
                    "Paramètre": f.get("parameter", ""), "Sévérité": f["severity"],
                    "Occurrences": f["occurrences"], "Preuve": f.get("evidence", "")[:90],
                }
                for f in grouped
            ])

        if results.vs_zap:
            st.subheader("Agent contre ZAP")
            counts = pl.comparison_counts(results.vs_zap)
            c1, c2, c3 = st.columns(3)
            c1.metric("Trouvés par les deux", counts["communs"])
            c2.metric("Agent seulement", counts["agent_seul"])
            c3.metric("ZAP seulement", counts["zap_seul"])
            st.caption("Comparaison à la granularité (catégorie, endpoint).")
            for label, key in (("Agent seulement", "agent_only"), ("Trouvés par les deux", "common")):
                items = results.vs_zap.get(key, [])
                if items:
                    with st.expander(f"{label} ({len(items)})"):
                        st.dataframe([{"Catégorie": c, "Endpoint": e} for c, e in items])
            zap_by_category = pl.count_by_category(results.zap_findings)
            if zap_by_category:
                with st.expander("Constats ZAP par catégorie"):
                    st.dataframe([{"Catégorie": k, "Constats": v} for k, v in zap_by_category.items()])

        journal = pl.llm_journal_summary()
        if journal["appels"]:
            with st.expander("Journal des appels au LLM"):
                j1, j2, j3, j4 = st.columns(4)
                j1.metric("Appels", journal["appels"])
                j2.metric("Erreurs", journal["erreurs"])
                j3.metric("Tokens en entrée", journal["tokens_entree"])
                j4.metric("Tokens en sortie", journal["tokens_sortie"])

# --- Onglet explications -----------------------------------------------------

with tab_about:
    st.subheader("Le pipeline en un schéma")
    st.graphviz_chart("""
    digraph {
        rankdir=LR; node [shape=box, style=rounded];
        "Prompt par technique" -> "LLM local (Ollama)" -> "Plan d'attaque validé";
        "Plan d'attaque validé" -> "Exécuteur (liste blanche)" -> "Juice Shop (127.0.0.1)";
        "Exécuteur (liste blanche)" -> "Juge heuristique" -> "Constats de l'agent";
        "ZAP" -> "Constats de ZAP";
        "Challenges Juice Shop" -> "Évaluation";
        "Constats de l'agent" -> "Évaluation";
        "Constats de ZAP" -> "Évaluation";
    }
    """)
    st.markdown(
        "- **Génération** : un prompt par technique demande au LLM un lot de payloads, validé par "
        "un schéma (sortie JSON contrainte, retry limité).\n"
        "- **Exécution** : liste blanche d'hôte, débit limité, chaque requête enregistrée comme preuve.\n"
        "- **Jugement** : une règle explicite par technique, sa limite est documentée dans le code.\n"
        "- **Évaluation** : les constats sont confrontés à l'état réel de Juice Shop, puis à ZAP."
    )
    st.subheader("Prompts utilisés")
    for technique, template in TECHNIQUE_PROMPTS.items():
        with st.expander(f"{technique} (version {template.version})"):
            st.markdown(f"**Pourquoi ce prompt :** {template.rationale}")
            st.code(template.system, language="text")
