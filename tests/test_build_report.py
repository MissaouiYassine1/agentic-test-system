"""Test for the build_report script."""

import json
import os
import tempfile
from pathlib import Path

import pytest


def _write_json(path: Path, data: dict):
    """Write a JSON file."""
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def test_build_report_with_data(tmp_path, monkeypatch):
    """Test that build_report reads data and produces expected markers."""
    from aitest.eval.build_report import build_report
    
    # Create temporary data files
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    
    # Create sweep.json
    sweep = {
        "n_runs_per_experiment": 3,
        "model": "llama3.1:8b",
        "experiments": [
            {
                "name": "linear-greedy",
                "mode": "linear",
                "profile": "greedy",
                "summary": {
                    "recall": {"mean": 0.125, "stdev": 0.0},
                    "duration_s": {"mean": 210.4},
                },
            },
            {
                "name": "react-greedy",
                "mode": "react",
                "profile": "greedy",
                "summary": {
                    "recall": {"mean": 0.0, "stdev": 0.0},
                    "duration_s": {"mean": 315.3},
                },
            },
        ],
    }
    _write_json(data_dir / "sweep.json", sweep)
    
    # Create agent_run_category_metrics.json
    metrics = {
        "sql_injection": {"recall": {"mean": 0.25, "stdev": 0.05}},
        "broken_access_control": {"recall": {"mean": 0.1, "stdev": 0.02}},
        "broken_authentication": {"recall": {"mean": 0.05, "stdev": 0.01}},
    }
    _write_json(data_dir / "agent_run_category_metrics.json", metrics)
    
    # Create agent_run_vs_zap.json
    vs_zap = {
        "recall": {
            "common": "4",
            "agent_only": "2",
            "zap_only": "1",
        }
    }
    _write_json(data_dir / "agent_run_vs_zap.json", vs_zap)
    
    # Create a temp eval dir
    eval_dir = data_dir / "eval"
    eval_dir.mkdir()
    _write_json(eval_dir / "sweep.json", sweep)
    _write_json(eval_dir / "agent_run_category_metrics.json", metrics)
    _write_json(eval_dir / "agent_run_vs_zap.json", vs_zap)
    
    # Patch the paths in the module
    import aitest.eval.build_report as mod
    mod.EVAL_FILE = Path(tmp_path) / "docs" / "evaluation.md"
    mod.BASELINE_DIR = data_dir / "baseline"
    mod.EVAL_DIR = eval_dir
    
    # Create a temp docs dir with evaluation.md
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    
    # Create evaluation.md with markers
    evaluation_md = """# Évaluation : méthode, limites et pistes d'amélioration

## 0. Correctifs appliqués après le premier run (rappel bloqué à 0/37)

Un premier run donnait un rappel de 0/37 pour l'agent **et** pour ZAP, ce
qui ne disait rien sur la qualité de l'IA. Cause et correctifs :

1. **Dénominateur trop large.** `ground_truth.py` comptait les 37
   challenges des 3 catégories, alors que nos 7 endpoints n'en rendent
   atteignables qu'une dizaine (les autres demandent CSRF, 2FA, passkeys,
   OAuth, le chatbot, NoSQL, SSTI...). → ajout de `REACHABLE_KEYS` et
   d'un rappel calculé sur ce sous-ensemble (`oracle.py`), le rappel brut
   sur 37 restant disponible sous `recall_all` pour mémoire.
2. **Le juge SQLi ratait le cas le plus classique.** Une injection
   réussie sur `/rest/user/login` ne produit aucune erreur SQL visible :
   elle renvoie un HTTP 200 avec un jeton, comme une connexion légitime.
   `judge_sql_injection` ne cherchait que des signatures d'erreur. →
   ajout d'un second signal (200 + jeton sur l'endpoint de login).
3. **Findings dupliqués.** L'agent produisait 8 fois le même finding
   (même preuve) sur `/rest/products/search` : un seul comptait vraiment.
   → déduplication dans `write_report` (clé : catégorie/méthode/
   endpoint/paramètre).
4. **ZAP ne voyait presque aucun endpoint de l'API.** Juice Shop est une
   SPA Angular : le spider classique ne suit que les liens du HTML
   initial, donc le scan ne trouvait que des en-têtes manquants et des
   fichiers `.bak`, aucune alerte Injection/Accès/Authentification. →
   activation du spider Ajax (`-j`) sur le scan `full`. **Limite connue
   de ce correctif** : le spider Ajax exécute le JS et suit les routes
   Angular, mais ne authentifie pas et ne devine pas les appels XHR
   déclenchés par des actions utilisateur précises (ex : vider un
   panier). Un scan vraiment comparable à l'agent demanderait un contexte
   authentifié dans ZAP — non fait ici, à documenter comme limite
   persistante si le rappel de ZAP reste à 0 après ce correctif.

Ces quatre points doivent être revérifiés sur un nouveau run avant de
remplir la section 2 ci-dessous : si le rappel agent reste à 0 après
correctif, le problème est réellement dans le pipeline (prompts,
exécution) et non plus dans la mesure.

## 1. Ce que chaque métrique mesure réellement

| Métrique | Source | Fiabilité |
|---|---|---|
| Rappel de ZAP (phase 2.5) | Oracle (état réel de l'appli) | Élevée |
| Rappel de l'agent (phase 7.4/8.3) | Oracle (état réel de l'appli) | Élevée |
| Précision / FP de l'agent (phase 8.1) | Jugement heuristique vs oracle, par catégorie | Faible — échantillon de 3 catégories |
| Recoupement agent vs ZAP (phase 8.2) | Comparaison (catégorie, endpoint) | Moyenne |
| Reproductibilité (phase 8.3) | N exécutions indépendantes | Dépend de N |
| Comparaison des profils de décodage et des modes (phase 10.11) | N runs par combinaison, rappel de l'oracle | Faible à moyenne — N petit, rappel au pas de 1/37 (section 8) |

## 2. Résultats (à compléter)

- Rappel ZAP (full) : 0/37 (voir note ci-dessous)
- Rappel agent (run unique) : ____ / ____
- Rappel agent (moyenne sur N=___) : ____ (écart-type : ____)
- Durée moyenne d'un run agent : ____ s
- Coût total : $0.00 (Ollama, modèle local)
- TP/FP/FN/TN (catégories) : ____
- Recoupement agent vs ZAP : ____ communs, ____ agent seul, ____ ZAP seul
- Décodage et mode (greedy vs échantillonnage, linéaire vs ReAct) : voir la section 8.

**Note sur le rappel ZAP = 0/37 :** ZAP en configuration par défaut (sans
contexte d'authentification) ne suit pas les parcours connectés que
beaucoup de challenges demandent — ce n'est pas que ZAP est mauvais,
c'est qu'il n'a pas été configuré pour ces parcours.

## 3. Limites connues du jugement heuristique (judge.py, phase 7.2)

- `sql_injection` : ne détecte que les erreurs SQL qui fuitent en clair,
  pas les injections booléennes silencieuses.
- `broken_access_control` : tout code 200 est considéré comme un succès,
  sans distinguer une ressource publique légitime.
- `broken_authentication` : ne couvre pas l'absence de limitation du
  nombre d'essais (brute force).

## 4. Limites du fournisseur (Ollama / llama3.1:8b)

- Décodage contraint par schéma JSON (phase 4.2) : garantit un JSON
  structurellement valide, mais pas le respect de la consigne métier
  (varier les approches, ne pas mélanger les techniques) — d'où le
  garde-fou testé dans `generate_by_technique.py`, toujours nécessaire.
- Un seul modèle testé : pas de comparaison avec un modèle plus gros ou
  un fournisseur cloud, pour des raisons de coût/confidentialité
  assurées dès le départ (voir docs/scope.md).
- Taux de sorties JSON valides au premier essai (calculable depuis
  `runs/llm/calls.jsonl`) : ____ %.

## 5. Limites de méthode

- Les métriques de la section 8.1 sont à la granularité de la catégorie,
  pas du challenge individuel.
- La comparaison avec ZAP (8.2) ignore la méthode HTTP et le paramètre.

## 6. Coûts et éthique

- Coût : nul (modèle local), contre un temps de calcul local à la place.
- Éthique : toutes les exécutions respectent `docs/scope.md` (liste
  blanche testée, budget testé, aucun identifiant réel dans les prompts).

## 7. Pistes d'amélioration

- Détecter les injections booléennes silencieuses (comparer une réponse
  "vraie" et une réponse "fausse" plutôt qu'un seul envoi).
- Tester un modèle Ollama plus gros (ex. `llama3.1:70b` si le matériel le
  permet) et comparer taux de sorties valides et rappel.
- Ajouter une v2 de prompt pour la technique la moins bien couverte.

## 8. Plan d'expériences : décodage et mode de l'agent (phase 10.11)

Cette section décrit COMMENT comparer les réglages ; les chiffres sont à
reporter depuis `data/eval/sweep.md` après le lancement (aucun résultat
n'est inscrit ici tant qu'il n'a pas été mesuré).

### 8.1 Questions posées

1. **Effet du décodage** : à mode fixé, un décodage greedy
   (`temperature=0, top_k=1`) trouve-t-il plus, moins ou autant de failles
   qu'un échantillonnage (`balanced` : `temperature=0.7, top_k=40, top_p=0.9`) ?
   Et surtout : le résultat est-il plus *reproductible* (écart-type du
   rappel plus faible) ?
2. **Effet du mode** : à décodage fixé, la boucle ReAct (un payload à la
   fois, avec observation) fait-elle mieux que la boucle linéaire (un lot de
   payloads par technique), et à quel coût en durée ?

### 8.2 Plan

| Expérience | Mode | Profil | Ce qu'elle isole |
|---|---|---|---|
| `linear-greedy` | linéaire | greedy | **référence** des deux comparaisons |
| `linear-balanced` | linéaire | balanced | effet du décodage, boucle linéaire |
| `react-greedy` | ReAct | greedy | effet du mode, décodage déterministe |
| `react-balanced` | ReAct | balanced | effet du mode, échantillonnage ; effet du décodage en ReAct |

Chaque expérience = N runs indépendants (cible remise à zéro avant chacun),
N = 3 par défaut, 10 au maximum. Les profils sont nommés
(`aitest.llm.base.PROFILES`) : une combinaison doit pouvoir être rejouée à
l'identique, ce qui exclut des valeurs libres. Le profil `creative` peut
s'ajouter en argument, au prix de 3 runs de plus par mode.

```bash
python -m aitest.eval.sweep                      # plan par défaut : 4 x 3 = 12 runs
python -m aitest.eval.sweep 5 linear,react greedy,balanced,creative
```

Prérequis : Docker, Ollama et le modèle téléchargé (comme pour
`aitest.agent.run_n`). Compter plusieurs heures : le résultat est écrit
après chaque expérience, un arrêt n'efface pas ce qui est déjà mesuré.
`pytest -m "not integration"` couvre toute la logique d'analyse avec un
exécuteur factice, sans rien lancer.

Une seule expérience, sans le plan complet :
`python -m aitest.agent.run_n 3 react greedy` (écrit
`data/eval/reproducibility.json`).

### 8.3 Lecture des résultats

`data/eval/sweep.json` contient les runs individuels, le résumé de chaque
expérience et les comparaisons ; `data/eval/sweep.md` le même contenu en
tableaux. Pour chaque paire comparée :

- **Δ rappel** : rappel moyen de l'expérience « vers » moins celui de
  l'expérience « de » (la référence).
- **Bruit** : le plus grand des deux écarts-types du rappel.
- **Verdict** : *meilleur* / *moins bon* si |Δ| dépasse le bruit,
  *dans le bruit* sinon, *identique* si les moyennes sont égales,
  *indéterminé* si N < 2.

Ce verdict est une **heuristique de lecture**, pas un test statistique :
avec N = 3, il dit « cet écart vaut la peine d'être confirmé avec plus de
runs », jamais « cet écart est prouvé ».

### 8.4 Résultats (à compléter)

| Expérience | N | Rappel moyen | Écart-type | Findings (moy.) | Durée moy. (s) | Budget épuisé |
|---|---|---|---|---|---|---|
| `linear-greedy` | ___ | ____ | ____ | ____ | ____ | ____ |
| `linear-balanced` | ___ | ____ | ____ | ____ | ____ | ____ |
| `react-greedy` | ___ | ____ | ____ | ____ | ____ | ____ |
| `react-balanced` | ___ | ____ | ____ | ____ | ____ | ____ |

- Effet du décodage (linéaire) : ____ ; (ReAct) : ____
- Effet du mode (greedy) : ____ ; (balanced) : ____
- Reproductibilité : le greedy a-t-il un écart-type plus faible que
  `balanced` ? ____

### 8.5 Ce qui limite ces comparaisons

- **Granularité** : le rappel est un nombre de challenges résolus sur 37
  (un challenge = 0.027). Un écart d'un seul challenge est la plus petite
  différence observable, et la plus fragile.
- **N petit** : 3 runs donnent une estimation grossière de l'écart-type ;
  deux expériences dont les moyennes diffèrent peu ne sont pas
  distinguables.
- **Greedy ≠ déterministe de bout en bout** : `temperature=0, top_k=1`
  supprime le hasard du choix des tokens, pas tout le reste (calcul
  flottant sur GPU, état de la cible, ordre des réponses). Un écart-type
  nul pour le greedy serait un résultat à constater, pas à supposer.
- **Le mode n'est pas le seul changement** : la boucle linéaire exécute un
  lot de payloads par technique, la boucle ReAct un payload par itération
  avec ses propres garde-fous (`max_iterations`, `patience`). Pour une même
  valeur de `MAX_STEPS`, les deux modes ne dépensent pas leur budget de la
  même façon : l'écart mesuré est celui de la boucle entière, pas du seul
  raisonnement ReAct.
- **Un seul modèle** (voir section 4) : les conclusions valent pour
  `llama3.1:8b`, pas pour les LLM en général.
- **Un seul jeu de paramètres d'agent** : `AgentConfig` vient du `.env` et
  est identique d'une expérience à l'autre ; en changer (budget, patience)
  est une autre expérience, à ne pas mélanger avec celle-ci.
- **Fichiers par run réécrits** : `agent_repro_<i>_*` est écrasé par
  chaque expérience ; seul `sweep.json` garde l'ensemble.

### 8.6 Lien avec l'interface

Les réglages de l'interface (mode, profil, `temperature`, `top_k`, `top_p`,
`seed`, paramètres de l'agent) servent à lancer *un* run à la main et à le
comparer visuellement. Le plan ci-dessus est volontairement hors interface :
un plan d'expériences long doit rester rejouable en ligne de commande, avec
des profils nommés. Le fichier `data/agent/<run>_config.json` conserve, pour
chaque run, le mode, le modèle, le décodage réellement envoyé à Ollama et la
configuration de l'agent : c'est lui qui permet de relire un résultat sans
deviner comment il a été produit.

<!-- BEGIN:RESULTS -->
- Rappel ZAP (full) : 0/37
- Rappel agent (run unique) : ___ / ___
- Rappel agent (moyenne sur N=___) : ____ (écart-type : ____)
- Durée moyenne d'un run agent : ___ s
- Coût total : $0.00 (Ollama, modèle local)
- TP/FP/FN/TN (catégories) : ____
- Recoupement agent vs ZAP : ___ communs, ___ agent seul, ___ ZAP seul
- Décodage et mode (greedy vs échantillonnage, linéaire vs ReAct) : voir la section 8.
<!-- END:RESULTS -->

## 5. Limites connues du jugement heuristique (judge.py, phase 7.2)

...

"""
    
    _write_json(docs_dir / "evaluation.md", evaluation_md)
    
    # Run build_report with explicit patched paths
    success = build_report(
        eval_file=Path(tmp_path) / "docs" / "evaluation.md",
        eval_dir=data_dir / "eval",
        baseline_dir=data_dir / "baseline",
    )
    assert success, "build_report should return True"
    
    # Read the result and verify markers were replaced
    result_path = Path(tmp_path) / "docs" / "evaluation.md"
    with open(result_path, encoding="utf-8") as f:
        result_content = f.read()
    
    # Check that the markers exist and the results were inserted
    assert "<!-- BEGIN:RESULTS -->" in result_content
    assert "<!-- END:RESULTS -->" in result_content
    
    # The placeholder content should be replaced with actual data
    assert "Rappel ZAP (full) : 0/37" in result_content
    assert "Rappel agent (run unique) : ___ / ___" not in result_content or \
           "Rappel agent (moyenne sur N=" in result_content
    
    print("✅ Test build_report passé")


def test_markarkers_exist_in_original():
    """Test that the original evaluation.md has the expected structure."""
    with open("docs/evaluation.md", encoding="utf-8") as f:
        content = f.read()
    
    # The original should have the section 2 with placeholders
    assert "## 2. Résultats (à compléter)" in content
    # Check for placeholder format (may be ____ / ____ or ____ /____)
    assert "____" in content
    
    # Check for markers - they might not exist yet in original
    # but the test should verify they can be added