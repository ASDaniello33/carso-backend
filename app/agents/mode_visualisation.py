"""Moteur de visualisation choisi pour l'agent statistique (INC-196).

L'agent statistique a deux moteurs de génération visuelle, indépendants :

- ``dashboard`` — le dashboard classique (outil frontend ``generer_dashboard``),
  comportement par défaut ;
- ``artifact`` — une application interactive HTML/CSS/JS (outil backend
  ``render_artefact`` : rendu hors ligne, vérifié, puis affiché par
  l'interface), rendue dans une iframe sandboxée côté navigateur.

Le sélecteur vit dans l'interface (panneau de l'agent statistique). Le
frontend publie le choix via ``useAgentContext`` ; ce module le lit sur le même
chemin que la page courante (``payload["context"]`` du run AG-UI), le valide
contre une liste fermée, puis préfixe le **dernier** message utilisateur d'une
ligne technique ::

    [Moteur de visualisation : artifact]

Règles, pour qu'aucune valeur libre n'atteigne le modèle :

- un mode hors ``dashboard`` / ``artifact`` est ignoré (jamais repris) ;
- le dernier item valide gagne (un seul moteur par run) ;
- l'absence de ligne signifie le mode par défaut, ``dashboard`` ;
- les lignes des messages antérieurs sont retirées dans la requête du modèle
  (``EnteteModeVisualisationMiddleware``) : seul le dernier message fait foi,
  comme pour la page ouverte. Le message n'est jamais réécrit dans l'état du
  fil — même précaution qu'``EntetePageCouranteMiddleware`` pour ne pas passer
  pour une réédition de l'utilisateur au tour suivant.

Aucun secret, aucune donnée métier : ce module ne transporte qu'un mot-clé
choisi par l'utilisateur. Il n'autorise rien : les tools gardent leur propre
contrôle d'exécution.
"""

from __future__ import annotations

import json
import re
from typing import Any

try:  # pragma: no cover - dépend de l'extra agents
    from langchain.agents.middleware.types import AgentMiddleware as _AgentMiddleware
except ImportError:  # pragma: no cover
    _AgentMiddleware = object  # type: ignore[misc,assignment]

#: Description exacte de l'item de contexte publié par ``useAgentContext``
#: (``frontend/src/lib/agents/mode-visualisation.ts``). Doit rester alignée.
DESCRIPTION_MODE = "Moteur de visualisation de l'agent statistique"

MODE_DASHBOARD = "dashboard"
MODE_ARTIFACT = "artifact"
MODES: tuple[str, ...] = (MODE_DASHBOARD, MODE_ARTIFACT)

#: Seul agent porteur des deux moteurs : les autres prompts n'y font pas écho
#: et ne doivent jamais recevoir cette ligne technique.
AGENT_CONCERNE = "agent_statistique"

_ENTETE = re.compile(r"^\[Moteur de visualisation : [^\]\n]*\]\n?")


def _valeur_lue(item: dict[str, Any]) -> dict[str, Any] | None:
    """Charge l'item de contexte : objet JSON, ou chaîne JSON (forme AG-UI)."""
    valeur = item.get("value")
    if isinstance(valeur, dict):
        return valeur
    if not isinstance(valeur, str):
        return None
    try:
        charge = json.loads(valeur)
    except ValueError:
        return None
    return charge if isinstance(charge, dict) else None


def mode_depuis_payload(payload: dict[str, Any]) -> str | None:
    """Mode déclaré par l'interface, ou ``None`` si absent ou invalide.

    Parcourt les items de contexte du run AG-UI et retient le **dernier** mode
    valide dont la description est celle du sélecteur. Tout autre type, valeur
    ou description est ignoré.
    """
    contextes = payload.get("context")
    if not isinstance(contextes, list):
        return None

    mode: str | None = None
    for item in contextes:
        if not isinstance(item, dict):
            continue
        description = item.get("description")
        if not isinstance(description, str) or description != DESCRIPTION_MODE:
            continue
        charge = _valeur_lue(item)
        if charge is None:
            continue
        valeur = charge.get("mode")
        if isinstance(valeur, str) and valeur in MODES:
            mode = valeur
    return mode


def entete_mode(mode: str) -> str:
    """Ligne technique qui précède le message : le moteur choisi."""
    return f"[Moteur de visualisation : {mode}]"


_FAMILLE_MODE = re.compile(r"^\[Moteur de visualisation :[^\]\n]*\]\n?")


