"""Rendu PowerPoint natif (``python-pptx``) — 16:9, thème CARSO (incrément 71).

Le deck est construit à partir du modèle ``presentation`` : la mise en page, les
espacements et les tailles de police sont **décidés ici**, jamais par l'agent.
Ce qui ne tient pas est refusé avec un message actionnable (« scinde la
diapositive ») plutôt que rogné en silence — c'est la promesse du point 5.

Choix assumés :

- les graphiques et illustrations sont des **images PNG** (rasterisées par
  resvg) : rendu identique au PDF, mais pas de graphique PowerPoint éditable ;
- les SVG de l'agent ont déjà été convertis en PNG par ``html_builder`` avant
  d'arriver ici — Word et PowerPoint ne lisent pas le SVG ;
- aucun fichier n'est écrit hors du chemin demandé, aucune ressource distante
  n'est téléchargée.
"""

from __future__ import annotations

import base64
import io
import math
import re
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Emu, Inches, Pt

from app.core.errors import ValidationError

from .animations_pptx import appliquer_animations, appliquer_transition
from .presentation import Bloc, Diapositive, Figure, Tableau, couleur_texte_lisible
from .themes import BORDURE, CALLOUT_VARIANTES, MUTED, TEXTE, Theme, get_theme

__all__ = ["HAUTEUR_IN", "LARGEUR_IN", "rendre_pptx"]

#: Format 16:9 standard PowerPoint (13,333 × 7,5 pouces).
LARGEUR_IN = 13.333
HAUTEUR_IN = 7.5

MARGE_IN = 0.75
#: Corps : du haut du titre (0,55) au pied (6,95).
CORPS_HAUT_IN = 2.12
CORPS_BAS_IN = 6.72
CORPS_HAUTEUR_IN = CORPS_BAS_IN - CORPS_HAUT_IN
LARGEUR_UTILE_IN = LARGEUR_IN - 2 * MARGE_IN

POLICE = "Calibri"
BLANC = "#FFFFFF"
#: Tailles candidates, de la plus confortable à la plus dense.
TAILLES_CORPS = (16.0, 14.0, 12.5, 11.0)

#: Géométrie du colonnage quand une figure occupe la moitié droite.
LARGEUR_TEXTE_AVEC_FIGURE_IN = 5.05
ECART_COLONNES_IN = 0.45

#: Une figure « bandeau » (frise, cycle, organigramme horizontal : hauteur/
#: largeur en dessous de ce seuil) ne s'écrase pas dans une demi-colonne :
#: elle passe PLEINE LARGEUR, empilée sous le texte — comme dans un document.
RATIO_BANDEAU = 0.45



# --------------------------------------------------------------------------- couleurs/forme
def _rgb(couleur: str) -> RGBColor:
    return RGBColor.from_string(couleur.lstrip("#").upper())


def _rectangle(slide, x: float, y: float, largeur: float, hauteur: float, fond: str, *,
               contour: str | None = None, arrondi: bool = False):
    forme = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE if arrondi else MSO_SHAPE.RECTANGLE,
        Inches(x), Inches(y), Inches(largeur), Inches(hauteur),
    )
    forme.fill.solid()
    forme.fill.fore_color.rgb = _rgb(fond)
    if contour is None:
        forme.line.fill.background()
    else:
        forme.line.color.rgb = _rgb(contour)
        forme.line.width = Pt(0.75)
    forme.shadow.inherit = False
    if arrondi:
        try:
            forme.adjustments[0] = 0.08
        except (IndexError, ValueError):
            pass
    return forme


def _cadre_texte(
    slide,
    x: float,
    y: float,
    largeur: float,
    hauteur: float,
    *,
    ancre=MSO_ANCHOR.TOP,
):
    zone = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(largeur), Inches(hauteur))
    cadre = zone.text_frame
    cadre.word_wrap = True
    cadre.margin_left = 0
    cadre.margin_right = 0
    cadre.margin_top = 0
    cadre.margin_bottom = 0
    cadre.vertical_anchor = ancre
    return cadre


def _ecrire(
    paragraphe,
    texte: str,
    *,
    taille: float,
    couleur: str = TEXTE,
    gras: bool = False,
    italique: bool = False,
    alignement=PP_ALIGN.LEFT,
    police: str = POLICE,
) -> None:
    paragraphe.alignment = alignement
    run = paragraphe.add_run()
    run.text = texte
    run.font.name = police or POLICE
    run.font.size = Pt(taille)
    run.font.bold = gras
    run.font.italic = italique
    run.font.color.rgb = _rgb(couleur)


