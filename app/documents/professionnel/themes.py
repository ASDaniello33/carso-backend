"""Palettes et réglages de base disponibles pour les documents.

Un ``Theme`` porte la palette (``primary``, ``accent``, ``soft``, ``callout``)
et, en option, les réglages globaux qu'un agent peut surcharger par CSS
(``--fond``, ``--texte``, ``--police-titres``, ``--police-texte``). Les champs
optionnels gardent leur valeur vide quand aucun CSS ne les fixe : chaque moteur
(Word, PowerPoint, Chromium) conserve alors sa police par défaut.
"""

from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Theme:
    """Une palette : utilisée à la fois par le rendu PDF (CSS) et DOCX (Word)."""

    nom: str
    primary: str  # titres, en-têtes de tableaux, couverture
    accent: str  # filets, puces, chiffres clés, liens
    soft: str  # fonds légers (lignes alternées, KPI)
    callout: str  # fond des encadrés d'information
    #: Réglages libres (issus des variables CSS de l'agent ou d'une image
    #: modèle). Chaîne vide = valeur par défaut du moteur, jamais imposée.
    fond: str = ""
    texte: str = ""
    police_titres: str = ""
    police_texte: str = ""


THEMES: dict[str, Theme] = {
    "corporate": Theme("corporate", "#1E3A5F", "#2563EB", "#F3F4F6", "#EFF6FF"),
    "moderne": Theme("moderne", "#1F1147", "#7C3AED", "#F5F3FF", "#F3E8FF"),
    "nature": Theme("nature", "#14532D", "#16A34A", "#F0FDF4", "#ECFDF5"),
}

TEXTE = "#1F2937"
MUTED = "#6B7280"
BORDURE = "#E5E7EB"

# variante -> (couleur de bordure, couleur de fond)
CALLOUT_VARIANTES: dict[str, tuple[str, str]] = {
    "success": ("#059669", "#ECFDF5"),
    "warning": ("#D97706", "#FFFBEB"),
    "danger": ("#DC2626", "#FEF2F2"),
}


def get_theme(nom: str | Theme | None) -> Theme:
    """Retourne le thème demandé, ou 'corporate' si le nom est inconnu."""
    if isinstance(nom, Theme):
        return nom
    return THEMES.get((nom or "corporate").strip().lower(), THEMES["corporate"])


def avec_reglages(theme: Theme, **reglages: str) -> Theme:
    """Copie un thème en remplaçant seulement les réglages non vides."""
    changements = {
        cle: valeur.strip()
        for cle, valeur in reglages.items()
        if isinstance(valeur, str) and valeur.strip()
    }
    return replace(theme, **changements) if changements else theme
