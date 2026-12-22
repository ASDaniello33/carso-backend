"""CSS écrit par l'agent : nettoyage, variables de thème, mesures de page.

Le générateur professionnel laisse désormais l'agent écrire librement du CSS
(``<style>`` dans ``contenu_html``, attributs ``style=``, paramètre
``css_supplementaire``). Ce module est le seul endroit où ce CSS est **lu et
filtré** avant d'atteindre un moteur :

- ``nettoyer_css`` retire ce qui exécute ou lit hors du document (``@import``,
  ``expression()``, ``javascript:``, ``url(file:…)``) et signale chaque retrait ;
- ``analyser_theme_css`` extrait les variables connues (``--primary``,
  ``--accent``, ``--fond``, ``--police-titres``…) pour que **tous** les formats
  (PDF, DOCX, PPTX, XLSX) héritent de la même palette et des mêmes polices ;
- ``parametres_page`` lit l'``@page`` (marges) pour l'appliquer réellement aux
  moteurs ;
- ``inliner_images_css`` remplace les ``url(http…)`` par leur data URI via un
  résolveur fourni par l'appelant (le serveur télécharge, l'agent ne déclenche
  aucune requête).

Aucune dépendance à python-docx ni à Playwright : ``html_builder`` importe ce
module pour le nettoyage de sécurité, il doit rester léger.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import replace

from .themes import Theme

__all__ = [
    "analyser_theme_css",
    "appliquer_theme_css",
    "inliner_images_css",
    "nettoyer_css",
    "normaliser_couleur",
    "normaliser_famille_police",
    "parametres_page",
    "parse_declarations",
    "resoudre_variables",
    "resoudre_variables_css",
    "sans_regles_page",
    "surcharge_image_couverture",
    "variables_css",
]

#: Couleurs CSS nommées les plus courantes (sous-ensemble suffisant pour un
#: thème ; le navigateur, lui, comprend tout le vocabulaire CSS).
_COULEURS_NOMMEES = {
    "black": "000000", "white": "ffffff", "red": "ff0000", "green": "008000",
    "blue": "0000ff", "yellow": "ffff00", "orange": "ffa500", "purple": "800080",
    "gray": "808080", "grey": "808080", "silver": "c0c0c0", "maroon": "800000",
    "olive": "808000", "lime": "00ff00", "aqua": "00ffff", "teal": "008080",
    "navy": "000080", "fuchsia": "ff00ff", "pink": "ffc0cb", "brown": "a52a2a",
    "gold": "ffd700", "indigo": "4b0082", "violet": "ee82ee", "coral": "ff7f50",
    "salmon": "fa8072", "crimson": "dc143c", "beige": "f5f5dc", "ivory": "fffff0",
    "lavender": "e6e6fa", "transparent": None, "none": None,
}

_GENERIQUES = {
    "sans-serif": "Calibri",
    "serif": "Times New Roman",
    "monospace": "Consolas",
    "cursive": "Segoe Script",
    "fantasy": "Impact",
}

#: Polices réellement installées avec Windows/Office (et leurs équivalents
#: macOS/Linux). Une famille écrite par l'agent hors de cette liste (Poppins,
#: FreeSerif, Inter…) n'existe pas dans Word/PowerPoint : le document affichait
#: « Police manquante » et Word substituait une police fantaisiste. Quand la
#: liste CSS contient une famille connue (``"FreeSerif", Georgia, serif``),
#: c'est elle qui est retenue.
POLICES_NATIVES = frozenset({
    "arial", "arial black", "book antiqua", "calibri", "cambria", "candara",
    "century gothic", "comic sans ms", "consolas", "constantia", "corbel",
    "courier new", "franklin gothic medium", "garamond", "georgia", "gill sans mt",
    "impact", "lucida console", "palatino linotype", "segoe script", "segoe ui",
    "tahoma", "times new roman", "trebuchet ms", "verdana",
    # macOS / Linux (Word et LibreOffice les connaissent)
    "dejavu sans", "dejavu serif", "helvetica", "helvetica neue", "liberation sans",
    "liberation serif", "noto sans", "times",
})

_RE_BLOC = re.compile(r"([^{}]+)\{([^{}]*)\}", re.S)
_RE_URL = re.compile(r"url\(\s*(['\"]?)(.*?)\1\s*\)", re.I | re.S)
_RE_IMPORT = re.compile(r"@import\b[^;{}]*;?", re.I)
_RE_DANGEREUX = re.compile(
    r"(?:expression\s*\(|javascript\s*:|vbscript\s*:|behavior\s*:|-moz-binding\s*:)",
    re.I,
)
_RE_DECL_DANGEREUSE = re.compile(
    r"[-\w]+\s*:\s*[^;{}]*(?:expression\s*\(|javascript\s*:|vbscript\s*:|"
    r"behavior\s*:|-moz-binding\s*:)[^;{}]*;?",
    re.I,
)
_RE_LONGUEUR = re.compile(
    r"^(-?\d*\.?\d+)\s*(mm|cm|in|pt|px|em|rem|%)?$", re.I
)
_SCHEMAS_SURS = ("data:", "#")

#: Noms de variables admis pour chaque réglage (français et anglais).
_ALIAS_VARIABLES = {
    "primary": ("--primary", "--primaire", "--couleur-primaire"),
    "accent": ("--accent", "--accent-couleur"),
    "soft": ("--soft", "--doux", "--fond-doux"),
    "callout": ("--callout", "--encadre", "--fond-encadre"),
    "fond": ("--fond", "--background", "--background-color", "--bg"),
    "texte": ("--texte", "--text", "--couleur-texte"),
    "police_titres": (
        "--police-titres", "--police-titre", "--font-titre", "--font-title",
        "--font-heading", "--titre-police",
    ),
    "police_texte": (
        "--police-texte", "--police-corps", "--font-texte", "--font-body",
        "--corps-police",
    ),
}


def parse_declarations(texte: str) -> dict[str, str]:
    """Déclarations ``propriété: valeur`` d'un bloc CSS ou d'un ``style=``."""
    declarations: dict[str, str] = {}
    morceaux: list[str] = []
    courant = ""
    profondeur = 0
    for caractere in texte or "":
        if caractere == "(":
            profondeur += 1
        elif caractere == ")":
            profondeur = max(0, profondeur - 1)
        if caractere == ";" and profondeur == 0:
            morceaux.append(courant)
            courant = ""
        else:
            courant += caractere
    if courant.strip():
        morceaux.append(courant)
    for morceau in morceaux:
        if ":" not in morceau:
            continue
        propriete, _, valeur = morceau.partition(":")
        propriete = propriete.strip().lower()
        valeur = valeur.strip()
        if propriete and valeur:
            declarations[propriete] = valeur
    return declarations


def _sans_commentaires(css: str) -> str:
    css = re.sub(r"/\*.*?\*/", " ", css or "", flags=re.S)
    css = re.sub(r"<!--|-->", " ", css)
    return css


def nettoyer_css(css: str | None, avertissements: list[str] | None = None) -> str:
    """Nettoie un CSS avant insertion dans un document.

    Retire ``@import``, les expressions actives (``expression()``,
    ``javascript:``, ``behavior:``) et toute ``url()`` dont le schéma n'est ni
    ``data:``, ni relatif, ni ``http(s)`` (que l'appelant embarque ensuite).
    Chaque retrait est signalé une fois dans ``avertissements``.
    """
    constats: list[str] = []
    texte = _sans_commentaires(str(css or ""))
    if _RE_IMPORT.search(texte):
        constats.append("CSS : @import retiré (aucune feuille externe n'est chargée).")
        texte = _RE_IMPORT.sub(" ", texte)
    if _RE_DANGEREUX.search(texte):
        constats.append(
            "CSS : déclaration active retirée (expression(), javascript:, "
            "behavior: ou -moz-binding interdits)."
        )
        texte = _RE_DECL_DANGEREUSE.sub(" ", texte)
        # Filet de sécurité : un motif actif resté hors d'une déclaration.
        texte = _RE_DANGEREUX.sub(" ", texte)

    def _filtrer_url(morceau: re.Match[str]) -> str:
        brut = (morceau.group(2) or "").strip()
        if not brut or brut.startswith(_SCHEMAS_SURS):
            return morceau.group(0)
        minuscule = brut.lower()
        if minuscule.startswith(("http://", "https://")):
            return morceau.group(0)
        if re.match(r"^(?:[a-z][a-z0-9+.-]*):", minuscule):
            constats.append(
                f"CSS : url({brut[:80]}) retirée (schéma non autorisé dans un document)."
            )
            return "none"
        return morceau.group(0)

    texte = _RE_URL.sub(_filtrer_url, texte)
    if avertissements is not None:
        for constat in constats:
            if constat not in avertissements:
                avertissements.append(constat)
    return texte.strip()


def normaliser_couleur(valeur: str | None) -> str | None:
    """Couleur CSS → ``#rrggbb`` minuscule, ou ``None`` si illisible."""
    if not valeur:
        return None
    brut = str(valeur).strip().lower()
    if brut.startswith("var("):
        return None
    if brut.startswith("#"):
        hexa = brut[1:]
        if len(hexa) == 3 and re.fullmatch(r"[0-9a-f]{3}", hexa):
            hexa = "".join(c * 2 for c in hexa)
        if len(hexa) == 8:
            hexa = hexa[:6]  # alpha ignoré pour Word/Excel/PowerPoint
        if re.fullmatch(r"[0-9a-f]{6}", hexa):
            return f"#{hexa}"
        return None
    m = re.match(r"rgba?\(([^)]+)\)", brut)
    if m:
        parties = [p.strip().rstrip("%") for p in m.group(1).split(",")]
        try:
            r, g, b = (int(float(p)) for p in parties[:3])
        except (ValueError, IndexError):
            return None
        return f"#{max(0, min(255, r)):02x}{max(0, min(255, g)):02x}{max(0, min(255, b)):02x}"
    m = re.match(r"hsla?\(([^)]+)\)", brut)
    if m:
        parties = [p.strip() for p in m.group(1).split(",")]
        try:
            teinte = float(parties[0].replace("deg", "")) % 360 / 360.0
            saturation = float(parties[1].rstrip("%")) / 100.0
            clarte = float(parties[2].rstrip("%")) / 100.0
        except (ValueError, IndexError):
            return None
        return _hsl_hex(teinte, saturation, clarte)
    if brut in _COULEURS_NOMMEES:
        return f"#{_COULEURS_NOMMEES[brut]}" if _COULEURS_NOMMEES[brut] else None
    return None


def _hsl_hex(h: float, s: float, li: float) -> str:
    if s == 0:
        r = g = b = li
    else:
        q = li * (1 + s) if li < 0.5 else li + s - li * s
        p = 2 * li - q

        def _canal(t: float) -> float:
            t = t + 1 if t < 0 else (t - 1 if t > 1 else t)
            if t < 1 / 6:
                return p + (q - p) * 6 * t
            if t < 1 / 2:
                return q
            if t < 2 / 3:
                return p + (q - p) * (2 / 3 - t) * 6
            return p

        r, g, b = _canal(h + 1 / 3), _canal(h), _canal(h - 1 / 3)
    return f"#{round(r * 255):02x}{round(g * 255):02x}{round(b * 255):02x}"


def normaliser_famille_police(valeur: str | None) -> str | None:
    """Famille de police exploitable par Word/PowerPoint, ou ``None``.

    La liste CSS est lue dans l'ordre : la première famille installée avec
    Windows/Office (``POLICES_NATIVES``) gagne, sinon la première famille
    générique (``sans-serif`` → Calibri, ``serif`` → Times New Roman), sinon la
    première famille écrite (``'Poppins', sans-serif`` → Calibri ; ``Poppins``
    seule → Poppins). ``"FreeSerif", Georgia, serif`` → Georgia : la police de
    repli écrite par l'agent est enfin utilisée.
    """
    if not valeur:
        return None
    brut = str(valeur).strip()
    if brut.lower().startswith("var("):
        return None
    familles = [
        morceau.strip().strip("'\"").strip()
        for morceau in brut.split(",")
    ]
    familles = [famille for famille in familles if famille]
    if not familles:
        return None
    premiere = familles[0]
    nom: str | None = None
    for famille in familles:
        generique = _GENERIQUES.get(famille.lower())
        if generique:
            nom = generique
            break
        if famille.lower() in POLICES_NATIVES:
            nom = famille
            break
    if nom is None:
        nom = _GENERIQUES.get(premiere.lower()) or premiere
    # Un nom de police raisonnable : lettres, chiffres, espaces et tirets.
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,60}", nom):
        return None
    return nom