def _luminance(couleur: str) -> float:
    hexa = couleur.lstrip("#")
    if len(hexa) != 6:
        return 255.0
    r, g, b = int(hexa[0:2], 16), int(hexa[2:4], 16), int(hexa[4:6], 16)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _texte_sur_fond(fond: str) -> str:
    """Couleur de texte lisible sur un fond choisi par l'agent."""
    return "#FFFFFF" if _luminance(fond) < 128 else TEXTE


def _puce(paragraphe, *, retrait_in: float = 0.26) -> None:
    """Puce PowerPoint réelle (a:buChar), pas un caractère dans le texte."""
    ppr = paragraphe._p.get_or_add_pPr()
    ppr.set("marL", str(int(Inches(retrait_in))))
    ppr.set("indent", str(-int(Inches(retrait_in))))
    police = OxmlElement("a:buFont")
    police.set("typeface", "Arial")
    caractere = OxmlElement("a:buChar")
    caractere.set("char", "•")
    ppr.append(police)
    ppr.append(caractere)


# --------------------------------------------------------------------------- texte
def _blocs_texte(blocs: tuple[Bloc, ...]) -> list[Bloc]:
    return [bloc for bloc in blocs if bloc.genre in {"sous_titre", "paragraphe", "puces"}]


def _encadres(blocs: tuple[Bloc, ...]) -> list[Bloc]:
    return [bloc for bloc in blocs if bloc.genre == "encadre"]


def _tableaux(blocs: tuple[Bloc, ...]) -> list[Bloc]:
    return [bloc for bloc in blocs if bloc.genre == "tableau" and bloc.tableau is not None]


def _kpis(blocs: tuple[Bloc, ...]) -> list[Bloc]:
    return [bloc for bloc in blocs if bloc.genre == "kpi" and bloc.kpis]


def _estimation_lignes(blocs: list[Bloc], taille: float, largeur_in: float) -> int:
    """Estimation conservatrice du nombre de lignes (aucune police mesurée)."""
    caracteres_par_ligne = max(12, int((largeur_in * 72) / (taille * 0.52)))
    lignes = 0
    for bloc in blocs:
        if bloc.genre == "sous_titre":
            lignes += max(1, math.ceil(len(bloc.texte) / caracteres_par_ligne))
        elif bloc.genre == "paragraphe":
            lignes += max(1, math.ceil(len(bloc.texte) / caracteres_par_ligne))
        elif bloc.genre == "puces":
            for item in bloc.items:
                lignes += max(1, math.ceil(len(item) / caracteres_par_ligne))
    return lignes


def _hauteur_texte_reelle(blocs: list[Bloc], taille: float, largeur_in: float) -> float:
    """Hauteur estimée du texte rendu, en pouces.

    Sert à empiler un bloc sous le texte (tableau, chiffres clés, figure
    bandeau) **à sa vraie hauteur** : un décalage fixe laissait un tiers de
    diapositive vide au-dessus d'un tableau seul.
    """
    lignes = _estimation_lignes(blocs, taille, largeur_in)
    return lignes * taille * 1.45 / 72 + 0.2


def _taille_corps(
    blocs: list[Bloc],
    largeur_in: float,
    hauteur_in: float,
    titre_diapositive: str,
) -> float:
    """Choisit la plus grande taille qui tient, ou refuse la diapositive."""
    for taille in TAILLES_CORPS:
        lignes = _estimation_lignes(blocs, taille, largeur_in)
        capacite = int((hauteur_in * 72) / (taille * 1.38))
        if lignes + len(blocs) - 1 <= capacite:
            return taille
    raise ValidationError(
        f"Diapositive « {titre_diapositive or 'sans titre'} » trop chargée : le texte "
        "déborderait même à 11 pt. Réduis le nombre de puces ou scinde la "
        "diapositive en deux.",
        details={"taille_minimum": TAILLES_CORPS[-1]},
    )


# --------------------------------------------------------------------------- images
def _image_bytes(figure: Figure, base_dir: Path) -> bytes:
    src = figure.src
    if not src:
        raise ValidationError("Figure sans image : l'emplacement est vide.")
    if src.startswith("data:image"):
        entete, separateur, donnees = src.partition(",")
        if not separateur or "base64" not in entete:
            raise ValidationError("Image data URI invalide (base64 attendu).")
        try:
            return base64.b64decode(donnees)
        except (ValueError, TypeError) as erreur:
            raise ValidationError("Image data URI illisible (base64 invalide).") from erreur
    if re.match(r"^https?://", src):
        raise ValidationError(
            "Image distante non intégrée dans un PPTX : utilise un fichier local "
            "ou une image data:.",
            details={"src": src[:200]},
        )
    chemin = Path(re.sub(r"^file:/*", "", src)) if src.startswith("file:") else Path(src)
    if not chemin.is_absolute():
        chemin = base_dir / chemin
    if not chemin.is_file():
        raise ValidationError(
            f"Image introuvable pour la diapositive : {figure.libelle or src[:80]}",
            details={"conseil": "Dépose l'image ou retire la figure."},
        )
    return chemin.read_bytes()


