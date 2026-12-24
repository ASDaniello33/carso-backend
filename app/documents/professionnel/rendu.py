"""Point d'entrée CARSO du rendu professionnel—octets en mémoire, jamais un chemin.

Reprend ``outil.py`` du module d'origine avec trois différences assumées :

1. **Le rendu se fait dans un dossier temporaire interne**, effacé à la sortie :
   l'appelant reçoit des octets, le dépôt documentaire reste la seule écriture
   (``DocumentService``, statut ``proposed``) ;
2. **Un échec lève une erreur explicite** (``GenerationError`` / ``ValidationError``)
   au lieu d'un dictionnaire ``succes: false``—un agent ne peut pas présenter
   silencieusement un document qui n'a pas été produit ;
3. **Les avertissements qualité du moteur sont conservés** (``verification``)—ils
   apprennent à l'agent à corriger son HTML avant de livrer.

Pour un DOCX, le PDF jumeau est rendu **si un navigateur est disponible**—c'est
lui qui rend le livrable prévisualisable (``render_document`` ne rend que des PDF).
Sans navigateur, le DOCX est tout de même produit et l'absence d'aperçu est
signalée dans ``avertissements``—jamais un échec silencieux ni un fichier vide.
"""

from __future__ import annotations

import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.errors import GenerationError, ValidationError
from app.documents.navigateur import NavigateurIndisponible
from app.documents.navigateur import sans_chemin as _sans_chemin

from .css_agent import appliquer_theme_css, parametres_page
from .docx_renderer import rendre_docx
from .graphiques import render_chart
from .html_builder import (
    DocumentPrepare,
    compter_svg,
    convertir_svg_en_png,
    injecter_graphiques,
    injecter_illustrations,
    preparer,
)
from .illustrations import render_illustration
from .pdf_renderer import (
    navigateur_disponible,
    rendre_pdf,
)
from .presentation import lire_presentation, verifier_presentation
from .rasterisation import rasterisation_disponible, rasteriser_svg
from .themes import THEMES, Theme, get_theme
from .verification import verifier

__all__ = ["FORMATS_PROFESSIONNEL", "ORIENTATIONS", "RenduProfessionnel", "rendre_professionnel"]

#: Formats de sortie du moteur (vocabulaire fermé : ni html).
#: ``pptx`` est le deck natif 16:9 (``presentation`` + ``pptx_renderer``) ;
#: ``xlsx`` le classeur natif (``xlsx_renderer`` : les tableaux du corps).
FORMATS_PROFESSIONNEL = ("pdf", "docx", "pptx", "xlsx")

#: Un deck ne se met pas en page A4 ; un classeur non plus. Ignorées, jamais
#: refusées.
FORMATS_SANS_ORIENTATION = ("pptx", "xlsx")

#: Orientations A4 acceptées.
ORIENTATIONS = ("portrait", "paysage")

#: Nom interne des fichiers rendus — le nom logique du document est décidé par
#: l'appelant (le tool), ce dossier est éphémère.
_NOM_INTERNE = "document"


@dataclass(frozen=True, slots=True)
class RenduProfessionnel:
    """Résultat d'un rendu : les octets, la pagination et les avertissements.

    Attributes:
        octets: octets du format demandé (``pdf`` ou ``docx``).
        format: format effectivement produit.
        pages: nombre de pages (exact pour un PDF ; ``None`` pour un DOCX sans
            navigateur, qui n'a pas de pages physiques fiables).
        avertissements: constats qualité du moteur, à lire et à corriger par
            l'agent avant de présenter le document.
        jumeau_pdf: pour un DOCX, le PDF du même contenu (aperçu), ou ``None``
            si aucun navigateur n'est disponible.
        theme: thème appliqué (après repli éventuel sur ``corporate``).
    """

    octets: bytes
    format: str
    pages: int | None
    avertissements: tuple[str, ...]
    jumeau_pdf: bytes | None = None
    theme: str = "corporate"

    @property
    def conseil(self) -> str:
        """Consigne de relecture, alignée sur les avertissements réellement remontés."""
        if self.avertissements:
            return "Corrige les avertissements puis regenere le document avant de le presenter."
        return "Rendu sans avertissement : verifie tout de meme l'apercu des pages."


