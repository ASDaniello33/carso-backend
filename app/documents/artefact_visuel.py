"""Diagnostic d'un artefact interactif (Open Generative UI), sans image.

L'agent écrit une application HTML/CSS/JS dans le chat. L'outil
``render_artefact`` l'ouvre dans Chromium hors ligne avec le même cadre que
l'interface CARSO et renvoie **un diagnostic texte** :

- largeur du panneau du chat (360 px par défaut) ou de l'onglet Application
  (1 000 px pour l'Agent Statistique) ;
- variables ``--carso-*`` du thème clair ou sombre, identiques à
  ``frontend/src/lib/agents/artifact-style.ts`` ;
- même règle de dépassement horizontal (``overflow-x: auto``) et même marge
  basse que le cadre CARSO ;
- le HTML, ``jsFunctions`` puis chaque expression de ``jsExpressions`` sont
  exécutés comme dans la sandbox CopilotKit ;
- mesures utiles (hauteur, largeur du contenu, débordement) et **journaux
  d'erreur** : erreurs JavaScript non rattrapées (``pageerror``) et messages
  ``console.error`` / ``console.warn``.

**Pas de capture d'image (décision du 23/12).** Les captures coûtaient une à
quatre secondes par appel et faisaient refuser la requête entière par un
fournisseur dont le modèle n'accepte pas les images (HTTP 400 mesuré), ce qui
bloquait le run. L'agent ne vérifie donc plus le rendu « à l'œil » : il lit les
mesures et les erreurs, corrige le code et rappelle l'outil. L'interface
affiche l'artefact dès que les arguments sont complets, sans attendre ce
diagnostic.

Sécurité : aucun réseau (les ressources externes — CDN, images http(s) — sont
bloquées et comptées), aucun accès au système, téléchargements refusés,
dialogues fermés automatiquement. Rien n'est écrit sur le disque.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.core.errors import GenerationError
from app.documents.navigateur import (
    NavigateurIndisponible,
    bloquer_reseau,
    sans_chemin,
)
from app.documents.navigateur_partage import rendre_avec_navigateur_partage

#: Largeurs admises : panneau du chat (≥ 240) à onglet Application (≤ 1200).
LARGEUR_MIN = 240
LARGEUR_MAX = 1_200

#: Hauteur de fenêtre simulée pendant les mesures (aucune capture n'en dépend).
HAUTEUR_FENETRE = 800

TIMEOUT_PAGE_MS = 8_000
TIMEOUT_NAVIGATION_MS = 10_000

#: Nombre maximal de messages gardés par catégorie (borne de sortie d'outil).
ERREURS_MAX = 8

#: Taille maximale d'un message de journal renvoyé à l'agent.
LONGUEUR_MESSAGE_MAX = 240

#: Palettes copiées de ``frontend/src/lib/agents/artifact-style.ts`` (test de
#: cohérence dans ``tests/test_render_artefact.py`` : les deux doivent rester
#: alignées à la main, le front et le back ne partagent pas de module CSS).
PALETTES: dict[str, dict[str, str]] = {
    "light": {
        "--carso-fond": "oklch(0.985 0.003 240)",
        "--carso-surface": "oklch(1 0 0)",
        "--carso-surface-douce": "oklch(0.96 0.006 240)",
        "--carso-surface-accent": "oklch(0.94 0.02 245)",
        "--carso-texte": "oklch(0.22 0.03 250)",
        "--carso-texte-doux": "oklch(0.5 0.02 250)",
        "--carso-bord": "oklch(0.91 0.008 240)",
        "--carso-accent": "oklch(0.55 0.17 250)",
        "--carso-accent-texte": "oklch(0.99 0.005 240)",
        "--carso-succes": "oklch(0.58 0.14 155)",
        "--carso-alerte": "oklch(0.72 0.15 75)",
        "--carso-danger": "oklch(0.58 0.22 27)",
    },
    "dark": {
        "--carso-fond": "oklch(0.16 0.025 255)",
        "--carso-surface": "oklch(0.2 0.028 255)",
        "--carso-surface-douce": "oklch(0.24 0.028 254)",
        "--carso-surface-accent": "oklch(0.28 0.035 250)",
        "--carso-texte": "oklch(0.93 0.008 240)",
        "--carso-texte-doux": "oklch(0.68 0.015 245)",
        "--carso-bord": "oklch(0.33 0.025 252)",
        "--carso-accent": "oklch(0.62 0.16 245)",
        "--carso-accent-texte": "oklch(0.14 0.02 255)",
        "--carso-succes": "oklch(0.68 0.13 155)",
        "--carso-alerte": "oklch(0.76 0.14 75)",
        "--carso-danger": "oklch(0.62 0.2 25)",
    },
}

#: Vocabulaire public (français) → clé de palette.
THEMES: dict[str, str] = {"clair": "light", "sombre": "dark"}


@dataclass(frozen=True, slots=True)
class DiagnosticArtefact:
    """Mesures et journaux d'un artefact exécuté hors ligne (aucune image)."""

    largeur: int
    theme: str
    hauteur_totale: int
    largeur_contenu: int
    debordement_horizontal: bool
    ressources_bloquees: int
    erreurs_js: tuple[str, ...]
    erreurs_console: tuple[str, ...]