def _ratio_figure(figure: Figure, base_dir: Path) -> float:
    """Ratio hauteur/largeur de l'image (lit les pixels réels, jamais l'attribut)."""
    donnees = _image_bytes(figure, base_dir)
    try:
        with Image.open(io.BytesIO(donnees)) as image:
            largeur_px, hauteur_px = image.width, image.height
    except Exception as erreur:  # noqa: BLE001 - le format réel est nommé
        raise ValidationError(
            f"Image illisible ({type(erreur).__name__}) : {figure.libelle or 'figure'}"
        ) from erreur
    if largeur_px <= 0 or hauteur_px <= 0:
        raise ValidationError("Image de dimensions nulles.")
    return hauteur_px / largeur_px


def _image_fond_slide(slide, source: str, base_dir: Path) -> None:
    """Pose une image de fond plein cadre derrière le contenu de la diapositive."""
    if not source:
        return
    donnees = _image_bytes(Figure(src=source), base_dir)
    slide.shapes.add_picture(
        io.BytesIO(donnees), 0, 0, Inches(LARGEUR_IN), Inches(HAUTEUR_IN)
    )


def _image(slide, figure: Figure, base_dir: Path, x: float, y: float,
           largeur_max: float, hauteur_max: float, legende: bool,
           *, ratio: float | None = None, police: str = POLICE) -> None:
    donnees = _image_bytes(figure, base_dir)
    if ratio is None:
        ratio = _ratio_figure(figure, base_dir)
    largeur = largeur_max
    hauteur = largeur * ratio
    if hauteur > hauteur_max:
        hauteur = hauteur_max
        largeur = hauteur / ratio
    gauche = x + (largeur_max - largeur) / 2
    haut = y + (hauteur_max - hauteur) / 2
    forme = slide.shapes.add_picture(
        io.BytesIO(donnees), Inches(gauche), Inches(haut), Inches(largeur), Inches(hauteur)
    )
    libelle = figure.libelle.strip()
    if libelle:
        # Le texte alternatif devient la description lue par PowerPoint.
        forme._element.nvPicPr.cNvPr.set("descr", libelle[:250])
    if legende and libelle:
        cadre = _cadre_texte(slide, x, haut + hauteur + 0.06, largeur_max, 0.35,
                             ancre=MSO_ANCHOR.TOP)
        _ecrire(cadre.paragraphs[0], libelle, taille=9, couleur=MUTED,
                italique=True, alignement=PP_ALIGN.CENTER, police=police)


# --------------------------------------------------------------------------- blocs
def _texte_colonne(
    slide,
    blocs: list[Bloc],
    x: float,
    y: float,
    largeur: float,
    hauteur: float,
    *,
    taille: float,
    accent: str,
    couleur_texte: str = TEXTE,
    police: str = POLICE,
) -> None:
    cadre = _cadre_texte(slide, x, y, largeur, hauteur)
    premier = True
    for bloc in blocs:
        if bloc.genre == "sous_titre":
            paragraphe = cadre.paragraphs[0] if premier else cadre.add_paragraph()
            _ecrire(paragraphe, bloc.texte, taille=taille - 1.5, couleur=accent, gras=True,
                    police=police)
            paragraphe.space_before = Pt(6)
            paragraphe.space_after = Pt(2)
            premier = False
        elif bloc.genre == "paragraphe":
            paragraphe = cadre.paragraphs[0] if premier else cadre.add_paragraph()
            _ecrire(paragraphe, bloc.texte, taille=taille, couleur=couleur_texte, police=police)
            paragraphe.space_after = Pt(7)
            premier = False
        elif bloc.genre == "puces":
            for item in bloc.items:
                paragraphe = cadre.paragraphs[0] if premier else cadre.add_paragraph()
                _ecrire(paragraphe, item, taille=taille, couleur=couleur_texte, police=police)
                _puce(paragraphe)
                paragraphe.space_after = Pt(6)
                paragraphe.line_spacing = 1.05
                premier = False



