"""Nettoyage du HTML de l'agent et construction de la page HTML complète (thème injecté).

Trois responsabilités, dans cet ordre : **nettoyer** ce que l'agent écrit
(`preparer` — HTML et SVG), **insérer** les graphiques déclarés
(`injecter_graphiques`) et **adapter les SVG au DOCX**
(`convertir_svg_en_png`), Word ne sachant pas lire un SVG.
"""

from __future__ import annotations

import base64
import html
import re
import unicodedata
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup, Comment, NavigableString, Tag

from app.core.errors import ValidationError

from .css_agent import nettoyer_css, surcharge_image_couverture
from .rasterisation import dimension_px, taille_svg
from .theme_css import THEME_CSS
from .themes import Theme, get_theme

BALISES_INTERDITES = [
    "script",
    "style",
    "link",
    "meta",
    "iframe",
    "object",
    "embed",
    "head",
    "title",
    "form",
    "noscript",
]

#: Balises interdites **dans un SVG** (en plus des précédentes, qui s'appliquent
#: déjà à tout l'arbre). L'agent a le droit d'écrire un schéma (organigramme,
#: flèches, diagramme) : ce qui reste interdit est ce qui n'est pas un dessin.
#:
#: Noms en **minuscules obligatoirement** : ``html.parser`` met les noms de
#: balises en minuscules, et ``find_all("foreignObject")`` ne matche alors
#: **rien** (mesuré : l'élément survivait au nettoyage).
BALISES_SVG_INTERDITES = [
    # du HTML ré-embarqué : tout le nettoyage précédent serait à refaire, et
    # c'est le contournement classique d'un assainisseur SVG.
    "foreignobject",
    # l'animation n'a aucun sens dans un livrable imprimé.
    "animate",
    "animatemotion",
    "animatetransform",
    "set",
]

#: Propriétés CSS qu'un ``style`` d'attribut peut porter **dans un SVG**.
#: Écrire ``style="font-family:Arial;font-size:13px"`` est la façon naturelle
#: de styler un schéma (l'agent vient du HTML) : le retirer laissait des figures
#: invisibles (``fill:#fff`` perdu, donc du texte blanc sur fond blanc).
#: Allowlist stricte : aucune propriété ne peut charger quoi que ce soit
#: (``url(`` est refusé sur toute propriété hors des deux admises).
_COULEUR_CSS = r"(?:#[0-9a-f]{3,8}|[a-z]+|rgba?\([^)]*\)|hsla?\([^)]*\)|none|currentcolor)"
_STYLE_SVG_AUTORISE = {
    "fill": re.compile("^" + _COULEUR_CSS + "$", re.I),
    "stroke": re.compile("^" + _COULEUR_CSS + "$", re.I),
    "stroke-width": re.compile(r"^\d+(?:\.\d+)?(?:px|pt)?$", re.I),
    "opacity": re.compile(r"^(?:0|1|0?\.\d+)$"),
    "stroke-opacity": re.compile(r"^(?:0|1|0?\.\d+)$"),
    "fill-opacity": re.compile(r"^(?:0|1|0?\.\d+)$"),
    "font-family": re.compile(r"^[\w\s,\-]+" + chr(34) + r"?\b[\w\s,\-]*$"),
    "font-size": re.compile(r"^\d+(?:\.\d+)?(?:px|pt|%)?$", re.I),
}

#: Références admises dans un SVG : une ancre interne (`#id`, marqueurs,
#: dégradés) ou une image raster embarquée. Toute URL (http, file, data:text…)
#: est retirée : Chromium irait la chercher **côté serveur** au moment du rendu.
_RE_REF_SVG = re.compile(r"^(?:#|data:image/(?:png|jpe?g|gif|webp);base64,)", re.I)

#: Serveur de peinture **distant** dans un attribut (``fill="url(http://…)"``,
#: ``marker-end``, ``clip-path``, ``mask``, ``filter``…). Le filtre sur ``href``
#: ne suffit pas : le SVG accepte une URL dans la **valeur** d'autres attributs,
#: et Chromium irait la chercher au rendu. Seule la référence interne ``url(#…)``
#: est admise (dégradés, marqueurs, motifs).
_RE_PAINT_EXTERNE = re.compile(r"url\(\s*['\"]?\s*(?!#)", re.I)