def css_cadre(theme: str) -> str:
    """Feuille CARSO ajoutée après le CSS de l'artefact, pour le thème choisi."""
    cle = THEMES.get(theme, "light")
    palette = PALETTES[cle]
    variables = "\n".join(f"  {nom}: {valeur};" for nom, valeur in palette.items())
    return "\n".join(
        [
            "/* CARSO — cadre de l'artefact interactif (diagnostic). */",
            f":root {{\n  color-scheme: {cle};\n{variables}\n}}",
            "*, *::before, *::after {",
            "  box-sizing: border-box;",
            "  scrollbar-width: thin;",
            "  scrollbar-color: var(--carso-bord) transparent;",
            "}",
            "html:root {",
            "  background: var(--carso-fond);",
            "  overflow-x: auto !important;",
            "  overflow-y: hidden !important;",
            "  scrollbar-width: thin;",
            "  scrollbar-color: var(--carso-bord) transparent;",
            "}",
            "html body {",
            "  background: var(--carso-fond) !important;",
            "  color: var(--carso-texte) !important;",
            "  max-width: 100%;",
            "  overflow: visible !important;",
            "  margin-bottom: 14px !important;",
            "}",
            "img, video { max-width: 100%; height: auto; }",
            ".tableau-defilant {",
            "  max-width: 100% !important;",
            "  overflow-x: auto !important;",
            "  scrollbar-width: thin;",
            "  scrollbar-color: var(--carso-bord) transparent;",
            "}",
        ]
    )


def document_html(*, css: str, html: str, theme: str) -> str:
    """Document complet autonome : palette + CSS de l'artefact + corps HTML."""
    return (
        '<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<style>{css_cadre(theme)}\n{css}</style></head>"
        f"<body>{html}</body></html>"
    )


_MESURE_JS = """() => {
  const body = document.body;
  const html = document.documentElement;
  const style = getComputedStyle(body);
  const hauteurBody = body.scrollHeight
    + (parseFloat(style.marginTop) || 0)
    + (parseFloat(style.marginBottom) || 0);
  return {
    hauteur: Math.ceil(Math.max(hauteurBody, html.scrollHeight)),
    largeur_contenu: Math.max(html.scrollWidth, body.scrollWidth),
    largeur_client: html.clientWidth,
  };
}"""


def _erreur_lisible(erreur: object) -> str:
    texte = sans_chemin(str(erreur)).replace("\n", " ").strip()
    return texte[:LONGUEUR_MESSAGE_MAX] or type(erreur).__name__


def _executer_script(page: Any, script: str, origine: str, erreurs: list[str]) -> None:
    """Exécute un script comme la sandbox ; une erreur est notée, pas fatale."""
    try:
        page.add_script_tag(content=script)
    except Exception as erreur:  # noqa: BLE001 - une erreur JS de l'artefact est un constat
        if len(erreurs) < ERREURS_MAX:
            erreurs.append(f"{origine}: {_erreur_lisible(erreur)}")


def _noter(liste: list[str], message: str) -> None:
    if len(liste) < ERREURS_MAX and message.strip():
        liste.append(_erreur_lisible(message))