def _tableau(slide, tableau: Tableau, t: Theme, x: float, y: float,
             largeur: float, hauteur_max: float, *, police: str = POLICE) -> None:
    lignes = 1 + len(tableau.lignes)
    colonnes = len(tableau.entetes)
    if colonnes == 0:
        return
    hauteur = min(hauteur_max, max(0.4, 0.33 * lignes))
    if 0.33 * lignes > hauteur_max:
        raise ValidationError(
            f"Tableau de {len(tableau.lignes)} lignes trop haut pour une diapositive : "
            "réduis-le ou scinde-le.",
            details={"lignes": lignes, "hauteur_max_in": hauteur_max},
        )
    forme = slide.shapes.add_table(
        lignes, colonnes, Inches(x), Inches(y), Inches(largeur), Inches(hauteur)
    )
    table = forme.table
    # Largeurs de colonnes égales, sauf la première (souvent un libellé).
    for index in range(colonnes):
        table.columns[index].width = Inches(largeur / colonnes)
    taille = 10.5 if lignes <= 7 else 9.5
    for index, entete in enumerate(tableau.entetes):
        cellule = table.cell(0, index)
        cellule.fill.solid()
        cellule.fill.fore_color.rgb = _rgb(t.primary)
        cellule.vertical_anchor = MSO_ANCHOR.MIDDLE
        cadre = cellule.text_frame
        cadre.margin_left = Inches(0.08)
        cadre.margin_right = Inches(0.08)
        paragraphe = cadre.paragraphs[0]
        _ecrire(paragraphe, entete, taille=taille, couleur=BLANC, gras=True,
                alignement=PP_ALIGN.RIGHT if index in tableau.colonnes_num else PP_ALIGN.LEFT,
                police=police)
    for rang, ligne in enumerate(tableau.lignes, start=1):
        for index, valeur in enumerate(ligne):
            cellule = table.cell(rang, index)
            cellule.fill.solid()
            cellule.fill.fore_color.rgb = _rgb(t.soft if rang % 2 == 0 else BLANC)
            cellule.vertical_anchor = MSO_ANCHOR.MIDDLE
            cadre = cellule.text_frame
            cadre.margin_left = Inches(0.08)
            cadre.margin_right = Inches(0.08)
            _ecrire(
                cadre.paragraphs[0],
                valeur,
                taille=taille,
                couleur=TEXTE,
                alignement=PP_ALIGN.RIGHT if index in tableau.colonnes_num else PP_ALIGN.LEFT,
                police=police,
            )


#: Au-delà, les chiffres passent à la ligne suivante (colonne trop étroite).
COLONNES_KPI_MAX = 5


def _kpi(slide, kpis: tuple[tuple[str, str], ...], t: Theme, x: float, y: float,
         largeur: float, hauteur_max: float | None = None, *, police: str = POLICE) -> None:
    """Bandeau de chiffres clés — sans carte ni fond coloré.

    Un rectangle doux derrière chaque chiffre faisait « bloc de formulaire » et
    rognait les libellés longs sur trois ou quatre lignes. Ici : une règle
    fine au-dessus du groupe, le chiffre et son libellé alignés à gauche,
    séparés par un filet vertical. Au-delà de cinq chiffres, on passe à la
    ligne plutôt que d'écraser les colonnes.
    """
    nombre = len(kpis)
    if nombre == 0:
        return
    colonnes = min(nombre, COLONNES_KPI_MAX)
    lignes = math.ceil(nombre / colonnes)
    ecart = 0.26
    largeur_colonne = (largeur - ecart * (colonnes - 1)) / colonnes
    hauteur_ligne = 1.05
    if hauteur_max is not None and hauteur_max > 0:
        hauteur_ligne = max(0.72, min(hauteur_ligne, hauteur_max / lignes))
    taille_valeur = 24.0 if colonnes <= 3 else (21.0 if colonnes == 4 else 18.0)
    _rectangle(slide, x, y, largeur, 0.02, t.primary)
    for index, (valeur, label) in enumerate(kpis):
        rang, position = divmod(index, colonnes)
        gauche = x + position * (largeur_colonne + ecart)
        haut = y + 0.16 + rang * hauteur_ligne
        if position:
            _rectangle(slide, gauche - ecart / 2, haut, 0.01,
                       hauteur_ligne - 0.24, BORDURE)
        cadre = _cadre_texte(slide, gauche, haut, largeur_colonne - (0.1 if position else 0),
                             hauteur_ligne - 0.12)
        paragraphe = cadre.paragraphs[0]
        _ecrire(paragraphe, valeur, taille=taille_valeur, couleur=t.primary, gras=True,
                police=police)
        paragraphe.space_after = Pt(3)
        if label:
            _ecrire(cadre.add_paragraph(), label.upper(), taille=9, couleur=MUTED, police=police)