#: Noms d'éléments SVG que `html.parser` met en minuscules alors que le SVG est
#: du **XML** (casse significative). Table volontairement courte : seuls les
#: noms dont la perte change le rendu. Un nom absent garde son défaut SVG.
_ELEMENTS_XML = {
    "clippath": "clipPath",
    "lineargradient": "linearGradient",
    "radialgradient": "radialGradient",
    "textpath": "textPath",
}

#: Attributs SVG dont la casse perdue **change le rendu**. `viewBox` d'abord :
#: resvg (XML strict) ignore `viewbox`, et un SVG qui ne porte qu'un viewBox
#: était mesuré **distordu** (220 × 160 au lieu de 400 × 160).
_ATTRIBUTS_XML = {
    "viewbox": "viewBox",
    "preserveaspectratio": "preserveAspectRatio",
    "gradientunits": "gradientUnits",
    "gradienttransform": "gradientTransform",
    "patternunits": "patternUnits",
    "patterncontentunits": "patternContentUnits",
    "patterntransform": "patternTransform",
    "clippathunits": "clipPathUnits",
    "maskunits": "maskUnits",
    "maskcontentunits": "maskContentUnits",
    "markerwidth": "markerWidth",
    "markerheight": "markerHeight",
    "markerunits": "markerUnits",
    "refx": "refX",
    "refy": "refY",
    "textlength": "textLength",
    "lengthadjust": "lengthAdjust",
    "spreadmethod": "spreadMethod",
    "stddeviation": "stdDeviation",
    "startoffset": "startOffset",
    "pathlength": "pathLength",
    "zoomandpan": "zoomAndPan",
}


@dataclass
class EntreeSommaire:
    id: str
    titre: str
    niveau: int = 1


@dataclass
class DocumentPrepare:
    """Résultat du nettoyage : corps, couverture séparée et entrées du sommaire.

    ``css_agent`` porte le CSS écrit par l'agent dans le HTML (balises
    ``<style>``) : il n'est plus supprimé mais nettoyé puis appliqué après le
    thème. C'est ce qui permet à l'agent de redessiner librement un document
    (alignements, tailles, polices, couleurs, marges, images de fond).
    """

    corps: str
    couverture: str | None = None
    sommaire: list[EntreeSommaire] = field(default_factory=list)
    css_agent: str = ""


def slugifier(texte: str, separateur: str = "-") -> str:
    texte = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", separateur, texte.lower()).strip(separateur)


def _racine(soup: BeautifulSoup) -> Tag | BeautifulSoup:
    if soup.body is not None:
        return soup.body
    if soup.html is not None:
        return soup.html
    return soup


def _assainir_svg(svg: Tag) -> None:
    """Nettoie un SVG **écrit par l'agent** (schéma, illustration, organigramme).

    Un SVG du modèle est une donnée non fiable rendue par deux moteurs
    (Chromium pour le PDF, resvg pour le DOCX) : ce qui est retiré ici l'est
    pour les deux. Le nettoyage global a déjà agi (``<script>``, ``<style>``,
    ``on*``) ; restent les vecteurs propres au SVG :

    - ``BALISES_SVG_INTERDITES`` — HTML ré-embarqué et animation ;
    - les **références distantes** (``href``/``xlink:href`` hors ancre interne
      et hors raster embarqué) : Chromium irait les chercher côté serveur au
      moment du rendu (AGENTS.md §7 et §9) ;
    - les attributs d'événement (repassés ici pour que la règle SVG tienne
      seule, sans dépendre de l'ordre du nettoyage) ;
    - ``style`` **filtré**, jamais supprimé : ``_STYLE_SVG_AUTORISE`` garde le
      remplissage, la police et la taille, et retire tout le reste (mise en
      page, ``url(…)``, expression).
    """
    for balise in svg.find_all(BALISES_SVG_INTERDITES):
        balise.decompose()
    for balise in [svg, *svg.find_all(True)]:
        for attribut in list(balise.attrs):
            nom = attribut.lower()
            if nom.startswith("on"):
                del balise[attribut]
            elif nom == "style":
                filtre = _filtrer_style_svg(str(balise[attribut]))
                if filtre:
                    balise[attribut] = filtre
                else:
                    del balise[attribut]
            elif nom in ("href", "xlink:href"):
                if not _RE_REF_SVG.match(str(balise[attribut]).strip()):
                    del balise[attribut]
            elif _RE_PAINT_EXTERNE.search(str(balise[attribut])):
                del balise[attribut]


