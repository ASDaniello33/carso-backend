"""Contrôles qualité : avertissements renvoyés à l'agent pour qu'il se corrige."""

from __future__ import annotations

import re

from bs4 import BeautifulSoup

FORMULES_CREUSES = (
    "il est important de noter",
    "dans un monde en constante évolution",
    "jouer un rôle crucial",
    "joue un rôle crucial",
    "en somme",
    "plongeons",
    "n'hésitez pas à",
)
RESTES_ASSISTANT = ("bien sûr !", "voici votre", "en tant qu'ia", "en tant qu'assistant")

_RE_LAYOUT = re.compile(r"display\s*:\s*(flex|grid)|position\s*:\s*absolute|float\s*:", re.I)
_RE_CSS_DANGEREUX = re.compile(
    r"@import\b|url\(\s*['\"]?\s*(?:file:|javascript:|vbscript:|expression\s*\()", re.I
)
_RE_MARKDOWN = re.compile(r"\*\*[^*\n]+\*\*|^\s*#{1,3}\s+\w", re.M)
_RE_PLACEHOLDER = re.compile(r"\[[A-ZÀ-ÖØ-Ý][^\]\n<>]{2,40}\]|\bXXX+\b|lorem ipsum", re.I)

#: Références SVG locales : ancre interne ou image raster embarquée (mêmes
#: règles que ``html_builder._RE_REF_SVG``, appliquées au HTML brut).
_RE_REF_LOCALE_SVG = re.compile(r"^(?:#|data:image/(?:png|jpe?g|gif|webp);base64,)", re.I)

#: Serveur de peinture distant dans un attribut (``fill="url(http://…)"``,
#: ``marker-end``, ``clip-path``…), retiré par ``html_builder``.
_RE_PAINT_EXTERNE = re.compile(r"url\(\s*['\"]?\s*(?!#)", re.I)

#: Primitives qui dessinent réellement : leur absence = schéma vide (mesuré :
#: un `<svg>` sans dessin produit un PNG valide mais blanc, donc une figure
#: blanche silencieuse dans le livrable).
DESSIN_SVG = (
    "rect", "circle", "ellipse", "line", "polyline", "polygon",
    "path", "text", "image", "use",
)


_RE_REGLE_CSS = re.compile(r"([^{}]+)\{([^{}]*)\}")
_RE_DECL_IMAGE = re.compile(r"(?:float\s*:|position\s*:\s*absolute)", re.I)


def _regles_pour_images(selecteur: str, classes_images: set[str]) -> bool:
    """Vrai si chaque sélecteur d'une règle CSS ne vise que des images."""
    for partie in selecteur.split(","):
        morceaux = re.findall(r"[.#]?[\w-]+", partie.strip())
        if not morceaux:
            return False
        dernier = morceaux[-1]
        if dernier == "img":
            continue
        if dernier.startswith(".") and dernier[1:] in classes_images:
            continue
        return False
    return True


def _layout_non_traduit(html_sans_svg: str, format: str) -> bool:
    """Reste-t-il une mise en page que le moteur natif ne sait pas traduire ?

    Deux usages sont traduits et ne doivent donc pas déclencher l'avertissement :
    ``.kpi-ligne { display: flex }`` (rangée de cartes KPI native en DOCX/PPTX)
    et, en DOCX seulement, ``float``/``position: absolute`` sur une **image**
    (ancre carrée ou ancrée devant/derrière le texte).
    """
    soup = BeautifulSoup(html_sans_svg, "html.parser")
    classes_images = {
        str(classe) for img in soup.find_all("img") for classe in (img.get("class") or [])
    }

    def _filtrer(regle: re.Match[str]) -> str:
        selecteur, declarations = regle.group(1), regle.group(2)
        if format == "docx" and _regles_pour_images(selecteur, classes_images):
            declarations = _RE_DECL_IMAGE.sub("", declarations)
        if re.search(r"\.kpi-ligne\b", selecteur):
            declarations = re.sub(r"display\s*:\s*(flex|grid)", "", declarations, flags=re.I)
        return f"{selecteur}{{{declarations}}}"

    for bloc in soup.find_all("style"):
        css = str(bloc.string or bloc.get_text() or "")
        bloc.string = _RE_REGLE_CSS.sub(_filtrer, css)
    if format == "docx":
        for img in soup.find_all("img"):
            style = _RE_DECL_IMAGE.sub("", img.get("style") or "")
            if style.strip():
                img["style"] = style
            else:
                img.attrs.pop("style", None)
    return bool(_RE_LAYOUT.search(str(soup)))


def _colonnes(table) -> int:
    ligne = table.find("tr")
    if ligne is None:
        return 0
    total = 0
    for cellule in ligne.find_all(["td", "th"], recursive=False):
        try:
            total += max(1, int(cellule.get("colspan", 1)))
        except ValueError:
            total += 1
    return total


