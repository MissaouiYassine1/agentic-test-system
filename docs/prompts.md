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
`AttackPlan.model_json_schema()` — plutôt qu'un mécanisme d'outils
forcés comme chez Anthropic, qu'Ollama ne propose pas de la même façon.

## sql_injection — v1

- **Cibles** : `GET /rest/products/search` (q), `POST /rest/user/login`
  (email)
- **Choix clé** : demander explicitement la variété des approches
  (booléen, UNION, commentaire de fin de requête)
- **Pourquoi** : sans cette consigne, les premiers essais produisaient
  presque uniquement des variantes de `' OR 1=1--`

## broken_access_control — v1

- **Cibles** : `GET /rest/basket/{id}` (id), `GET /api/Feedbacks`
- **Choix clé** : préciser que `payload_value` est un identifiant à
  substituer, jamais une charge d'injection
- **Pourquoi** : ce champ est partagé avec `sql_injection` (même schéma
  `AttackPayload`), et sans cette précision le modèle réutilisait parfois
  une syntaxe d'injection ici

## broken_authentication — v1

- **Cibles** : `POST /rest/user/login` (password), `POST /api/Users`
  (email)
- **Choix clé** : n'utiliser que des identifiants plausibles ou publics,
  jamais ceux d'une personne réelle
- **Pourquoi** : fait porter la règle éthique n°4 (`docs/scope.md`) par le
  prompt lui-même, pas seulement par le code qui l'entoure

## Comment faire évoluer un prompt

1. Dupliquer la constante (`..._V2`), jamais écraser une version qui a
   déjà servi à produire des résultats enregistrés.
2. Mettre à jour `TECHNIQUE_PROMPTS` pour pointer vers la nouvelle
   version.
3. Ajouter une entrée ici avec le `rationale` du changement.
4. Committer : `feat(prompts): <technique> vN — <résumé du changement>`.

## Limites connues (à enrichir en phase 8)

- Un seul essai de prompt par technique pour l'instant : pas encore de
  comparaison v1 vs v2 chiffrée.
- Les prompts ne couvrent que les endpoints de `docs/api-recon.md` ;
  élargir la reconnaissance élargira aussi les prompts.
- Le décodage contraint garantit un JSON **structurellement** valide
  (bonnes clés, bons types), mais ne garantit pas que le modèle respecte
  la *consigne métier* (varier les approches, ne pas mélanger les
  techniques) — d'où le garde-fou testé en code dans
  `generate_by_technique.py`, qui reste nécessaire malgré la contrainte
  de schéma.