def assainir_svg(fragment: str) -> str:
    """Nettoie un SVG **écrit par un agent** et rend son balisage (INC-123).

    Point d'entrée public de ``_assainir_svg`` pour les chemins qui ne passent
    pas par ``preparer`` : un bloc ``image.svg`` d'un ``DocumentSpec``, un SVG
    isolé fourni à un renderer. Le nettoyage est **le même** que celui du moteur
    professionnel — c'est la condition pour que le SVG libre soit accepté
    partout sans multiplier les règles.

    Args:
        fragment: balisage SVG (un ou plusieurs ``<svg>``).

    Returns:
        Le balisage nettoyé des ``<svg>`` trouvés, sans le conteneur.

    Raises:
        ValidationError: aucun ``<svg>`` dans le fragment fourni.
    """
    soup = BeautifulSoup(fragment or "", "html.parser")
    racines = soup.find_all("svg")
    if not racines:
        raise ValidationError(
            "SVG attendu : aucune balise <svg> dans le contenu fourni."
        )
    for racine in racines:
        # Le <title> d'un SVG est son nom accessible : il reste (comme dans
        # ``preparer``), le reste du HTML ré-embarqué part.
        for balise in racine.find_all(BALISES_INTERDITES):
            if balise.name == "title":
                continue
            balise.decompose()
        for commentaire in racine.find_all(string=lambda s: isinstance(s, Comment)):
            commentaire.extract()
        _assainir_svg(racine)
    return "".join(str(racine) for racine in racines)


def _filtrer_style_svg(style: str) -> str:
    """Conserve les seules déclarations SVG admises d'un ``style`` d'attribut.

    Laisse la partie vide si aucune déclaration ne survit : l'appelant retire
    alors l'attribut plutôt que de garder un ``style=""`` inutile.
    """
    gardees: list[str] = []
    for declaration in style.split(";"):
        propriete, _, valeur = declaration.partition(":")
        propriete = propriete.strip().lower()
        motif = _STYLE_SVG_AUTORISE.get(propriete)
        if motif is None:
            continue
        valeur = valeur.strip()
        if motif.match(valeur):
            gardees.append(f"{propriete}:{valeur}")
    return ";".join(gardees)


#: Séquence littérale d'un saut de ligne écrite par le modèle.
_SEQUENCE_SAUT_LITTERAL = "\\n"


def _corriger_sauts_litteraux(racine: Tag | BeautifulSoup) -> None:
    """Remplace les ``\\n`` **littéraux** du HTML de l'agent par un vrai saut.

    Constat de recette (11/11) : quelques sections générées partie par partie
    arrivaient avec un paragraphe dont le texte était la séquence ``\\n`` (deux
    caractères, barre inversée puis n). Le convertisseur la recopiait fidèlement :
    le document imprimait alors ``\\n`` au lieu d'un blanc entre deux
    paragraphes. Le modèle écrit un HTML, mais recopie parfois des séquences
    d'échappement au lieu des sauts réels.

    Correction minimale et sûre :

    - un élément dont le texte est exactement la séquence devient un **blanc**
      (paragraphe vide) ;
    - ailleurs dans un texte, la séquence devient une espace (jamais une balise
      construite par substitution, qui casserait l'échappement) ;
    - le contenu de ``<pre>`` et ``<code>`` n'est **jamais** touché : là, ``\\n``
      peut être le texte voulu.
    """
    for noeud in list(racine.find_all(string=True)):
        if not isinstance(noeud, NavigableString) or isinstance(noeud, Comment):
            continue
        if _SEQUENCE_SAUT_LITTERAL not in noeud:
            continue
        parent = noeud.parent
        if parent is not None and parent.name in ("pre", "code"):
            continue
        if noeud.strip() == _SEQUENCE_SAUT_LITTERAL:
            noeud.replace_with("")
            if parent is not None and not parent.get_text(strip=True):
                # L'élément ne portait que la séquence : il devient un vrai
                # paragraphe vide, ce qu'un blanc doit être dans le document.
                for enfant in list(parent.children):
                    if isinstance(enfant, Comment) or (
                        isinstance(enfant, NavigableString) and not enfant.strip()
                    ):
                        continue
                    enfant.extract()
            continue
        noeud.replace_with(str(noeud).replace(_SEQUENCE_SAUT_LITTERAL, " "))