#: Hauteur d'une rangée du bandeau de chiffres clés (voir ``_kpi``).
HAUTEUR_LIGNE_KPI = 1.05

#: Largeur visée par colonne d'un tableau de diapositive : un tableau court
#: reste centré au lieu de s'étirer sur toute la largeur.
LARGEUR_COLONNE_TABLEAU_IN = 2.6
#: Tailles candidates du texte d'une boîte, de la plus lisible à la plus dense.
TAILLES_ENCADRE = (12.5, 11.5, 10.5, 9.5)
ECART_BLOCS_IN = 0.2
#: Place prise par la légende d'une figure (pouces).
HAUTEUR_LEGENDE_IN = 0.35


def _lignes_estimees(texte: str, taille: float, largeur_in: float) -> int:
    """Nombre de lignes estimé pour un texte, sans mesure de police."""
    if not texte:
        return 0
    caracteres_par_ligne = max(12, int((largeur_in * 72) / (taille * 0.52)))
    return max(1, math.ceil(len(texte) / caracteres_par_ligne))


def _encadre_hauteur(bloc: Bloc, largeur_in: float, taille: float) -> float:
    """Hauteur nécessaire d'une boîte (titre éventuel + texte), en pouces."""
    utile = max(1.0, largeur_in - 0.5)
    hauteur = 0.28  # marges intérieures haut/bas
    if bloc.titre:
        taille_titre = taille + 1.0
        hauteur += _lignes_estimees(bloc.titre, taille_titre, utile) * taille_titre * 1.3 / 72
    if bloc.texte:
        hauteur += _lignes_estimees(bloc.texte, taille, utile) * taille * 1.35 / 72
    return hauteur


def _encadre(slide, bloc: Bloc, t: Theme, x: float, y: float,
             largeur: float, hauteur: float, *, taille: float = 12.5,
             police: str = POLICE) -> None:
    """Boîte native : fond, filet de gauche, titre éventuel puis texte."""
    bord_defaut, fond_defaut = CALLOUT_VARIANTES.get(bloc.variante, (t.accent, t.callout))
    bord = bloc.bordure_encadre or bord_defaut
    fond = bloc.fond_encadre or fond_defaut
    couleur = bloc.couleur_encadre or (
        _texte_sur_fond(fond) if bloc.fond_encadre else TEXTE
    )
    _rectangle(slide, x, y, largeur, hauteur, fond)
    _rectangle(slide, x, y, 0.055, hauteur, bord)
    cadre = _cadre_texte(
        slide, x + 0.2, y + 0.1, largeur - 0.3, hauteur - 0.16,
        ancre=MSO_ANCHOR.TOP if bloc.titre else MSO_ANCHOR.MIDDLE,
    )
    premier = True
    if bloc.titre:
        _ecrire(cadre.paragraphs[0], bloc.titre, taille=taille + 1.0, couleur=couleur,
                gras=True, police=police)
        cadre.paragraphs[0].space_after = Pt(3)
        premier = False
    if bloc.texte:
        paragraphe = cadre.paragraphs[0] if premier else cadre.add_paragraph()
        _ecrire(paragraphe, bloc.texte, taille=taille, couleur=couleur, police=police)


