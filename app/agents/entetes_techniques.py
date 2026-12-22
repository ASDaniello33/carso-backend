"""Lignes d'en-tête techniques posées devant le message utilisateur.

Deux modules ajoutent une ligne technique devant le **dernier** message
utilisateur d'un run AG-UI :

- ``page_courante`` : ``[Page ouverte : …]`` ;
- ``mode_visualisation`` : ``[Moteur de visualisation : …]``.

Constat de recette (INC-196) : chacun vérifiait que **sa** ligne était en tête
du message. Quand l'autre module en avait posé une devant, la vérification
échouait et la ligne était ajoutée une nouvelle fois — le message grossissait
à chaque tour (``[Moteur …] / [Page …] / [Moteur …] / …``) et
``ag-ui-langgraph`` le prenait pour une réédition, rejouait le tour en boucle.

Ce module retire, dans le **bloc d'en-têtes de tête** seulement, les lignes
d'une famille donnée : chaque module pose ensuite sa propre ligne, une seule
fois, sans jamais toucher au texte de l'utilisateur ni aux lignes des autres
familles.
"""

from __future__ import annotations

import re
from typing import Any

#: Familles d'en-têtes techniques reconnues (une seule ligne par famille).
FAMILLES: tuple[re.Pattern[str], ...] = (
    re.compile(r"^\[Page ouverte :[^\]\n]*\]\n?"),
    re.compile(r"^\[Moteur de visualisation :[^\]\n]*\]\n?"),
)


def _est_entete(texte: str) -> bool:
    """Vrai si le texte commence par une ligne d'en-tête technique."""
    return any(famille.match(texte) for famille in FAMILLES)


def retirer_entetes_famille(contenu: Any, famille: re.Pattern[str]) -> Any:
    """Retire les lignes d'une famille dans le bloc d'en-têtes de tête.

    Le bloc s'arrête à la première ligne (ou partie) qui n'est pas un en-tête :
    une ligne ``[Page ouverte …]`` au milieu du texte de l'utilisateur reste
    intacte. Les en-têtes des autres familles sont conservés dans leur ordre.
    Rend le contenu tel quel s'il n'est ni chaîne ni liste de parties.
    """
    if isinstance(contenu, str):
        gardees: list[str] = []
        en_tete = True
        for ligne in contenu.splitlines(keepends=True):
            if en_tete and _est_entete(ligne):
                if not famille.match(ligne):
                    gardees.append(ligne)
                continue
            en_tete = False
            gardees.append(ligne)
        return "".join(gardees)

    if isinstance(contenu, list):
        restant: list[Any] = []
        en_tete = True
        for partie in contenu:
            texte = partie.get("text") if isinstance(partie, dict) else None
            if (
                en_tete
                and isinstance(partie, dict)
                and isinstance(texte, str)
                and _est_entete(texte)
            ):
                if not famille.match(texte):
                    restant.append(partie)
                continue
            en_tete = False
            restant.append(partie)
        return restant

    return contenu


__all__ = ["FAMILLES", "retirer_entetes_famille"]
