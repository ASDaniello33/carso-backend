"""Résolution CSS pour les moteurs natifs (DOCX, XLSX).

Le PDF est rendu par Chromium : il comprend tout le CSS. Word et Excel n'ont
pas de moteur CSS ; ce module calcule, pour chaque élément HTML, le style
**explicite** qui le vise (règles ``<style>`` + attribut ``style=``, héritage
des propriétés héritables) et le met à disposition des renderers, qui
traduisent les propriétés utiles en objets natifs.

La cascade et les unités viennent de ``app.documents.html_to_docx``
(``Stylesheet``, ``compute_style``) : une seule vérité pour lire le CSS dans
tout le paquet documentaire.
"""

from __future__ import annotations

from typing import Any

from bs4 import BeautifulSoup, Tag

from app.documents.html_to_docx import (
    INHERITABLE_PROPS,
    Stylesheet,
    compute_style,
    default_root_style,
    parse_declarations,
)

from .css_agent import resoudre_variables, variables_css
from .themes import Theme

__all__ = ["ResolveurCSS"]

#: Propriétés dont la valeur explicitement écrite est retenue par l'héritage.
_CSS_PAR_HERITAGE = tuple(INHERITABLE_PROPS)


class ResolveurCSS:
    """Styles résolus d'un document, consultables par élément HTML.

    Usage :
        resolveur = ResolveurCSS(css_total, theme)
        resolveur.enregistrer(soup_corps)
        style = resolveur.style(el)  # dict ou None
    """

    def __init__(self, css: str | None, theme: Theme) -> None:
        self._variables = variables_css(css or "", theme)
        self.feuille = Stylesheet(resoudre_variables(css or "", self._variables))
        self.theme = theme
        self.styles: dict[int, dict[str, Any]] = {}
        self._style_body: dict[str, Any] | None = None

    # ------------------------------------------------------------------ styles
    def _style_racine(self, parent: dict[str, Any]) -> dict[str, Any]:
        base = dict(parent)
        base.setdefault("color", None)
        base.setdefault("font-size-pt", 10.5)
        base.setdefault("font-family", None)
        base.setdefault("text-align", None)
        base.setdefault("line-height", None)
        base.setdefault("font-weight", "normal")
        base.setdefault("font-style", "normal")
        base.setdefault("text-decoration", "none")
        base["_explicites"] = set()
        base["_herite_explicite"] = set()
        return base

    def _style_body_calcule(self) -> dict[str, Any]:
        if self._style_body is not None:
            return self._style_body
        racine = default_root_style()
        racine["font-size-pt"] = 10.5
        racine["color"] = None
        racine["font-family"] = None
        soup = BeautifulSoup("<body></body>", "html.parser")
        corps = soup.body
        assert corps is not None
        style = self._calculer(corps, racine)
        self._style_body = style
        return style

    def _calculer(self, el: Tag, parent_style: dict[str, Any]) -> dict[str, Any]:
        style = compute_style(el, parent_style, self.feuille)
        decls = self.feuille.match(el)
        inline = el.get("style")
        if inline:
            inline_resolu = resoudre_variables(str(inline), self._variables)
            decls = {**decls, **parse_declarations(inline_resolu)}
        explicites = set(decls)
        herite_parent = set(parent_style.get("_herite_explicite") or set())
        herite = set(herite_parent)
        for propriete in explicites:
            if propriete in _CSS_PAR_HERITAGE:
                herite.add(propriete)
        # ``background-image`` n'est pas lu par compute_style : on l'extrait.
        image_fond = ""
        brut_fond = decls.get("background-image") or decls.get("background") or ""
        image_fond = _url_dans(brut_fond)
        style["background-image"] = image_fond
        style["_explicites"] = explicites
        style["_herite_explicite"] = herite
        # Déclarations brutes résolues (variables comprises) : les moteurs s'y
        # réfèrent quand ``compute_style`` omet une propriété isolée (ex.
        # ``border-left-color`` sans largeur de bordure).
        style["_declarations"] = decls
        return style

    def _parcourir(self, el: Tag, parent_style: dict[str, Any]) -> None:
        style = self._calculer(el, parent_style)
        self.styles[id(el)] = style
        for enfant in el.find_all(True, recursive=False):
            self._parcourir(enfant, style)

    def enregistrer(self, soup: BeautifulSoup | Tag) -> None:
        """Calcule les styles de toute une soupe HTML (``body`` compris)."""
        body_style = self._style_body_calcule()
        if isinstance(soup, BeautifulSoup):
            racine = soup.body or soup.html
            if racine is None:
                # Fragment sans <html> (corps du document) : chaque élément de
                # premier niveau hérite du style de ``body``.
                for enfant in soup.find_all(True, recursive=False):
                    self._parcourir(enfant, body_style)
                return
        else:
            racine = soup
        if racine is None:
            return
        if racine.name == "body":
            self.styles[id(racine)] = body_style
            for enfant in racine.find_all(True, recursive=False):
                self._parcourir(enfant, body_style)
            return
        self._parcourir(racine, body_style)

    # ------------------------------------------------------------- consultation
    def style(self, el: Any) -> dict[str, Any]:
        """Style résolu d'un élément (dict vide s'il n'a pas été enregistré)."""
        return self.styles.get(id(el), {})

    def style_body(self) -> dict[str, Any]:
        return self._style_body_calcule()

    @staticmethod
    def explicite(style: dict[str, Any], propriete: str) -> bool:
        """La propriété a-t-elle été écrite (sur l'élément ou un ancêtre) ?"""
        if not style:
            return False
        if propriete in (style.get("_explicites") or set()):
            return True
        herite = style.get("_herite_explicite") or set()
        if propriete in herite:
            return True
        explicites = style.get("_explicites") or set()
        if propriete == "background-color" and "background" in explicites:
            return True
        if propriete in ("margin", "padding"):
            return any(
                cle == propriete or cle.startswith(propriete + "-")
                for cle in (style.get("_explicites") or set())
            )
        if propriete == "border":
            return any(
                cle == "border" or cle.startswith("border-")
                for cle in (style.get("_explicites") or set())
            )
        if propriete == "font-weight" and "font-weight" in herite:
            return True
        if propriete == "font-style" and "font-style" in herite:
            return True
        if propriete == "text-decoration" and "text-decoration" in herite:
            return True
        return False

    def herite_explicite(self, style: dict[str, Any], propriete: str) -> bool:
        """Valeur héritée (ou écrite sur l'élément) pour une propriété héritable."""
        if not style:
            return False
        return propriete in (style.get("_herite_explicite") or set())


def _url_dans(valeur: str) -> str:
    import re

    m = re.search(r"url\(\s*['\"]?(.*?)['\"]?\s*\)", str(valeur or ""), re.I | re.S)
    return (m.group(1) or "").strip() if m else ""