# --------------------------------------------------------------------------- diapositives
def _titre(slide, diapositive: Diapositive, t: Theme, document_titre: str,
           base_dir: Path | None = None) -> None:
    fond = diapositive.fond
    # Sur une image de fond sombre sans ``color`` explicite, un texte sombre
    # disparaissait (titre de couverture illisible) : la luminosité du fond
    # choisit la couleur du texte.
    couleur = (
        diapositive.couleur_texte
        or couleur_texte_lisible(fond, diapositive.image_fond, base_dir)
        or (t.texte or TEXTE)
    )
    police_titre = diapositive.police or t.police_titres or POLICE
    police_texte = diapositive.police or t.police_texte or POLICE
    # Couverture neutre : aucun fond, filet ni ornement imposé. L'agent écrit
    # son style sur la section (background-color/image) ou via data-bg-image-html.
    if fond:
        _rectangle(slide, 0, 0, LARGEUR_IN, HAUTEUR_IN, fond)
    # L'image de fond vient APRÈS le rectangle de couleur : sinon elle est
    # masquée par lui dans l'ordre d'empilement PowerPoint.
    if diapositive.image_fond and base_dir is not None:
        _image_fond_slide(slide, diapositive.image_fond, base_dir)
    y = 1.55
    if diapositive.surtitre:
        cadre = _cadre_texte(slide, MARGE_IN, y, 11.0, 0.4)
        _ecrire(cadre.paragraphs[0], diapositive.surtitre.upper(), taille=12,
                couleur=couleur, gras=True, police=police_titre)
        y += 0.45
    cadre = _cadre_texte(slide, MARGE_IN, y, 11.0, 2.2)
    titre = diapositive.titre or document_titre or "Présentation"
    _ecrire(cadre.paragraphs[0], titre, taille=40, couleur=couleur, gras=True,
            police=police_titre)
    if diapositive.sous_titre:
        cadre = _cadre_texte(slide, MARGE_IN, 4.35, 10.2, 1.0)
        _ecrire(cadre.paragraphs[0], diapositive.sous_titre, taille=18, couleur=couleur,
                police=police_texte)
    if diapositive.meta:
        cadre = _cadre_texte(slide, MARGE_IN, 6.48, 11.83, 0.45)
        _ecrire(cadre.paragraphs[0], diapositive.meta, taille=11, couleur=couleur,
                police=police_texte)


