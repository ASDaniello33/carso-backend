"""Affiche rendue depuis du HTML + CSS + SVG par ``blitz_py``.

Un SVG écrit à la main par un modèle donne rarement une affiche correcte : pas
de moteur de mise en page, pas de retour à la ligne, pas de grille, pas d'ombre.
L'agent écrit donc une **page HTML** (styles, SVG inline, images réelles en data
URI) et le moteur la rend en PNG : le CSS fait son travail — flux, flex, grille,
dégradés, coins arrondis, typographie — comme dans un navigateur, mais **sans
réseau, sans JavaScript et sans navigateur** (``blitz_py`` est un moteur de
rendu natif embarqué).

Deux bornes, explicites :

- ``width`` est **obligatoire** : le moteur n'invente pas de largeur de page ;
- ``height`` omis ⇒ la hauteur suit le contenu (affiche qui grandit avec son
  texte). Fournie, elle fixe la fenêtre de rendu.

Sécurité : le contenu vient d'un modèle, pas d'un utilisateur. Aucun script n'est
exécuté (il n'y a pas de moteur JS) et aucune ressource distante n'est chargée :
les ``src``/``href`` http(s) et les ``url(...)`` de police ou d'image distante
sont neutralisés, et le retrait est **signalé** à l'agent. Une image réelle entre
dans l'affiche par une data URI (``data:image/png;base64,…``).

Rien n'est écrit sur le disque : le module rend les octets à déposer, la fiche
documentaire est créée par le service documentaire (une transaction, un statut).
"""

from __future__ import annotations

import re
import struct
from dataclasses import dataclass

from app.core.errors import GenerationError
from app.core.errors import ValidationError as BusinessValidationError
from app.documents.images_inline import OCTETS_CIBLE

__all__ = [
    "ECHELLE_MAX",
    "ECHELLE_MIN",
    "HAUTEUR_MAX",
    "LARGEUR_MAX",
    "LARGEUR_MIN",
    "AfficheRendue",
    "depuis_html",
]

#: Bornes du rendu : au-delà, le PNG devient inutilisable dans un document et
#: coûte des centaines de mégaoctets de mémoire au moteur.
LARGEUR_MIN = 240
LARGEUR_MAX = 3_840
HAUTEUR_MAX = 10_000
ECHELLE_MIN = 0.5
ECHELLE_MAX = 3.0

#: Signature PNG : le moteur rend toujours du PNG, on le vérifie plutôt que de le
#: croire (un rendu vide ou tronqué serait déposé comme une image valide).
_SIGNATURE_PNG = b"\x89PNG\r\n\x1a\n"

#: Caractères de HTML **écrit** (hors charges base64) : c'est la borne qui
#: protège d'une page interminable rédigée par le modèle.
HTML_MAX_HORS_IMAGES = 400_000

#: Caractères de la page une fois les images du stockage embarquées. Le serveur
#: ajoute lui-même ces charges (réduites à ≤ 1 Mio chacune) : les compter dans la
#: borne ci-dessus ferait refuser une affiche contenant une seule photo.
HTML_MAX_CARACTERES = 12_000_000

#: Charge base64 d'une image embarquée (seule partie ignorée dans le compte).
_RE_CHARGE_DATA_URI = re.compile(
    r"data:image/[a-z0-9.+-]+;base64,[A-Za-z0-9+/=\s]+", re.IGNORECASE
)

_RE_SCRIPT = re.compile(r"<script\b[^>]*>.*?</script\s*>", re.IGNORECASE | re.DOTALL)
_RE_CADRE = re.compile(r"<(?:iframe|object|embed|base)\b[^>]*>", re.IGNORECASE)
_RE_GESTIONNAIRE = re.compile(r"""\s+on[a-z]+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)""", re.IGNORECASE)
#: Référence distante (http(s) ou protocole relatif) : jamais chargée.
_RE_REFERENCE_DISTANTE = re.compile(
    r"""(?P<attribut>\b(?:src|href|poster|srcset|xlink:href)\s*=\s*)"""
    r"""(?P<guillemet>["'])(?:(?:https?:)?//)[^"']*(?P=guillemet)""",
    re.IGNORECASE,
)
_RE_URL_DISTANTE = re.compile(r"""url\(\s*['"]?(?:https?:)?//.*?\)""", re.IGNORECASE)
_RE_IMPORT = re.compile(r"@import\b[^;]*;", re.IGNORECASE)
_RE_BALISE = re.compile(r"<\s*[a-zA-Z][^>]*>")