def _theme_effectif(theme: str, css_agent: str, css_supplementaire: str = "") -> Theme:
    """Thème du moteur surchargé par les variables CSS de l'agent.

    Les deux feuilles comptent : ``<style>`` du document puis
    ``css_supplementaire`` (prioritaire, comme dans la cascade PDF).
    """
    return appliquer_theme_css(
        get_theme(theme), f"{css_agent or ''}\n{css_supplementaire or ''}"
    )


def _graphiques_valides(
    graphiques: Mapping[str, Mapping[str, Any]] | None,
    avertissements: list[str],
) -> dict[str, dict[str, Any]] | None:
    """Écarte les graphiques dont les données sont inutilisables.

    Constat du 11/11 : la même spec défectueuse (camembert dont la somme des
    valeurs est nulle, séries désalignées) faisait **échouer** un DOCX et un
    PDF par ``ValidationError``, alors qu'un classeur la signalait seulement en
    avertissement. Un graphique raté ne doit pas coûter le document entier :
    l'agent reçoit un avertissement explicite, corrige sa spec, régénère.

    Ce qui reste bloquant n'est pas ici : une ancre sans graphique déclaré, ou
    un graphique déclaré sans ancre, sont des erreurs de **structure** que
    ``injecter_graphiques`` continue de refuser (le document mentirait sur son
    contenu).

    Les règles sont celles du classeur (``xlsx_graphiques._probleme``) : une
    seule vérité, sinon les formats divergeraient sur ce qu'ils acceptent.
    """
    if not graphiques:
        return None
    from .xlsx_graphiques import _probleme

    retenus: dict[str, dict[str, Any]] = {}
    for identifiant, spec in graphiques.items():
        probleme = _probleme(spec)
        if probleme:
            avertissements.append(
                f"Graphique {identifiant!r} ignoré : {probleme} Corrige la spec "
                "puis régénère le document."
            )
            continue
        retenus[identifiant] = dict(spec)
    return retenus or None