def _contenu(slide, diapositive: Diapositive, t: Theme, total: int, index: int,
             document_titre: str, base_dir: Path) -> None:
    fond = diapositive.fond
    if fond:
        _rectangle(slide, 0, 0, LARGEUR_IN, HAUTEUR_IN, fond)
    # Même ordre que la couverture : le fond coloré d'abord, l'image ensuite.
    if diapositive.image_fond:
        _image_fond_slide(slide, diapositive.image_fond, base_dir)
    police_titre = diapositive.police or t.police_titres or POLICE
    police_texte = diapositive.police or t.police_texte or POLICE
    couleur_fond = couleur_texte_lisible(fond, diapositive.image_fond, base_dir)
    couleur_base = diapositive.couleur_texte or couleur_fond or (t.texte or TEXTE)
    couleur_titre = diapositive.couleur_texte or couleur_fond or t.primary
    # Aucune barre, bande ni filet décoratif par défaut : le titre n'est pas
    # souligné et la diapositive reste personnalisable par son style/CSS.
    cadre = _cadre_texte(slide, MARGE_IN, 0.55, LARGEUR_UTILE_IN, 0.8)
    if diapositive.titre:
        _ecrire(cadre.paragraphs[0], diapositive.titre, taille=28, couleur=couleur_titre,
                gras=True, police=police_titre)
    if diapositive.lead:
        cadre = _cadre_texte(slide, MARGE_IN, 1.55, LARGEUR_UTILE_IN, 0.5)
        _ecrire(cadre.paragraphs[0], diapositive.lead, taille=14,
                couleur=couleur_base if (fond or diapositive.image_fond) else MUTED,
                police=police_texte)

    figure = diapositive.figure
    texte = _blocs_texte(diapositive.blocs)
    encadres = _encadres(diapositive.blocs)
    tableaux = _tableaux(diapositive.blocs)
    tous_kpis = tuple(k for bloc in _kpis(diapositive.blocs) for k in bloc.kpis)

    # Placement de la figure : une figure carrée/haute avec du texte seul garde
    # la demi-colonne droite (split 50/50, comme « avec-figure » du PDF) ; un
    # bandeau large (frise, cycle, schéma horizontal, ratio h/l < RATIO_BANDEAU)
    # ou une figure sans texte passe PLEINE LARGEUR, dans le flux.
    ratio_figure = _ratio_figure(figure, base_dir) if figure is not None else None
    bandeau = ratio_figure is not None and ratio_figure < RATIO_BANDEAU
    en_colonne = (
        figure is not None
        and not bandeau
        and bool(texte)
        and not encadres
        and not tous_kpis
        and not tableaux
    )
    largeur_texte = LARGEUR_TEXTE_AVEC_FIGURE_IN if en_colonne else LARGEUR_UTILE_IN

    # --- Flux vertical : texte, chiffres clés, figure, tableau, encadrés.
    # Chaque bloc suit le précédent à sa hauteur réelle : plus de boîte unique
    # collée en bas ni de grand blanc au milieu de la diapositive.
    disponibles = CORPS_BAS_IN - CORPS_HAUT_IN
    colonnes_kpi = min(len(tous_kpis), COLONNES_KPI_MAX) if tous_kpis else 0
    lignes_kpi = math.ceil(len(tous_kpis) / colonnes_kpi) if tous_kpis else 0
    hauteur_kpi = (
        0.16 + lignes_kpi * HAUTEUR_LIGNE_KPI + ECART_BLOCS_IN if tous_kpis else 0.0
    )
    hauteur_tableau = 0.0
    if tableaux and tableaux[0].tableau is not None:
        hauteur_tableau = (
            max(0.4, 0.33 * (1 + len(tableaux[0].tableau.lignes))) + 0.22
        )
    hauteur_figure_naturelle = (
        LARGEUR_UTILE_IN * ratio_figure + HAUTEUR_LEGENDE_IN
        if figure is not None and not en_colonne
        else 0.0
    )

    # Encadrés : chacun sa boîte, à la taille la plus lisible qui laisse de la
    # place au texte et à la figure ; ils ne sont plus fusionnés en un bloc.
    taille_encadre = TAILLES_ENCADRE[0]
    hauteurs_encadres = [
        _encadre_hauteur(bloc, largeur_texte, taille_encadre) for bloc in encadres
    ]
    reserve_texte = 0.55 if texte else 0.0
    while encadres and taille_encadre > TAILLES_ENCADRE[-1]:
        occupe = (
            hauteur_kpi
            + hauteur_tableau
            + hauteur_figure_naturelle
            + sum(hauteurs_encadres)
            + ECART_BLOCS_IN * len(encadres)
            + reserve_texte
        )
        if occupe <= disponibles:
            break
        taille_encadre = TAILLES_ENCADRE[TAILLES_ENCADRE.index(taille_encadre) + 1]
        hauteurs_encadres = [
            _encadre_hauteur(bloc, largeur_texte, taille_encadre) for bloc in encadres
        ]
    hauteur_encadres = sum(hauteurs_encadres) + ECART_BLOCS_IN * len(encadres)
    besoin_fixe = hauteur_kpi + hauteur_tableau + hauteur_encadres

    hauteur_figure = 0.0
    if hauteur_figure_naturelle:
        place_figure = disponibles - besoin_fixe - reserve_texte
        if place_figure < 1.2:
            raise ValidationError(
                f"Diapositive « {diapositive.titre or 'sans titre'} » trop chargée : "
                "la figure ne tient plus avec le texte et les encadrés. Retire un "
                "bloc ou scinde la diapositive en deux.",
                details={"place_figure_in": round(place_figure, 2)},
            )
        hauteur_figure = min(hauteur_figure_naturelle, place_figure)
    espaces_texte = disponibles - besoin_fixe - hauteur_figure
    if texte and espaces_texte < 0.45:
        raise ValidationError(
            f"Diapositive « {diapositive.titre or 'sans titre'} » trop chargée : "
            "le texte n'a plus de place avec les autres blocs. Retire un bloc ou "
            "scinde la diapositive en deux.",
            details={"place_texte_in": round(espaces_texte, 2)},
        )

    y = CORPS_HAUT_IN
    if texte:
        taille = _taille_corps(texte, largeur_texte, espaces_texte, diapositive.titre)
        hauteur_estimee = _hauteur_texte_reelle(texte, taille, largeur_texte)
        hauteur_texte = min(hauteur_estimee, espaces_texte)
        _texte_colonne(slide, texte, MARGE_IN, y, largeur_texte,
                       hauteur_texte, taille=taille, accent=t.accent,
                       couleur_texte=couleur_base, police=police_texte)
        y += hauteur_texte + 0.18

    if tous_kpis:
        _kpi(slide, tous_kpis, t, MARGE_IN, y, LARGEUR_UTILE_IN, None,
             police=police_texte)
        y += 0.16 + lignes_kpi * HAUTEUR_LIGNE_KPI + ECART_BLOCS_IN

    if figure is not None and not en_colonne:
        # La figure prend la place restante au-dessus du tableau et des encadrés.
        place_figure = CORPS_BAS_IN - y - hauteur_tableau - hauteur_encadres
        hauteur_figure = min(hauteur_figure or place_figure, place_figure)
        if hauteur_figure - HAUTEUR_LEGENDE_IN < 0.5:
            raise ValidationError(
                f"Diapositive « {diapositive.titre or 'sans titre'} » trop chargée : "
                "la figure ne tient plus avec les autres blocs. Retire un bloc ou "
                "scinde la diapositive en deux.",
                details={"place_figure_in": round(hauteur_figure, 2)},
            )
        _image(
            slide,
            figure,
            base_dir,
            MARGE_IN,
            y,
            LARGEUR_UTILE_IN,
            hauteur_figure - HAUTEUR_LEGENDE_IN,
            legende=True,
            ratio=ratio_figure,
            police=police_texte,
        )
        y += hauteur_figure + 0.15
    elif figure is not None:
        _image(
            slide,
            figure,
            base_dir,
            MARGE_IN + largeur_texte + ECART_COLONNES_IN,
            CORPS_HAUT_IN,
            LARGEUR_UTILE_IN - largeur_texte - ECART_COLONNES_IN,
            CORPS_HAUTEUR_IN,
            legende=True,
            ratio=ratio_figure,
            police=police_texte,
        )

    if tableaux and tableaux[0].tableau is not None:
        # Largeur réelle du tableau : un tableau étroit est centré au lieu de
        # laisser un grand vide à droite (constaté dans WPS, diapo « quatre lots »).
        colonnes = len(tableaux[0].tableau.entetes) or max(
            (len(ligne) for ligne in tableaux[0].tableau.lignes), default=0
        )
        largeur_tableau = min(
            LARGEUR_UTILE_IN, max(4.5, colonnes * LARGEUR_COLONNE_TABLEAU_IN)
        )
        gauche_tableau = MARGE_IN + (LARGEUR_UTILE_IN - largeur_tableau) / 2
        _tableau(slide, tableaux[0].tableau, t, gauche_tableau, y,
                 largeur_tableau, CORPS_BAS_IN - y - hauteur_encadres,
                 police=police_texte)
        y += hauteur_tableau

    for bloc, hauteur in zip(encadres, hauteurs_encadres, strict=True):
        if y + hauteur > CORPS_BAS_IN + 0.01:
            raise ValidationError(
                f"Diapositive « {diapositive.titre or 'sans titre'} » trop chargée : "
                "les encadrés déborderaient en bas de la diapositive. Retire un "
                "bloc ou scinde la diapositive en deux.",
                details={"hauteur_restante_in": round(CORPS_BAS_IN - y, 2)},
            )
        _encadre(slide, bloc, t, MARGE_IN, y, largeur_texte, hauteur,
                 taille=taille_encadre, police=police_texte)
        y += hauteur + ECART_BLOCS_IN

    if diapositive.notes:
        slide.notes_slide.notes_text_frame.text = diapositive.notes

    cadre = _cadre_texte(slide, MARGE_IN, 7.03, LARGEUR_UTILE_IN - 1.6, 0.3)
    _ecrire(cadre.paragraphs[0], document_titre, taille=8.5, couleur=MUTED,
            police=police_texte)
    cadre = _cadre_texte(slide, LARGEUR_IN - MARGE_IN - 1.6, 7.03, 1.6, 0.3)
    _ecrire(cadre.paragraphs[0], f"{index} / {total}", taille=8.5, couleur=t.primary,
            alignement=PP_ALIGN.RIGHT, police=police_texte)