def _blocs(css: str) -> list[tuple[str, dict[str, str]]]:
    textes = _sans_commentaires(css or "")
    blocs: list[tuple[str, dict[str, str]]] = []
    for m in _RE_BLOC.finditer(textes):
        selecteur = m.group(1).strip()
        if not selecteur or selecteur.startswith("@"):
            continue
        blocs.append((selecteur, parse_declarations(m.group(2))))
    return blocs


def variables_css(css: str | None, theme: Theme | None = None) -> dict[str, str]:
    """Variables CSS actives (``:root``/``html``/``body``) + variables du thème.

    Sert aux moteurs natifs (DOCX, XLSX, PPTX) qui n'ont pas de moteur CSS :
    ils remplacent ``var(--nom)`` par sa valeur avant de lire les déclarations.
    """
    variables: dict[str, str] = {}
    racines = {
        ":root", "html", "body", "*", ".document", ".page-corps", ".page-couverture",
    }
    for selecteur, declarations in _blocs(css or ""):
        morceaux = {s.strip().lower() for s in selecteur.split(",")}
        if not morceaux & racines:
            continue
        for propriete, valeur in declarations.items():
            if propriete.startswith("--"):
                variables[propriete.lower()] = valeur.strip()
    if theme is not None:
        for cle, alias in _ALIAS_VARIABLES.items():
            valeur = getattr(theme, cle, "")
            if valeur:
                for nom in alias:
                    variables.setdefault(nom, str(valeur))
    return variables