def _rendre_classeur(
    contenu_html: str,
    titre: str,
    *,
    theme: str,
    auteur: str,
    base_dir: str | Path | None,
    graphiques: Mapping[str, Mapping[str, Any]] | None,
    illustrations: Mapping[str, Mapping[str, Any]] | None = None,
) -> RenduProfessionnel:
    """Corps HTML → classeur Excel natif (les tableaux du document).

    Chaque ``table.data`` devient une feuille stylée ; les ``table.kpi`` une
    feuille « Chiffres clés » ; sans tableau, refus explicite (jamais un .xlsx
    vide livré). Un PDF jumeau rend le classeur prévisualisable, comme pour un
    DOCX.
    """
    from .xlsx_renderer import rendre_xlsx

    if not contenu_html or not contenu_html.strip():
        raise ValidationError("contenu_html est vide : rien à rendre.")
    if theme not in THEMES:
        raise ValidationError(
            f"Thème inconnu : {theme!r}",
            details={"themes_disponibles": list(THEMES)},
        )
    avertissements: list[str] = []
    # Les graphiques deviennent des objets Excel **natifs** (voir
    # xlsx_graphiques) : plus de paramètre ignoré, comme c'était le cas avant
    # le 11/11 pour les classeurs.
    # Nettoyage de sécurité commun (scripts, on*, SVG assainis) ; la couverture
    # est remise en tête pour ne rien perdre, puis on extrait les tableaux.
    source = contenu_html
    if illustrations:
        source = injecter_illustrations(
            source, illustrations, produire_svg=render_illustration
        )
    document = preparer(source)
    corps = (document.couverture or "") + document.corps
    if illustrations and compter_svg(corps):
        if rasterisation_disponible():
            corps = convertir_svg_en_png(corps, rasteriser_svg)
        else:
            avertissements.append(
                "Illustrations non intégrées au classeur : 'resvg-py' est absent."
            )
    avertissements.extend(verifier(contenu_html, format="xlsx", orientation="portrait"))
    theme_effectif = _theme_effectif(theme, document.css_agent)

    with tempfile.TemporaryDirectory(prefix="carso_gendoc_") as dossier:
        constats: list[str] = []
        chemin = rendre_xlsx(
            corps,
            Path(dossier) / f"{_NOM_INTERNE}.xlsx",
            theme=theme_effectif,
            titre=titre,
            auteur=auteur,
            avertissements=constats,
            graphiques=graphiques,
            css_agent=document.css_agent,
            base_dir=base_dir,
        )
        avertissements.extend(constats)
        octets = Path(chemin).read_bytes()

    # Le PDF jumeau rend le classeur prévisualisable (render_document ne rend
    # que des PDF) ; son absence est annoncée, jamais silencieuse.
    pdf_jumeau: bytes | None = None
    disponible, raison = navigateur_disponible()
    if disponible:
        try:
            doc, avertissements_insertion = _preparer_document(
                contenu_html, "pdf", "portrait", theme, graphiques, illustrations
            )
            avertissements.extend(avertissements_insertion)
            with tempfile.TemporaryDirectory(prefix="carso_gendoc_") as dossier:
                chemin_pdf = Path(dossier) / f"{_NOM_INTERNE}_apercu.pdf"
                rendre_pdf(
                    doc,
                    chemin_pdf,
                    css_supplementaire="",
                    theme=theme_effectif,
                    titre=titre,
                    auteur=auteur,
                    orientation="portrait",
                    base_dir=Path(base_dir) if base_dir else None,
                )
                pdf_jumeau = chemin_pdf.read_bytes()
        except Exception as erreur:  # noqa: BLE001 - dégradation annoncée
            avertissements.append(
                "PDF jumeau indisponible (le classeur reste livrable) : "
                f"{type(erreur).__name__}: {_sans_chemin(str(erreur))}"
            )
    else:
        avertissements.append(
            "PDF jumeau indisponible (le classeur reste livrable, sans aperçu "
            f"des pages) : {raison}"
        )

    return RenduProfessionnel(
        octets=octets,
        format="xlsx",
        pages=None,
        avertissements=tuple(avertissements),
        jumeau_pdf=pdf_jumeau,
        theme=theme,
    )


