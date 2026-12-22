"""Modèle de présentation : HTML de diapositives → diapositives interprétées.

Contrat exposé à l'agent (même outil, même paramètre ``contenu_html``) :

- ``<section class="cover">`` : diapositive de titre (composant existant) ;
- ``<section class="slide">`` : une diapositive de contenu, avec ``h1``/``h2``
  pour le titre, ``p.lead`` pour le message clé, ``ul``/``ol``, ``table.kpi``,
  ``table.data``, ``figure`` (ancre de graphique/illustration, SVG ou image),
  ``div.callout`` et ``aside.notes`` pour les notes présentateur.

Ce module est le **seul propriétaire** de la lecture : le rendu PPTX et le PDF
jumeau consomment le même modèle. Un élément non reconnu n'est jamais deviné —
il est signalé par ``verification.py`` ou refusé explicitement.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from bs4 import BeautifulSoup, NavigableString, Tag

from app.core.errors import ValidationError

from .themes import CALLOUT_VARIANTES, TEXTE, Theme, get_theme

__all__ = [
    "Bloc",
    "Diapositive",
    "Figure",
    "MAX_DIAPOSITIVES",
    "Tableau",
    "couleur_texte_lisible",
    "lire_presentation",
    "luminance_couleur",
    "luminance_image",
    "verifier_presentation",
]

#: Bornes de travail : au-delà, la présentation est refusée (pas de deck de 200
#: diapositives qui ferait expirer le rendu).
MAX_DIAPOSITIVES = 40

#: Limites de contenu (contrôlées par ``verification`` et appliquées au rendu).
TITRE_MAX = 90
LEAD_MAX = 220
PUCES_MAX = 7
PUCE_MAX = 180
#: Deux rangées de cinq chiffres — au-delà, la diapositive devient un mur.
KPIS_MAX = 10

GenreBloc = Literal["sous_titre", "paragraphe", "puces", "kpi", "tableau", "encadre"]


@dataclass(frozen=True, slots=True)
class Tableau:
    """Tableau de données : en-têtes + lignes, colonnes numériques alignées."""

    entetes: tuple[str, ...]
    lignes: tuple[tuple[str, ...], ...]
    colonnes_num: tuple[int, ...] = ()


@dataclass(frozen=True, slots=True)
class Figure:
    """Visuel d'une diapositive (image déjà intégrée, PNG ou data URI)."""

    src: str
    libelle: str = ""


@dataclass(frozen=True, slots=True)
class Bloc:
    """Bloc de contenu d'une diapositive, dans l'ordre du document."""

    genre: GenreBloc
    texte: str = ""
    titre: str = ""
    variante: str = ""
    items: tuple[str, ...] = ()
    kpis: tuple[tuple[str, str], ...] = ()
    tableau: Tableau | None = None
    fond_encadre: str = ""
    bordure_encadre: str = ""
    couleur_encadre: str = ""


@dataclass(frozen=True, slots=True)
class Diapositive:
    """Une diapositive interprétée.

    Les champs de style (``fond``, ``couleur_texte``, ``image_fond``,
    ``police``) viennent de l'attribut ``style=`` de la section : ils laissent
    l'agent donner à chaque diapositive sa propre ambiance au lieu de répéter
    le même gabarit.
    """

    titre: str = ""
    surtitre: str = ""
    lead: str = ""
    blocs: tuple[Bloc, ...] = field(default_factory=tuple)
    figure: Figure | None = None
    notes: str = ""
    est_titre: bool = False
    sous_titre: str = ""
    meta: str = ""
    fond: str = ""
    couleur_texte: str = ""
    image_fond: str = ""
    police: str = ""
    transition: str = ""
    transition_vitesse: str = ""
    animation: str = ""
    animation_declencheur: str = ""
    animation_duree_ms: int = 0
    animation_delai_ms: int = 0
    animation_stagger_ms: int = 0


# --------------------------------------------------------------------------- lecture
def _classes(el: Tag) -> set[str]:
    valeur: Any = el.get("class") or []
    if isinstance(valeur, str):
        return set(valeur.split())
    return {str(classe) for classe in valeur}


def _texte(el: Tag | None) -> str:
    if el is None:
        return ""
    return " ".join(el.get_text(" ", strip=True).split())


