# ai-test : tests de sécurité d'API assistés par IA

Projet universitaire (3e année Génie Informatique), Sujet 6 : un agent IA
génère et exécute des attaques contre une API volontairement vulnérable
(OWASP Juice Shop), puis ses résultats sont comparés à ceux d'un scanner
classique (OWASP ZAP).

> ⚠️ Toutes les attaques visent **uniquement** une cible locale prévue à cet
> effet. Voir `docs/scope.md`.

## Statut

🚧 En construction (réalisé pas à pas, voir l'historique des commits).

## Prérequis

- Git, Docker, Python (voir `python --version`)

## Installation

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Lancer la cible (Juice Shop)

```powershell
docker compose up -d      # démarre sur http://127.0.0.1:3000 (local uniquement)
docker compose down       # arrête et détruit le conteneur (état remis à zéro)
```

## Reproduire la démonstration

À compléter au fil du projet (objectif : quelques commandes depuis zéro).