@dataclass(frozen=True, slots=True)
class AfficheRendue:
    """Octets de l'affiche et ce qu'il faut dire de son rendu."""

    octets: bytes
    #: Toujours ``png`` : le moteur ne rend pas d'autre format.
    extension: str
    largeur: int
    hauteur: int
    #: Phrases à joindre au retour d'outil (nettoyage, poids).
    avertissements: tuple[str, ...]

    @property
    def octets_finis(self) -> int:
        """Poids du fichier déposé (octets)."""
        return len(self.octets)


def depuis_html(
    html: str,
    *,
    width: int,
    height: int | None = None,
    scale: float = 1.0,
    designation: str = "Affiche",
) -> AfficheRendue:
    """Rend une page HTML+CSS+SVG en PNG prêt au dépôt.

    Args:
        html: page HTML complète (``<style>``, SVG inline, images en data URI —
            les images du stockage sont embarquées avant l'appel).
        width: largeur du rendu en pixels (obligatoire, bornée par
            ``LARGEUR_MIN``/``LARGEUR_MAX``).
        height: hauteur fixée en pixels ; ``None`` laisse le contenu décider.
        scale: facteur d'échelle (2.0 pour un export haute densité).
        designation: libellé repris dans les phrases d'avertissement.

    Returns:
        L'affiche rendue, avec ses dimensions réelles et ses avertissements.

    Raises:
        ValidationError: contenu vide, sans balise, ou dimensions hors bornes.
        GenerationError: moteur ``blitz-py`` absent ou rendu impossible.
    """
    page = str(html or "")
    if not page.strip():
        raise BusinessValidationError(
            "Aucun HTML fourni : décrire l'affiche en HTML (styles, SVG, images)."
        )
    if len(page) > HTML_MAX_CARACTERES:
        raise BusinessValidationError(
            f"HTML trop long : {len(page)} caractères, images comprises "
            f"(maximum {HTML_MAX_CARACTERES}).",
            details={"caracteres": len(page), "maximum": HTML_MAX_CARACTERES},
        )
    # Les data URI d'images sont ajoutées par le serveur après réduction : les
    # compter dans la borne du HTML rédigé interdirait toute affiche illustrée.
    ecrits = len(_RE_CHARGE_DATA_URI.sub("", page))
    if ecrits > HTML_MAX_HORS_IMAGES:
        raise BusinessValidationError(
            f"HTML trop long : {ecrits} caractères hors images "
            f"(maximum {HTML_MAX_HORS_IMAGES}).",
            details={"caracteres": ecrits, "maximum": HTML_MAX_HORS_IMAGES},
        )
    if not _RE_BALISE.search(page):
        raise BusinessValidationError(
            "HTML attendu : aucune balise trouvée dans le contenu fourni."
        )
    _verifier_bornes(width=width, height=height, scale=scale)

    propre, avertissements = _nettoyer(page)
    # Le moteur n'a pas de largeur par défaut : elle est exigée par le schéma et
    # revérifiée ici (un handler peut être appelé directement).
    octets = _rendre(propre, width=width, height=height, scale=scale)
    largeur, hauteur = _dimensions_png(octets)
    if largeur <= 0 or hauteur <= 0:
        raise GenerationError(
            "Rendu vide : le moteur n'a produit aucune surface. Vérifier que la "
            "page a du contenu visible et une largeur non nulle."
        )
    if len(octets) > OCTETS_CIBLE:
        poids = len(octets) / (1024 * 1024)
        avertissements.append(
            f"{designation} lourde : {poids:.1f} Mio. Baisser `scale` ou "
            "simplifier le décor si le fichier doit être inséré dans un document."
        )
    return AfficheRendue(
        octets=octets,
        extension="png",
        largeur=largeur,
        hauteur=hauteur,
        avertissements=tuple(avertissements),
    )