def _style_section(section: Tag) -> dict[str, str]:
    """Lit ``background-color``, ``color``, ``background-image`` et la police.

    Les couleurs sont acceptées en hexadécimal, rgb() ou nommées ; une valeur
    illisible est ignorée (le thème reprend ses droits) sans faire échouer le
    deck.
    """
    from .css_agent import normaliser_couleur, normaliser_famille_police, parse_declarations

    declarations = parse_declarations(str(section.get("style") or ""))
    resultat: dict[str, str] = {}
    fond = normaliser_couleur(
        declarations.get("background-color")
        or declarations.get("background")
        or ""
    )
    if fond:
        resultat["fond"] = fond
    couleur = normaliser_couleur(declarations.get("color") or "")
    if couleur:
        resultat["couleur_texte"] = couleur
    brut_image = declarations.get("background-image") or declarations.get("background") or ""
    import re

    m = re.search(r"url\(\s*['\"]?(.*?)['\"]?\s*\)", brut_image, re.I | re.S)
    if m and m.group(1).strip():
        resultat["image_fond"] = m.group(1).strip()
    police = normaliser_famille_police(declarations.get("font-family") or "")
    if police:
        resultat["police"] = police
    return resultat


def luminance_couleur(couleur: str) -> float | None:
    """Luminance d'une couleur ``#rrggbb`` (0 = noir, 255 = blanc)."""
    hexa = (couleur or "").strip().lstrip("#")
    if len(hexa) != 6:
        return None
    try:
        r, g, b = int(hexa[0:2], 16), int(hexa[2:4], 16), int(hexa[4:6], 16)
    except ValueError:
        return None
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def luminance_image(source: str, base_dir: Any = None) -> float | None:
    """Luminance moyenne d'une image de fond (data URI ou fichier), sinon ``None``."""
    import base64
    import io
    from pathlib import Path

    from PIL import Image

    brut = (source or "").strip()
    if not brut:
        return None
    try:
        if brut.startswith("data:image"):
            donnees = base64.b64decode(brut.split(",", 1)[1])
        else:
            chemin = Path(brut)
            if not chemin.is_absolute():
                if base_dir is None:
                    return None
                chemin = Path(base_dir) / chemin
            if not chemin.is_file():
                return None
            donnees = chemin.read_bytes()
        with Image.open(io.BytesIO(donnees)) as image:
            rgba = image.convert("RGBA")
            aplat = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            aplat.alpha_composite(rgba)
            pixels = list(aplat.convert("L").resize((8, 8)).tobytes())
        return sum(pixels) / len(pixels)
    except Exception:  # noqa: BLE001 - image illisible : pas de déduction
        return None


def couleur_texte_lisible(
    couleur_fond: str = "", image_fond: str = "", base_dir: Any = None
) -> str:
    """Couleur de texte lisible sur le fond de la diapositive (``""`` sans fond).

    Une diapositive portant une image de fond sombre sans ``color`` explicite
    recevait un texte sombre : le titre disparaissait sur la couverture. La
    luminosité réelle du fond décide (blanc sur fond sombre).
    """
    luminance = luminance_couleur(couleur_fond) if couleur_fond else None
    if luminance is None and image_fond:
        luminance = luminance_image(image_fond, base_dir)
    if luminance is None:
        return ""
    return "#FFFFFF" if luminance < 128 else TEXTE


def _couleur_encadre(valeur: Any) -> str:
    import re

    from .css_agent import normaliser_couleur

    brut = str(valeur or "").strip()
    if re.fullmatch(r"[0-9a-fA-F]{6}", brut):
        brut = "#" + brut
    return normaliser_couleur(brut) or ""


def _style_encadre(el: Tag, resolveur: Any | None) -> dict[str, str]:
    """Couleurs CSS explicites d'un encadré (`.callout`, `.callout.success`, style=)."""
    if resolveur is None:
        return {}
    st = resolveur.style(el)
    if not st:
        return {}
    explicites = st.get("_explicites") or set()
    resultat: dict[str, str] = {}
    if resolveur.explicite(st, "background-color"):
        fond = _couleur_encadre(st.get("background-color"))
        if fond:
            resultat["fond_encadre"] = fond
    if "color" in explicites:
        couleur = _couleur_encadre(st.get("color"))
        if couleur:
            resultat["couleur_encadre"] = couleur
    if resolveur.explicite(st, "border"):
        bord = st.get("border") or {}
        gauche = bord.get("left") if isinstance(bord, dict) else None
        couleur = ""
        if isinstance(gauche, dict):
            couleur = _couleur_encadre(gauche.get("color"))
        if not couleur:
            declarations = st.get("_declarations") or {}
            couleur = _couleur_encadre(declarations.get("border-left-color"))
            if not couleur:
                for jeton in str(declarations.get("border-left") or "").split():
                    couleur = _couleur_encadre(jeton)
                    if couleur:
                        break
        if couleur:
            resultat["bordure_encadre"] = couleur
    return resultat


