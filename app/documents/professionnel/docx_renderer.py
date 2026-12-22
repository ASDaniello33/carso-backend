"""Rendu DOCX natif : le HTML est converti en vrais objets Word (styles, tableaux, champs).

Contrairement à une conversion HTML -> DOCX générique (qui perd le CSS), chaque composant
du thème (couverture, KPI, encadrés, tableaux...) a ici son équivalent Word dédié.
Le document reste entièrement modifiable dans Word.
"""

from __future__ import annotations

import base64
import datetime
import io
import re
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup, Comment, NavigableString, Tag
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_ROW_HEIGHT_RULE, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor
from PIL import Image

from app.documents.html_to_docx import set_page_background

from .css_agent import normaliser_famille_police
from .html_builder import DocumentPrepare
from .rasterisation import dimension_px
from .resolveur_css import ResolveurCSS
from .themes import BORDURE, CALLOUT_VARIANTES, MUTED, TEXTE, Theme, get_theme

POLICE = "Calibri"
BLANC = "#FFFFFF"
INLINE = {"a", "abbr", "b", "br", "code", "em", "i", "img", "label", "mark", "s", "small",
          "span", "strong", "sub", "sup", "time", "u"}
SANS_BORDURE = {c: None for c in ("top", "left", "bottom", "right", "insideH", "insideV")}

# Ordre imposé par le schéma OOXML (Word refuse parfois un ordre différent)
ORDRE_TCPR = [
    "w:cnfStyle", "w:tcW", "w:gridSpan", "w:hMerge", "w:vMerge", "w:tcBorders", "w:shd",
    "w:noWrap", "w:tcMar", "w:textDirection", "w:tcFitText", "w:vAlign", "w:hideMark",
]
ORDRE_TBLPR = [
    "w:tblStyle", "w:tblpPr", "w:tblOverlap", "w:bidiVisual", "w:tblStyleRowBandSize",
    "w:tblStyleColBandSize", "w:tblW", "w:jc", "w:tblCellSpacing", "w:tblInd",
    "w:tblBorders", "w:shd", "w:tblLayout", "w:tblCellMar", "w:tblLook", "w:tblCaption",
    "w:tblDescription",
]
ORDRE_PPR = [
    "w:pStyle", "w:keepNext", "w:keepLines", "w:pageBreakBefore", "w:framePr",
    "w:widowControl", "w:numPr", "w:suppressLineNumbers", "w:pBdr", "w:shd", "w:tabs",
    "w:suppressAutoHyphens", "w:kinsoku", "w:wordWrap", "w:overflowPunct", "w:topLinePunct",
    "w:autoSpaceDE", "w:autoSpaceDN", "w:bidi", "w:adjustRightInd", "w:snapToGrid",
    "w:spacing", "w:ind", "w:contextualSpacing", "w:mirrorIndents", "w:suppressOverlap",
    "w:jc", "w:textDirection", "w:textAlignment", "w:textboxTightWrap", "w:outlineLvl",
    "w:divId", "w:cnfStyle", "w:rPr", "w:sectPr", "w:pPrChange",
]
SUIVANTS_UPDATEFIELDS = {
    "hdrShapeDefaults", "footnotePr", "endnotePr", "compat", "docVars", "rsids", "mathPr",
    "attachedSchema", "themeFontLang", "clrSchemeMapping", "doNotIncludeSubdocsInStats",
    "doNotAutoCompressPictures", "forceUpgrade", "captions", "readModeInkLockDown",
    "smartTagType", "schemaLibrary", "shapeDefaults", "doNotEmbedSmartTags",
    "decimalSymbol", "listSeparator",
}


# --------------------------------------------------------------------------- helpers XML
def _rgb(couleur: str) -> RGBColor:
    return RGBColor.from_string(couleur.lstrip("#").upper())


def _placer(parent, element, ordre: list[str]):
    """Insère `element` dans `parent` en respectant l'ordre du schéma (remplace l'existant)."""
    noms = [qn(n) for n in ordre]
    for ancien in parent.findall(element.tag):
        parent.remove(ancien)
    suivants = set(noms[noms.index(element.tag) + 1:])
    for i, enfant in enumerate(parent):
        if enfant.tag in suivants:
            parent.insert(i, element)
            return element
    parent.append(element)
    return element


def _bordures(nom: str, cotes: dict) -> Any:
    conteneur = OxmlElement(nom)
    for cote in ("top", "left", "bottom", "right", "insideH", "insideV"):
        if cote not in cotes:
            continue
        e = OxmlElement(f"w:{cote}")
        valeur = cotes[cote]
        if valeur is None:
            e.set(qn("w:val"), "nil")
        else:
            taille, couleur = valeur
            e.set(qn("w:val"), "single")
            e.set(qn("w:sz"), str(taille))
            e.set(qn("w:space"), "0")
            e.set(qn("w:color"), couleur.lstrip("#"))
        conteneur.append(e)
    return conteneur


def _marges(nom: str, haut: int, gauche: int, bas: int, droite: int) -> Any:
    conteneur = OxmlElement(nom)
    for cote, valeur in (("top", haut), ("left", gauche), ("bottom", bas), ("right", droite)):
        e = OxmlElement(f"w:{cote}")
        e.set(qn("w:w"), str(valeur))
        e.set(qn("w:type"), "dxa")
        conteneur.append(e)
    return conteneur


def _ombrage(couleur: str) -> Any:
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), couleur.lstrip("#"))
    return shd


_ALIGN_DOCX = {
    "left": WD_ALIGN_PARAGRAPH.LEFT,
    "right": WD_ALIGN_PARAGRAPH.RIGHT,
    "center": WD_ALIGN_PARAGRAPH.CENTER,
    "justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
}


def _ancre_image(
    paragraphe,
    donnees: bytes,
    largeur_mm: float,
    hauteur_mm: float,
    *,
    x_mm: float = 0.0,
    y_mm: float = 0.0,
    behind: bool = True,
    wrap: str = "none",
    position_h: str = "page",
    position_v: str = "page",
    align_h: str = "",
    dist_mm: float = 0.0,
) -> bool:
    """Insère une image **ancrée** (flottante) dans un paragraphe.

    Trois usages, tous en ``wp:anchor`` :

    - fond de page / couverture : ``behind=True, wrap="none"`` — derrière le
      texte, positionnée par rapport à la page ;
    - image « devant le texte » (``behind=False``) : au-dessus du texte ;
    - image flottante ``float:left|right`` : ``wrap="square"`` (habillage
      carré) et ``position_h="margin"`` — le texte l'enveloppe.

    Word n'a pas de propriété « background-image » : c'est cette ancre qui
    porte l'image de fond.
    """
    from copy import deepcopy

    try:
        run = paragraphe.add_run()
        inline = run.add_picture(
            io.BytesIO(donnees), width=Mm(largeur_mm), height=Mm(hauteur_mm)
        )._inline
    except Exception:  # noqa: BLE001 - format non supporté
        return False
    drawing = inline.getparent()
    if drawing is None:
        return False
    distance = str(int(Mm(dist_mm))) if dist_mm else "0"
    anchor = OxmlElement("wp:anchor")
    for cle, valeur in (
        ("behindDoc", "1" if behind else "0"),
        ("distT", distance),
        ("distB", distance),
        ("distL", distance),
        ("distR", distance),
        ("simplePos", "0"),
        ("locked", "0"),
        # 0 = l'ancre ignore la cellule : Word et WPS la placent par rapport à
        # la PAGE. À 1, la couverture était rognée aux marges de la cellule
        # (bande blanche en haut dans WPS, image non plein cadre).
        ("layoutInCell", "1" if not (behind and position_h == "page") else "0"),
        ("allowOverlap", "1"),
        ("relativeHeight", "0" if behind else "2"),
    ):
        anchor.set(cle, valeur)
    simple_pos = OxmlElement("wp:simplePos")
    simple_pos.set("x", "0")
    simple_pos.set("y", "0")
    anchor.append(simple_pos)
    for cote, position, depuis, alignement in (
        ("positionH", x_mm, position_h, align_h),
        ("positionV", y_mm, position_v, ""),
    ):
        el = OxmlElement(f"wp:{cote}")
        el.set("relativeFrom", depuis)
        if alignement:
            noeud = OxmlElement("wp:align")
            noeud.text = alignement
        else:
            noeud = OxmlElement("wp:posOffset")
            noeud.text = str(int(Mm(position)))
        el.append(noeud)
        anchor.append(el)
    extent = OxmlElement("wp:extent")
    extent.set("cx", str(int(Mm(largeur_mm))))
    extent.set("cy", str(int(Mm(hauteur_mm))))
    anchor.append(extent)
    effect = OxmlElement("wp:effectExtent")
    for cote in ("l", "t", "r", "b"):
        effect.set(cote, "0")
    anchor.append(effect)
    if wrap == "square":
        carre = OxmlElement("wp:wrapSquare")
        carre.set("wrapText", "bothSides")
        anchor.append(carre)
    else:
        anchor.append(OxmlElement("wp:wrapNone"))
    anchor.append(deepcopy(inline.docPr))
    cadre = inline.find(qn("wp:cNvGraphicFramePr"))
    anchor.append(deepcopy(cadre) if cadre is not None else OxmlElement("wp:cNvGraphicFramePr"))
    graphic = inline.find(qn("a:graphic"))
    if graphic is None:
        return False
    anchor.append(deepcopy(graphic))
    drawing.replace(inline, anchor)
    return True