def verifier(contenu: str, format: str = "pdf", orientation: str = "portrait") -> list[str]:
    """Analyse le HTML fourni par l'agent et retourne une liste d'avertissements lisibles."""
    avertissements: list[str] = []
    if not contenu or not contenu.strip():
        return ["Contenu HTML vide."]

    soup = BeautifulSoup(contenu, "html.parser")
    texte = soup.get_text(" ", strip=True)
    texte_min = texte.lower()

    # Les contrôles de mise en page et de CSS visent le DOCUMENT, pas le SVG :
    # dans un schéma, `style="font-…"` et une couleur explicite sont légitimes
    # et n'affectent en rien le thème (le SVG est un langage graphique à part).
    hors_svg = BeautifulSoup(contenu, "html.parser")
    for trace in hors_svg.find_all("svg"):
        trace.decompose()
    # Le HTML destiné à ``data-image-html`` est rasterisé en image : ses
    # styles (flex/grid…) ne sont pas interprétés par les moteurs DOCX/PPTX.
    for attribut in ("data-image-html", "data-bg-image-html", "bg-image-html"):
        for trace in hors_svg.find_all(attrs={attribut: True}):
            trace.decompose()
    hors_svg_texte = str(hors_svg)

    css_document = "\n".join(
        str(balise.string or balise.get_text() or "") for balise in soup.find_all("style")
    )
    if _RE_CSS_DANGEREUX.search(css_document):
        avertissements.append(
            "CSS : @import ou url(file:/javascript:) ignoré(e) — une ressource "
            "externe n'entre pas dans le document."
        )
    if soup.find("script"):
        avertissements.append("Balise <script> supprimée (interdite).")
    # Le CSS libre est désormais honoré par le PDF (Chromium) et traduit par
    # les moteurs natifs. flex/grid/position:absolute restent fidèles en PDF
    # seulement : on le dit pour les formats natifs, sans bloquer l'agent.
    if format in {"docx", "pptx"} and _layout_non_traduit(hors_svg_texte, format):
        avertissements.append(
            "flex/grid/absolute/float détecté : fidèle en PDF seulement ; en "
            "DOCX/PPTX, préfère table.layout ou génère un PDF."
        )
    if _RE_MARKDOWN.search(texte if "<" in contenu else contenu):
        avertissements.append(
            "Syntaxe Markdown détectée (** ou #) : utilise <strong> et <h1>/<h2>."
        )

    placeholders = sorted({m.group(0) for m in _RE_PLACEHOLDER.finditer(texte)})
    if placeholders:
        avertissements.append(
            "Placeholder détecté : "
            + ", ".join(placeholders[:5])
            + " -> remplace par une vraie valeur."
        )

    # Typographie imposée : le tiret cadratin n'a pas sa place dans un
    # livrable CARSO (demande 17/10). Le constat est hors SVG : un <text>
    # de schéma n'est pas de la prose.
    if "—" in hors_svg.get_text(" ", strip=True):
        avertissements.append(
            "Tiret cadratin « — » détecté : à ne jamais utiliser dans un "
            "document ; remplace-le par « : », une virgule ou des parenthèses."
        )

    if not soup.find("h1"):
        avertissements.append("Aucun titre <h1> : la hiérarchie du document est absente.")

    creuses = [f for f in FORMULES_CREUSES if f in texte_min]
    if creuses:
        avertissements.append(
            "Formules creuses à reformuler : " + ", ".join(f"« {f} »" for f in creuses)
        )
    restes = [r for r in RESTES_ASSISTANT if r in texte_min]
    if restes:
        avertissements.append(
            "Restes de conversation d'assistant : " + ", ".join(f"« {r} »" for r in restes)
        )

    for table in soup.find_all("table", class_="data"):
        n = _colonnes(table)
        if n > 6 and orientation == "portrait":
            avertissements.append(f"Tableau de {n} colonnes : envisage orientation='paysage'.")
        if table.find("thead") is None:
            avertissements.append("Tableau table.data sans <thead> : ajoute une ligne d'en-tête.")

    if format == "docx":
        for img in soup.find_all("img"):
            if re.match(r"^https?://", str(img.get("src") or "")):
                avertissements.append(
                    "Image distante non intégrée dans le DOCX : utilise un fichier "
                    "local ou data:image."
                )
                break
        # En DOCX, l'image de fond native est prise en charge sur body et
        # .cover (ancre derrière le texte). Les autres blocs la reçoivent en
        # PDF/PPTX : on le dit plutôt que de l'ignorer en silence.
        fonds_non_portes = False
        for regle in re.finditer(r"([^{}]+)\{([^{}]*)\}", css_document):
            corps_regle = regle.group(2).lower()
            if "background-image" not in corps_regle and not re.search(
                r"background\s*:[^;]*url\(", corps_regle
            ):
                continue
            selecteurs = [s.strip().lower() for s in regle.group(1).split(",")]
            if any(
                not any(cle in s for cle in ("body", "html", ":root", ".cover", ".page-"))
                for s in selecteurs
            ):
                fonds_non_portes = True
                break
        for el in soup.find_all(style=True):
            style = str(el.get("style") or "").lower()
            if "background-image" in style or re.search(r"background\s*:[^;]*url\(", style):
                classes_el = el.get("class") or []
                if isinstance(classes_el, str):
                    classes_el = classes_el.split()
                if "cover" not in classes_el and el.name not in ("body", "html"):
                    fonds_non_portes = True
                    break
        if fonds_non_portes:
            avertissements.append(
                "Image de fond CSS d'un bloc : rendue en PDF et PPTX ; en DOCX "
                "elle n'est posée que sur body et .cover (sinon utiliser une "
                "<img> ou générer un PDF)."
            )

    avertissements.extend(verifier_graphiques(soup))
    avertissements.extend(verifier_svg(soup, format))
    return avertissements


