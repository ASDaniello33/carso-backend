"""Repli automatique quand le modèle configuré refuse les images.

**Constat (23/12).** L'image est envoyée sans réglage manuel : un modèle qui voit
l'image la lit (``deepseek-v4.1-flash:free`` répond la bonne couleur), et un
modèle texte ne l'ignore pas silencieusement. Interrogée en HTTP brut sur la
passerelle configurée (``https://tokenharbor.ai/v1``), la passerelle **refuse la
requête entière** :

    Model 'deepseek-v4-flash' does not accept image input. Use
    'deepseek-v4.1-flash' instead, or send text only.   (HTTP 400)

Un run qui envoie une image à un modèle aveugle échouerait donc au lieu de
continuer sans voir l'image. Aucun nom de modèle ne permet de décider à
l'avance : le même nom peut être servi par plusieurs backends (un modèle qui
voyait la veille peut être aveugle le lendemain).

**Correctif.** Le modèle reçoit toujours les images. Si le fournisseur refuse
la requête **à cause des images** (``refus_image``), le tour est rejoué **une
fois** sans les blocs d'image, chaque bloc étant remplacé par un texte qui dit
au modèle qu'il ne voit pas l'image. Le modèle marqué « n'accepte pas les
images » reste marqué dans le processus : les tours suivants retirent les images
avant l'envoi, sans appel refusé inutile.

**Ce qui n'est pas touché.** Une erreur sans rapport avec les images (débit,
panne, schéma d'outil) remonte telle quelle — le repli de modèle
(``app/agents/repli_modele.py``) et les autres gardes gardent leur rôle. Un
second refus après le retrait des images remonte aussi : aucun bouclage.

**Limite, dite explicitement.** Le retrait des images est fait pour la durée du
processus, par nom de modèle et d'adresse ; un redémarrage le réapprend au
premier refus. Le retry suppose que le refus arrive **avant** les premiers
morceaux de réponse (c'est le cas d'un 400 de requête) : un refus émis après
des morceaux déjà diffusés rejouerait le tour, comme le repli de modèle.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import Any

from app.agents.mesure_latence_modele import adresse_modele, nom_modele

_logger = logging.getLogger(__name__)

try:  # pragma: no cover - dépend de l'extra agents
    from langchain.agents.middleware.types import AgentMiddleware as _AgentMiddleware
except ImportError:  # pragma: no cover - extra agents absent
    _AgentMiddleware = object  # type: ignore[misc,assignment]

#: Types de blocs qui portent une image dans un contenu multimodal.
TYPES_IMAGE: frozenset[str] = frozenset({"image_url", "image"})

#: Texte qui remplace une image retirée avant l'envoi. Il dit la vérité au
#: modèle : une image absente ne se décrit pas de mémoire (INC-144).
TEXTE_IMAGE_RETIREE = (
    "[Image non transmise : le modèle configuré n'accepte pas les images. "
    "Ne décris pas ce que tu ne vois pas ; appuie-toi sur le texte, les "
    "métriques et les valeurs rendues par l'outil.]"
)

#: Formulations d'un fournisseur qui refuse une image. Mesurée sur la
#: passerelle du projet le 23/12 : « does not accept image input ».
MARQUEURS_REFUS_IMAGE: tuple[str, ...] = (
    "does not accept image",
    "does not support image",
    "does not support the image",
    "image input is not supported",
    "image_url is only supported",
    "invalid content type",
    "not a vision model",
    "unsupported image",
    "does not accept images",
    "images are not supported",
)

#: Nombre maximal de modèles marqués dans le processus (borne mémoire).
MODELES_SUIVIS_MAX = 64

#: Modèles dont le fournisseur a refusé une image, par « adresse|nom ».
_modeles_sans_vision: set[str] = set()


def refus_image(erreur: BaseException) -> bool:
    """Vrai si l'erreur est un refus du fournisseur à cause des images."""
    texte = str(erreur).lower()
    return any(marqueur in texte for marqueur in MARQUEURS_REFUS_IMAGE)


