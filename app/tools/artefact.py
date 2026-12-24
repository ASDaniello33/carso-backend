"""Outil ``render_artefact`` : l'agent CONTRÔLE son artefact sans image.

L'outil ne lit aucune donnée CARSO et n'écrit rien : il exécute le HTML/CSS/JS
fourni par l'agent dans Chromium hors ligne (voir
``app/documents/artefact_visuel.py``) et renvoie un **diagnostic texte** —
mesures (hauteur, largeur du contenu, débordement horizontal, ressources
bloquées) et journaux d'erreur (``erreurs_js``, ``erreurs_console``).

Décision du 23/12 : plus aucune capture PNG. L'affichage de l'application ne
dépend plus de ce diagnostic — l'interface affiche l'artefact dès que l'appel
d'outil est complet.

Plusieurs applications par run : chaque appel porte un ``artefact_id``. Un
appel avec un nouvel identifiant ouvre un **nouveau** bloc dans le fil ; un
appel avec un identifiant déjà affiché **remplace** ce bloc en place. Pour
corriger une ligne ou un bloc sans régénérer le code, l'agent appelle
``corriger_artefact`` : le code retenu (``app/documents/registre_artefacts``)
est modifié par remplacement de texte exact puis réaffiché en place.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, StringConstraints

from app.core.errors import GenerationError
from app.documents.registre_artefacts import CodeArtefact, code_de, enregistrer
from app.tools.base import TypedTool

#: Bornes de service : un artefact plus long n'est pas exécuté (coût mémoire et
#: risque de boucle JS), l'erreur indique la borne.
CSS_MAX = 200_000
HTML_MAX = 200_000
JS_FONCTIONS_MAX = 100_000
EXPRESSION_JS_MAX = 10_000
EXPRESSIONS_MAX = 40

ExpressionJs = Annotated[str, StringConstraints(max_length=EXPRESSION_JS_MAX)]
ID_MAX = 64

#: Champs texte qu'une correction peut viser.
CHAMPS_CORRIGEABLES = ("css", "html", "jsFunctions")


class RenderArtefactInput(BaseModel):
    """Mêmes contenus que ``generateSandboxedUi`` + identifiant, thème et largeur."""

    artefact_id: str | None = Field(
        default=None,
        max_length=ID_MAX,
        description=(
            "Identifiant de l'application (ex. « simulateur_prix »). Un nouvel "
            "identifiant crée un nouveau bloc dans la conversation ; le même "
            "identifiant remplace le bloc existant en place."
        ),
    )
    css: str = Field(
        default="",
        max_length=CSS_MAX,
        description="Tous les styles CSS de l'artefact.",
    )
    html: str = Field(
        min_length=1,
        max_length=HTML_MAX,
        description="Balisage du corps de l'artefact (obligatoire).",
    )
    jsFunctions: str | None = Field(
        default=None,
        max_length=JS_FONCTIONS_MAX,
        description="Fonctions JavaScript de l'artefact.",
    )
    jsExpressions: list[ExpressionJs] = Field(
        default_factory=list,
        max_length=EXPRESSIONS_MAX,
        description=(
            "Instructions d'initialisation JavaScript, appliquées après jsFunctions."
        ),
    )
    largeur: int = Field(
        default=360,
        ge=240,
        le=1_200,
        description=(
            "Largeur simulée en pixels : 360 (défaut) pour le panneau du chat ; "
            "1 000 pour l'onglet Application de l'Agent Statistique."
        ),
    )
    theme: Literal["clair", "sombre"] = Field(
        default="clair",
        description="Thème de l'application à simuler : « clair » (défaut) ou « sombre ».",
    )


def _avertissements(rendu: Any) -> list[str]:
    """Défauts lisibles, dans l'ordre où l'agent doit les corriger."""
    liste: list[str] = []
    if rendu.debordement_horizontal:
        liste.append(
            f"Débordement horizontal : contenu de {rendu.largeur_contenu}px pour "
            f"une largeur de {rendu.largeur}px — un élément sort du panneau."
        )
    if rendu.ressources_bloquees:
        liste.append(
            f"{rendu.ressources_bloquees} ressource(s) externe(s) bloquée(s) "
            "(exécution hors ligne) : les bibliothèques CDN et images http(s) ne "
            "sont pas chargées."
        )
    if rendu.erreurs_js:
        liste.append(
            "Erreur(s) JavaScript non rattrapée(s) : "
            + " | ".join(rendu.erreurs_js[:5])
        )
    if rendu.erreurs_console:
        liste.append(
            "Journal console (erreur/avertissement) : "
            + " | ".join(rendu.erreurs_console[:5])
        )
    return liste


def _cle_artefact(payload: dict[str, Any], defaut: str) -> str:
    """Identifiant d'affichage : celui de l'agent, sinon un repli stable."""
    brut = str(payload.get("artefact_id") or "").strip()
    return brut[:ID_MAX] or defaut


def _diagnostic(code: CodeArtefact, *, largeur: int, theme: str) -> Any:
    """Exécute le code hors ligne ; une panne de rendu devient un message."""
    from app.documents.artefact_visuel import diagnostiquer_artefact

    return diagnostiquer_artefact(
        css=code.css,
        html=code.html,
        js_functions=code.js_functions,
        js_expressions=list(code.js_expressions),
        largeur=largeur,
        theme=theme,
    )


def _resultat(code: CodeArtefact, rendu: Any, *, cle: str) -> dict[str, Any]:
    """Champs communs du diagnostic (aucune image, aucune copie du code)."""
    return {
        "ok": True,
        "artefact_id": cle,
        "largeur": rendu.largeur,
        "theme": rendu.theme,
        "hauteur_totale": rendu.hauteur_totale,
        "largeur_contenu": rendu.largeur_contenu,
        "debordement_horizontal": rendu.debordement_horizontal,
        "ressources_externes_bloquees": rendu.ressources_bloquees,
        "erreurs_js": list(rendu.erreurs_js),
        "erreurs_console": list(rendu.erreurs_console),
        "avertissements": _avertissements(rendu),
    }


def executer_render_artefact(payload: dict[str, Any]) -> dict[str, Any]:
    """Handler de l'outil : exécute l'artefact et renvoie son diagnostic.

    Le résultat ne contient aucune image : un fournisseur de modèle texte ne
    peut donc plus refuser la requête. L'interface affiche l'artefact avec les
    arguments de l'appel dès sa fin, sans attendre ce résultat. Le code est
    retenu sous ``artefact_id`` pour une correction ciblée ultérieure.
    """
    try:
        from app.documents.artefact_visuel import diagnostiquer_artefact
    except ImportError as erreur:  # pragma: no cover - dépend de l'extra documents
        raise GenerationError(
            "Diagnostic de l'artefact indisponible : Playwright n'est pas "
            "installé sur ce serveur."
        ) from erreur

    code = CodeArtefact(
        css=str(payload.get("css") or ""),
        html=str(payload.get("html") or ""),
        js_functions=str(payload.get("jsFunctions") or ""),
        js_expressions=tuple(str(e) for e in (payload.get("jsExpressions") or [])),
    )
    cle = _cle_artefact(payload, "artefact")
    rendu = _diagnostic(
        code,
        largeur=int(payload.get("largeur") or 360),
        theme=str(payload.get("theme") or "clair"),
    )
    enregistrer(cle, code)

    message = (
        f"Artefact « {cle} » exécuté hors ligne ; l'interface l'affiche déjà : "
        "ne recopie pas le code dans ta réponse. "
        "Aucune image n'est renvoyée : contrôle les mesures et les journaux "
        "ci-dessous (erreurs JavaScript, journal console, débordement "
        "horizontal, ressources bloquées). "
        f"Pour corriger quelques lignes sans tout réécrire, appelle "
        f"corriger_artefact avec artefact_id=\"{cle}\". "
        "L'exécution est hors ligne : aucune ressource externe n'est chargée."
    )

    return {**_resultat(code, rendu, cle=cle), "message": message}


def build_render_artefact_tool() -> TypedTool:
    """Construit l'outil ``render_artefact`` (lecture seule, texte uniquement)."""
    return TypedTool(
        name="render_artefact",
        description=(
            "Exécute un artefact interactif (application HTML/CSS/JS) dans un "
            "navigateur headless HORS LIGNE, l'AFFICHE dans l'interface dès la "
            "fin de l'appel et renvoie un diagnostic texte : mesures, "
            "débordement horizontal, ressources externes bloquées, erreurs "
            "JavaScript (erreurs_js) et journal console (erreurs_console). "
            "Aucune image n'est renvoyée. Écris le code UNE SEULE FOIS par "
            "version et ne le recopie pas dans ta réponse. Appelle-le avec "
            "tout le code : css, html, jsFunctions, jsExpressions. "
            "L'interface (panneau du chat ; "
            "onglet Application de la page Rapports pour l'Agent Statistique) "
            "affiche l'artefact à la fin de l'appel : n'écris jamais le code "
            "dans ta réponse et n'appelle pas generateSandboxedUi. Pour "
            "corriger, rappelle l'outil avec le code complet corrigé : "
            "l'affichage est remplacé en place, sans doublon. largeur=360 "
            "(défaut) pour le chat, 1000 pour l'Agent Statistique ; "
            "theme='clair' (défaut) ou 'sombre' pour l'exécution. Les "
            "ressources externes (CDN, http(s)) sont bloquées : le HTML/CSS/JS "
            "doit être autonome."
        ),
        handler=executer_render_artefact,
        input_schema=RenderArtefactInput,
        tags=("artefact", "inspection"),
        multimodal=False,
    )


