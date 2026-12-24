"""Registre en mémoire des artefacts d'un run (affichage et corrections ciblées).

Un run peut produire **plusieurs** applications interactives. L'agent les
distingue par un identifiant (`artefact_id`) qui lui sert ensuite à corriger
l'une sans toucher les autres :

- ``render_artefact(artefact_id="simulateur", ...)`` exécute et affiche
  l'application ; son code est retenu ici ;
- ``corriger_artefact(artefact_id="simulateur", remplacement=..., contenu=...)``
  applique un remplacement de texte **exact** (un bloc ou une ligne) sur le code
  retenu, puis renvoie le code complet corrigé, que l'interface affiche en
  place, au même endroit du fil (`replace: true` côté activité AG-UI).

Le registre est un cache de travail, pas une donnée métier : il ne contient
aucune donnée CARSO, rien n'est écrit sur le disque, et il est borné
(``ARTEFACTS_MAX``) pour ne pas croître. Un identifiant absent n'est pas une
erreur silencieuse : l'outil répond que l'artefact doit être régénéré.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass

#: Nombre maximal d'artefacts retenus (borne mémoire : 8 × 200 Ko de code).
ARTEFACTS_MAX = 8


@dataclass(frozen=True, slots=True)
class CodeArtefact:
    """Code complet d'une application interactive retenue."""

    css: str = ""
    html: str = ""
    js_functions: str = ""
    js_expressions: tuple[str, ...] = ()

    def champ(self, nom: str) -> str:
        """Valeur d'un champ texte (``css``, ``html``, ``jsFunctions``)."""
        if nom == "css":
            return self.css
        if nom == "jsFunctions":
            return self.js_functions
        return self.html

    def remplacer_champ(self, nom: str, valeur: str) -> CodeArtefact:
        """Nouvelle version avec un champ entièrement remplacé."""
        if nom == "css":
            return CodeArtefact(valeur, self.html, self.js_functions, self.js_expressions)
        if nom == "jsFunctions":
            return CodeArtefact(self.css, self.html, valeur, self.js_expressions)
        return CodeArtefact(self.css, valeur, self.js_functions, self.js_expressions)

    def remplacer_texte(self, nom: str, ancien: str, nouveau: str) -> CodeArtefact:
        """Remplace un texte exact (bloc ou ligne) dans un champ."""
        return self.remplacer_champ(nom, self.champ(nom).replace(ancien, nouveau, 1))


@dataclass
class _Entree:
    ordre: int
    code: CodeArtefact


_registre: dict[str, _Entree] = {}
_verrou = threading.Lock()
_compteur = 0


def _prochain_ordre() -> int:
    global _compteur
    _compteur += 1
    return _compteur


def enregistrer(artefact_id: str, code: CodeArtefact) -> None:
    """Retient le code d'un artefact (remplace la version précédente)."""
    with _verrou:
        _registre[artefact_id] = _Entree(ordre=_prochain_ordre(), code=code)
        if len(_registre) > ARTEFACTS_MAX:
            plus_ancien = min(_registre, key=lambda cle: _registre[cle].ordre)
            _registre.pop(plus_ancien, None)


def code_de(artefact_id: str) -> CodeArtefact | None:
    """Code retenu pour cet identifiant, ou ``None``."""
    with _verrou:
        entree = _registre.get(artefact_id)
        return entree.code if entree else None


def oublier(artefact_id: str) -> None:
    """Retire un artefact du registre (tests et fin de run)."""
    with _verrou:
        _registre.pop(artefact_id, None)


def reinitialiser() -> None:
    """Vide le registre (tests)."""
    with _verrou:
        _registre.clear()


__all__ = [
    "ARTEFACTS_MAX",
    "CodeArtefact",
    "code_de",
    "enregistrer",
    "oublier",
    "reinitialiser",
]