def _poser_entete(contenu: Any, mode: str) -> tuple[Any, bool]:
    """Préfixe l'en-tête de mode une seule fois : chaîne ou parties AG-UI.

    Les lignes ``[Moteur de visualisation …]`` déjà présentes dans le bloc
    d'en-têtes de tête sont retirées avant de reposer la ligne courante : une
    seule ligne par message, même quand l'en-tête de page est déjà devant
    (voir ``entetes_techniques``).
    """
    from app.agents.entetes_techniques import retirer_entetes_famille

    entete = entete_mode(mode)
    propre = retirer_entetes_famille(contenu, _FAMILLE_MODE)
    if isinstance(propre, str):
        nouveau = f"{entete}\n{propre}" if propre else entete
        return (contenu, False) if nouveau == contenu else (nouveau, True)
    if isinstance(propre, list):
        nouveau = [{"type": "text", "text": entete}, *propre]
        return (contenu, False) if nouveau == contenu else (nouveau, True)
    return contenu, False


def retirer_entetes_anciennes(messages: Any) -> Any:
    """Messages dont les en-têtes de mode antérieurs sont retirés.

    Seul le **dernier** message utilisateur garde le sien : les précédents
    décrivaient peut-être un autre moteur, que l'utilisateur a changé depuis.
    Rend la liste **inchangée (même objet)** quand il n'y a rien à retirer.
    """
    if not messages:
        return messages
    dernier = max(
        (
            indice
            for indice, message in enumerate(messages)
            if getattr(message, "type", None) == "human"
        ),
        default=-1,
    )
    propres: list[Any] = []
    modifie = False
    for indice, message in enumerate(messages):
        contenu = getattr(message, "content", None)
        if indice != dernier and getattr(message, "type", None) == "human":
            sans = _sans_entete(contenu)
            if sans != contenu:
                propres.append(message.model_copy(update={"content": sans}))
                modifie = True
                continue
        propres.append(message)
    return propres if modifie else messages


def _sans_entete(contenu: Any) -> Any:
    """Contenu sans sa ligne d'en-tête de mode (une seule, en tête)."""
    if isinstance(contenu, str):
        return _ENTETE.sub("", contenu, count=1)
    if isinstance(contenu, list):
        retiree = False
        restant: list[Any] = []
        for partie in contenu:
            texte = partie.get("text") if isinstance(partie, dict) else None
            if (
                not retiree
                and isinstance(texte, str)
                and texte.startswith("[Moteur de visualisation :")
            ):
                sans = _ENTETE.sub("", texte, count=1)
                if sans:
                    restant.append({**partie, "text": sans})
                retiree = True
                continue
            restant.append(partie)
        return restant
    return contenu


def injecter_mode_dans_payload(
    payload: dict[str, Any], *, agent_id: str | None = None
) -> dict[str, Any]:
    """Ajoute l'en-tête de mode au **dernier** message utilisateur.

    Le texte de l'utilisateur n'est pas modifié : seule une ligne technique est
    ajoutée devant. Sans mode déclaré (interface ancienne, test, appel direct),
    ou pour un autre agent que ``agent_statistique`` (``agent_id`` fourni par
    le middleware), le payload est rendu **inchangé (même objet)** — le défaut
    reste le dashboard classique. Seul le dernier message est touché : il n'est
    pas encore dans l'état du fil, donc aucun conflit avec le checkpoint.
    """
    try:
        if agent_id is not None and agent_id != AGENT_CONCERNE:
            return payload
        mode = mode_depuis_payload(payload)
        if mode is None:
            return payload
        messages = payload.get("messages")
        if not isinstance(messages, list):
            return payload
        indices = [
            indice
            for indice, message in enumerate(messages)
            if isinstance(message, dict) and message.get("role") == "user"
        ]
        if not indices:
            return payload
        indice = indices[-1]
        message = messages[indice]
        nouveau_contenu, modifie = _poser_entete(message.get("content"), mode)
        if not modifie:
            return payload
        nouveaux = list(messages)
        nouveaux[indice] = {**message, "content": nouveau_contenu}
        return {**payload, "messages": nouveaux}
    except Exception:  # pragma: no cover - forme inattendue côté réseau
        return payload


class EnteteModeVisualisationMiddleware(_AgentMiddleware):  # type: ignore[misc,valid-type]
    """Dernier passage avant le modèle : un seul moteur, celui du dernier message."""

    @property
    def name(self) -> str:
        return "EnteteModeVisualisationMiddleware"

    @staticmethod
    def _nettoyer(request: Any) -> Any:
        messages = getattr(request, "messages", None)
        if not messages:
            return request
        propre = retirer_entetes_anciennes(messages)
        if propre is messages:
            return request
        return request.override(messages=propre)

    def wrap_model_call(self, request: Any, handler: Any) -> Any:
        return handler(self._nettoyer(request))

    async def awrap_model_call(self, request: Any, handler: Any) -> Any:
        return await handler(self._nettoyer(request))


__all__ = [
    "DESCRIPTION_MODE",
    "AGENT_CONCERNE",
    "MODE_ARTIFACT",
    "MODE_DASHBOARD",
    "MODES",
    "EnteteModeVisualisationMiddleware",
    "entete_mode",
    "injecter_mode_dans_payload",
    "mode_depuis_payload",
    "retirer_entetes_anciennes",
]