_RE_VAR = re.compile(
    r"var\(\s*(--[A-Za-z0-9_-]+)\s*(?:,\s*([^()]*(?:\([^()]*\)[^()]*)*))?\)",
    re.I,
)


def resoudre_variables(texte: str, variables: dict[str, str]) -> str:
    """Remplace ``var(--nom[, repli])`` par sa valeur (borné à 10 passes)."""
    if not texte or "var(" not in texte.lower() or not variables:
        return texte

    def _remplacer(m: re.Match[str]) -> str:
        nom = m.group(1).lower()
        if nom in variables:
            return variables[nom]
        if m.group(2) is not None:
            return m.group(2).strip()
        return m.group(0)

    resultat = texte
    for _ in range(10):
        nouveau = _RE_VAR.sub(_remplacer, resultat)
        if nouveau == resultat:
            break
        resultat = nouveau
    return resultat


def resoudre_variables_css(css: str | None, theme: Theme | None = None) -> str:
    """CSS avec les ``var()`` résolues pour les moteurs natifs."""
    texte = _sans_commentaires(str(css or ""))
    return resoudre_variables(texte, variables_css(texte, theme))


def surcharge_image_couverture(css: str | None) -> bool:
    """Vrai si le CSS de l'agent place sa propre image de fond sur ``.cover``."""
    for selecteur, declarations in _blocs(css or ""):
        morceaux = [s.strip().lower() for s in selecteur.split(",")]
        if not any(".cover" in morceau for morceau in morceaux):
            continue
        brut = (
            declarations.get("background-image")
            or declarations.get("background")
            or ""
        ).lower()
        if "url(" in brut:
            return True
    return False