class CorrigerArtefactInput(BaseModel):
    """Correction ciblée : un texte exact remplacé par un autre."""

    artefact_id: str = Field(
        min_length=1,
        max_length=ID_MAX,
        description="Identifiant de l'application à corriger (celui de render_artefact).",
    )
    champ: Literal["html", "css", "jsFunctions"] = Field(
        default="html",
        description="Partie du code à modifier : « html » (défaut), « css » ou « jsFunctions ».",
    )
    remplacement: str = Field(
        min_length=1,
        max_length=HTML_MAX,
        description=(
            "Texte EXACT à remplacer, copié du code affiché : une ligne, un bloc "
            "ou un attribut. Assez long pour être unique."
        ),
    )
    nouveau: str = Field(
        default="",
        description="Texte qui remplace (vide = suppression du bloc).",
    )
    theme: Literal["clair", "sombre"] = Field(default="clair")
    largeur: int = Field(default=360, ge=240, le=1_200)


def executer_corriger_artefact(payload: dict[str, Any]) -> dict[str, Any]:
    """Remplace un bloc ou une ligne du code retenu, puis le réaffiche.

    Aucune régénération complète : le code retenu pour cet ``artefact_id`` est
    modifié par remplacement de texte exact. Le résultat porte le **code
    complet corrigé** : l'interface remplace alors le bloc existant en place
    (même identifiant), sans doublure dans la conversation.
    """
    cle = str(payload.get("artefact_id") or "").strip()[:ID_MAX]
    champ = str(payload.get("champ") or "html")
    ancien = str(payload.get("remplacement") or "")
    nouveau = str(payload.get("nouveau") or "")
    if champ not in CHAMPS_CORRIGEABLES:
        raise GenerationError(
            f"Champ inconnu « {champ} » : choisis html, css ou jsFunctions."
        )
    if not ancien:
        raise GenerationError(
            "Le paramètre remplacement est vide : indique le texte exact à remplacer."
        )
    code = code_de(cle)
    if code is None:
        raise GenerationError(
            f"Aucun artefact « {cle} » dans ce run : appelle d'abord "
            "render_artefact avec artefact_id et le code complet."
        )
    occurrences = code.champ(champ).count(ancien)
    if occurrences == 0:
        raise GenerationError(
            f"Texte non trouvé dans {champ} de « {cle} » : copie-le exactement "
            "(espaces compris) ou appelle render_artefact avec le code complet."
        )
    corrige = code.remplacer_texte(champ, ancien, nouveau)
    rendu = _diagnostic(
        corrige,
        largeur=int(payload.get("largeur") or 360),
        theme=str(payload.get("theme") or "clair"),
    )
    enregistrer(cle, corrige)
    resultat = _resultat(corrige, rendu, cle=cle)
    resultat.update(
        {
            "champ": champ,
            "remplacements": 1,
            "autres_occurrences": max(occurrences - 1, 0),
            "code": {
                "css": corrige.css,
                "html": corrige.html,
                "jsFunctions": corrige.js_functions,
                "jsExpressions": list(corrige.js_expressions),
            },
            "message": (
                f"Bloc remplacé dans {champ} de « {cle} » ; l'interface affiche "
                "la version corrigée au même endroit. Ne recopie pas le code."
                + (
                    f" {occurrences - 1} autre(s) occurrence(s) du même texte "
                    "n'ont pas été modifiées."
                    if occurrences > 1
                    else ""
                )
            ),
        }
    )
    return resultat