#: Chiffres clés par rangée dans un document (A4/Word).
KPI_PAR_LIGNE = 5


def _reflow_kpis(racine: Tag, maximum: int = KPI_PAR_LIGNE) -> None:
    """Coupe une rangée de chiffres clés trop longue en rangées de ``maximum``.

    Le deck 16:9 répartit les chiffres en grille dans son renderer ; un document
    A4 ou Word ne sait pas replier une ``<tr>``. Dix chiffres dans une seule
    rangée donnaient des colonnes de 20 mm et un dixième hors page : on
    redistribue les cellules ici, une seule fois, pour le PDF, le DOCX et le
    classeur (qui aplatit de toute façon les cellules).
    """
    for table in racine.find_all("table"):
        classes = table.get("class") or []
        if isinstance(classes, str):
            classes = classes.split()
        if "kpi" not in classes:
            continue
        rangees = [
            tr for tr in table.find_all("tr") if tr.find_parent("table") is table
        ]
        for tr in rangees:
            cellules = tr.find_all(["td", "th"], recursive=False)
            if len(cellules) <= maximum:
                continue
            ancre = tr
            for debut in range(maximum, len(cellules), maximum):
                nouvelle = BeautifulSoup("<tr></tr>", "html.parser").tr
                for cellule in cellules[debut:debut + maximum]:
                    nouvelle.append(cellule.extract())
                ancre.insert_after(nouvelle)
                ancre = nouvelle


def preparer(contenu: str) -> DocumentPrepare:
    """Nettoie le HTML, sépare la couverture et prépare le sommaire."""
    soup = BeautifulSoup(contenu or "", "html.parser")
    racine = _racine(soup)

    # 0. CSS de l'agent : extrait avant le retrait des balises, nettoyé, puis
    #    réinjecté par le moteur (le thème reste la base, l'agent surcharge).
    feuilles = [
        str(balise.string or balise.get_text() or "")
        for balise in racine.find_all("style")
        if balise.find_parent("svg") is None
    ]
    css_agent = nettoyer_css("\n".join(feuilles)) if feuilles else ""

    # 1. Nettoyage de sécurité
    for balise in racine.find_all(BALISES_INTERDITES):
        # Le <title> d'un SVG n'est pas celui du document : c'est le **nom
        # accessible** du dessin, et la source du texte alternatif du DOCX.
        # Le supprimer rendait un schéma muet (mesuré par test).
        if balise.name == "title" and balise.find_parent("svg") is not None:
            continue
        balise.decompose()
    for commentaire in racine.find_all(string=lambda s: isinstance(s, Comment)):
        commentaire.extract()
    for balise in racine.find_all(True):
        for attribut in list(balise.attrs):
            if attribut.lower().startswith("on"):
                del balise[attribut]
        if str(balise.get("href", "")).strip().lower().startswith("javascript:"):
            del balise["href"]
    for svg in racine.find_all("svg"):
        _assainir_svg(svg)

    # 1 bis. Sauts de ligne littéraux écrits par le modèle
    _corriger_sauts_litteraux(racine)

    # 1 ter. Bandeau de chiffres clés : rangées ramenées à 5 cellules
    _reflow_kpis(racine)

    # 2. Couverture extraite (rendue sur une page séparée)
    couverture = None
    section = racine.find("section", class_="cover")
    if section is not None:
        couverture = str(section.extract())

    # 2 bis. Un saut de page placé juste après la couverture ouvrait le corps
    # sur une page blanche (constaté à l'essai réel) : retirer les sauts
    # initiaux du corps, la couverture étant déjà une page séparée.
    for enfant in list(racine.contents):
        if isinstance(enfant, Tag):
            classes = enfant.get("class") or []
            if isinstance(classes, str):
                classes = classes.split()
            if "page-break" in classes:
                enfant.decompose()
                continue
            break
        if isinstance(enfant, NavigableString) and not str(enfant).strip():
            continue
        break

    # 3. Identifiants uniques sur les titres
    utilises = {str(t["id"]) for t in racine.find_all(id=True)}
    for titre in racine.find_all(["h1", "h2"]):
        if titre.find_parent("nav") is not None or titre.get("id"):
            continue
        base = slugifier(titre.get_text(" ", strip=True)) or "section"
        candidat, k = base, 2
        while candidat in utilises:
            candidat, k = f"{base}-{k}", k + 1
        titre["id"] = candidat
        utilises.add(candidat)

    # 4. Sommaire : liens réécrits (titre ....... page), auto-rempli s'il est vide
    entrees: list[EntreeSommaire] = []
    nav = racine.find("nav", class_="toc")
    if nav is not None:
        try:
            profondeur = max(2, min(4, int(str(nav.get("data-niveaux") or "2"))))
        except ValueError:
            profondeur = 2
        balises_titres = ["h1", "h2", "h3", "h4"][:profondeur]
        liens = nav.find_all("a", href=True)
        if not liens:
            utilises = {str(el["id"]) for el in racine.find_all(id=True)}
            for titre in racine.find_all(balises_titres):
                if titre.find_parent("nav") is not None:
                    continue
                if not titre.get("id"):
                    base = slugifier(titre.get_text(" ", strip=True), "-") or "section"
                    identifiant = base[:60]
                    suffixe = 2
                    while identifiant in utilises:
                        identifiant = f"{base[:56]}-{suffixe}"
                        suffixe += 1
                    titre["id"] = identifiant
                    utilises.add(identifiant)
                lien = soup.new_tag("a", href=f"#{titre['id']}")
                lien.string = titre.get_text(" ", strip=True)
                nav.append(lien)
            liens = nav.find_all("a", href=True)
        for lien in liens:
            cible_id = str(lien["href"]).lstrip("#")
            cible = racine.find(id=cible_id) if cible_id else None
            if cible is None:
                lien.decompose()
                continue
            texte = lien.get_text(" ", strip=True) or cible.get_text(" ", strip=True)
            niveau = int(cible.name[1]) if cible.name[:1] == "h" and cible.name[1:].isdigit() else 2
            lien.clear()
            lien["class"] = f"toc-n{niveau}"
            for classe, valeur in (("toc-titre", texte), ("toc-points", ""), ("toc-page", "00")):
                span = soup.new_tag("span", attrs={"class": classe})
                if valeur:
                    span.string = valeur
                lien.append(span)
            entrees.append(EntreeSommaire(cible_id, texte, niveau))

    corps = "".join(str(enfant) for enfant in racine.contents)
    return DocumentPrepare(
        corps=corps.strip(),
        couverture=couverture,
        sommaire=entrees,
        css_agent=css_agent,
    )