def _animation_section(section: Tag) -> dict[str, Any]:
    """Lit les attributs d'animation/transition d'une section (data-*)."""

    def _attribut(*noms: str) -> str:
        for nom in noms:
            valeur = section.get(nom)
            if valeur is not None and str(valeur).strip():
                return str(valeur).strip()
        return ""

    def _entier(valeur: str, defaut: int) -> int:
        try:
            return max(0, int(float(valeur)))
        except (TypeError, ValueError):
            return defaut

    resultat: dict[str, Any] = {}
    transition = _attribut("data-transition", "transition").lower()
    if transition:
        resultat["transition"] = transition
        vitesse = _attribut("data-transition-speed", "data-transition-vitesse").lower()
        if vitesse:
            resultat["transition_vitesse"] = vitesse
    animation = _attribut("data-animation").lower()
    if animation:
        resultat["animation"] = animation
        resultat["animation_declencheur"] = (
            _attribut("data-animation-trigger", "data-animation-declencheur").lower()
            or "auto"
        )
        resultat["animation_duree_ms"] = _entier(
            _attribut("data-animation-duration", "data-animation-duree"), 500
        )
        resultat["animation_delai_ms"] = _entier(
            _attribut("data-animation-delay", "data-animation-delai"), 0
        )
        resultat["animation_stagger_ms"] = _entier(
            _attribut("data-animation-stagger"), 150
        )
    return resultat


def _tableau(el: Tag) -> Tableau | None:
    lignes: list[tuple[str, ...]] = []
    colonnes_num: list[int] = []
    entetes: tuple[str, ...] = ()
    for tr in el.find_all("tr"):
        if tr.find_parent("table") is not el:
            continue
        cellules = tr.find_all(["td", "th"], recursive=False)
        if not cellules:
            continue
        parent = tr.parent.name if tr.parent is not None else ""
        valeurs = tuple(_texte(cellule) for cellule in cellules)
        if parent == "thead" or (not entetes and cellules and cellules[0].name == "th"):
            entetes = valeurs
            continue
        if parent == "tfoot":
            continue  # un total de page n'a pas de sens sur une diapositive
        if not colonnes_num:
            colonnes_num = [
                index for index, cellule in enumerate(cellules) if "num" in _classes(cellule)
            ]
        lignes.append(valeurs)
    if not lignes and not entetes:
        return None
    if not entetes:
        entetes = tuple(f"Colonne {index + 1}" for index in range(len(lignes[0])))
    largeur = len(entetes)
    normalisees = tuple(
        tuple((list(ligne) + [""] * largeur)[:largeur]) for ligne in lignes
    )
    return Tableau(entetes=entetes, lignes=normalisees, colonnes_num=tuple(colonnes_num))


def _kpis(el: Tag) -> tuple[tuple[str, str], ...]:
    kpis: list[tuple[str, str]] = []
    for cellule in el.find_all(["td", "th"]):
        valeur = cellule.find(class_="kpi-value")
        label = cellule.find(class_="kpi-label")
        if valeur is not None:
            kpis.append((_texte(valeur), _texte(label)))
        else:
            texte = _texte(cellule)
            if texte:
                kpis.append((texte, ""))
    return tuple(kpis)


def _figure(el: Tag) -> Figure | None:
    image = el.find("img")
    if image is None:
        return None
    legende = el.find("figcaption")
    return Figure(src=str(image.get("src") or "").strip(), libelle=_texte(legende))


def _carte_kpi(el: Tag) -> tuple[str, str] | None:
    """Un chiffre clé écrit en carte HTML : ``.valeur`` + ``.libelle``."""
    valeur = el.find(class_="valeur") or el.find(class_="kpi-value")
    if valeur is None:
        return None
    libelle = el.find(class_="libelle") or el.find(class_="kpi-label")
    return _texte(valeur), _texte(libelle)