def _longueur_mm(valeur: str | None, reference_mm: float) -> float | None:
    """Longueur CSS en millimètres (``12pt``, ``40%``, ``2cm``, ``96px``…)."""
    if not valeur:
        return None
    brut = str(valeur).strip().lower()
    m = re.fullmatch(r"(-?\d+(?:[.,]\d+)?)\s*(mm|cm|in|pt|px|%)?", brut)
    if not m:
        return None
    nombre = float(m.group(1).replace(",", "."))
    unite = m.group(2) or "px"
    if unite == "mm":
        return nombre
    if unite == "cm":
        return nombre * 10.0
    if unite == "in":
        return nombre * 25.4
    if unite == "pt":
        return nombre * 25.4 / 72.0
    if unite == "%":
        return reference_mm * nombre / 100.0
    return nombre * 25.4 / 96.0


def _composer_fond_page(
    donnees: bytes,
    couleur: str | None,
    largeur_mm: float,
    hauteur_mm: float,
) -> bytes:
    """Bitmap plein cadre : couleur de fond sous l'image de couverture."""
    from PIL import Image as _Image

    try:
        largeur_px = max(1, int(round(largeur_mm / 25.4 * 110)))
        hauteur_px = max(1, int(round(hauteur_mm / 25.4 * 110)))
        teinte = (255, 255, 255, 0)
        hexa = (couleur or "").lstrip("#")
        if len(hexa) == 6:
            teinte = tuple(  # type: ignore[assignment]
                int(hexa[i : i + 2], 16) for i in (0, 2, 4)
            ) + (255,)
        base = _Image.new("RGBA", (largeur_px, hauteur_px), teinte)
        with _Image.open(io.BytesIO(donnees)) as source:
            image = source.convert("RGBA").resize((largeur_px, hauteur_px))
        base.paste(image, (0, 0), image)
        sortie = io.BytesIO()
        base.convert("RGB").save(sortie, format="PNG")
        return sortie.getvalue()
    except Exception:  # noqa: BLE001 - image illisible : l'original reste utilisable
        return donnees


def _definir_police(rpr, nom: str) -> None:
    rfonts = rpr.get_or_add_rFonts()
    for attribut in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        rfonts.attrib.pop(qn(attribut), None)
    for attribut in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rfonts.set(qn(attribut), nom)


def _bordure_paragraphe(ppr, cote: str, couleur: str, taille: int = 6, espace: int = 1) -> None:
    pbdr = ppr.find(qn("w:pBdr"))
    if pbdr is None:
        pbdr = _placer(ppr, OxmlElement("w:pBdr"), ORDRE_PPR)
    ancien = pbdr.find(qn(f"w:{cote}"))
    if ancien is not None:
        pbdr.remove(ancien)
    e = OxmlElement(f"w:{cote}")
    e.set(qn("w:val"), "single")
    e.set(qn("w:sz"), str(taille))
    e.set(qn("w:space"), str(espace))
    e.set(qn("w:color"), couleur.lstrip("#"))
    pbdr.append(e)


def _champ(paragraphe, instruction: str, texte_defaut: str = ""):
    """Ajoute un champ Word (PAGE, NUMPAGES, TOC...) et retourne le run du texte affiché."""
    def fld(type_):
        run = paragraphe.add_run()
        e = OxmlElement("w:fldChar")
        e.set(qn("w:fldCharType"), type_)
        run._r.append(e)

    fld("begin")
    run = paragraphe.add_run()
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" {instruction} "
    run._r.append(instr)
    fld("separate")
    affiche = paragraphe.add_run(texte_defaut)
    fld("end")
    return affiche


def _colspan(cellule: Tag) -> int:
    try:
        return max(1, int(str(cellule.get("colspan") or 1)))
    except ValueError:
        return 1


def _classes(el: Tag) -> list[str]:
    """Classes CSS d'un élément (BeautifulSoup renvoie une liste, ou une chaîne)."""
    valeur: Any = el.get("class") or []
    if isinstance(valeur, str):
        return valeur.split()
    return [str(classe) for classe in valeur]


def _carte_kpi(el: Tag) -> tuple[Tag | None, Tag | None]:
    """Une carte de chiffre clé HTML : ``.valeur`` (ou ``.kpi-value``) + libellé."""
    valeur = el.find(class_="valeur") or el.find(class_="kpi-value")
    libelle = el.find(class_="libelle") or el.find(class_="kpi-label")
    return valeur, libelle


def _cartes_kpi_div(el: Tag) -> list[Tag]:
    """Cartes ``div.kpi`` d'un conteneur (``.kpi-ligne``) → rangée de cartes native."""
    return [
        enfant
        for enfant in el.find_all("div", recursive=False)
        if "kpi" in _classes(enfant) and _carte_kpi(enfant)[0] is not None
    ]


def _nettoyer_cellule(cell) -> None:
    """Supprime le paragraphe vide initial d'une cellule (une cellule finit par un paragraphe)."""
    tc = cell._tc
    blocs: list[Any] = [e for e in tc if e.tag in (qn("w:p"), qn("w:tbl"))]
    if len(blocs) > 1 and blocs[0].tag == qn("w:p") and blocs[0].find(qn("w:r")) is None:
        tc.remove(blocs[0])
        blocs = blocs[1:]
    if blocs and blocs[-1].tag == qn("w:tbl"):
        tc.append(OxmlElement("w:p"))