def _figure_ancre(soup: BeautifulSoup, ancre: Tag, contenu: str, legende: str) -> None:
    """Remplit une ancre ``<figure data-graphique>`` et pose sa légende."""
    ancre.clear()
    ancre.attrs.pop("data-graphique", None)
    ancre.attrs.pop("data-legende", None)
    fragment = BeautifulSoup(contenu, "html.parser")
    for enfant in list(fragment.contents):
        ancre.append(enfant.extract())
    if legende:
        cap = soup.new_tag("figcaption")
        cap.string = legende
        ancre.append(cap)


def _injecter_figures(
    corps: str,
    specs: Mapping[str, Mapping[str, Any]],
    *,
    attribut: str,
    produire_svg: Callable[[Mapping[str, Any]], str],
    libelle: str,
    cle_disponibles: str,
    cle_sans_ancre: str,
) -> str:
    """Insère des SVG à la place d'ancres ``<figure data-…="id">``.

    Pourquoi une ancre plutôt qu'un simple paramètre de liste : l'ancre donne à
    l'agent le contrôle de **l'emplacement** (après le paragraphe qui commente
    la figure) sans lui donner le contrôle du **contenu**. Le SVG est construit
    par le serveur (graphique ou illustration).

    Le visuel est inséré en **SVG inline quelle que soit la cible** : Chromium
    (PDF) le rend nativement, et ``convertir_svg_en_png`` l'adapte ensuite pour
    Word et PowerPoint. Une seule voie d'insertion, une seule voie d'adaptation.
    """
    if not specs:
        return corps
    soup = BeautifulSoup(corps or "", "html.parser")
    ancres = soup.select(f"[{attribut}]")
    vues: set[str] = set()
    for ancre in ancres:
        identifiant = str(ancre.get(attribut) or "").strip()
        if not identifiant or identifiant not in specs:
            raise ValidationError(
                f"{libelle} inconnu référencé par le corps : {identifiant!r}",
                details={cle_disponibles: sorted(specs)},
            )
        if identifiant in vues:
            raise ValidationError(f"Ancre de {libelle.lower()} en double : {identifiant!r}")
        vues.add(identifiant)
        spec = specs[identifiant]
        _figure_ancre(
            soup,
            ancre,
            produire_svg(spec),
            str(spec.get("legende") or spec.get("titre") or spec.get("title") or ""),
        )
    manquants = sorted(set(specs) - vues)
    if manquants:
        raise ValidationError(
            f"{libelle}(s) déclaré(s) sans ancre dans le corps : " + ", ".join(manquants),
            details={cle_sans_ancre: manquants},
        )
    return str(soup)