def build_corriger_artefact_tool() -> TypedTool:
    """Construit l'outil ``corriger_artefact`` (correction ciblée, texte seul)."""
    return TypedTool(
        name="corriger_artefact",
        description=(
            "Corrige un bloc ou une ligne d'une application déjà affichée, sans "
            "régénérer tout le code. Donne artefact_id (celui de "
            "render_artefact), champ ('html', 'css' ou 'jsFunctions'), "
            "remplacement (le texte EXACT à remplacer, copié du code, assez "
            "long pour être unique) et nouveau (le texte qui remplace ; vide = "
            "suppression). L'interface remplace le bloc existant en place, au "
            "même endroit de la conversation, et renvoie le diagnostic "
            "(erreurs JavaScript, journal console, débordement). Utilise-le "
            "pour une retouche ; appelle render_artefact pour une application "
            "nouvelle ou une refonte complète."
        ),
        handler=executer_corriger_artefact,
        input_schema=CorrigerArtefactInput,
        tags=("artefact", "inspection"),
        multimodal=False,
    )


__all__ = [
    "CHAMPS_CORRIGEABLES",
    "CorrigerArtefactInput",
    "EXPRESSIONS_MAX",
    "EXPRESSION_JS_MAX",
    "HTML_MAX",
    "ID_MAX",
    "JS_FONCTIONS_MAX",
    "RenderArtefactInput",
    "build_corriger_artefact_tool",
    "build_render_artefact_tool",
    "executer_corriger_artefact",
    "executer_render_artefact",
]