def analyser_theme_css(css: str | None) -> dict[str, str]:
    """Réglages de thème lisibles dans un CSS (variables + body + titres).

    Retourne les clés ``primary``, ``accent``, ``soft``, ``callout``, ``fond``,
    ``texte``, ``police_titres``, ``police_texte`` — uniquement celles trouvées.
    """
    texte = str(css or "")
    variables: dict[str, str] = {}
    motif_racine = (
        r":root|(?:^|,)\s*(?:html|body|\*|\.document|\.page-corps|"
        r"\.page-couverture)\s*(?:,|$)"
    )
    for selecteur, declarations in _blocs(texte):
        if not re.search(motif_racine, selecteur, re.I):
            continue
        for propriete, valeur in declarations.items():
            if propriete.startswith("--"):
                variables[propriete.lower()] = valeur.strip()

    reglages: dict[str, str] = {}
    for cle, alias in _ALIAS_VARIABLES.items():
        for nom in alias:
            if nom in variables:
                reglages[cle] = variables[nom]
                break

    # Styles de base écrits directement sur body/html (sans variable).
    for selecteur, declarations in _blocs(texte):
        morceaux = [s.strip().lower() for s in selecteur.split(",")]
        selecteurs_racine = {
            ":root", "html", "body", ".document", ".page-corps", ".page-couverture"
        }
        if any(s in selecteurs_racine for s in morceaux):
            if "police_texte" not in reglages and declarations.get("font-family"):
                reglages["police_texte"] = declarations["font-family"]
            if "texte" not in reglages and declarations.get("color"):
                reglages["texte"] = declarations["color"]
            if "fond" not in reglages and (
                declarations.get("background-color") or declarations.get("background")
            ):
                brut = declarations.get("background-color") or declarations.get("background")
                for jeton in str(brut).split():
                    if normaliser_couleur(jeton):
                        reglages["fond"] = jeton
                        break
        if any(s in {"h1", "h2", ".cover-title", ".cover h1"} for s in morceaux):
            if "police_titres" not in reglages and declarations.get("font-family"):
                reglages["police_titres"] = declarations["font-family"]

    normalises: dict[str, str] = {}
    for cle, valeur in reglages.items():
        if cle in ("police_titres", "police_texte"):
            police = normaliser_famille_police(valeur)
            if police:
                normalises[cle] = police
        else:
            couleur = normaliser_couleur(valeur)
            if couleur:
                normalises[cle] = couleur
    return normalises


