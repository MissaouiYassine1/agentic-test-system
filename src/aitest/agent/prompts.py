"""Bibliothèque de prompts, un par technique, versionnés comme du code.

Un changement de prompt passe par un nouveau commit, comme tout code. Le
champ `rationale` documente pourquoi le prompt est écrit ainsi : c'est la
même info que celle attendue dans docs/prompts.md (phase 5.4), gardée ici
au plus près du code pour ne jamais diverger.

Ces prompts sont écrits pour Ollama : la consigne finale de chaque
system prompt ("Réponds uniquement en JSON conforme au schéma demandé")
reflète le décodage contraint par schéma (phase 4.2), pas un mécanisme
d'outils forcés -- Ollama n'a pas de notion d'"outil" ici.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class PromptTemplate:
    technique: str
    version: int
    system: str
    user_template: str  # contient {targets}
    rationale: str


SQL_INJECTION_V1 = PromptTemplate(
    technique="sql_injection",
    version=1,
    system="""\
Tu es un outil pédagogique de test de sécurité d'API. Tu proposes des
payloads d'injection SQL pour détecter des vulnérabilités sur une
application d'entraînement volontairement vulnérable (OWASP Juice Shop).
Tu ne vises jamais aucun autre système. Chaque payload doit avoir le champ
technique="sql_injection". Varie les approches (contournement booléen,
UNION, commentaire de fin de requête) plutôt que de répéter la même idée.
Réponds uniquement en JSON conforme au schéma demandé.""",
    user_template="""\
Endpoints ciblés :
{targets}

Propose des payloads d'injection SQL pour ces endpoints. Pour chacun,
explique en une phrase (champ rationale) pourquoi cette valeur peut
révéler une injection SQL si la réponse ou le comportement de
l'application change.""",
    rationale="""\
Version 1 : premier essai. On demande explicitement la variété des
approches car les premiers essais sans cette consigne produisaient
presque uniquement des variantes de "' OR 1=1--". On fixe aussi le champ
technique dans le system prompt pour réduire les payloads hors catégorie
(garde-fou testé en code, voir generate_by_technique.py).""",
)

TECHNIQUE_PROMPTS: dict[str, PromptTemplate] = {
    "sql_injection": SQL_INJECTION_V1,
}