def _rendre_presentation(
    contenu_html: str,
    titre: str,
    *,
    theme: str,
    auteur: str,
    base_dir: str | Path | None,
    graphiques: Mapping[str, Mapping[str, Any]] | None,
    css_supplementaire: str | None = None,
    illustrations: Mapping[str, Mapping[str, Any]] | None = None,
) -> RenduProfessionnel:
    """Corps HTML de diapositives → PPTX natif, plus les constats qualité.

    Le HTML suit le même contrat que ``generate_document_professionnel`` :
    ``<section class="cover">`` puis une ``<section class="slide">`` par
    diapositive. Les ancres ``<figure data-graphique>`` sont remplies par le
    moteur ; les SVG (graphiques comme schémas) deviennent des **PNG** —
    PowerPoint ne lit pas le SVG.

    Raises:
        ValidationError: contenu vide, thème inconnu, aucune diapositive, SVG
            présent sans ``resvg-py`` (aucun repli muet), diapositive trop
            chargée ou image introuvable.
    """
    from .pptx_renderer import rendre_pptx

    if not contenu_html or not contenu_html.strip():
        raise ValidationError("contenu_html est vide : rien à rendre.")
    if theme not in THEMES:
        raise ValidationError(
            f"Thème inconnu : {theme!r}",
            details={"themes_disponibles": list(THEMES)},
        )
    corps = contenu_html
    if graphiques:
        corps = injecter_graphiques(corps, graphiques, produire_svg=render_chart)
    if illustrations:
        corps = injecter_illustrations(
            corps, illustrations, produire_svg=render_illustration
        )
    # ``preparer`` applique le nettoyage de sécurité (scripts, on*, SVG) ; il
    # sort la couverture à part, on la remet en tête : une diapositive de titre
    # ouvre le deck.
    document = preparer(corps)
    corps = (document.couverture or "") + document.corps

    avertissements: list[str] = []
    if compter_svg(corps):
        if not rasterisation_disponible():
            raise ValidationError(
                "Un PPTX ne peut pas contenir de SVG (PowerPoint ne le lit pas). "
                "Installe 'resvg-py' pour convertir les figures en images, ou "
                "choisis le format 'pdf'."
            )
        corps = convertir_svg_en_png(corps, rasteriser_svg)

    theme_effectif = _theme_effectif(theme, document.css_agent, css_supplementaire or "")
    css_effectif = f"{document.css_agent or ''}\n{css_supplementaire or ''}"
    diapositives = lire_presentation(corps, css=css_effectif, theme=theme_effectif)
    avertissements.extend(verifier_presentation(diapositives))

    with tempfile.TemporaryDirectory(prefix="carso_gendoc_") as dossier:
        chemin = rendre_pptx(
            diapositives,
            Path(dossier) / f"{_NOM_INTERNE}.pptx",
            theme=theme_effectif,
            titre=titre,
            auteur=auteur,
            base_dir=Path(base_dir) if base_dir else None,
        )
        octets = Path(chemin).read_bytes()

    # Un deck se relit comme un document : un PDF d'aperçu (une page par
    # diapositive) rend les diapositives visibles à l'agent et à l'utilisateur
    # (``render_document`` ne lit que des PDF). Sans navigateur, le deck reste
    # livrable et l'absence d'aperçu est annoncée.
    pdf_jumeau: bytes | None = None
    disponible, raison = navigateur_disponible()
    if disponible:
        try:
            pdf_jumeau = _pdf_apercu_diapositives(
                diapositives,
                theme=theme_effectif,
                titre=titre,
                auteur=auteur,
                base_dir=base_dir,
            )
        except Exception as erreur:  # noqa: BLE001 - dégradation annoncée
            avertissements.append(
                "Aperçu PDF du deck indisponible (le PPTX reste livrable) : "
                f"{type(erreur).__name__}: {_sans_chemin(str(erreur))}"
            )
    else:
        avertissements.append(
            "Aperçu PDF du deck indisponible (le PPTX reste livrable, sans "
            f"aperçu des diapositives) : {raison}"
        )

    return RenduProfessionnel(
        octets=octets,
        format="pptx",
        pages=len(diapositives),
        avertissements=tuple(avertissements),
        jumeau_pdf=pdf_jumeau,
        theme=theme,
    )


def _pdf_apercu_diapositives(
    diapositives: tuple[Any, ...],
    *,
    theme: Theme,
    titre: str,
    auteur: str,
    base_dir: str | Path | None,
) -> bytes | None:
    """PDF d'aperçu du deck : une page 16:9 par diapositive.

    Les diapositives **interprétées** (``presentation.Diapositive``) sont
    rendues, pas le HTML d'origine : l'aperçu montre ce que le PPTX contient
    réellement, avec le même texte, les mêmes blocs et les mêmes couleurs.

    Returns:
        Les octets du PDF, ou ``None`` si la présentation n'a aucune diapositive.
    """
    from .apercu import construire_pages_apercu

    pages = construire_pages_apercu(diapositives, base_dir=base_dir)
    if not pages:
        return None
    document = preparer("")
    document.corps = "".join(pages)
    document.css_agent = ""
    with tempfile.TemporaryDirectory(prefix="carso_gendoc_") as dossier:
        chemin = Path(dossier) / f"{_NOM_INTERNE}_apercu.pdf"
        rendre_pdf(
            document,
            chemin,
            theme=theme,
            titre=titre,
            auteur=auteur,
            orientation="paysage",
            css_supplementaire=_CSS_APERCU_DECK,
            base_dir=Path(base_dir) if base_dir else None,
        )
        return chemin.read_bytes()