def _cartes_kpi(el: Tag) -> tuple[tuple[str, str], ...]:
    """Cartes ``div.kpi`` d'un conteneur (``.kpi-ligne``) → chiffres clés natifs.

    L'agent écrit souvent ses chiffres clés en cartes flex (``<div class="kpi">
    <span class="valeur">4</span><span class="libelle">Lots</span></div>``)
    plutôt qu'en ``table.kpi`` : sans cette lecture, chaque carte devenait un
    encadré et le bandeau de chiffres disparaissait.
    """
    cartes: list[tuple[str, str]] = []
    for enfant in el.find_all("div", recursive=False):
        if "kpi" not in _classes(enfant):
            continue
        carte = _carte_kpi(enfant)
        if carte is not None:
            cartes.append(carte)
    return tuple(cartes)


def _encadre_titre_et_texte(el: Tag) -> tuple[str, str]:
    """Titre (premier h2/h3/h4) et corps d'une boîte HTML.

    Une boîte ``<div class="boite"><h2>Qui, quoi, où</h2><p>…</p></div>``
    garde son titre : le texte concaténé le fondait dans le paragraphe.
    """
    titre_el = el.find(["h2", "h3", "h4"])
    if titre_el is None:
        return "", _texte(el)
    morceaux: list[str] = []
    for enfant in el.children:
        if isinstance(enfant, NavigableString):
            texte = " ".join(str(enfant).split())
            if texte:
                morceaux.append(texte)
        elif isinstance(enfant, Tag):
            if enfant is titre_el or any(
                noeud is titre_el for noeud in enfant.descendants
            ):
                continue
            texte = _texte(enfant)
            if texte:
                morceaux.append(texte)
    return _texte(titre_el), " ".join(morceaux).strip()


def _parcourir(
    el: Tag, blocs: list[Bloc], diapositive: dict[str, Any], resolveur: Any | None = None
) -> None:
    """Parcourt les enfants d'une section et remplit blocs + champs simples."""
    for enfant in el.children:
        if isinstance(enfant, NavigableString):
            texte_direct = " ".join(str(enfant).split())
            if texte_direct:
                blocs.append(Bloc("paragraphe", texte=texte_direct))
            continue
        if not isinstance(enfant, Tag):
            continue
        classes = _classes(enfant)
        nom = enfant.name
        if nom in ("h1", "h2"):
            if not diapositive["titre"]:
                diapositive["titre"] = _texte(enfant)
            else:
                blocs.append(Bloc("sous_titre", texte=_texte(enfant)))
        elif nom == "h3":
            blocs.append(Bloc("sous_titre", texte=_texte(enfant)))
        elif nom == "p":
            if "lead" in classes and not diapositive["lead"]:
                diapositive["lead"] = _texte(enfant)
            elif "notes" in classes:
                diapositive["notes"] = (diapositive["notes"] + " " + _texte(enfant)).strip()
            else:
                texte = _texte(enfant)
                if texte:
                    blocs.append(Bloc("paragraphe", texte=texte))
        elif nom in ("ul", "ol"):
            items = tuple(
                _texte(li)
                for li in enfant.find_all("li", recursive=False)
                if _texte(li)
            )
            if items:
                blocs.append(Bloc("puces", items=items))
        elif nom == "table":
            if "kpi" in classes:
                kpis = _kpis(enfant)
                if kpis:
                    blocs.append(Bloc("kpi", kpis=kpis))
            elif "layout" in classes:
                # Une table de mise en page n'a pas de sens ici : son texte
                # compte quand même, en paragraphes, plutôt que de disparaître.
                texte = _texte(enfant)
                if texte:
                    blocs.append(Bloc("paragraphe", texte=texte))
            else:
                tableau = _tableau(enfant)
                if tableau is not None:
                    blocs.append(Bloc("tableau", tableau=tableau))
        elif nom == "figure":
            figure = _figure(enfant)
            if figure is not None and diapositive["figure"] is None:
                diapositive["figure"] = figure
        elif nom == "aside" and "notes" in classes:
            diapositive["notes"] = (diapositive["notes"] + " " + _texte(enfant)).strip()
        elif "callout" in classes or nom == "blockquote":
            variante = next((v for v in CALLOUT_VARIANTES if v in classes), "")
            titre, texte = _encadre_titre_et_texte(enfant)
            blocs.append(
                Bloc(
                    "encadre",
                    texte=texte,
                    titre=titre,
                    variante=variante,
                    **_style_encadre(enfant, resolveur),
                )
            )
        elif nom in ("div", "section", "article", "main", "header", "footer"):
            if "lead" in classes and not diapositive["lead"]:
                diapositive["lead"] = _texte(enfant)
                continue
            # Cartes de chiffres clés (div.kpi avec .valeur/.libelle) :
            # rendues en bandeau natif, comme un table.kpi.
            if "kpi" in classes:
                carte = _carte_kpi(enfant)
                if carte is not None:
                    blocs.append(Bloc("kpi", kpis=(carte,)))
                    continue
            cartes = _cartes_kpi(enfant)
            if cartes:
                blocs.append(Bloc("kpi", kpis=cartes))
                continue
            # Conteneur div stylé (carte, panneau, boîte) : une boîte native
            # avec le texte et les couleurs CSS, sans perdre le contenu.
            styles_conteneur = (
                _style_encadre(enfant, resolveur) if nom == "div" else {}
            )
            titre_boite, texte_boite = _encadre_titre_et_texte(enfant)
            if (
                (styles_conteneur.get("fond_encadre") or styles_conteneur.get("bordure_encadre"))
                and texte_boite
                and not enfant.find(["table", "figure", "ul", "ol"])
                and not enfant.find(class_="callout")
            ):
                blocs.append(
                    Bloc("encadre", texte=texte_boite, titre=titre_boite, **styles_conteneur)
                )
                continue
            _parcourir(enfant, blocs, diapositive, resolveur)


