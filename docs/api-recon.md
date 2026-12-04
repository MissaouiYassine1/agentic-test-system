# Reconnaissance de l'API Juice Shop

Cible : http://127.0.0.1:3000 
Méthode : navigation avec les outils de développement (onglet Réseau) puis
vérification avec curl.exe.

## Endpoints retenus pour les tests

| Méthode | Endpoint | Auth requise | Catégorie visée | Vérifié |
|---|---|---|---|---|
| GET | /rest/products/search?q= | non | Injection | [x] |
| POST | /rest/user/login | non | Injection / Authentification | [x] |
| POST | /api/Users | non | Authentification | [x] |
| GET | /rest/user/whoami | oui | Authentification | [x] |
| GET | /rest/basket/{id} | oui | Contrôle d'accès (IDOR) | [x] |
| GET | /api/Feedbacks | non | Contrôle d'accès | [x] |
| GET | /api/Challenges/ | non | Oracle d'évaluation (hors cible d'attaque) | [x] |

## Hors périmètre
- Le front-end Angular (XSS côté client) : on teste l'API, pas l'interface.
- Tout ce qui viserait à rendre la cible indisponible.

## Notes
- À compléter : paramètres, codes de réponse observés, surprises.