def modele_sans_vision(cle: str) -> bool:
    """Vrai si ce modèle a déjà refusé une image dans ce processus."""
    return cle in _modeles_sans_vision


def marquer_sans_vision(cle: str) -> None:
    """Retient que ce modèle n'accepte pas les images."""
    if len(_modeles_sans_vision) >= MODELES_SUIVIS_MAX:
        _modeles_sans_vision.clear()
    _modeles_sans_vision.add(cle)


def reinitialiser_modeles_sans_vision() -> None:
    """Vide la marque des modèles (tests et rechargement de configuration)."""
    _modeles_sans_vision.clear()


def _est_image(bloc: Any) -> bool:
    return isinstance(bloc, dict) and bloc.get("type") in TYPES_IMAGE


def sans_images(messages: Sequence[Any]) -> list[Any]:
    """Séquence où chaque bloc d'image est remplacé par un texte qui le dit.

    Les messages sans image restent **les mêmes objets** que ceux de l'entrée
    (l'appelant garde la requête d'origine quand rien n'a changé) ; un message
    qui portait plusieurs images ne reçoit le texte de remplacement qu'une fois.
    """
    resultat: list[Any] = []
    modifie = False
    for message in messages:
        contenu = getattr(message, "content", None)
        if not isinstance(contenu, list):
            resultat.append(message)
            continue
        blocs: list[Any] = []
        retire = False
        for bloc in contenu:
            if _est_image(bloc):
                if not retire:
                    blocs.append({"type": "text", "text": TEXTE_IMAGE_RETIREE})
                retire = True
                continue
            blocs.append(bloc)
        if retire:
            resultat.append(message.model_copy(update={"content": blocs}))
            modifie = True
            continue
        resultat.append(message)
    return resultat if modifie else list(messages)


def _inchange(avant: Sequence[Any], apres: Sequence[Any]) -> bool:
    return len(avant) == len(apres) and all(a is b for a, b in zip(avant, apres, strict=True))


class VisionAutoMiddleware(_AgentMiddleware):  # type: ignore[misc,valid-type]
    """Dernier passage avant le fournisseur : aucune image refusée ne casse.

    Placé après ``ImagesOutilsMiddleware`` dans la pile du harnais : les images
    d'outil ont déjà leur message utilisateur quand ce middleware les retire.
    """

    @property
    def name(self) -> str:
        return "VisionAutoMiddleware"

    @staticmethod
    def _cle(request: Any) -> str:
        modele = getattr(request, "model", None)
        return f"{adresse_modele(modele) or ''}|{nom_modele(modele)}"

    @classmethod
    def _sans_images(cls, request: Any) -> Any:
        if not modele_sans_vision(cls._cle(request)):
            return request
        messages = getattr(request, "messages", None)
        if not messages:
            return request
        propre = sans_images(messages)
        if _inchange(messages, propre):
            return request
        return request.override(messages=propre)

    @classmethod
    def _apres_refus(cls, request: Any) -> Any:
        marquer_sans_vision(cls._cle(request))
        _logger.warning(
            "images retirées après refus du modèle : model=%s, base_url=%s",
            nom_modele(getattr(request, "model", None)),
            adresse_modele(getattr(request, "model", None)) or "natif",
        )
        return cls._sans_images(request)

    def wrap_model_call(self, request: Any, handler: Any) -> Any:
        try:
            return handler(self._sans_images(request))
        except Exception as erreur:
            if not refus_image(erreur):
                raise
            return handler(self._apres_refus(request))

    async def awrap_model_call(self, request: Any, handler: Any) -> Any:
        try:
            return await handler(self._sans_images(request))
        except Exception as erreur:
            if not refus_image(erreur):
                raise
            return await handler(self._apres_refus(request))


__all__ = [
    "MARQUEURS_REFUS_IMAGE",
    "MODELES_SUIVIS_MAX",
    "TEXTE_IMAGE_RETIREE",
    "TYPES_IMAGE",
    "VisionAutoMiddleware",
    "marquer_sans_vision",
    "modele_sans_vision",
    "refus_image",
    "reinitialiser_modeles_sans_vision",
    "sans_images",
]