def appliquer_theme_css(theme: Theme, css: str | None, *, nom: str | None = None) -> Theme:
    """Applique au thème les variables CSS trouvées (les dernières gagnent)."""
    reglages = analyser_theme_css(css)
    if not reglages:
        return theme
    change = {cle: valeur for cle, valeur in reglages.items() if cle in Theme.__dataclass_fields__}
    if nom:
        change["nom"] = nom
    return replace(theme, **change) if change else theme


def _longueur_mm(valeur: str) -> float | None:
    m = _RE_LONGUEUR.match(str(valeur or "").strip())
    if not m:
        return None
    nombre = float(m.group(1))
    unite = (m.group(2) or "mm").lower()
    if unite == "mm":
        return nombre
    if unite == "cm":
        return nombre * 10
    if unite == "in":
        return nombre * 25.4
    if unite == "pt":
        return nombre * 25.4 / 72
    if unite == "px":
        return nombre * 25.4 / 96
    return None


def sans_regles_page(css: str | None) -> str:
    """Retire les blocs ``@page`` d'un CSS (la couverture garde ses marges 0).

    Le corps d'un PDF utilise les marges tirées de ``@page`` ; la couverture,
    rendue à part, doit rester pleine page. Les règles ``@page`` imbriquées
    (margin boxes) sont retirées avec leur bloc par comptage d'accolades.
    """
    texte = _sans_commentaires(str(css or ""))
    morceaux: list[str] = []
    position = 0
    for m in re.finditer(r"@page\b", texte, re.I):
        if m.start() < position:
            continue
        i = m.end()
        while i < len(texte) and texte[i] not in "{;":
            i += 1
        if i >= len(texte):
            break
        morceaux.append(texte[position:m.start()])
        if texte[i] == ";":
            position = i + 1
            continue
        profondeur = 0
        j = i
        while j < len(texte):
            if texte[j] == "{":
                profondeur += 1
            elif texte[j] == "}":
                profondeur -= 1
                if profondeur == 0:
                    j += 1
                    break
            j += 1
        position = j
    morceaux.append(texte[position:])
    return "".join(morceaux).strip()