def injecter_graphiques(
    corps: str,
    graphiques: Mapping[str, Mapping[str, Any]],
    *,
    produire_svg: Callable[[Mapping[str, Any]], str],
) -> str:
    """Remplace chaque ancre ``<figure data-graphique="id">`` par son graphique.

    Args:
        corps: corps HTML de l'agent.
        graphiques: ``{id: spec}`` du tool (spec vue par ``render_chart``).
        produire_svg: générateur de SVG (injecté pour rester testable sans moteur).

    Returns:
        Le corps avec les ancres remplacées, et **seulement** les ancres : le
        reste du HTML est inchangé à l'octet près.

    Raises:
        ValidationError: ancre sans graphique déclaré, identifiant déclaré mais
            aucune ancre dans le corps (le document mentirait sur son contenu).
    """
    return _injecter_figures(
        corps,
        graphiques,
        attribut="data-graphique",
        produire_svg=produire_svg,
        libelle="Graphique",
        cle_disponibles="graphiques_disponibles",
        cle_sans_ancre="graphiques_sans_ancre",
    )


def injecter_illustrations(
    corps: str,
    illustrations: Mapping[str, Mapping[str, Any]],
    *,
    produire_svg: Callable[[Mapping[str, Any]], str],
) -> str:
    """Remplace chaque ancre ``<figure data-illustration="id">`` par son dessin.

    Même contrat que ``injecter_graphiques`` : l'agent choisit l'emplacement, le
    moteur choisit le dessin (``illustrations.render_illustration``).
    """
    return _injecter_figures(
        corps,
        illustrations,
        attribut="data-illustration",
        produire_svg=produire_svg,
        libelle="Illustration",
        cle_disponibles="illustrations_disponibles",
        cle_sans_ancre="illustrations_sans_ancre",
    )


# ---------------------------------------------------------------------------
# SVG → DOCX : Word ne lit pas le SVG
# ---------------------------------------------------------------------------


#: Alias publics (INC-123) — la conversion HTML→DOCX/PDF du spec réutilise
#: exactement le nettoyage et la sérialisation du moteur professionnel, plutôt
#: que d'en écrire une seconde version qui divergerait.
def assainir_svg_tag(trace: Tag) -> None:
    """Nettoie en place un ``<svg>`` déjà parsé (alias public de ``_assainir_svg``)."""
    _assainir_svg(trace)


def svg_pour_rasterisation(trace: Tag) -> str:
    """Sérialise un ``<svg>`` parsé **pour resvg** (casse XML restaurée, xmlns)."""
    return _svg_pour_xml(trace)


def taille_logique_svg(trace: Tag, xml: str) -> tuple[float, float]:
    """Taille d'affichage d'un ``<svg>`` en pixels (width/height puis viewBox)."""
    return _taille_logique_svg(trace, xml)


def compter_svg(corps: str) -> int:
    """Nombre de SVG inline d'un corps — pour **annoncer** une omission."""
    return len(BeautifulSoup(corps or "", "html.parser").find_all("svg"))


def _taille_logique_svg(trace: Tag, xml: str) -> tuple[float, float]:
    """Taille logique d'un SVG, en pixels — même priorité que le HTML.

    ``width``/``height`` déclarés d'abord : c'est la taille **d'affichage** que
    l'agent a demandée, et la seule que Chromium respecte dans le PDF.
    ``viewBox`` ensuite : ce n'est qu'un système de coordonnées, mais son ratio
    et ses dimensions donnent une taille crédible quand rien n'est déclaré.
    Sans cette priorité, un schéma ``viewBox="0 0 600 600" width="200"`` aurait
    été rendu 3 fois plus grand en DOCX qu'en PDF.
    """
    largeur, hauteur = dimension_px(trace.get("width")), dimension_px(trace.get("height"))
    largeur_vb, hauteur_vb = taille_svg(xml)
    if largeur is not None and hauteur is not None:
        return largeur, hauteur
    # ``dimension_px`` ne lit que des px : ``width="100%"`` ou ``width="15cm"``
    # (fréquent quand un outil exporte un schéma) faisait alors mesurer l'image
    # sur le viewBox seul, sans le ratio pourtant déclaré par l'agent.
    ratio = (largeur_vb / hauteur_vb) if hauteur_vb else 1.0
    if largeur is not None and ratio:
        return largeur, largeur / ratio
    if hauteur is not None:
        return hauteur * ratio, hauteur
    return largeur_vb, hauteur_vb