def _sections_racines(soup: BeautifulSoup) -> list[Tag]:
    sections = [
        section
        for section in soup.find_all("section")
        if _classes(section) & {"slide", "cover"}
    ]
    # Une section imbriquée dans une autre section de diapositive n'est pas une
    # diapositive : elle appartient à celle qui la porte.
    return [
        section
        for section in sections
        if not any(
            _classes(parent) & {"slide", "cover"}
            for parent in section.parents
            if isinstance(parent, Tag)
        )
    ]


def lire_presentation(
    corps: str, *, css: str | None = None, theme: str | Theme = "corporate"
) -> tuple[Diapositive, ...]:
    """Interprète le corps HTML en diapositives.

    Raises:
        ValidationError: aucune section ``.slide``/``.cover``, ou plus de
            ``MAX_DIAPOSITIVES`` diapositives. Le message donne le contrat attendu.
    """
    soup = BeautifulSoup(corps or "", "html.parser")
    # Toujours résoudre les styles : les attributs ``style=`` d'un callout ou
    # d'un conteneur div doivent être lus même sans balise <style>.
    from .resolveur_css import ResolveurCSS

    resolveur = ResolveurCSS(css or "", get_theme(theme))
    resolveur.enregistrer(soup)
    sections = _sections_racines(soup)
    if not sections:
        raise ValidationError(
            "Une présentation attend des sections <section class=\"cover\"> "
            "(diapositive de titre) et <section class=\"slide\"> (une par "
            "diapositive) — aucune n'a été trouvée. Réécris contenu_html avec "
            "ces sections.",
            details={"sections_attendues": ["cover", "slide"]},
        )
    if len(sections) > MAX_DIAPOSITIVES:
        raise ValidationError(
            f"Présentation trop longue : {len(sections)} diapositives "
            f"(maximum {MAX_DIAPOSITIVES}).",
            details={"maximum": MAX_DIAPOSITIVES, "recu": len(sections)},
        )

    diapositives: list[Diapositive] = []
    for section in sections:
        classes = _classes(section)
        if "cover" in classes:
            titre_el = section.find(class_="cover-title") or section.find("h1")
            styles_section = {
                **_style_section(section),
                **_animation_section(section),
            }
            diapositives.append(
                Diapositive(
                    titre=_texte(titre_el),
                    surtitre=_texte(section.find(class_="cover-label")),
                    sous_titre=_texte(section.find(class_="cover-subtitle")),
                    meta=_texte(section.find(class_="cover-meta")),
                    est_titre=True,
                    **styles_section,
                )
            )
            continue
        champs: dict[str, Any] = {"titre": "", "lead": "", "notes": "", "figure": None}
        blocs: list[Bloc] = []
        _parcourir(section, blocs, champs, resolveur)
        styles = {**_style_section(section), **_animation_section(section)}
        diapositives.append(
            Diapositive(
                titre=str(champs["titre"]),
                lead=str(champs["lead"]),
                notes=str(champs["notes"]),
                blocs=tuple(blocs),
                figure=champs["figure"],
                **styles,
            )
        )
    return tuple(diapositives)


