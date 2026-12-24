"""Règles de présentation **partagées** par les renderers (DOCX, PDF, XLSX).

Un tableau doit se lire de la même façon quel que soit le format de sortie :
l'en-tête est coloré et gras, les lignes alternées sont tramées, la ligne de
total ressort, et une cellule peut toujours décider pour elle-même. Ces règles
vivaient dans le renderer DOCX ; elles sont ici parce que le renderer XLSX en a
besoin **des mêmes**—dupliquer la décision produirait deux vérités visuelles.

Aucune librairie tierce n'est importée ici—ces fonctions ne manipulent que le
``DocumentSpec`` et ses tokens de style.
"""

from __future__ import annotations

from typing import Any

from app.documents.styles import DocumentStyle, StyleTableau

__all__ = [
    "alignement_cellule",
    "couleur_cellule",
    "couleur_lisible_sur",
    "fond_cellule",
    "gras_cellule",
    "est_fond_fonce",
    "est_ligne_de_donnee_alternee",
]

#: Couleurs de repli pour garder un contraste lisible sur un fond imposé.
TEXTE_CLAIR = "#FFFFFF"
TEXTE_SOMBRE = "#000000"


def _composantes(couleur: str) -> tuple[int, int, int] | None:
    """Décompose ``#RRGGBB`` en trois canaux, ou ``None`` si la valeur est illisible."""
    valeur = couleur.strip().lstrip("#")
    if len(valeur) == 3:
        valeur = "".join(c * 2 for c in valeur)
    if len(valeur) != 6:
        return None
    try:
        return (int(valeur[0:2], 16), int(valeur[2:4], 16), int(valeur[4:6], 16))
    except ValueError:
        return None


def est_fond_fonce(couleur: str | None) -> bool:
    """Vrai si la couleur est sombre (luminance perçue sous le seuil de 0,5)."""
    canaux = _composantes(couleur) if couleur else None
    if canaux is None:
        return False
    rouge, vert, bleu = canaux
    luminance = (0.299 * rouge + 0.587 * vert + 0.114 * bleu) / 255.0
    return luminance < 0.5


def couleur_lisible_sur(fond: str | None, couleur: str | None) -> str | None:
    """Retourne ``couleur``, ou un repli clair/sombre si le contraste manque.

    La règle ne s'applique que si un fond est réellement posé : sans fond, la
    couleur demandée est conservée telle quelle.
    """
    if not fond or not couleur:
        return couleur
    if est_fond_fonce(fond) and est_fond_fonce(couleur):
        return TEXTE_CLAIR
    return couleur

#: Alignement du spec → valeur neutre, traduite par chaque renderer.
ALIGNEMENTS: dict[str, str] = {
    "gauche": "gauche",
    "centre": "centre",
    "droite": "droite",
}


def est_ligne_de_donnee_alternee(index_donnee: int) -> bool:
    """Vrai si la ligne de données (0-based, en-tête exclue) porte la bande alternée."""
    return index_donnee % 2 == 1


def gras_cellule(
    cellule: Any, *, en_entete: bool, total: bool, tokens: StyleTableau
) -> bool:
    """Graisse effective d'une cellule (la cellule décide, sinon l'en-tête/le total)."""
    if cellule.gras is not None:
        return bool(cellule.gras)
    return bool(tokens.entete_gras) if en_entete else total


def fond_cellule(
    cellule: Any,
    *,
    en_entete: bool,
    total: bool,
    alternance: bool,
    tokens: StyleTableau,
) -> str | None:
    """Trame effective d'une cellule (cellule > en-tête > total > bande alternée)."""
    if cellule.fond:
        return cellule.fond
    if en_entete:
        return tokens.entete_fond or None
    if total or alternance:
        return tokens.bande_fond or None
    return None


def couleur_cellule(
    cellule: Any,
    *,
    en_entete: bool,
    style: DocumentStyle,
    tokens: StyleTableau,
    fond: str | None = None,
) -> str:
    """Couleur de texte effective d'une cellule (cellule > en-tête > corps).

    Si un fond foncé est posé sur la cellule, un texte sombre est remplacé par
    un texte clair : l'en-tête reste lisible quel que soit le fond choisi.
    """
    couleur = cellule.couleur_texte or (
        tokens.entete_couleur if en_entete else style.corps.couleur
    )
    if cellule.couleur_texte:
        return cellule.couleur_texte
    return couleur_lisible_sur(fond, couleur) or couleur


def alignement_cellule(
    cellule: Any, alignements: list[str] | None, colonne: int
) -> str | None:
    """Alignement de la cellule, sinon celui de sa colonne de départ."""
    if cellule.alignement:
        return cellule.alignement
    if alignements and colonne < len(alignements):
        return alignements[colonne]
    return None
