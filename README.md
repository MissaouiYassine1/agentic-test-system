# ai-test : tests de sécurité d'API assistés par IA

Projet universitaire (3e année Génie Informatique), **Sujet 6 : tests de
sécurité d'API assistés par IA**. Un agent s'appuyant sur un LLM local
génère des charges utiles d'attaque, les exécute contre une API
volontairement vulnérable (**OWASP Juice Shop**), puis ses résultats sont
comparés à ceux d'un scanner classique (**OWASP ZAP**) et à une vérité
terrain (les challenges de Juice Shop).

> ⚠️ **Usage strictement pédagogique.** Toutes les requêtes visent
> **uniquement** la cible locale `127.0.0.1:3000` (liste blanche codée et
> testée). Ne jamais pointer ce projet vers un système qui ne vous
> appartient pas. Voir [`docs/scope.md`](docs/scope.md).

## Sommaire

1. [Prérequis](#1-prérequis)
2. [Installation](#2-installation)
3. [Configuration](#3-configuration)
4. [Lancer la cible](#4-lancer-la-cible)
5. [Vérifier l'installation](#5-vérifier-linstallation)
6. [Reproduire la démonstration complète](#6-reproduire-la-démonstration-complète)
7. [Interface graphique (optionnelle)](#7-interface-graphique-optionnelle)
8. [Fonctionnement](#8-fonctionnement)
9. [Structure du dépôt](#9-structure-du-dépôt)
10. [Documentation](#10-documentation)
11. [Dépannage](#11-dépannage)

## 1. Prérequis

| Outil | Rôle | Vérification |
|---|---|---|
| Git | cloner le dépôt | `git --version` |
| Docker (Docker Desktop sous Windows, **démarré**) | Juice Shop et ZAP | `docker compose version` |
| Python **3.12 ou plus** | le projet | `python --version` |
| Ollama | LLM local, 100 % gratuit, sans clé d'API | `ollama --version` |

Modèle de langage utilisé : **`llama3.1:8b`**. À télécharger une seule fois :

```powershell
ollama pull llama3.1:8b
```

Aucun fournisseur cloud n'est utilisé : le coût par exécution est nul.

## 2. Installation

Commandes PowerShell, à lancer dans le dossier de votre choix :

```powershell
git clone https://github.com/<compte>/agentic-test-system.git
cd agentic-test-system

python -m venv .venv
.\.venv\Scripts\Activate.ps1

pip install -r requirements.txt
pip install -e .
```

`pip install -e .` installe le paquet `aitest` (dossier `src/`) : il est
nécessaire pour que `python -m aitest...` fonctionne.

Si l'activation est refusée (politique d'exécution) :
`Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`, puis relancer
l'activation.

## 3. Configuration

```powershell
Copy-Item .env.example .env
```

Les valeurs par défaut conviennent pour une installation standard. Le
fichier `.env` ne doit **jamais** être versionné (déjà dans `.gitignore`).

| Variable | Rôle | Défaut |
|---|---|---|
| `LLM_MODEL` | modèle Ollama | `llama3.1:8b` |
| `OLLAMA_BASE_URL` | serveur Ollama local | `http://127.0.0.1:11434` |
| `TARGET_BASE_URL` | cible (liaison locale uniquement) | `http://127.0.0.1:3000` |
| `EXECUTOR_MIN_INTERVAL_S` | délai minimal entre deux requêtes | `0.5` |
| `EXECUTOR_TIMEOUT_S` | délai maximal par requête | `10` |
| `MAX_STEPS` | budget : nombre maximal d'étapes de l'agent | `20` |
| `MAX_COST_USD` | budget : coût maximal (toujours 0 avec Ollama) | `1.00` |

## 4. Lancer la cible

```powershell
docker compose up -d juice-shop   # http://127.0.0.1:3000 (local uniquement)
docker compose down               # arrête et détruit le conteneur (état remis à zéro)
```

La première fois, Docker télécharge l'image (version figée dans
`docker-compose.yml`). Attendre quelques secondes que l'application réponde.

## 5. Vérifier l'installation

```powershell
# 1) Tests unitaires et lint (ne nécessitent ni Docker ni Ollama)
ruff check .
pytest -m "not integration"

# 2) Ollama répond-il ? (le premier appel peut être lent : chargement du modèle)
python -m aitest.llm.ollama_hello

# 3) Tests d'intégration (nécessitent Juice Shop lancé ET Ollama)
pytest -m integration
```

Résultat attendu pour le point 1 : `All checks passed!` puis tous les tests
passent. Les tests marqués `integration` sont **volontairement exclus de la
CI GitHub** : le runner n'a ni Docker Compose, ni Ollama.

## 6. Reproduire la démonstration complète

Ordre à respecter : vérité terrain, puis ZAP, puis agent, puis évaluation.
Juice Shop doit tourner (`docker compose up -d juice-shop`) et Ollama aussi.

> Les durées dépendent de votre machine (surtout du LLM sans GPU et du scan
> actif de ZAP) : prévoir plusieurs minutes pour les étapes B et C. Chaque
> étape affiche sa progression. Le mode \linear\ est conservé pour la comparaison.

### A. Vérité terrain (challenges Juice Shop du périmètre)

```powershell
python -m aitest.eval.ground_truth
```

Produit `data/ground_truth/challenges.json`.

### B. Scanner de référence : OWASP ZAP

```powershell
python -m aitest.baseline.run_zap full        # scan actif ; "baseline" = passif, plus rapide
python -m aitest.baseline.zap_report full     # alertes compactes -> data/baseline/
python -m aitest.baseline.normalize full      # alertes -> findings au format commun
python -m aitest.eval.oracle zap_full         # challenges résolus par ZAP
```

À lancer **dans cet ordre et sans réinitialiser la cible** entre le scan et
l'oracle : l'oracle lit l'état de Juice Shop juste après l'attaque.

Produit `data/baseline/zap_full_alerts.json`, `zap_full_findings.json` et
`zap_full_solved.json` (rapports bruts dans `runs/zap/`, non versionnés).

### C. Agent IA

```powershell
python -m aitest.agent.run_all [linear|react] [greedy|balanced|creative]
```

Remet la cible à zéro, lance l'agent sur les trois techniques
(`sql_injection`, `broken_access_control`, `broken_authentication`), exporte
le rapport, puis relève les challenges résolus.

- **mode** (optionnel, défaut `react`) : `react` observe-pense-agis, un payload à la fois, avec ses garde-fous ; `linear` propose un lot de payloads par technique, conservé pour la comparaison.
  payloads par technique en un seul appel LLM (`loop.py`) ; `react` observe
  le résultat de chaque tentative avant de décider la suivante, un payload à
  la fois (`react.py`), avec ses propres garde-fous contre les
  hallucinations et les boucles sans progrès (`react_guard.py`).
- **profil** (optionnel) : `greedy`, `balanced` ou `creative` — surcharge le
  décodage du LLM pour tout le run, quelles que soient les variables
  `LLM_*` du `.env` (voir `.env.example` pour tous les paramètres
  disponibles individuellement : `LLM_TEMPERATURE`, `LLM_TOP_K`,
  `LLM_TOP_P`, `LLM_SEED`...).

Produit `data/agent/agent_run_findings.json` et
`data/agent/agent_run_config.json` (mode, modèle, décodage effectivement
utilisé, configuration de l'agent — pour pouvoir comparer deux runs entre
eux) et `data/baseline/agent_run_solved.json`. Les appels au LLM sont
journalisés dans `runs/llm/calls.jsonl`, les preuves d'exécution dans
`runs/`.

Un seul run ne prouve rien (un LLM n'est pas déterministe). Pour mesurer la
**reproductibilité** sur N exécutions (cible remise à zéro à chaque fois,
même mode et même profil sur les N) :

```powershell
python -m aitest.agent.run_n 3 [linear|react] [greedy|balanced|creative]
```

### D. Évaluation

```powershell
python -m aitest.eval.compare_agent_to_truth agent_run        # précision, rappel, faux positifs
python -m aitest.eval.compare_agent_to_zap agent_run full     # agent vs ZAP : communs / propres à chacun
```

Produit `data/eval/agent_run_category_metrics.json` et
`data/eval/agent_run_vs_zap.json`. Interprétation : voir
[`docs/evaluation.md`](docs/evaluation.md).

### Utilisations ponctuelles

```powershell
python -m aitest.agent.generate_by_technique sql_injection   # voir les payloads générés pour une technique
python -m aitest.agent.loop sql_injection                    # exécuter l'agent sur une seule technique
```

## 7. Interface graphique (optionnelle)

Une interface web locale permet de lancer la démonstration et de consulter
les résultats **sans taper de commandes** (utile pour une soutenance).

```powershell
pip install -e ".[ui]"     # une seule fois : installe Streamlit
python -m aitest.ui        # ouvre http://127.0.0.1:8501 dans le navigateur
```

- **Démonstration** : un bouton lance tout le pipeline (cible, vérité
  terrain, ZAP, agent, évaluation) ; chaque étape peut aussi être lancée
  séparément, avec sa sortie en direct. Les prérequis manquants (Docker,
  Ollama, modèle) sont signalés clairement avant de lancer.
- **Résultats** : lus dans `data/`, donc affichables **sans Docker ni
  Ollama** (plan de repli de la soutenance) : agent contre ZAP, précision et
  rappel, constats, journal des appels au LLM.
- **Comment ça marche** : schéma du pipeline et prompts utilisés.

L'interface n'exécute que les commandes prévues par le projet et n'écoute
que sur `127.0.0.1` (elle peut lancer des scans : elle ne doit jamais être
exposée sur le réseau). Elle n'est pas installée par la CI.

## 8. Fonctionnement

```
Prompt de technique ──► LLM (Ollama, sortie JSON validée) ──► AttackPlan
                                                                  │
                         liste blanche (127.0.0.1 uniquement) ◄───┘
                                      │
                               Exécuteur HTTP ──► Juice Shop
                                      │
                               Juge heuristique ──► Finding ──► rapport JSON
                                      │
              Budget (étapes, coût) borne toute la boucle
```

- **Génération** : un prompt par technique produit un lot de payloads, validé
  par un schéma Pydantic (retry limité). Des garde-fous corrigent les champs
  que le modèle omet et rejettent les endpoints inventés.
- **Exécution** : liste blanche d'hôte, débit limité, délai maximal, chaque
  requête enregistrée comme preuve (JSONL).
- **Jugement** : un signal explicite par technique, avec sa limite
  documentée dans `src/aitest/agent/judge.py`.
- **Garde-fous éthiques** : cible locale, budget d'étapes, aucun payload
  destructeur, aucun secret versionné (`docs/scope.md`).

## 9. Structure du dépôt

```
.
├── docker-compose.yml        # Juice Shop (toujours) + ZAP (profil "scan")
├── pyproject.toml            # paquet, pytest, ruff
├── requirements.txt          # dépendances figées
├── .env.example              # modèle de configuration
├── .github/workflows/ci.yaml # lint + tests unitaires à chaque push
├── docs/                     # périmètre, reconnaissance, prompts, évaluation
├── data/                     # résultats versionnés (vérité terrain, ZAP, agent, évaluation)
├── runs/                     # sorties brutes, journaux, preuves (régénérables, non versionnées)
├── src/aitest/
│   ├── agent/                # prompts, génération, boucle, juge, budget, rapport, runs
│   ├── baseline/             # scan ZAP et normalisation en findings
│   ├── eval/                 # vérité terrain, oracle, métriques, comparaisons
│   ├── executor/             # liste blanche, exécution HTTP, preuves
│   ├── llm/                  # abstraction LLM, Ollama, journal des appels
│   ├── ui/                   # interface graphique (pipeline.py testé, app.py = affichage)
│   └── findings.py           # format commun des findings (ZAP et agent)
└── tests/                    # tests unitaires et d'intégration
```

Le dossier `data/` contient les résultats d'un run de référence : il sert de
plan de repli si Docker ou Ollama est indisponible.

## 10. Documentation

| Document | Contenu |
|---|---|
| [`docs/scope.md`](docs/scope.md) | périmètre, règles éthiques, métriques, livrables |
| [`docs/api-recon.md`](docs/api-recon.md) | reconnaissance de l'API Juice Shop, endpoints retenus |
| [`docs/prompts.md`](docs/prompts.md) | prompts utilisés et leurs versions |
| [`docs/evaluation.md`](docs/evaluation.md) | méthode et résultats de l'évaluation |

## 11. Dépannage

| Symptôme | Cause probable | Solution |
|---|---|---|
| `La cible ne répond pas après le redémarrage` | Docker Desktop non démarré ou image en cours de téléchargement | démarrer Docker Desktop, relancer |
| Erreur de connexion vers `:11434` | Ollama non lancé | lancer l'application Ollama (ou `ollama serve`) |
| Le run semble bloqué | le LLM local est lent (sans GPU) | patienter : des logs de progression s'affichent à chaque étape |
| `LLM_MODEL doit être défini dans .env` | `.env` absent | `Copy-Item .env.example .env` |
| `No module named aitest` | paquet non installé | `pip install -e .` dans le venv activé |
| `pip install -e ".[ui]"` échoue | Python trop récent pour une dépendance de Streamlit | créer un venv avec Python 3.12 ou 3.13 pour l'interface |
| Oracle à 0 challenge après un scan | cible réinitialisée avant l'oracle | relancer le scan puis l'oracle sans `docker compose down` entre les deux |