def _libelle_svg(trace: Tag) -> str:
    """Libellé d'un SVG : ``<title>``, sinon ``<desc>``, sinon ``aria-label``.

    Ce libellé devient l'attribut ``alt`` de l'image du DOCX : un schéma sans
    texte alternatif est un schéma inaccessible.
    """
    for nom in ("title", "desc"):
        noeud = trace.find(nom)
        texte = noeud.get_text(" ", strip=True) if noeud is not None else ""
        if texte:
            return texte[:200]
    return str(trace.get("aria-label") or "")[:200]


def _svg_pour_xml(trace: Tag) -> str:
    """Sérialise un SVG tel qu'un parseur **XML** le lira (resvg).

    ``BeautifulSoup`` analyse le document avec ``html.parser``, qui met les noms
    d'éléments et d'attributs en minuscules — correct pour du HTML, faux pour du
    SVG, qui est du XML à casse significative. Mesuré : resvg **ignore** un
    ``viewbox`` minuscule, et un SVG qui ne portait qu'un ``viewBox`` sortait
    distordu (220 × 160 au lieu de 400 × 160). Chromium, lui, applique la table
    d'ajustement HTML5 et n'a donc pas besoin de cette réparation : elle est
    faite ici, au seul endroit qui exige du XML strict.

    ``xmlns`` est posé s'il manque : sans lui, le document n'est pas un SVG
    pour un parseur XML — l'agent n'a pas à le savoir.
    """
    if not trace.get("xmlns"):
        trace["xmlns"] = "http://www.w3.org/2000/svg"
    for balise in [trace, *trace.find_all(True)]:
        balise.name = _ELEMENTS_XML.get(balise.name, balise.name)
        balise.attrs = {
            _ATTRIBUTS_XML.get(nom.lower(), nom): valeur
            for nom, valeur in balise.attrs.items()
        }
    return str(trace)


def convertir_svg_en_png(
    corps: str, rasteriser: Callable[[str], bytes] | None
) -> str:
    """Adapte les SVG inline au DOCX : PNG embarqué, ou retrait annoncé.

    Word (``python-docx``) ne sait pas lire un SVG. Sans cette conversion, le
    moteur DOCX **descendrait dans le SVG** et répandrait le texte de ses
    ``<text>`` en paragraphes : mesuré — un organigramme devenait une suite de
    mots épars (« Direction », « Formation »…), sans image. Une corruption
    silencieuse, jamais un livrable.

    Elle traite **tous** les SVG du corps, sans distinguer ceux du moteur
    (graphiques) de ceux de l'agent (schémas) : une seule voie d'adaptation.

    Args:
        corps: corps déjà nettoyé (``preparer``) et graphiques injectés.
        rasteriser: convertisseur SVG→PNG. ``None`` ⇒ aucun SVG ne peut entrer
            dans le DOCX : ils sont **retirés** (leur texte ne doit pas se
            répandre) et l'appelant annonce leur nombre dans les avertissements.

    Returns:
        Le corps adapté : chaque ``<svg>`` remplacé par ``<img>`` (PNG embarqué,
        ``alt`` = libellé du SVG, taille logique du SVG en ``width``/``height``).

    Raises:
        ValidationError: le SVG n'a pas pu être rasterisé. Aucun repli muet :
            le message nomme la figure et propose la sortie PDF.
    """
    soup = BeautifulSoup(corps or "", "html.parser")
    for trace in soup.find_all("svg"):
        if rasteriser is None:
            trace.decompose()
            continue
        xml = _svg_pour_xml(trace)
        libelle = _libelle_svg(trace)
        try:
            png = rasteriser(xml)
        except Exception as erreur:  # noqa: BLE001 - la cause exacte est transmise
            raise ValidationError(
                "SVG non rasterisable pour le DOCX "
                f"({libelle or 'figure sans titre'}) : "
                f"{type(erreur).__name__} : {erreur}",
                details={
                    "conseil": "Génère un PDF (le SVG y reste vectoriel) ou "
                    "corrige le SVG signalé.",
                },
            ) from erreur
        largeur, hauteur = _taille_logique_svg(trace, xml)
        image = soup.new_tag(
            "img",
            src=f"data:image/png;base64,{base64.b64encode(png).decode('ascii')}",
            alt=libelle,
            width=str(int(round(largeur))),
            height=str(int(round(hauteur))),
        )
        trace.replace_with(image)
    return str(soup)