#: Feuille de l'aperçu du deck : une section = une page, sans en-tête ni pied
#: (le PPTX n'en a pas). La page reste A4 paysage : l'aperçu sert à relire le
#: contenu, la mise en page exacte reste celle du fichier PowerPoint.
_CSS_APERCU_DECK = """
.deck-page { box-sizing: border-box; min-height: 160mm; padding: 0;
             page-break-after: always; break-after: page; }
.deck-page:last-child { page-break-after: auto; break-after: auto; }
.deck-page h1 { font-size: 28pt; line-height: 1.15; margin: 0 0 6mm; }
.deck-page h2 { font-size: 17pt; margin: 5mm 0 3mm; }
.deck-page--fond h1, .deck-page--fond h2, .deck-page--fond .lead,
.deck-page--fond b, .deck-page--fond strong { color: inherit; }
.deck-page .deck-surtitre { font-size: 10pt; font-weight: 600;
             letter-spacing: .08em; text-transform: uppercase; margin-bottom: 3mm; }
.deck-page .lead { font-size: 14pt; margin: 0 0 6mm; }
.deck-page ul, .deck-page ol { font-size: 12pt; margin: 0 0 5mm;
             padding-left: 7mm; }
.deck-page li { margin-bottom: 2mm; }
.deck-page table { border-collapse: collapse; font-size: 10.5pt;
             margin: 0 0 5mm; width: 100%; }
.deck-page td, .deck-page th { padding: 1.5mm 3mm; text-align: left;
             border-bottom: 1px solid #d9dee5; }
.deck-page td.num { text-align: right; }
.deck-page .kpi { display: flex; gap: 6mm; flex-wrap: wrap;
             margin: 0 0 5mm; }
.deck-page .kpi div { flex: 1 1 40mm; }
.deck-page .kpi b { display: block; font-size: 22pt; }
.deck-page .kpi span { font-size: 10pt; }
.deck-page .callout { padding: 4mm 5mm; margin: 0 0 5mm; font-size: 11.5pt;
             border-left: 4px solid #0070d8; }
.deck-page figure { margin: 0; }
.deck-page figure img { max-width: 100%; max-height: 120mm; }
.deck-page figcaption { font-size: 9pt; color: #6b7280; margin-top: 2mm; }
.deck-page .deck-meta { font-size: 10pt; color: #6b7280; margin-top: 4mm; }
"""


def _preparer_document(
    contenu_html: str,
    format: str,
    orientation: str,
    theme: str,
    graphiques: Mapping[str, Mapping[str, Any]] | None = None,
    illustrations: Mapping[str, Mapping[str, Any]] | None = None,
) -> tuple[DocumentPrepare, tuple[str, ...]]:
    """Vérifie les paramètres (vocabulaire fermé), insère les graphiques, nettoie,
    puis adapte les SVG au DOCX.

    L'ordre compte : le **nettoyage précède la rasterisation** — l'assainissement
    du SVG (``html_builder._assainir_svg``) doit passer avant que resvg ne voie le
    document, exactement comme avant que Chromium ne le rende.

    Retourne le document préparé et les avertissements nés de l'adaptation (des
    SVG retirés d'un DOCX faute de resvg-py, par exemple).
    """
    if not contenu_html or not contenu_html.strip():
        raise ValidationError("contenu_html est vide : rien à rendre.")
    if format not in FORMATS_PROFESSIONNEL:
        raise ValidationError(
            f"Format inconnu : {format!r}",
            details={"formats_disponibles": list(FORMATS_PROFESSIONNEL)},
        )
    if format not in FORMATS_SANS_ORIENTATION and orientation not in ORIENTATIONS:
        raise ValidationError(
            f"Orientation inconnue : {orientation!r}",
            details={"orientations_disponibles": list(ORIENTATIONS)},
        )
    if theme not in THEMES:
        raise ValidationError(
            f"Thème inconnu : {theme!r}",
            details={"themes_disponibles": list(THEMES)},
        )
    avertissements: list[str] = []
    corps = contenu_html
    if graphiques:
        corps = injecter_graphiques(corps, graphiques, produire_svg=render_chart)
    if illustrations:
        corps = injecter_illustrations(
            corps, illustrations, produire_svg=render_illustration
        )
    document = preparer(corps)
    if format == "docx":
        # Word ne lit pas un SVG : chaque SVG du corps (graphique du moteur comme
        # schéma de l'agent) devient un PNG. La conversion passe par resvg-py
        # (1,2 Mo, sans navigateur) — PAS par Chromium, qui ne sert qu'au PDF.
        # Sans ce paquet, les SVG sont RETIRÉS et l'omission est ANNONCÉE : les
        # laisser dans le corps répandrait le texte de leurs <text> en paragraphes.
        rasteriser = rasteriser_svg if rasterisation_disponible() else None
        if rasteriser is None:
            omis = compter_svg(document.corps) + compter_svg(document.couverture or "")
            if omis:
                avertissements.append(
                    f"{omis} SVG non intégré(s) au DOCX (rasterisation "
                    "indisponible) : le paquet 'resvg-py' n'est pas installé — "
                    "le PDF n'a pas cette limite."
                )
        document.corps = convertir_svg_en_png(document.corps, rasteriser)
        if document.couverture:
            document.couverture = convertir_svg_en_png(document.couverture, rasteriser)
    return document, tuple(avertissements)