def _verifier_bornes(*, width: int, height: int | None, scale: float) -> None:
    """Refuse un rendu démesuré avant d'allouer sa surface."""
    if width is None:
        raise BusinessValidationError(
            "`width` est obligatoire : préciser la largeur de l'affiche en pixels "
            "(par exemple 1080 pour une affiche carrée)."
        )
    if not (LARGEUR_MIN <= int(width) <= LARGEUR_MAX):
        raise BusinessValidationError(
            f"Largeur hors bornes : {width} px (attendu entre {LARGEUR_MIN} et "
            f"{LARGEUR_MAX}).",
            details={"width": width},
        )
    if height is not None and not (1 <= int(height) <= HAUTEUR_MAX):
        raise BusinessValidationError(
            f"Hauteur hors bornes : {height} px (attendu entre 1 et {HAUTEUR_MAX}), "
            "ou omettre `height` pour une hauteur automatique.",
            details={"height": height},
        )
    if not (ECHELLE_MIN <= float(scale) <= ECHELLE_MAX):
        raise BusinessValidationError(
            f"Échelle hors bornes : {scale} (attendu entre {ECHELLE_MIN} et "
            f"{ECHELLE_MAX}).",
            details={"scale": scale},
        )


def _rendre(html: str, *, width: int, height: int | None, scale: float) -> bytes:
    """Appelle le moteur de rendu, avec un diagnostic actionnable."""
    try:
        import blitz_py
    except ImportError as erreur:
        raise GenerationError(
            "Le moteur d'affiche (`blitz-py`) n'est pas installé sur ce serveur : "
            "installer la dépendance 'blitz-py' (extra 'documents_pro'). Rien "
            "n'a été déposé."
        ) from erreur
    try:
        octets = blitz_py.render_png(
            html,
            width=int(width),
            height=None if height is None else int(height),
            scale=float(scale),
        )
    except Exception as erreur:  # noqa: BLE001 - le moteur lève des erreurs natives
        raise GenerationError(
            f"Rendu de l'affiche impossible : {erreur}. Vérifier le HTML et le "
            "CSS (une propriété inconnue est ignorée, une balise non fermée peut "
            "faire échouer le rendu)."
        ) from erreur
    if not isinstance(octets, bytes) or not octets:
        raise GenerationError("Rendu vide : le moteur n'a produit aucune image.")
    return octets


def _dimensions_png(octets: bytes) -> tuple[int, int]:
    """Dimensions réelles du PNG, lues dans son en-tête IHDR."""
    if len(octets) < 24 or not octets.startswith(_SIGNATURE_PNG) or octets[12:16] != b"IHDR":
        raise GenerationError(
            "Le moteur n'a pas rendu un PNG valide : le fichier ne commence pas "
            "par l'en-tête attendu."
        )
    largeur, hauteur = struct.unpack(">II", octets[16:24])
    return int(largeur), int(hauteur)


def _nettoyer(html: str) -> tuple[str, list[str]]:
    """Retire ce qui n'a aucune raison d'être dans une affiche, et le dit.

    Trois familles : les scripts (aucun moteur JS ne les exécuterait, mais un
    ``<script>`` dans un fichier livré inquiète à juste titre), les cadres et
    objets embarqués, et **toute ressource distante** (le rendu ne doit pas
    sortir du serveur : une URL oubliée dans un ``src`` est une requête
    sortante). Les images en data URI ne sont pas touchées.
    """
    avertissements: list[str] = []
    page, scripts = _RE_SCRIPT.subn("", html)
    if scripts:
        avertissements.append(
            f"{scripts} bloc(s) <script> retiré(s) : aucun JavaScript n'est "
            "exécuté dans une affiche, le décor doit être en CSS."
        )
    page, cadres = _RE_CADRE.subn("", page)
    if cadres:
        avertissements.append(
            f"{cadres} balise(s) iframe/object/embed/base retirée(s) : une "
            "affiche est autonome."
        )
    page, gestionnaires = _RE_GESTIONNAIRE.subn("", page)
    if gestionnaires:
        avertissements.append(
            f"{gestionnaires} gestionnaire(s) d'événement HTML retiré(s)."
        )
    page, distantes = _RE_REFERENCE_DISTANTE.subn(r"\g<attribut>\g<guillemet>\g<guillemet>", page)
    page, urls = _RE_URL_DISTANTE.subn("none", page)
    page, imports = _RE_IMPORT.subn("", page)
    total = distantes + urls + imports
    if total:
        avertissements.append(
            f"{total} ressource(s) distante(s) neutralisée(s) : une affiche ne "
            "charge rien du réseau. Fournir les images en data URI "
            "(data:image/png;base64,…) ou en SVG inline."
        )
    return page, avertissements