def remplir_numeros(corps: str, numeros: dict[str, int]) -> str:
    """Écrit les numéros de page calculés dans le sommaire."""
    soup = BeautifulSoup(corps, "html.parser")
    for lien in soup.select("nav.toc a[href]"):
        span = lien.find("span", class_="toc-page")
        if span is not None:
            numero = numeros.get(str(lien["href"]).lstrip("#"))
            span.string = str(numero) if numero else ""
    return str(soup)


def construire_html(
    corps: str,
    *,
    theme: str | Theme = "corporate",
    titre: str = "",
    auteur: str = "",
    orientation: str = "portrait",
    css_supplementaire: str = "",
    css_agent: str = "",
    couverture: bool = False,
    base_dir: str | Path | None = None,
) -> str:
    """Assemble une page HTML complète : thème, variables, CSS agent, contenu.

    L'ordre des feuilles est la cascade : le thème CARSO reste la base, les
    variables de palette et de polices viennent ensuite, le CSS de l'agent
    (extrait de ``<style>``) puis ``css_supplementaire`` ferment la marche et
    peuvent donc redéfinir n'importe quelle classe du thème (``.cover``,
    ``table.data``, ``h1``…).
    """
    t = get_theme(theme)
    hauteur = "209mm" if orientation == "paysage" else "296mm"
    variables_css = (
        f"--primary:{t.primary};--accent:{t.accent};--soft:{t.soft};"
        f"--callout:{t.callout};--cover-h:{hauteur};"
    )
    if t.fond:
        variables_css += f"--fond:{t.fond};"
    if t.texte:
        variables_css += f"--texte:{t.texte};"
    if t.police_titres:
        variables_css += f"--police-titres:'{t.police_titres}';"
    if t.police_texte:
        variables_css += f"--police-texte:'{t.police_texte}';"
    variables = f":root{{{variables_css}}}"
    # Règles qui branchent les variables sur la feuille du thème : un agent
    # qui écrit --police-titres ou --fond obtient le changement sans réécrire
    # chaque sélecteur.
    liaison = (
        "html{font-family:var(--police-texte,\"Inter\",\"Segoe UI\",Arial,sans-serif);"
        "color:var(--texte,var(--text));background-color:var(--fond,#FFFFFF);}"
        "h1,h2,h3,h4,.cover-title,.cover-subtitle{"
        "font-family:var(--police-titres,inherit);}"
    )
    extra = nettoyer_css(css_supplementaire or "").replace("</", "<\\/")
    agent = nettoyer_css(css_agent or "").replace("</", "<\\/")
    # Le cercle décoratif du thème (.cover::after) est masqué quand l'agent
    # fournit sa propre image de fond de couverture ; placé AVANT son CSS, il
    # reste réactivable par ``.cover::after { display: block; … }``.
    personnalisee = surcharge_image_couverture(f"{agent}\n{extra}")
    if couverture and not personnalisee and corps:
        personnalisee = bool(
            re.search(r"background(?:-image)?\s*:[^\"';}]*url\(", corps, re.I)
        )
    ornement = ".cover::after{display:none}" if personnalisee else ""
    base = f'<base href="{Path(base_dir).resolve().as_uri()}/">' if base_dir else ""
    classe = "page-couverture" if couverture else "page-corps"
    return (
        '<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">'
        f"{base}<title>{html.escape(titre)}</title>"
        f'<meta name="author" content="{html.escape(auteur)}">'
        f"<style>{THEME_CSS}\n{variables}\n{liaison}\n{ornement}\n{agent}\n{extra}</style></head>"
        f'<body class="{classe}">{corps}</body></html>'
    )