def _rendre_sync(
    navigateur: Any,
    *,
    css: str,
    html: str,
    js_functions: str,
    js_expressions: list[str],
    largeur: int,
    theme: str,
) -> DiagnosticArtefact:
    """Exécute l'artefact dans le Chromium partagé et lit ses mesures."""
    erreurs: list[str] = []
    console: list[str] = []
    bloquees = [0]
    contexte = navigateur.new_context(
        viewport={"width": largeur, "height": HAUTEUR_FENETRE},
        device_scale_factor=1,
        java_script_enabled=True,
        accept_downloads=False,
        service_workers="block",
        locale="fr-FR",
        color_scheme="dark" if theme == "sombre" else "light",
    )
    try:
        page = contexte.new_page()
        page.set_default_timeout(TIMEOUT_PAGE_MS)
        page.set_default_navigation_timeout(TIMEOUT_NAVIGATION_MS)
        page.on("dialog", lambda dialogue: dialogue.dismiss())
        page.on("pageerror", lambda erreur: _noter(erreurs, _erreur_lisible(erreur)))

        def sur_console(message: Any) -> None:
            if message.type in ("error", "warning"):
                _noter(console, f"{message.type}: {message.text}")

        page.on("console", sur_console)
        bloquer_reseau(page, lambda _url: bloquees.__setitem__(0, bloquees[0] + 1))
        page.set_content(
            document_html(css=css, html=html, theme=theme),
            wait_until="load",
            timeout=TIMEOUT_NAVIGATION_MS,
        )
        if js_functions.strip():
            _executer_script(page, js_functions, "jsFunctions", erreurs)
        for index, expression in enumerate(js_expressions):
            if expression.strip():
                _executer_script(
                    page, expression, f"jsExpressions[{index}]", erreurs
                )
        page.wait_for_timeout(250)
        try:
            page.evaluate(
                "() => (document.fonts && document.fonts.ready)"
                " ? document.fonts.ready.then(() => true) : true"
            )
        except Exception:  # noqa: BLE001 - les polices ne changent pas le diagnostic
            pass
        mesures = page.evaluate(_MESURE_JS)
        hauteur_totale = max(int(mesures["hauteur"]), 1)
        largeur_contenu = int(mesures["largeur_contenu"])
        largeur_client = int(mesures["largeur_client"]) or largeur
        return DiagnosticArtefact(
            largeur=largeur,
            theme=theme,
            hauteur_totale=hauteur_totale,
            largeur_contenu=largeur_contenu,
            debordement_horizontal=largeur_contenu > largeur_client + 2,
            ressources_bloquees=bloquees[0],
            erreurs_js=tuple(erreurs),
            erreurs_console=tuple(console),
        )
    finally:
        contexte.close()


def diagnostiquer_artefact(
    *,
    css: str = "",
    html: str,
    js_functions: str = "",
    js_expressions: list[str] | None = None,
    largeur: int = 360,
    theme: str = "clair",
) -> DiagnosticArtefact:
    """Exécute un artefact hors ligne et renvoie ses mesures et ses erreurs.

    Raises:
        GenerationError: contenu invalide, navigateur indisponible ou exécution
            impossible — message lisible, sans chemin du serveur.
    """
    html_propre = str(html or "")
    if not html_propre.strip():
        raise GenerationError(
            "Diagnostic de l'artefact impossible : le paramètre html est vide."
        )
    largeur = max(LARGEUR_MIN, min(LARGEUR_MAX, int(largeur)))
    theme_propre = theme if theme in THEMES else "clair"
    expressions = [str(expression) for expression in (js_expressions or [])]
    try:
        return rendre_avec_navigateur_partage(
            _rendre_sync,
            css=str(css or ""),
            html=html_propre,
            js_functions=str(js_functions or ""),
            js_expressions=expressions,
            largeur=largeur,
            theme=theme_propre,
        )
    except GenerationError:
        raise
    except NavigateurIndisponible as erreur:
        raise GenerationError(
            f"Diagnostic de l'artefact impossible : {sans_chemin(str(erreur))}"
        ) from erreur
    except Exception as erreur:  # noqa: BLE001 - cause nommée pour l'agent
        raise GenerationError(
            f"Diagnostic de l'artefact impossible ({type(erreur).__name__}) : "
            f"{_erreur_lisible(erreur)}"
        ) from erreur


__all__ = [
    "DiagnosticArtefact",
    "ERREURS_MAX",
    "HAUTEUR_FENETRE",
    "LARGEUR_MAX",
    "LARGEUR_MIN",
    "LONGUEUR_MESSAGE_MAX",
    "PALETTES",
    "THEMES",
    "css_cadre",
    "diagnostiquer_artefact",
    "document_html",
]