# --------------------------------------------------------------------------- contrôle qualité
def verifier_presentation(diapositives: tuple[Diapositive, ...]) -> list[str]:
    """Constats lisibles sur un deck interprété — l'agent corrige avant de livrer.

    Ces avertissements ne bloquent pas le rendu (sauf ce que ``rendre_pptx``
    refuse : trop de texte pour la zone) : ils disent ce qui rendra mal à
    l'écran — une diapositive sans titre, sept puces de 30 lignes, un tableau à
    neuf colonnes, un deck sans page de titre.
    """
    constats: list[str] = []
    if not diapositives:
        return ["Présentation vide : aucune diapositive."]
    if not diapositives[0].est_titre:
        constats.append(
            "Aucune diapositive de titre : commence par "
            "<section class='cover'> pour ouvrir la présentation."
        )
    if len(diapositives) > 25:
        constats.append(
            f"{len(diapositives)} diapositives : au-delà de 25, un deck se lit mal "
            "— regroupe ou supprime les diapositives faibles."
        )
    sans_notes: list[int] = []
    for index, diapositive in enumerate(diapositives, start=1):
        nom = f"Diapositive {index}" + (f" ({diapositive.titre})" if diapositive.titre else "")
        if diapositive.est_titre:
            if not diapositive.titre:
                constats.append(f"{nom} : titre de couverture vide.")
            continue
        if not diapositive.titre:
            constats.append(f"{nom} : aucun titre (h1/h2) — la diapositive est muette.")
        elif len(diapositive.titre) > TITRE_MAX:
            constats.append(
                f"{nom} : titre de {len(diapositive.titre)} caractères "
                f"(maximum conseillé {TITRE_MAX}) — raccourcis-le."
            )
        if len(diapositive.lead) > LEAD_MAX:
            constats.append(
                f"{nom} : message clé de {len(diapositive.lead)} caractères "
                f"(maximum conseillé {LEAD_MAX})."
            )
        puces = [item for bloc in diapositive.blocs if bloc.genre == "puces" for item in bloc.items]
        if len(puces) > PUCES_MAX:
            constats.append(
                f"{nom} : {len(puces)} puces (maximum {PUCES_MAX}) — une "
                "diapositive porte une idée, pas un document."
            )
        longues = [item for item in puces if len(item) > PUCE_MAX]
        if longues:
            constats.append(
                f"{nom} : {len(longues)} puce(s) de plus de {PUCE_MAX} caractères "
                "— coupe en deux puces ou résume."
            )
        for bloc in diapositive.blocs:
            if bloc.genre == "kpi" and len(bloc.kpis) > KPIS_MAX:
                constats.append(
                    f"{nom} : {len(bloc.kpis)} chiffres clés (maximum {KPIS_MAX}, "
                    "deux rangées de cinq) — garde les plus parlants ou scinde "
                    "la diapositive."
                )
            if bloc.genre == "tableau" and bloc.tableau is not None:
                colonnes = len(bloc.tableau.entetes)
                if colonnes > 6:
                    constats.append(
                        f"{nom} : tableau de {colonnes} colonnes — illisible "
                        "projeté ; garde l'essentiel ou scinde."
                    )
                if len(bloc.tableau.lignes) > 10:
                    constats.append(
                        f"{nom} : tableau de {len(bloc.tableau.lignes)} lignes "
                        "— au-delà de 10, seules les premières sont lues."
                    )
        if not diapositive.blocs and diapositive.figure is None:
            constats.append(f"{nom} : aucun contenu (ni texte, ni figure).")
        if not diapositive.notes:
            sans_notes.append(index)
    if sans_notes:
        constats.append(
            f"{len(sans_notes)} diapositive(s) sans notes présentateur "
            "(<aside class='notes'>) — facultatif, mais utile pour l'oral."
        )
    return constats