# --------------------------------------------------------------------------- styles & page
def _configurer_styles(doc, t: Theme) -> None:
    styles = doc.styles
    police_texte = t.police_texte or POLICE
    police_titres = t.police_titres or police_texte
    normal = styles["Normal"]
    _definir_police(normal.element.get_or_add_rPr(), police_texte)
    normal.font.size = Pt(10.5)
    normal.font.color.rgb = _rgb(t.texte or TEXTE)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.15

    for nom, taille, couleur, avant, apres in (
        ("Heading 1", 20, t.primary, 18, 8),
        ("Heading 2", 14, t.primary, 14, 4),
        ("Heading 3", 11.5, t.accent, 10, 3),
    ):
        style = styles[nom]
        _definir_police(style.element.get_or_add_rPr(), police_titres)
        style.font.size = Pt(taille)
        style.font.bold = True
        style.font.italic = False
        style.font.color.rgb = _rgb(couleur)
        style.paragraph_format.space_before = Pt(avant)
        style.paragraph_format.space_after = Pt(apres)
        style.paragraph_format.keep_with_next = True
    _bordure_paragraphe(styles["Heading 1"].element.get_or_add_pPr(), "bottom", t.accent, 12, 4)

    lead = styles.add_style("Lead", WD_STYLE_TYPE.PARAGRAPH)
    lead.base_style = normal
    lead.font.size = Pt(12)
    lead.font.color.rgb = _rgb(MUTED)
    lead.paragraph_format.space_after = Pt(10)

    legende = styles.add_style("Legende", WD_STYLE_TYPE.PARAGRAPH)
    legende.base_style = normal
    legende.font.size = Pt(8.5)
    legende.font.italic = True
    legende.font.color.rgb = _rgb(MUTED)
    legende.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    legende.paragraph_format.space_after = Pt(8)

    for nom in (
        "List Bullet",
        "List Number",
        "List Bullet 2",
        "List Number 2",
        "List Bullet 3",
        "List Number 3",
    ):
        try:
            styles[nom].paragraph_format.space_after = Pt(3)
        except KeyError:
            pass


def _configurer_page(
    doc,
    titre: str,
    paysage: bool,
    avec_couverture: bool,
    t: Theme | None = None,
    marges_mm: dict[str, float] | None = None,
) -> None:
    section = doc.sections[0]
    section.page_width, section.page_height = (Mm(297), Mm(210)) if paysage else (Mm(210), Mm(297))
    section.orientation = WD_ORIENT.LANDSCAPE if paysage else WD_ORIENT.PORTRAIT
    marges = marges_mm or {"top": 24.0, "bottom": 20.0, "left": 18.0, "right": 18.0}
    section.top_margin = Mm(marges.get("top", 24))
    section.bottom_margin = Mm(marges.get("bottom", 20))
    section.left_margin = Mm(marges.get("left", 18))
    section.right_margin = Mm(marges.get("right", 18))
    section.header_distance = section.footer_distance = Mm(10)
    section.different_first_page_header_footer = avec_couverture

    police = (t.police_texte if t is not None else "") or POLICE
    entete = section.header.paragraphs[0]
    run = entete.add_run(titre)
    run.font.size = Pt(8)
    run.font.name = police
    run.font.color.rgb = _rgb(MUTED)
    _bordure_paragraphe(entete._p.get_or_add_pPr(), "bottom", BORDURE, 4, 4)

    pied = section.footer.paragraphs[0]
    pied.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    _champ(pied, "PAGE", "1")
    pied.add_run(" / ")
    _champ(pied, "NUMPAGES", "1")
    for r in pied.runs:
        r.font.size = Pt(8)
        r.font.name = police
        r.font.color.rgb = _rgb(MUTED)


def _activer_maj_champs(doc) -> None:
    """Demande à Word de mettre à jour les champs (sommaire) à l'ouverture."""
    settings = doc.settings.element
    if settings.find(qn("w:updateFields")) is not None:
        return
    element = OxmlElement("w:updateFields")
    element.set(qn("w:val"), "true")
    for i, enfant in enumerate(settings):
        if isinstance(enfant.tag, str) and enfant.tag.split("}")[-1] in SUIVANTS_UPDATEFIELDS:
            settings.insert(i, element)
            return
    settings.append(element)


def _metadonnees(doc, titre: str, auteur: str) -> None:
    maintenant = datetime.datetime.now(datetime.UTC).replace(microsecond=0)
    cp = doc.core_properties
    cp.title = titre
    cp.author = auteur or ""
    cp.last_modified_by = auteur or ""
    cp.created = maintenant
    cp.modified = maintenant
    cp.revision = 1
    cp.comments = ""
    cp.subject = ""
    cp.keywords = ""
    cp.category = ""


def _taille_declaree(el: Tag) -> tuple[float, float] | None:
    """``width``/``height`` d'une balise en pixels logiques, si exploitables.

    Une image née d'un SVG porte sa taille logique ici (voir
    ``html_builder.convertir_svg_en_png``) : c'est elle qui dit la place que le
    schéma doit occuper, et non les pixels du PNG embarqué (rendu au double pour
    la netteté à l'impression).
    """

    largeur, hauteur = dimension_px(el.get("width")), dimension_px(el.get("height"))
    if largeur is None or hauteur is None:
        return None
    return largeur, hauteur