def rendre_professionnel(
    contenu_html: str,
    titre: str,
    *,
    format: str = "pdf",
    auteur: str = "",
    theme: str = "corporate",
    orientation: str = "portrait",
    css_supplementaire: str | None = None,
    base_dir: str | Path | None = None,
    graphiques: Mapping[str, Mapping[str, Any]] | None = None,
    illustrations: Mapping[str, Mapping[str, Any]] | None = None,
) -> RenduProfessionnel:
    """Rend le document demandé et retourne ses octets (aucune écriture persistante).

    Args:
        contenu_html: **corps** du document (les ``<style>``/``<script>`` sont
            retirés : le thème est injecté par le moteur). Chaque emplacement de
            graphique s'écrit ``<figure data-graphique="id"></figure>``.
        titre: titre du document (en-tête de page, métadonnées).
        format: ``pdf`` (défaut), ``docx``, ``pptx`` (diapositives 16:9) ou
            ``xlsx`` (classeur : les tableaux du corps).
        auteur: auteur inscrit dans les métadonnées.
        theme: ``corporate``, ``moderne`` ou ``nature``.
        orientation: ``portrait`` (défaut) ou ``paysage``.
        css_supplementaire: CSS libre de l'agent. En PDF il complète le thème
            (Chromium rend tout le CSS) ; dans les formats natifs, ses variables
            (``--primary``, ``--accent``, ``--fond``, ``--texte``, polices…) et
            les styles portés par les éléments (paragraphes, cellules,
            diapositives) sont traduits en propriétés natives. Le CSS écrit dans
            une balise ``<style>`` du document est traité de la même façon.
        base_dir: dossier de base pour résoudre les images relatives du HTML.
        graphiques: ``{id: spec}`` — chaque spec alimente ``render_chart`` et
            remplace l'ancre de même ``id`` (SVG inline en PDF, PNG en DOCX).

    Returns:
        ``RenduProfessionnel`` — octets, pagination, avertissements, PDF jumeau.

    Raises:
        ValidationError: contenu vide, format/orientation/thème hors vocabulaire,
            ancre de graphique inconnue ou graphique déclaré mais non ancré.
        GenerationError: le rendu a échoué (navigateur absent, HTML sans contenu
            rendable) — le message porte la cause réelle, jamais un succès vide.
    """
    format = (format or "pdf").strip().lower().lstrip(".")
    orientation = (orientation or "portrait").strip().lower()
    theme = (theme or "corporate").strip().lower()
    titre = (titre or "").strip() or "Document"

    if format == "xlsx":
        return _rendre_classeur(
            contenu_html,
            titre,
            theme=theme,
            auteur=auteur,
            base_dir=base_dir,
            graphiques=graphiques,
            illustrations=illustrations,
        )

    if format == "pptx":
        return _rendre_presentation(
            contenu_html,
            titre,
            theme=theme,
            auteur=auteur,
            base_dir=base_dir,
            graphiques=graphiques,
            css_supplementaire=css_supplementaire,
            illustrations=illustrations,
        )

    # Un graphique aux données inutilisables est signalé, pas bloquant : le
    # document se rend sans lui et l'agent corrige sa spec (même règle qu'un
    # classeur). Les erreurs de structure (ancre sans spec, spec sans ancre)
    # restent refusées par `_preparer_document`.
    constats_graphiques: list[str] = []
    graphiques_retenus = _graphiques_valides(graphiques, constats_graphiques)
    doc, avertissements_insertion = _preparer_document(
        contenu_html, format, orientation, theme, graphiques_retenus, illustrations
    )
    avertissements = [
        *constats_graphiques,
        *avertissements_insertion,
        # Le contrôle qualité porte sur le HTML ORIGINAL (et non le corps nettoyé) :
        # preparer retire <style> et consomme les ancres de graphique, donc les
        # constats (« style ignoré », ancre vide/doublée) n'existeraient plus.
        *verifier(contenu_html, format, orientation),
    ]

    theme_effectif = _theme_effectif(theme, doc.css_agent, css_supplementaire or "")
    marges_mm = parametres_page(f"{doc.css_agent or ''}\n{css_supplementaire or ''}")
    options: dict[str, Any] = dict(
        theme=theme_effectif,
        titre=titre,
        auteur=auteur,
        orientation=orientation,
        base_dir=Path(base_dir) if base_dir else None,
        marges_mm=marges_mm,
    )

    with tempfile.TemporaryDirectory(prefix="carso_gendoc_") as dossier:
        racine = Path(dossier)
        octets: bytes
        pdf_jumeau: bytes | None = None
        pages: int | None = None

        try:
            if format == "docx":
                chemin_docx = rendre_docx(
                    doc,
                    racine / f"{_NOM_INTERNE}.docx",
                    css_supplementaire=css_supplementaire or "",
                    **options,
                )
                octets = Path(chemin_docx).read_bytes()
            else:
                chemin_pdf = racine / f"{_NOM_INTERNE}.pdf"
                pages = rendre_pdf(
                    doc,
                    chemin_pdf,
                    css_supplementaire=css_supplementaire or "",
                    **options,
                )
                octets = chemin_pdf.read_bytes()
        except NavigateurIndisponible as erreur:
            raise GenerationError(
                "Rendu PDF impossible : aucun navigateur Chromium utilisable. "
                f"{erreur}"
            ) from erreur
        except (ValidationError, GenerationError):
            raise
        except Exception as erreur:  # noqa: BLE001 - la cause exacte est transmise
            raise GenerationError(
                "Rendu du document impossible "
                f"({type(erreur).__name__}) : {_sans_chemin(str(erreur))}"
            ) from erreur

        if format == "docx":
            # Le PDF jumeau rend le DOCX prévisualisable (render_document ne rend
            # que des PDF). Son absence est annoncée, jamais silencieuse.
            disponible, raison = navigateur_disponible()
            if disponible:
                try:
                    chemin_pdf = racine / f"{_NOM_INTERNE}_apercu.pdf"
                    pages = rendre_pdf(
                        doc,
                        chemin_pdf,
                        css_supplementaire=css_supplementaire or "",
                        **options,
                    )
                    pdf_jumeau = chemin_pdf.read_bytes()
                except Exception as erreur:  # noqa: BLE001 - dégradation annoncée
                    avertissements.append(
                        "PDF jumeau indisponible (le DOCX reste livrable) : "
                        f"{type(erreur).__name__}: {_sans_chemin(str(erreur))}"
                    )
            else:
                avertissements.append(
                    "PDF jumeau indisponible (le DOCX reste livrable, sans aperçu "
                    f"des pages) : {raison}"
                )

    return RenduProfessionnel(
        octets=octets,
        format=format,
        pages=pages,
        avertissements=tuple(avertissements),
        jumeau_pdf=pdf_jumeau,
        theme=theme,
    )
