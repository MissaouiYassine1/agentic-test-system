# Prompts versionnés

Les templates sont dans `src/aitest/agent/prompts.py`. Ce document en
résume l'historique et les choix ; le texte exact envoyé à chaque appel
est de toute façon conservé dans `runs/llm/calls.jsonl` (champs `system`
et `prompt`).

## Note sur le fournisseur

Ces prompts sont écrits pour Ollama : la consigne finale de chaque
system prompt ("Réponds uniquement en JSON conforme au schéma demandé")
reflète le décodage contraint par schéma (phase 4.2) — le serveur Ollama
contraint le décodage token par token pour qu'il respecte le schéma
`AttackPlan.model_json_schema()` (mode linéaire) ou
`ReActStep.model_json_schema()` (mode ReAct) — plutôt qu'un mécanisme
d'outils forcés comme chez Anthropic, qu'Ollama ne propose pas de la même
façon.

## Mode linéaire (`TECHNIQUE_PROMPTS`)

### sql_injection — v1

- **Cibles** : `GET /rest/products/search` (q), `POST /rest/user/login`
  (email)
- **Choix clé** : demander explicitement la variété des approches
  (booléen, UNION, commentaire de fin de requête)
- **Pourquoi** : sans cette consigne, les premiers essais produisaient
  presque uniquement des variantes de `' OR 1=1--`

### broken_access_control — v1

- **Cibles** : `GET /rest/basket/{id}` (id), `GET /api/Feedbacks`
- **Choix clé** : préciser que `payload_value` est un identifiant à
  substituer, jamais une charge d'injection
- **Pourquoi** : ce champ est partagé avec `sql_injection` (même schéma
  `AttackPayload`), et sans cette précision le modèle réutilisait parfois
  une syntaxe d'injection ici

### broken_authentication — v1

- **Cibles** : `POST /rest/user/login` (password), `POST /api/Users`
  (email)
- **Choix clé** : n'utiliser que des identifiants plausibles ou publics,
  jamais ceux d'une personne réelle
- **Pourquoi** : fait porter la règle éthique n°4 (`docs/scope.md`) par le
  prompt lui-même, pas seulement par le code qui l'entoure

## Mode ReAct (`REACT_TECHNIQUE_PROMPTS`, phase 10)

Différence structurelle avec le mode linéaire : le LLM ne produit plus un
lot de tentatives (`AttackPlan`) mais une étape à la fois
(`ReActStep` — voir `schema.py`, phase 10.4), avec le choix explicite
entre continuer (`action="attack"`) et conclure (`action="finish"`). Le
`user_template` a donc un second placeholder, `{history}`, rempli par le
scratchpad des observations passées (phase 10.6) ; il est vide (`(aucune)`
ou équivalent) à la première itération.

### sql_injection — ReAct v1

- Reprend le system prompt linéaire v1 (variété des approches, technique
  fixée) et ajoute deux consignes propres à ReAct : ne jamais répéter un
  payload déjà dans l'historique, et savoir s'arrêter.
- **Pourquoi** : en test manuel, sans la première consigne le modèle
  répétait le même payload à chaque itération (il ne regardait pas
  l'historique) ; sans la seconde, il n'atteignait jamais `finish` avant
  `max_iterations`.

### broken_access_control — ReAct v1

- Même ajout que `sql_injection` : ne pas répéter un identifiant déjà
  essayé, et s'arrêter dès qu'un accès à une ressource d'autrui est
  confirmé plutôt que de continuer jusqu'à `max_iterations`.

### broken_authentication — ReAct v1

- Même ajout que `sql_injection`, en gardant la contrainte éthique n°4
  (identifiants plausibles ou publics) du prompt linéaire v1.

## Comment faire évoluer un prompt

1. Dupliquer la constante (`..._V2`), jamais écraser une version qui a
   déjà servi à produire des résultats enregistrés.
2. Mettre à jour `TECHNIQUE_PROMPTS` ou `REACT_TECHNIQUE_PROMPTS` pour
   pointer vers la nouvelle version.
3. Ajouter une entrée ici avec le `rationale` du changement.
4. Committer : `feat(prompts): <technique> vN — <résumé du changement>`.

## Historique des prompts pour le plan d'expériences (sujet 6)

### Version courante : v1 (décembre 2026)

- **Contexte** : Migration vers la version cible (sujet 6) : agent ReAct par défaut,
  évaluation chiffrée, journal de prompts exportable.
- **Prompts utilisés** :
  - `TECHNIQUE_PROMPTS` (mode linéaire) : sql_injection v1, broken_access_control v1,
    broken_authentication v1 — voir `src/aitest/agent/prompts.py`
  - `REACT_TECHNIQUE_PROMPTS` (mode ReAct) : sql_injection ReAct v1, broken_access_control
    ReAct v1, broken_authentication ReAct v1 — voir `src/aitest/agent/prompts.py`
- **Objectif** :	documenter les versions utilisées pour le plan d'expériences
  linéaire vs ReAct avec profils greedy/balanced, N=3 runs par combinaison.
- **Lien avec les résultats** : voir `data/eval/sweep.json` et `data/eval/sweep.md` pour
  les résultats chiffrés de chaque combinaison.

### Modifications notables pendant la migration

- Mode par défaut changé de `linear` à `react` (step 2.1)
- Export journal des prompts créé (step 3.1)
- Journal des appels LLM versionné dans `data/prompts/journal.jsonl` (step 3.2)
- Générateur de rapport automatiquement rempli dans `docs/evaluation.md` (step 5.1-5.3)

## Limites connues (à enrichir en phase 11/eval)

- Un seul essai de prompt par technique et par mode pour l'instant : pas
  encore de comparaison v1 vs v2 chiffrée, ni linéaire vs ReAct.
- Les prompts ne couvrent que les endpoints de `docs/api-recon.md` ;
  élargir la reconnaissance élargira aussi les prompts.
- Le décodage contraint garantit un JSON **structurellement** valide
  (bonnes clés, bons types), mais ne garantit pas que le modèle respecte
  la *consigne métier* (varier les approches, ne pas répéter un payload de
  l'historique, s'arrêter à bon escient) — d'où les garde-fous testés en
  code (`generate_by_technique.py` en linéaire, `react.py` en phase 10.8),
  qui restent nécessaires malgré la contrainte de schéma.