# --------------------------------------------------------------------------- point d'entrée
def rendre_pptx(
    diapositives: tuple[Diapositive, ...],
    chemin: str | Path,
    *,
    theme: str | Theme = "corporate",
    titre: str = "",
    auteur: str = "",
    base_dir: str | Path | None = None,
) -> Path:
    """Écrit le fichier PPTX et retourne son chemin.

    Raises:
        ValidationError: diapositive surchargée, tableau trop long, image
            introuvable ou distante — jamais une diapositive rognée en silence.
    """
    if not diapositives:
        raise ValidationError("Présentation vide : aucune diapositive à rendre.")
    t = get_theme(theme)
    presentation = Presentation()
    # Largeur canonique PowerPoint 16:9 : 12 192 000 EMU exactement
    # (13,333 in × 914400 arrondi donnerait un écran 1 EMU trop étroit).
    presentation.slide_width = Emu(12_192_000)
    presentation.slide_height = Inches(HAUTEUR_IN)

    dossier = Path(base_dir or ".")
    total = len(diapositives)
    for index, diapositive in enumerate(diapositives, start=1):
        slide = presentation.slides.add_slide(presentation.slide_layouts[6])
        if diapositive.est_titre:
            _titre(slide, diapositive, t, titre, dossier)
        else:
            _contenu(slide, diapositive, t, total, index, titre, dossier)
        appliquer_transition(slide, diapositive)
        appliquer_animations(slide, diapositive)

    proprietes = presentation.core_properties
    proprietes.title = titre or "Présentation"
    proprietes.author = auteur or ""
    proprietes.last_modified_by = auteur or ""

    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    presentation.save(str(chemin))
    return chemin
