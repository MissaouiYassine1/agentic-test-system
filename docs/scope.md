# Périmètre, éthique et métriques

## 1. Objectif
Évaluer ce qu'un agent IA apporte, face à un scanner classique, pour détecter
des vulnérabilités d'API sur une application volontairement vulnérable.

## 2. Système sous test (à faire valider par l'enseignant)
- Cible : OWASP Juice Shop, exécutée en local via Docker, accessible
  uniquement sur 127.0.0.1.
- Scanner de référence : OWASP ZAP.

## 3. Règles éthiques et de sécurité
1. Aucune requête n'est envoyée ailleurs que vers l'hôte autorisé
   (liste blanche codée dans le programme, et testée).
2. La cible n'est jamais exposée sur le réseau (liaison à 127.0.0.1).
3. L'agent a un budget : nombre d'étapes maximal et coût maximal.
4. Les charges utiles destructrices (suppression massive, déni de service)
   sont exclues du périmètre.
5. Aucun secret (clé d'API) n'est versionné.
6. Les techniques produites ne sont utilisées qu'à des fins pédagogiques.

## 4. Types de vulnérabilités ciblés
- Injections (SQL, etc.)
- Contrôle d'accès défaillant (IDOR)
- Authentification faible

## 5. Métriques (définies AVANT les expériences)
| Métrique | Définition |
|---|---|
| Rappel | vulnérabilités réelles trouvées / vulnérabilités réelles connues |
| Précision | alertes correctes / alertes émises |
| Faux positifs | alertes émises qui ne correspondent à aucune faille |
| Sorties valides | sorties JSON valides au 1er essai / sorties totales |
| Coût | coût en dollars (ou tokens) par exécution |
| Durée | temps d'exécution par exécution |
| Reproductibilité | variation des résultats sur N exécutions identiques |

Vérité terrain : la liste des challenges de Juice Shop (voir phase 1).

## 6. Livrables
- [x] Système sous test validé (migration effectuée)
- [x] Au moins une métrique quantitative
- [x] Journal de prompts (`data/prompts/journal.jsonl`)
- [x] Dépôt Git + README reproductible
- [ ] Présentation et démonstration (hors dépôt)