def parametres_page(css: str | None) -> dict[str, float] | None:
    """Marges ``@page`` en millimètres (haut, droite, bas, gauche), ou ``None``.

    Seules les marges sont reprises : le format et l'orientation restent les
    paramètres explicites de l'outil (``orientation='portrait'|'paysage'``).
    """
    texte = _sans_commentaires(str(css or ""))
    for m in re.finditer(r"@page[^{]*\{([^{}]*)\}", texte, re.S):
        declarations = parse_declarations(m.group(1))
        brut = declarations.get("margin")
        if not brut:
            cotes_margin = ("margin-top", "margin-right", "margin-bottom", "margin-left")
            if not any(k in declarations for k in cotes_margin):
                continue
            valeurs = {"top": "0", "right": "0", "bottom": "0", "left": "0"}
        else:
            jetons = str(brut).split()
            if len(jetons) == 1:
                valeurs = {c: jetons[0] for c in ("top", "right", "bottom", "left")}
            elif len(jetons) == 2:
                valeurs = {
                    "top": jetons[0], "bottom": jetons[0],
                    "right": jetons[1], "left": jetons[1],
                }
            elif len(jetons) == 3:
                valeurs = {
                    "top": jetons[0], "right": jetons[1],
                    "left": jetons[1], "bottom": jetons[2],
                }
            else:
                valeurs = {
                    "top": jetons[0], "right": jetons[1],
                    "bottom": jetons[2], "left": jetons[3],
                }
        for cote in ("top", "right", "bottom", "left"):
            specifique = declarations.get(f"margin-{cote}")
            if specifique:
                valeurs[cote] = specifique
        convertis: dict[str, float] = {}
        for cote, valeur in valeurs.items():
            mm = _longueur_mm(valeur)
            if mm is not None:
                convertis[cote] = max(8.0, min(60.0, mm))
        if len(convertis) == 4:
            return convertis
    return None


def inliner_images_css(
    css: str,
    recuperer: Callable[[str], str],
    avertissements: list[str] | None = None,
) -> str:
    """Remplace chaque ``url(http…)`` par la data URI rendue par ``recuperer``.

    ``recuperer`` reçoit l'URL et retourne une data URI, ou lève une exception
    (URL refusée, hôte injoignable, contenu non image). En cas d'échec, l'URL
    est remplacée par ``none`` et l'avertissement est ajouté : le document se
    rend sans l'image, jamais avec une requête réseau au moment du rendu.
    """
    constats: list[str] = avertissements if avertissements is not None else []

    def _remplacer(morceau: re.Match[str]) -> str:
        brut = (morceau.group(2) or "").strip()
        if not brut.lower().startswith(("http://", "https://")):
            return morceau.group(0)
        try:
            data_uri = recuperer(brut)
        except Exception as erreur:  # noqa: BLE001 - la cause est reprise
            constats.append(
                f"Image de fond non intégrée ({type(erreur).__name__}) : "
                f"{brut[:160]} — {str(erreur)[:160]}"
            )
            return "none"
        return f'url("{data_uri}")'

    return _RE_URL.sub(_remplacer, css or "")