def verifier_svg(soup: BeautifulSoup, format: str = "pdf") -> list[str]:
    """Constats sur les SVG **écrits par l'agent** (schémas, illustrations).

    L'agent a le droit d'en écrire : ces constats lui disent ce qui a été retiré
    (nettoyage) ou ce qui manque pour que son schéma survive au rendu — DOCX
    compris, où le SVG devient une image.

    Note : ``verifier`` analyse le HTML **brut** de l'agent, donc déjà analysé
    par ``html.parser`` — les noms y sont en minuscules (``viewbox``,
    ``foreignobject``).
    """
    constats: list[str] = []
    for svg in soup.find_all("svg"):
        if not svg.get("viewbox") and not svg.get("width"):
            constats.append(
                "SVG sans viewBox ni largeur : donne-lui un viewBox (par exemple "
                "viewBox=\"0 0 800 400\") pour qu'il se mette à l'échelle."
            )
        if not svg.find(DESSIN_SVG):
            constats.append(
                "SVG sans dessin : aucun <rect>, <path>, <text>… — un schéma "
                "vide apparaîtrait comme une figure blanche dans le document."
            )
        if svg.find("foreignobject"):
            constats.append(
                "<foreignObject> retiré du SVG : le HTML embarqué n'est pas "
                "accepté dans un schéma — dessine avec les primitives SVG."
            )
        distantes: set[str] = set()
        for balise in [svg, *svg.find_all(True)]:
            reference = str(balise.get("href") or balise.get("xlink:href") or "").strip()
            if reference and not _RE_REF_LOCALE_SVG.match(reference):
                distantes.add(reference)
            distantes.update(
                valeur
                for valeur in (str(v) for v in balise.attrs.values())
                if _RE_PAINT_EXTERNE.search(valeur)
            )
        if distantes:
            constats.append(
                "Référence distante retirée du SVG ("
                + ", ".join(sorted(distantes)[:3])
                + ") : un schéma ne peut pas dépendre d'une ressource externe."
            )
        evenements = sorted(
            {
                attribut
                for balise in [svg, *svg.find_all(True)]
                for attribut in balise.attrs
                if attribut.lower().startswith("on")
            }
        )
        if evenements:
            constats.append(
                "Attribut(s) d'événement retiré(s) du SVG : "
                + ", ".join(evenements)
                + " (sans effet dans un document)."
            )
    if format == "docx" and soup.find("svg"):
        constats.append(
            "SVG dans un DOCX : converti en image PNG haute résolution (Word ne lit "
            "pas le SVG). Pour un schéma vectoriel net à l'impression, choisis "
            "format='pdf'."
        )
    return constats


def verifier_graphiques(soup: BeautifulSoup) -> list[str]:
    """Constats sur les ancres ``<figure data-graphique>`` du corps.

    Le tool refusera de toute façon un id sans spec (et inversement) : ces
    avertissements apprennent à l'agent à écrire le bon HTML AVANT l'appel —
    une figure non remplie dans un livrable est un échec, pas un silence.
    """
    constats: list[str] = []
    ancres = soup.select("[data-graphique]")
    ids = [str(a.get("data-graphique") or "").strip() for a in ancres]
    vides = [i for i, a in zip(ids, ancres, strict=True) if not i]
    if vides:
        constats.append(
            "Ancre de graphique sans id (data-graphique vide) : le graphique ne "
            "sera pas placé."
        )
    doublons = sorted({i for i in ids if i and ids.count(i) > 1})
    if doublons:
        constats.append(
            "Ancre de graphique en double : " + ", ".join(doublons)
            + " — chaque id doit apparaître une seule fois."
        )
    return constats