# ---------------------------------------------------------- conversion HTML -> Word
class _Rendu:
    def __init__(
        self,
        doc,
        theme: Theme,
        base_dir: Path,
        largeur_utile_mm: float,
        hauteur_couverture_mm: float,
        hauteur_utile_mm: float,
        resolveur: ResolveurCSS | None = None,
        largeur_page_mm: float = 210.0,
        hauteur_page_mm: float = 297.0,
    ):
        self.doc = doc
        self.t = theme
        self.base_dir = base_dir
        self.largeur_utile_mm = largeur_utile_mm
        self.hauteur_couverture_mm = hauteur_couverture_mm
        self.hauteur_utile_mm = hauteur_utile_mm
        self.resolveur = resolveur
        self.a_sommaire = False
        self.largeur_page_mm = largeur_page_mm
        self.hauteur_page_mm = hauteur_page_mm

    # ---- utilitaires
    def _style(self, nom: str):
        try:
            return self.doc.styles[nom]
        except KeyError:
            return None

    def _st(self, el: Tag | None) -> dict[str, Any]:
        """Style CSS résolu de l'élément (dict vide sans CSS agent)."""
        if el is None or self.resolveur is None:
            return {}
        return self.resolveur.style(el)

    def _explicite(self, el: Tag | None, propriete: str) -> bool:
        st = self._st(el)
        return bool(self.resolveur is not None and st and self.resolveur.explicite(st, propriete))

    def _declaration(self, el: Tag | None, *noms: str) -> str:
        """Dernière déclaration CSS résolue (règle ou style=) pour un nom.

        Sert aux propriétés que Word ne connaît pas via ``compute_style`` :
        ``float``, ``position``, ``top``, ``left``, ``z-index``, ``width``.
        """
        st = self._st(el)
        declarations = st.get("_declarations") or {}
        for nom in noms:
            valeur = declarations.get(nom)
            if valeur not in (None, ""):
                return str(valeur).strip()
        return ""

    def _fond_explicite(self, el: Tag | None) -> str | None:
        st = self._st(el)
        if not st or self.resolveur is None:
            return None
        if not self.resolveur.explicite(st, "background-color"):
            return None
        couleur = st.get("background-color")
        return f"#{str(couleur).lstrip('#')}" if couleur else None

    def _fmt_css(self, el: Tag | None, fmt: dict | None = None) -> dict:
        """Fusionne le CSS explicitement écrit pour ``el`` dans le format de run."""
        f = dict(fmt or {})
        st = self._st(el)
        if not st or self.resolveur is None or el is None:
            return f
        r = self.resolveur
        if r.explicite(st, "color") and st.get("color"):
            f["couleur"] = f"#{str(st['color']).lstrip('#')}"
        if r.explicite(st, "font-size") and st.get("font-size-pt"):
            try:
                f["taille"] = max(6.0, min(96.0, float(st["font-size-pt"])))
            except (TypeError, ValueError):
                pass
        if r.explicite(st, "font-family") and st.get("font-family"):
            police = normaliser_famille_police(str(st["font-family"]))
            if police:
                f["police"] = police
        if r.explicite(st, "font-weight"):
            f["bold"] = bool(st.get("bold"))
        if r.explicite(st, "font-style"):
            f["italic"] = bool(st.get("italic"))
        if r.explicite(st, "text-decoration"):
            f["underline"] = bool(st.get("underline"))
        return f

    def _appliquer_css_paragraphe(self, p, el: Tag | None) -> None:
        """Traduit le CSS du bloc (alignement, marges, fond, bordures) en Word."""
        st = self._st(el)
        if not st or self.resolveur is None:
            return
        r = self.resolveur
        pf = p.paragraph_format
        if r.explicite(st, "text-align"):
            alignement = _ALIGN_DOCX.get(str(st.get("text-align") or "").lower())
            if alignement is not None:
                p.alignment = alignement
        if r.explicite(st, "margin") or r.explicite(st, "padding"):
            mt, mr, mb, ml = st.get("margin") or (0, 0, 0, 0)
            pt_, pr_, pb_, pl_ = st.get("padding") or (0, 0, 0, 0)
            if mt or pt_:
                pf.space_before = Pt(max(0.0, mt + pt_))
            if mb or pb_:
                pf.space_after = Pt(max(0.0, mb + pb_))
            if ml or pl_:
                pf.left_indent = Pt(max(0.0, ml + pl_))
            if mr or pr_:
                pf.right_indent = Pt(max(0.0, mr + pr_))
        if r.explicite(st, "line-height") and st.get("line-height"):
            brut = str(st["line-height"]).strip().lower()
            try:
                if brut.endswith("pt"):
                    pf.line_spacing = Pt(float(brut[:-2]))
                elif brut.endswith("%"):
                    pf.line_spacing = float(brut[:-1]) / 100.0
                else:
                    pf.line_spacing = float(brut)
            except (TypeError, ValueError):
                pass
        fond = self._fond_explicite(el)
        ppr = p._p.get_or_add_pPr()
        if fond:
            _placer(ppr, _ombrage(fond), ORDRE_PPR)
        if r.explicite(st, "border"):
            for cote, bordure in (st.get("border") or {}).items():
                if not bordure or cote not in ("top", "bottom", "left", "right"):
                    continue
                try:
                    largeur = float(bordure.get("width_pt") or 0)
                except (TypeError, ValueError):
                    largeur = 0.0
                couleur = bordure.get("color")
                if largeur > 0 and couleur:
                    _bordure_paragraphe(
                        ppr,
                        cote,
                        f"#{str(couleur).lstrip('#')}",
                        max(2, min(48, int(round(largeur * 8)))),
                        2,
                    )

    def _espace(self, cont) -> None:
        p = cont.add_paragraph()
        pf = p.paragraph_format
        pf.space_before = Pt(0)
        pf.space_after = Pt(0)
        pf.line_spacing = Pt(6)

    @staticmethod
    def _rogner(p) -> None:
        if p.runs and p.runs[-1].text.endswith(" "):
            p.runs[-1].text = p.runs[-1].text.rstrip()

    def _style_cellule(self, cell, fond=None, bordures=None, marges=None) -> None:
        tcpr = cell._tc.get_or_add_tcPr()
        if bordures is not None:
            _placer(tcpr, _bordures("w:tcBorders", bordures), ORDRE_TCPR)
        if fond:
            _placer(tcpr, _ombrage(fond), ORDRE_TCPR)
        if marges:
            _placer(tcpr, _marges("w:tcMar", *marges), ORDRE_TCPR)

    def _preparer_table(
        self,
        table,
        bordures: dict,
        marges=(60, 100, 60, 100),
        espacement: int | None = None,
    ):
        tblpr = table._tbl.tblPr
        largeur = OxmlElement("w:tblW")
        largeur.set(qn("w:w"), "5000")
        largeur.set(qn("w:type"), "pct")
        _placer(tblpr, largeur, ORDRE_TBLPR)
        if espacement:
            e = OxmlElement("w:tblCellSpacing")
            e.set(qn("w:w"), str(espacement))
            e.set(qn("w:type"), "dxa")
            _placer(tblpr, e, ORDRE_TBLPR)
        _placer(tblpr, _bordures("w:tblBorders", bordures), ORDRE_TBLPR)
        _placer(tblpr, _marges("w:tblCellMar", *marges), ORDRE_TBLPR)
        table.alignment = WD_TABLE_ALIGNMENT.CENTER

    def _remplir(self, cell, element: Tag) -> None:
        self.blocs(cell, element.contents)
        _nettoyer_cellule(cell)

    def _paragraphe(self, cont, noeuds, style=None, fmt=None, el: Tag | None = None):
        p = cont.add_paragraph(style=style)
        if el is not None:
            fmt = self._fmt_css(el, fmt)
            self._appliquer_css_paragraphe(p, el)
        self.inline(p, noeuds, fmt)
        self._rogner(p)
        return p

    # ---- niveau bloc
    def blocs(self, cont, noeuds, niveau_liste: int = 0) -> None:
        tampon: list = []

        def vider():
            a_contenu = any(
                (isinstance(n, NavigableString) and n.strip()) or isinstance(n, Tag)
                for n in tampon
            )
            if a_contenu:
                self._paragraphe(cont, list(tampon))
            tampon.clear()

        for n in noeuds:
            if isinstance(n, Comment):
                continue
            if isinstance(n, NavigableString):
                tampon.append(n)
            elif isinstance(n, Tag):
                if n.name in INLINE and n.name != "img":
                    tampon.append(n)
                else:
                    vider()
                    self.bloc(cont, n, niveau_liste)
        vider()

    def bloc(self, cont, el: Tag, niveau_liste: int = 0) -> None:
        nom = el.name
        classes = _classes(el)
        if nom in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self._paragraphe(cont, el.contents, style=f"Heading {min(int(nom[1]), 3)}", el=el)
        elif nom == "p":
            self._paragraphe(cont, el.contents, style="Lead" if "lead" in classes else None, el=el)
        elif nom in ("ul", "ol"):
            self.liste(cont, el, nom == "ol", niveau_liste)
        elif nom == "table":
            if "kpi" in classes:
                self.kpi(cont, el)
            elif "layout" in classes:
                self.layout(cont, el)
            else:
                self.tableau(cont, el)
        elif "page-break" in classes:
            cont.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
        elif "callout" in classes or nom == "blockquote":
            self.callout(cont, el)
        elif nom == "nav" and "toc" in classes:
            self.sommaire(cont, el)
        elif nom == "section" and "cover" in classes:
            self.couverture(cont, el)
        elif "signature" in classes:
            self.signature(cont, el)
        elif nom == "figure":
            self.figure(cont, el)
        elif nom == "img":
            self.image(cont, el)
        elif nom == "hr":
            p = cont.add_paragraph()
            _bordure_paragraphe(p._p.get_or_add_pPr(), "bottom", BORDURE, 6)
        elif nom == "pre":
            p = cont.add_paragraph()
            for i, ligne in enumerate(el.get_text().split("\n")):
                if i:
                    p.add_run().add_break()
                run = p.add_run(ligne)
                _definir_police(run._r.get_or_add_rPr(), "Consolas")
                run.font.size = Pt(9)
        elif nom == "div" and (
            ("kpi" in classes and _carte_kpi(el)[0] is not None)
            or bool(_cartes_kpi_div(el))
        ):
            # Cartes de chiffres clés (div.kpi avec .valeur/.libelle) : rangée
            # native de cartes au lieu d'un paragraphe qui collait tout.
            self.kpi_cartes(cont, el)
        else:  # div, section, article, header, footer, main...
            fond = self._fond_explicite(el)
            if fond:
                table = cont.add_table(rows=1, cols=1)
                self._preparer_table(table, SANS_BORDURE, marges=(80, 140, 80, 140))
                cellule = table.cell(0, 0)
                self._style_cellule(cellule, fond=fond)
                self._remplir(cellule, el)
                self._espace(cont)
            else:
                self.blocs(cont, el.contents, niveau_liste)

    # ---- niveau texte
    def inline(self, p, noeuds, fmt: dict | None = None) -> None:
        fmt = fmt or {}
        for n in noeuds:
            if isinstance(n, Comment):
                continue
            if isinstance(n, NavigableString):
                texte = re.sub(r"\s+", " ", str(n))
                if not p.text or p.text.endswith((" ", "\n")):
                    texte = texte.lstrip()
                if texte:
                    self._appliquer(p.add_run(texte), fmt)
                continue
            if not isinstance(n, Tag):
                continue
            nom = n.name
            classes = _classes(n)
            f = self._fmt_css(n, fmt)
            if nom == "br":
                p.add_run().add_break()
                continue
            if nom == "img":
                self._image_dans(p, n)
                continue
            if nom == "span" and "badge" in classes:
                run = p.add_run(f" {n.get_text(' ', strip=True)} ")
                run.bold = True
                run.font.size = Pt(8)
                run.font.color.rgb = _rgb(BLANC)
                run._r.get_or_add_rPr().append(_ombrage(self.t.accent))
                continue
            if nom in ("p", "div", "li") and p.text.strip():
                p.add_run().add_break()
            if nom in ("strong", "b"):
                f["bold"] = True
                f.setdefault("couleur", self.t.primary)
            elif nom in ("em", "i"):
                f["italic"] = True
            elif nom == "u":
                f["underline"] = True
            elif nom == "a":
                f.setdefault("couleur", self.t.accent)
            elif nom == "code":
                f["police"] = "Consolas"
            elif nom == "sup":
                f["exposant"] = True
            elif nom == "sub":
                f["indice"] = True
            elif nom == "small":
                f["taille"] = 8.5
            self.inline(p, n.contents, f)

    @staticmethod
    def _appliquer(run, f: dict) -> None:
        if f.get("bold"):
            run.bold = True
        if f.get("italic"):
            run.italic = True
        if f.get("underline"):
            run.underline = True
        if f.get("couleur"):
            run.font.color.rgb = _rgb(f["couleur"])
        if f.get("taille"):
            run.font.size = Pt(f["taille"])
        if f.get("police"):
            _definir_police(run._r.get_or_add_rPr(), f["police"])
        if f.get("exposant"):
            run.font.superscript = True
        if f.get("indice"):
            run.font.subscript = True

    # ---- listes
    def _nouvelle_numerotation(self, style):
        """Crée une nouvelle instance de numérotation pour que chaque <ol> recommence à 1."""
        try:
            numbering = self.doc.part.numbering_part.element
            num_id = style.element.pPr.numPr.numId.val
            abstract_id = numbering.num_having_numId(num_id).abstractNumId.val
            nouveau = numbering.add_num(abstract_id)
            nouveau.add_lvlOverride(ilvl=0).add_startOverride(1)
            return nouveau.numId
        except Exception:  # noqa: BLE001 - modèle sans numérotation : on garde le style seul
            return None

    def liste(self, cont, el: Tag, ordonnee: bool, niveau: int) -> None:
        base = "List Number" if ordonnee else "List Bullet"
        choisi = base if niveau == 0 else f"{base} {min(niveau + 1, 3)}"
        style = self._style(choisi) or self._style(base)
        num_id = (
            self._nouvelle_numerotation(style)
            if ordonnee and niveau == 0 and style is not None
            else None
        )
        for li in el.find_all("li", recursive=False):
            contenu = [
                c
                for c in li.contents
                if not (isinstance(c, Tag) and c.name in ("ul", "ol"))
            ]
            p = self._paragraphe(cont, contenu, style=style, el=li)
            if num_id is not None:
                numpr = p._p.get_or_add_pPr().get_or_add_numPr()
                numpr.get_or_add_ilvl().val = 0
                numpr.get_or_add_numId().val = num_id
            for sous in li.find_all(["ul", "ol"], recursive=False):
                self.liste(cont, sous, sous.name == "ol", niveau + 1)

    # ---- tableaux
    def tableau(self, cont, el: Tag) -> None:
        lignes: list[tuple[str, list[Any]]] = []
        for tr in el.find_all("tr"):
            if tr.find_parent("table") is not el:
                continue
            cellules_ligne: list[Any] = list(
                tr.find_all(["td", "th"], recursive=False)
            )
            if not cellules_ligne:
                continue
            nom_parent = tr.parent.name if tr.parent is not None else ""
            section = nom_parent if nom_parent in ("thead", "tfoot") else "tbody"
            if (
                section == "tbody"
                and not lignes
                and el.find("thead") is None
                and all(c.name == "th" for c in cellules_ligne)
            ):
                section = "thead"
            lignes.append((section, cellules_ligne))
        if not lignes:
            return
        lignes = [item for item in lignes if item[0] != "tfoot"] + [
            item for item in lignes if item[0] == "tfoot"
        ]
        ncols = max(sum(_colspan(c) for c in cs) for _, cs in lignes)

        table = cont.add_table(rows=len(lignes), cols=ncols)
        self._preparer_table(table, {
            "top": None, "left": None, "right": None, "insideV": None,
            "bottom": (8, self.t.primary), "insideH": (4, BORDURE),
        })
        index_corps = 0
        for i, (section, cellules) in enumerate(lignes):
            trpr = table.rows[i]._tr.get_or_add_trPr()
            trpr.append(OxmlElement("w:cantSplit"))
            fond = None
            if section == "thead":
                trpr.append(OxmlElement("w:tblHeader"))  # en-tête répété sur chaque page
                fond = self.t.primary
            elif section == "tbody":
                fond = self.t.soft if index_corps % 2 == 1 else None
                index_corps += 1
            j = 0
            for c in cellules:
                if j >= ncols:
                    break
                span = min(_colspan(c), ncols - j)
                cell = table.cell(i, j)
                if span > 1:
                    cell = cell.merge(table.cell(i, j + span - 1))
                bordures_ligne = (
                    {"top": (12, self.t.primary)} if section == "tfoot" else None
                )
                self._style_cellule(cell, fond=fond, bordures=bordures_ligne)
                fond_css = self._fond_explicite(c)
                if fond_css:
                    self._style_cellule(cell, fond=fond_css)
                self._remplir(cell, c)
                droite = "num" in _classes(c)
                couleur_css = self._fmt_css(c, {}).get("couleur")
                for p in cell.paragraphs:
                    p.paragraph_format.space_after = Pt(0)
                    if droite and not self._explicite(c, "text-align"):
                        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                    for r in p.runs:
                        if section == "thead":
                            r.bold = True
                            if not couleur_css:
                                r.font.color.rgb = _rgb(BLANC)
                        elif section == "tfoot" and not self._explicite(c, "font-weight"):
                            r.bold = True
                j += span
        self._espace(cont)

    def kpi(self, cont, el: Tag) -> None:
        lignes = [tr for tr in el.find_all("tr") if tr.find_parent("table") is el]
        lignes = [tr for tr in lignes if tr.find_all(["td", "th"], recursive=False)]
        if not lignes:
            return
        ncols = max(len(tr.find_all(["td", "th"], recursive=False)) for tr in lignes)
        table = cont.add_table(rows=len(lignes), cols=ncols)
        self._preparer_table(table, SANS_BORDURE, marges=(0, 0, 0, 0), espacement=0)
        for i, tr in enumerate(lignes):
            for j, td in enumerate(tr.find_all(["td", "th"], recursive=False)):
                cell = table.cell(i, j)
                # Bandeau de chiffres : ni fond, ni carte — un filet au-dessus
                # du groupe et un filet vertical entre les chiffres.
                self._style_cellule(
                    cell,
                    bordures={
                        "top": (16, self.t.primary),
                        "left": (6, BORDURE) if j else None,
                        "bottom": None,
                        "right": None,
                    },
                    marges=(140, 200, 140, 200) if j else (140, 0, 140, 200),
                )
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP
                fond_css = self._fond_explicite(td)
                if fond_css:
                    self._style_cellule(cell, fond=fond_css)
                valeur = td.find(class_="kpi-value")
                label = td.find(class_="kpi-label") if valeur is not None else None
                cible_valeur = valeur or td
                fmt_valeur = self._fmt_css(cible_valeur, {})
                p = cell.paragraphs[0]
                alignement = _ALIGN_DOCX.get(str(self._st(td).get("text-align") or "").lower())
                p.alignment = alignement or WD_ALIGN_PARAGRAPH.LEFT
                p.paragraph_format.space_after = Pt(2)
                run = p.add_run(cible_valeur.get_text(" ", strip=True))
                run.bold = True
                run.font.size = Pt(fmt_valeur.get("taille") or 20)
                run.font.color.rgb = _rgb(fmt_valeur.get("couleur") or self.t.primary)
                if fmt_valeur.get("police"):
                    _definir_police(run._r.get_or_add_rPr(), fmt_valeur["police"])
                if label is not None:
                    fmt_label = self._fmt_css(label, {})
                    p2 = cell.add_paragraph()
                    p2.alignment = alignement or WD_ALIGN_PARAGRAPH.LEFT
                    p2.paragraph_format.space_after = Pt(0)
                    r2 = p2.add_run(label.get_text(" ", strip=True).upper())
                    r2.font.size = Pt(fmt_label.get("taille") or 8)
                    r2.font.color.rgb = _rgb(fmt_label.get("couleur") or MUTED)
                    if fmt_label.get("police"):
                        _definir_police(r2._r.get_or_add_rPr(), fmt_label["police"])
        self._espace(cont)

    def kpi_cartes(self, cont, el: Tag) -> None:
        """Cartes ``div.kpi`` (`.valeur` + `.libelle`) → table native 1 × N."""
        cartes = (
            [el] if "kpi" in _classes(el) and _carte_kpi(el)[0] is not None
            else _cartes_kpi_div(el)
        )
        if not cartes:
            return
        table = cont.add_table(rows=1, cols=len(cartes))
        self._preparer_table(table, SANS_BORDURE, marges=(0, 0, 0, 0), espacement=120)
        for j, carte in enumerate(cartes):
            cell = table.cell(0, j)
            fond = self._fond_explicite(carte) or self.t.callout
            bord = self.t.primary
            bordures_css = (
                self._st(carte).get("border") if self._explicite(carte, "border") else None
            )
            if bordures_css:
                for cote in ("top", "left", "right", "bottom"):
                    bordure = bordures_css.get(cote)
                    if bordure and bordure.get("color"):
                        bord = f"#{str(bordure['color']).lstrip('#')}"
                        break
            self._style_cellule(
                cell,
                fond=fond,
                bordures={
                    "top": (24, bord),
                    "left": (4, self.t.primary),
                    "bottom": (4, BORDURE),
                    "right": (4, BORDURE),
                },
                marges=(120, 140, 120, 140),
            )
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            valeur, libelle = _carte_kpi(carte)
            alignement = _ALIGN_DOCX.get(
                str(self._st(carte).get("text-align") or "").lower()
            ) or WD_ALIGN_PARAGRAPH.CENTER
            if valeur is not None:
                fmt = self._fmt_css(
                    valeur, {"taille": 22, "couleur": self.t.primary, "bold": True}
                )
                p = cell.paragraphs[0]
                p.alignment = alignement
                p.paragraph_format.space_after = Pt(2)
                run = p.add_run(valeur.get_text(" ", strip=True))
                self._appliquer(run, {**fmt, "bold": True})
            if libelle is not None:
                fmt_l = self._fmt_css(libelle, {"taille": 9, "couleur": MUTED})
                p2 = cell.add_paragraph()
                p2.alignment = alignement
                p2.paragraph_format.space_after = Pt(0)
                r2 = p2.add_run(libelle.get_text(" ", strip=True))
                self._appliquer(r2, fmt_l)
        self._espace(cont)

    def layout(self, cont, el: Tag) -> None:
        lignes = [tr for tr in el.find_all("tr") if tr.find_parent("table") is el]
        lignes = [tr for tr in lignes if tr.find_all(["td", "th"], recursive=False)]
        if not lignes:
            return
        ncols = max(len(tr.find_all(["td", "th"], recursive=False)) for tr in lignes)
        table = cont.add_table(rows=len(lignes), cols=ncols)
        self._preparer_table(table, SANS_BORDURE, marges=(0, 0, 0, 160))
        for i, tr in enumerate(lignes):
            for j, td in enumerate(tr.find_all(["td", "th"], recursive=False)):
                cell = table.cell(i, j)
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP
                self._remplir(cell, td)
        self._espace(cont)

    # ---- composants
    def callout(self, cont, el: Tag) -> None:
        classes = _classes(el)
        bord, fond = next((CALLOUT_VARIANTES[v] for v in CALLOUT_VARIANTES if v in classes),
                          (self.t.accent, self.t.callout))
        fond_css = self._fond_explicite(el)
        if fond_css:
            fond = fond_css
        bordures_css = self._st(el).get("border") if self._explicite(el, "border") else None
        if bordures_css:
            for cote in ("left", "right", "top", "bottom"):
                bordure = bordures_css.get(cote)
                if bordure and bordure.get("color"):
                    bord = f"#{str(bordure['color']).lstrip('#')}"
                    break
        table = cont.add_table(rows=1, cols=1)
        self._preparer_table(table, SANS_BORDURE, marges=(100, 160, 100, 160))
        cell = table.cell(0, 0)
        self._style_cellule(
            cell,
            fond=fond,
            bordures={"top": None, "left": (24, bord), "bottom": None, "right": None},
        )
        self._remplir(cell, el)
        paragraphes = cell.paragraphs
        for k, p in enumerate(paragraphes):
            p.paragraph_format.space_after = Pt(0 if k == len(paragraphes) - 1 else 4)
        self._espace(cont)

    def couverture(self, cont, el: Tag) -> None:
        table = cont.add_table(rows=1, cols=1)
        self._preparer_table(table, SANS_BORDURE, marges=(0, 0, 0, 0))
        ligne = table.rows[0]
        ligne.height = Mm(self.hauteur_couverture_mm)
        ligne.height_rule = WD_ROW_HEIGHT_RULE.EXACTLY
        cell = table.cell(0, 0)
        st = self._st(el)
        # Aucune couleur de fond par défaut : la couverture reste neutre tant
        # que l'agent n'écrit pas ``.cover { background-color: … }``.
        fond = self._fond_explicite(el)
        # Image de fond (``.cover { background-image }``, ``data-bg-image-html``) :
        # une cellule teintée la masquait dans Word — l'image du PDF était
        # invisible, cachée derrière le « conteneur » qui porte le titre. Ici
        # la couleur est composée SOUS l'image, l'image est ancrée plein cadre
        # derrière le texte, et la cellule reste transparente.
        image_fond = st.get("background-image") if st else ""
        donnees_fond = self._source_image(str(image_fond)) if image_fond else None
        if donnees_fond is not None:
            donnees_fond = _composer_fond_page(
                donnees_fond, fond, self.largeur_page_mm, self.hauteur_page_mm
            )
            fond = None
        self._style_cellule(cell, fond=fond, marges=(0, 800, 0, 800))
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP
        couleur_texte = self.t.texte or TEXTE
        if (
            self.resolveur is not None
            and st
            and self.resolveur.explicite(st, "color")
            and st.get("color")
        ):
            couleur_texte = f"#{str(st['color']).lstrip('#')}"
        blanc = {"couleur": couleur_texte}
        police_titres = self.t.police_titres or self.t.police_texte or POLICE
        police_texte = self.t.police_texte or POLICE

        label = el.find(class_="cover-label")
        titre = el.find(class_="cover-title") or el.find("h1")
        sous_titre = el.find(class_="cover-subtitle")
        meta = el.find(class_="cover-meta")
        connus = [x for x in (label, titre, sous_titre, meta) if x is not None]

        premier = cell.paragraphs[0]
        premier.paragraph_format.space_before = Mm(self.hauteur_couverture_mm * 0.22)
        premier.paragraph_format.space_after = Pt(10)
        if donnees_fond is not None:
            _ancre_image(
                premier,
                donnees_fond,
                self.largeur_page_mm,
                self.hauteur_page_mm,
            )
        if label is not None:
            # Casse conservée : l'aperçu PDF ne met pas le libellé en capitales.
            run = premier.add_run(label.get_text(" ", strip=True))
            run.bold = True
            run.font.size = Pt(9)
            run.font.color.rgb = _rgb(couleur_texte)
            fmt_label = self._fmt_css(
                label, {**blanc, "bold": True, "taille": 9, "police": police_titres}
            )
            run.bold = bool(fmt_label.get("bold", True))
            if fmt_label.get("taille"):
                run.font.size = Pt(fmt_label["taille"])
            if fmt_label.get("couleur"):
                run.font.color.rgb = _rgb(fmt_label["couleur"])
            if fmt_label.get("police"):
                _definir_police(run._r.get_or_add_rPr(), fmt_label["police"])
            # Alignement hérité de la couverture (``.cover { text-align: center }``)
            # ou écrit sur le libellé.
            self._appliquer_css_paragraphe(premier, label)
        if titre is not None:
            p = cell.add_paragraph()
            p.paragraph_format.space_after = Pt(12)
            p.paragraph_format.line_spacing = 1.0
            self._appliquer_css_paragraphe(p, titre)
            self.inline(
                p,
                titre.contents,
                self._fmt_css(
                    titre, {**blanc, "bold": True, "taille": 32, "police": police_titres}
                ),
            )
        if sous_titre is not None:
            p = cell.add_paragraph()
            self._appliquer_css_paragraphe(p, sous_titre)
            self.inline(
                p,
                sous_titre.contents,
                self._fmt_css(sous_titre, {**blanc, "taille": 14, "police": police_texte}),
            )
        for autre in el.find_all(recursive=False):
            if autre not in connus:
                p = cell.add_paragraph()
                self._appliquer_css_paragraphe(p, autre)
                self.inline(
                    p,
                    autre.contents,
                    self._fmt_css(autre, {**blanc, "police": police_texte}),
                )
        if meta is not None:
            p = cell.add_paragraph()
            p.paragraph_format.space_before = Mm(self.hauteur_couverture_mm * 0.30)
            _bordure_paragraphe(p._p.get_or_add_pPr(), "top", couleur_texte, 4, 6)
            self._appliquer_css_paragraphe(p, meta)
            self.inline(
                p,
                meta.contents,
                self._fmt_css(meta, {**blanc, "taille": 10, "police": police_texte}),
            )

    def sommaire(self, cont, el: Tag) -> None:
        titre = el.find(["h1", "h2", "h3"])
        p = cont.add_paragraph()
        p.paragraph_format.space_after = Pt(10)
        run = p.add_run(titre.get_text(" ", strip=True) if titre else "Sommaire")
        run.bold = True
        run.font.size = Pt(16)
        run.font.color.rgb = _rgb(self.t.primary)
        p2 = cont.add_paragraph()
        texte = _champ(p2, 'TOC \\o "1-2" \\h \\z \\u',
                       "Clic droit puis « Mettre à jour les champs » pour afficher le sommaire.")
        texte.italic = True
        texte.font.color.rgb = _rgb(MUTED)
        self.a_sommaire = True

    def signature(self, cont, el: Tag) -> None:
        avant = len(cont.paragraphs)
        self.blocs(cont, el.contents)
        nouveaux = cont.paragraphs[avant:]
        for k, p in enumerate(nouveaux):
            p.paragraph_format.left_indent = Mm(self.largeur_utile_mm * 0.55)
            if k == 0:
                p.paragraph_format.space_before = Pt(28)

    def figure(self, cont, el: Tag) -> None:
        for enfant in el.children:
            if not isinstance(enfant, Tag):
                continue
            if enfant.name == "img":
                self.image(cont, enfant)
            elif enfant.name == "figcaption":
                self._paragraphe(cont, enfant.contents, style="Legende", el=enfant)
            else:
                self.bloc(cont, enfant)

    # ---- images
    def _source_image(self, src: str):
        if not src:
            return None
        if src.startswith("data:image"):
            try:
                return base64.b64decode(src.split(",", 1)[1])
            except (IndexError, ValueError):
                return None
        if re.match(r"^https?://", src):
            return None
        chemin = Path(re.sub(r"^file:/*", "", src)) if src.startswith("file:") else Path(src)
        if not chemin.is_absolute():
            chemin = self.base_dir / chemin
        return chemin.read_bytes() if chemin.is_file() else None

    def _mesure_mm(self, el: Tag, donnees: bytes) -> tuple[float, float]:
        """Taille d'une image en millimètres, bornée à la page (ratio conservé).

        La **taille déclarée** par la balise (pixels logiques, convention CSS
        96 dpi) prime ; à défaut, la taille réelle du fichier à son dpi —
        comportement d'origine pour les images déposées par l'agent.

        La hauteur est bornée comme la largeur : un schéma vertical plus haut que
        la zone de texte n'a pas de mise en page possible dans Word.
        """
        with Image.open(io.BytesIO(donnees)) as image:
            largeur_px, hauteur_px = image.width, image.height
            dpi = float((image.info.get("dpi") or (96, 96))[0]) or 96.0
        ratio = hauteur_px / largeur_px
        # La largeur CSS (``width: 40%``, ``width: 60mm``…) prime sur l'attribut.
        css_largeur = _longueur_mm(self._declaration(el, "width"), self.largeur_utile_mm)
        declaree = _taille_declaree(el)
        if css_largeur is not None and css_largeur > 0:
            largeur_mm = css_largeur
            if declaree is not None and declaree[0] > 0:
                ratio = declaree[1] / declaree[0]
        elif declaree is not None:
            largeur_mm = declaree[0] / 96 * 25.4
            ratio = declaree[1] / declaree[0]
        else:
            largeur_mm = largeur_px / dpi * 25.4
        hauteur_mm = largeur_mm * ratio
        facteur = min(
            1.0,
            self.largeur_utile_mm / largeur_mm,
            self.hauteur_utile_mm / hauteur_mm,
        )
        return largeur_mm * facteur, hauteur_mm * facteur

    def _image_dans(self, p, el: Tag) -> bool:
        """Place une image selon son CSS : en ligne, flottante ou positionnée.

        - ``float: left|right`` → ancre ``wrapSquare`` (habillage carré) sur la
          marge correspondante : le texte enveloppe l'image ;
        - ``position: absolute|fixed`` → ancre devant le texte, ou derrière si
          ``z-index`` est négatif, placée par ``left``/``right``/``top``/
          ``bottom`` depuis le coin de la page ;
        - sinon → image en ligne dans le paragraphe (alignement du paragraphe).
        """
        donnees = self._source_image(str(el.get("src", "")))
        if donnees is None:
            run = p.add_run(f"Image non intégrée : {el.get('alt') or el.get('src', '')}")
            run.italic = True
            run.font.color.rgb = _rgb(MUTED)
            return False
        try:
            largeur_mm, hauteur_mm = self._mesure_mm(el, donnees)
        except Exception:  # noqa: BLE001 - format non supporté (SVG...)
            run = p.add_run(f"Image non intégrée (format non supporté) : {el.get('alt', '')}")
            run.italic = True
            run.font.color.rgb = _rgb(MUTED)
            return False
        libelle = str(el.get("alt") or "").strip()
        position = self._declaration(el, "position").lower()
        flottant = self._declaration(el, "float").lower()
        if position in ("absolute", "fixed"):
            if self._ancre_placee(el, p, donnees, largeur_mm, hauteur_mm, libelle):
                return True
        elif flottant in ("left", "right"):
            if _ancre_image(
                p,
                donnees,
                largeur_mm,
                hauteur_mm,
                behind=False,
                wrap="square",
                position_h="margin",
                position_v="paragraph",
                align_h="left" if flottant == "left" else "right",
                dist_mm=3.0,
            ):
                return True
        try:
            forme = p.add_run().add_picture(
                io.BytesIO(donnees), width=Mm(largeur_mm), height=Mm(hauteur_mm)
            )
            if libelle:
                # Le texte alternatif du HTML devient la **description de l'image
                # Word** : c'est ce qu'annonce un lecteur d'écran sur un DOCX.
                forme._inline.docPr.set("descr", libelle)
            return True
        except Exception:  # noqa: BLE001 - format non supporté (SVG...)
            run = p.add_run(f"Image non intégrée (format non supporté) : {el.get('alt', '')}")
            run.italic = True
            run.font.color.rgb = _rgb(MUTED)
            return False

    def _ancre_placee(
        self,
        el: Tag,
        p,
        donnees: bytes,
        largeur_mm: float,
        hauteur_mm: float,
        libelle: str,
    ) -> bool:
        """``position: absolute`` : ancre devant/derrière le texte, sur la page."""
        z_index = self._declaration(el, "z-index")
        derriere = bool(re.fullmatch(r"-\d+", z_index or ""))
        gauche = _longueur_mm(self._declaration(el, "left"), self.largeur_page_mm)
        droite = _longueur_mm(self._declaration(el, "right"), self.largeur_page_mm)
        haut = _longueur_mm(self._declaration(el, "top"), self.hauteur_page_mm)
        bas = _longueur_mm(self._declaration(el, "bottom"), self.hauteur_page_mm)
        x = gauche if gauche is not None else (
            self.largeur_page_mm - largeur_mm - droite if droite is not None else 0.0
        )
        y = haut if haut is not None else (
            self.hauteur_page_mm - hauteur_mm - bas if bas is not None else 0.0
        )
        if not _ancre_image(
            p,
            donnees,
            largeur_mm,
            hauteur_mm,
            x_mm=max(0.0, x),
            y_mm=max(0.0, y),
            behind=derriere,
            wrap="none",
            position_h="page",
            position_v="page",
        ):
            return False
        if libelle:
            for forme in p._p.iter(qn("wp:docPr")):
                forme.set("descr", libelle)
        return True

    def _alignement_image(self, el: Tag):
        """Alignement du paragraphe d'une image : CSS hérité, sinon centré.

        ``text-align`` du parent (ou d'un ancêtre) s'applique ; sinon
        ``display:block`` avec marges automatiques centre (ou pousse à droite
        avec ``margin-left:auto`` / ``margin-right:0``).
        """
        valeur = ""
        parent = el.parent if isinstance(el.parent, Tag) else None
        if parent is not None and self.resolveur is not None:
            st = self._st(parent)
            if st and self.resolveur.explicite(st, "text-align"):
                valeur = str(st.get("text-align") or "").lower()
        if not valeur:
            gauche = self._declaration(el, "margin-left")
            droite = self._declaration(el, "margin-right")
            raccourci = self._declaration(el, "margin")
            if raccourci:
                jetons = raccourci.split()
                if len(jetons) == 2:
                    gauche = gauche or jetons[1]
                    droite = droite or jetons[1]
                elif len(jetons) >= 3:
                    droite = droite or jetons[1]
                    if len(jetons) > 3:
                        gauche = gauche or jetons[3]
                    else:
                        gauche = gauche or jetons[1]
            auto_gauche = "auto" in (gauche or "")
            auto_droite = "auto" in (droite or "")
            if auto_gauche and auto_droite:
                valeur = "center"
            elif auto_gauche:
                valeur = "right"
            elif auto_droite:
                valeur = "left"
        return _ALIGN_DOCX.get(valeur, WD_ALIGN_PARAGRAPH.CENTER)

    def image(self, cont, el: Tag) -> None:
        p = cont.add_paragraph()
        p.alignment = self._alignement_image(el)
        self._image_dans(p, el)


