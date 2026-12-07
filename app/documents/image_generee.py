"""Image « générée » par un agent, prête à être déposée (INC-135).

Une affiche se rend désormais depuis du HTML+CSS+SVG (``app.documents.affiche``,
``generer_affiche``) : le moteur de rendu fait la mise en page, ce qu'un SVG écrit
à la main ne sait pas faire. Ce module ne garde donc qu'une voie : **un SVG
d'agent est nettoyé** (mêmes règles que tout SVG d'agent) puis rasterisé en PNG
pour mesurer son rendu réel — c'est la matière du contrôle de design
(``verifier_image_svg``, INC-136).

Les bornes appliquées sont **les mêmes** que celles de l'insertion d'image dans
un document (``app.documents.images_inline``), et toute réduction est signalée à
l'agent.

Rien n'est écrit sur le disque : le module rend les octets à déposer, la fiche
documentaire est créée par le service documentaire (une transaction, un statut).
"""

from __future__ import annotations

from dataclasses import dataclass

from app.core.errors import GenerationError
from app.documents.images_inline import Reduction, reduire

__all__ = [
    "EXTENSIONS_IMAGE",
    "ImageGeneree",
    "depuis_svg",
]

#: Extensions des formats acceptés (vocabulaire du stockage documentaire).
EXTENSIONS_IMAGE = frozenset({"png", "jpg", "gif", "webp"})

#: Échelle de rasterisation d'un SVG : 2.0 donne un rendu net à l'impression
#: (même valeur que le moteur documentaire).
_ECHELLE_SVG = 2.0


@dataclass(frozen=True, slots=True)
class ImageGeneree:
    """Octets à déposer et ce qu'il faut dire de leur préparation."""

    octets: bytes
    #: Extension réelle du fichier produit (``png``, ``jpg``, ``gif``, ``webp``).
    extension: str
    largeur: int
    hauteur: int
    #: Phrases à joindre au retour d'outil (réduction, rasterisation).
    avertissements: tuple[str, ...]
    #: SVG **assaini** réellement rasterisé (``depuis_svg`` seulement) : c'est
    #: lui que contrôle le diagnostic de design (INC-136).
    source_svg: str | None = None
    #: Taille du rendu **avant** réduction éventuelle : le contrôle des textes
    #: doit se faire dans les coordonnées du SVG, pas dans celles du PNG réduit.
    rendu: tuple[int, int] | None = None

    @property
    def octets_finis(self) -> int:
        """Poids du fichier déposé (octets)."""
        return len(self.octets)


def depuis_svg(
    svg: str, *, designation: str = "Image", echelle: float = _ECHELLE_SVG
) -> ImageGeneree:
    """Rasterise un SVG **écrit par le modèle** en PNG prêt au dépôt.

    Le nettoyage est celui de tous les SVG d'agent (``assainir_svg``) : balises
    actives retirées, références distantes supprimées, ``style`` filtré. Un SVG
    refusé par le moteur ou une dépendance de rasterisation absente échoue avec
    un diagnostic explicite — jamais une image vide.

    Raises:
        ValidationError: aucun ``<svg>`` dans le contenu fourni.
        GenerationError: rasterisation indisponible (``resvg-py`` absent) ou SVG
            que le moteur refuse.
    """
    from app.documents.figures import png_depuis_svg
    from app.documents.professionnel.html_builder import assainir_svg

    propre = assainir_svg(svg)
    try:
        octets, largeur, hauteur = png_depuis_svg(propre, echelle=echelle)
    except GenerationError:
        raise
    reduction = reduire(octets)
    image = _depuis_reduction(reduction, "png", designation=designation)
    # La rasterisation est une transformation : un schéma fourni en SVG devient
    # un PNG, et l'agent doit le savoir avant de parler de « vecteur ».
    avertissements = (
        *image.avertissements,
        f"{designation} rasterisée depuis un SVG fourni "
        f"({largeur}×{hauteur} px à l'échelle {echelle:g}).",
    )
    return ImageGeneree(
        octets=image.octets,
        extension=image.extension,
        largeur=image.largeur or largeur,
        hauteur=image.hauteur or hauteur,
        avertissements=avertissements,
        source_svg=propre,
        rendu=(largeur, hauteur),
    )


def _depuis_reduction(
    reduction: Reduction, extension_repli: str, *, designation: str
) -> ImageGeneree:
    """Traduit une ``Reduction`` en image prête au dépôt.

    ``Reduction.format`` vient de Pillow ; sans Pillow (installation réduite) la
    réduction est intacte et le format retombe sur celui de la signature.
    """
    extension = (reduction.format or extension_repli).lower()
    if extension not in EXTENSIONS_IMAGE:
        extension = extension_repli
    phrase = reduction.phrase(designation)
    return ImageGeneree(
        octets=reduction.octets,
        extension=extension,
        largeur=reduction.largeur,
        hauteur=reduction.hauteur,
        avertissements=(phrase,) if phrase else (),
    )
