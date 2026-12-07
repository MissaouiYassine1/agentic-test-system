# Évaluation : méthode, limites et pistes d'amélioration

## 1. Ce que chaque métrique mesure réellement

| Métrique | Source | Fiabilité |
|---|---|---|
| Rappel de ZAP (phase 2.5) | Oracle (état réel de l'appli) | Élevée |
| Rappel de l'agent (phase 7.4/8.3) | Oracle (état réel de l'appli) | Élevée |
| Précision / FP de l'agent (phase 8.1) | Jugement heuristique vs oracle, par catégorie | Faible — échantillon de 3 catégories |
| Recoupement agent vs ZAP (phase 8.2) | Comparaison (catégorie, endpoint) | Moyenne |
| Reproductibilité (phase 8.3) | N exécutions indépendantes | Dépend de N |

## 2. Résultats (à compléter)

- Rappel ZAP (full) : 0/37 (voir note ci-dessous)
- Rappel agent (run unique) : ____ / ____
- Rappel agent (moyenne sur N=___) : ____ (écart-type : ____)
- Durée moyenne d'un run agent : ____ s
- Coût total : $0.00 (Ollama, modèle local)
- TP/FP/FN/TN (catégories) : ____
- Recoupement agent vs ZAP : ____ communs, ____ agent seul, ____ ZAP seul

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
  assumées dès le départ (voir docs/scope.md).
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

## Exemple concret de non-reproductibilité (section 8.3)

Deux runs successifs du même agent, même modèle, même cible : le premier
a généré un payload vers `/api/Feedbacks` (finding détecté), le second ne
l'a pas regénéré du tout, générant à la place des tentatives de connexion
et d'IDOR. Le LLM choisit des endpoints différents à chaque appel parmi
ceux proposés dans le prompt -- la liste de cibles n'épuise jamais
automatiquement toutes les possibilités en un seul run.

## Limite du juge IDOR, observée concrètement

Un essai réel a produit `GET /rest/basket/2 -> 401`. Le juge
broken_access_control ne compte ce cas ni comme succès ni comme échec
prouvé : la tentative n'était pas précédée d'une connexion réelle en tant
qu'utilisateur A, donc un refus ne prouve pas l'absence de faille IDOR
(qui est un challenge connu de Juice Shop). Un test d'IDOR rigoureux
demanderait une boucle en deux étapes (connexion, puis tentative sur un
ID différent), hors du périmètre actuel de l'agent -- piste
d'amélioration à citer en section 7.