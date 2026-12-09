"""Garde-fous contre les hallucinations du LLM en boucle ReAct : technique
mélangée, endpoint halluciné, payload répété malgré la consigne du prompt,
et absence de progrès (patience).

Ces trois premières situations sont du même ordre que le garde-fou déjà
appliqué en mode linéaire (generate_by_technique.py) : le schéma seul ne
peut pas les empêcher (plusieurs techniques et endpoints sont valides
dans l'absolu, juste pas pour CETTE étape-là), donc le code les détecte
et refuse d'exécuter silencieusement une requête qui ne teste pas ce
qu'on croit tester.

La patience est différente : ce n'est pas une hallucination, c'est un
LLM qui continue à essayer sans jamais choisir action="finish" (observé
en conditions réelles : 8 itérations, aucun finding, arrêt par
max_iterations seulement -- voir docs/prompts.md). Le prompt ReAct (phase
10.5) demande déjà au modèle de s'arrêter de lui-même ; ce garde-fou est
la mesure de sécurité côté code quand cette consigne ne suffit pas.
"""

from aitest.agent.schema import AttackPayload
from aitest.agent.scratchpad import Scratchpad
from aitest.agent.targets import expected_parameter


class ReActGuardError(ValueError):
    """Levée quand l'attaque proposée ne peut pas être exécutée telle
    quelle : technique mélangée ou endpoint absent de la reconnaissance
    (docs/api-recon.md). Pas de réparation possible ici (contrairement à
    un paramètre incorrect, voir enforce_payload) -- mieux vaut un run
    qui s'arrête qu'un run qui teste autre chose que prévu."""


class DuplicatePayloadError(Exception):
    """Levée quand l'attaque proposée a déjà été essayée dans cette
    session (même méthode, endpoint, paramètre et valeur), malgré la
    consigne du prompt ReAct de ne pas répéter. Continuer gaspillerait le
    budget sur une requête dont le résultat est déjà connu."""


def enforce_payload(payload: AttackPayload, technique: str) -> AttackPayload:
    """Valide (et corrige si besoin) l'attaque avant exécution. Même
    logique que generate_by_technique.generate_for_technique, appliquée
    ici à une étape ReAct plutôt qu'à un lot entier :
    - technique différente de celle demandée -> ReActGuardError ;
    - endpoint absent de la reconnaissance -> ReActGuardError
      (hallucination probable) ;
    - paramètre incorrect pour un endpoint CONNU -> corrigé en silence,
      comme en mode linéaire (le paramètre attendu est connu d'avance,
      la sortie du LLM pour ce champ n'est pas fiable).

    Mute et renvoie `payload` (AttackPayload n'est pas figé), pour rester
    cohérent avec generate_for_technique qui fait de même."""
    if payload.technique != technique:
        raise ReActGuardError(
            f"Technique hors sujet : {payload.technique!r} proposé alors que "
            f"cette session teste {technique!r}."
        )
    known = expected_parameter(technique, payload.method, payload.endpoint)
    if known is None:
        raise ReActGuardError(
            f"Endpoint non reconnu pour {technique} : {payload.method} {payload.endpoint} "
            f"(absent de aitest.agent.targets.TECHNIQUE_TARGETS -- "
            f"le LLM a peut-être halluciné un endpoint)."
        )
    if payload.parameter != known:
        payload.parameter = known
    return payload


def _payload_key(payload: AttackPayload) -> tuple[str, str, str, str]:
    return (payload.method, payload.endpoint, payload.parameter, payload.payload_value)


def check_not_repeated(payload: AttackPayload, scratchpad: Scratchpad) -> None:
    """Lève DuplicatePayloadError si cette attaque (même méthode, endpoint,
    paramètre, valeur) a déjà une entrée dans le scratchpad."""
    seen = {_payload_key(entry.observation.payload) for entry in scratchpad.entries}
    if _payload_key(payload) in seen:
        raise DuplicatePayloadError(
            f"Payload déjà essayé : {payload.method} {payload.endpoint} "
            f"(paramètre={payload.parameter!r}, valeur={payload.payload_value!r})."
        )


def patience_exceeded(scratchpad: Scratchpad, patience: int) -> bool:
    """True si aucune nouvelle vulnérabilité n'a été trouvée depuis au
    moins `patience` itérations (voir
    Scratchpad.iterations_since_last_finding). Un scratchpad vide ne
    déclenche jamais ceci : AgentConfig impose patience >= 1, et un
    scratchpad vide renvoie 0 -- il faut au moins `patience` tentatives
    passées sans succès pour s'arrêter, pas zéro."""
    return scratchpad.iterations_since_last_finding() >= patience