# --------------------------------------------------------------------------- point d'entrée
def rendre_docx(
    document: DocumentPrepare,
    chemin: str | Path,
    *,
    theme: str | Theme = "corporate",
    titre: str = "",
    auteur: str = "",
    orientation: str = "portrait",
    base_dir: str | Path | None = None,
    css_supplementaire: str = "",
    marges_mm: dict[str, float] | None = None,
) -> Path:
    """Génère le fichier DOCX et retourne son chemin."""
    t = get_theme(theme)
    paysage = orientation == "paysage"
    doc = Document()
    for p in list(doc.paragraphs):  # le modèle par défaut peut contenir un paragraphe vide
        if not p.text:
            p._p.getparent().remove(p._p)

    marges = marges_mm or {"top": 24.0, "bottom": 20.0, "left": 18.0, "right": 18.0}
    _configurer_styles(doc, t)
    _configurer_page(doc, titre, paysage, bool(document.couverture), t, marges)
    largeur_page = 297.0 if paysage else 210.0
    hauteur_page = 210.0 if paysage else 297.0
    largeur_utile = largeur_page - marges.get("left", 18.0) - marges.get("right", 18.0)
    hauteur_utile = hauteur_page - marges.get("top", 24.0) - marges.get("bottom", 20.0)

    css_total = f"{document.css_agent or ''}\n{css_supplementaire or ''}"
    soupe_couverture = (
        BeautifulSoup(document.couverture, "html.parser") if document.couverture else None
    )
    section_couverture = soupe_couverture.find("section") if soupe_couverture is not None else None
    soupe_corps = BeautifulSoup(document.corps or "", "html.parser")
    resolveur = ResolveurCSS(css_total, t)
    resolveur.enregistrer(soupe_corps)
    if section_couverture is not None:
        resolveur.enregistrer(section_couverture)

    rendu = _Rendu(
        doc,
        t,
        Path(base_dir or "."),
        largeur_utile_mm=largeur_utile,
        hauteur_couverture_mm=140 if paysage else 225,
        # Zone de texte : page A4 moins les marges (celles du thème ou de @page).
        hauteur_utile_mm=hauteur_utile,
        resolveur=resolveur,
        largeur_page_mm=largeur_page,
        hauteur_page_mm=hauteur_page,
    )

    # Fond de page : couleur (thème ou CSS ``body``) et image éventuelle.
    body_style = resolveur.style_body()
    fond_page = None
    if resolveur.explicite(body_style, "background-color") and body_style.get("background-color"):
        fond_page = f"#{str(body_style['background-color']).lstrip('#')}"
    elif t.fond:
        fond_page = t.fond
    if fond_page:
        set_page_background(doc, fond_page.lstrip("#"))
    image_page = body_style.get("background-image") if body_style else ""
    if image_page:
        donnees_page = rendu._source_image(str(image_page))
        if donnees_page is not None:
            p_fond = doc.add_paragraph()
            p_fond.paragraph_format.space_before = Pt(0)
            p_fond.paragraph_format.space_after = Pt(0)
            _ancre_image(p_fond, donnees_page, largeur_page, hauteur_page)

    if section_couverture is not None:
        rendu.couverture(doc, section_couverture)
        doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    rendu.blocs(doc, soupe_corps.contents)
    if not doc.paragraphs or doc.element.body[-2].tag == qn("w:tbl"):
        doc.add_paragraph()
    if rendu.a_sommaire:
        _activer_maj_champs(doc)
    _metadonnees(doc, titre, auteur)

    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(chemin))
    return chemin
