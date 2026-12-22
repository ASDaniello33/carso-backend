"""Copie du design d'une image modèle (capture d'un document, affiche, page).

Un utilisateur dépose une image d'un document dont il veut « le même design ».
Une image ne porte pas de CSS : on en extrait ce qui est **mesurable** —
couleurs dominantes, contraste, orientation, bandeau de couverture — et on en
déduit une palette et un CSS de thème réutilisables par les quatre moteurs
(``--primary``, ``--accent``, ``--soft``, ``--callout``, ``--fond``, ``--texte``).

Ce qui n'est pas mesurable est dit explicitement dans ``avertissements`` :
les polices ne se lisent pas dans des pixels, et la structure fine (colonnes,
encadrés) demande la vision du modèle (``lire_image``). Le résultat ne prétend
jamais être une copie au pixel : c'est une palette et une ambiance fidèles,
que l'agent peut affiner avec son CSS ou son propre jugement.
"""

from __future__ import annotations

import io
from typing import Any

from app.core.errors import ValidationError

__all__ = ["analyser_design_image", "css_depuis_palette"]


def _hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*rgb)


def _rgb(hexa: str) -> tuple[int, int, int]:
    valeur = hexa.lstrip("#")
    return int(valeur[0:2], 16), int(valeur[2:4], 16), int(valeur[4:6], 16)


def _luminance(hexa: str) -> float:
    r, g, b = _rgb(hexa)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _saturation(hexa: str) -> float:
    r, g, b = _rgb(hexa)
    maximum, minimum = max(r, g, b), min(r, g, b)
    return 0.0 if maximum == 0 else (maximum - minimum) / maximum


def _contraste(a: str, b: str) -> float:
    def _relative(hexa: str) -> float:
        canaux = []
        for canal in _rgb(hexa):
            c = canal / 255.0
            canaux.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
        return 0.2126 * canaux[0] + 0.7152 * canaux[1] + 0.0722 * canaux[2]

    la, lb = _relative(a), _relative(b)
    plus_clair, plus_sombre = max(la, lb), min(la, lb)
    return (plus_clair + 0.05) / (plus_sombre + 0.05)


def _melanger(a: str, b: str, part_a: float) -> str:
    ra, ga, ba = _rgb(a)
    rb, gb, bb = _rgb(b)
    return _hex(
        (
            round(ra * part_a + rb * (1 - part_a)),
            round(ga * part_a + gb * (1 - part_a)),
            round(ba * part_a + bb * (1 - part_a)),
        )
    )


def _ajuster_contraste(couleur: str, fond: str, cible: float = 4.5) -> str:
    """Éclaircit ou assombrit ``couleur`` jusqu'au contraste visé avec ``fond``."""
    if _contraste(couleur, fond) >= cible:
        return couleur
    cible_couleur = "#000000" if _luminance(fond) > 128 else "#ffffff"
    resultat = couleur
    for pas in range(1, 11):
        resultat = _melanger(cible_couleur, couleur, pas / 10)
        if _contraste(resultat, fond) >= cible:
            return resultat
    return cible_couleur


def _couleurs_dominantes(image: Any, maximum: int = 12) -> list[tuple[str, float]]:
    """Palette de l'image, de la plus fréquente à la moins fréquente."""
    from PIL import Image

    reduite = image.copy()
    reduite.thumbnail((256, 256))
    if reduite.mode in ("RGBA", "LA", "P"):
        reduite = reduite.convert("RGBA")
        fond_blanc = Image.new("RGBA", reduite.size, (255, 255, 255, 255))
        reduite = Image.alpha_composite(fond_blanc, reduite)
    reduite = reduite.convert("RGB")
    quantifiee = reduite.quantize(colors=maximum)
    palette = quantifiee.getpalette() or []
    couleurs = quantifiee.getcolors(maxcolors=1 << 20) or []
    total = sum(nombre for nombre, _ in couleurs) or 1
    resultat: list[tuple[str, float]] = []
    for nombre, index in sorted(couleurs, reverse=True):
        base = index * 3
        if base + 2 >= len(palette):
            continue
        rgb = (palette[base], palette[base + 1], palette[base + 2])
        resultat.append((_hex(rgb), nombre / total))
    return resultat


def _bandeau_haut(image: Any) -> dict[str, Any] | None:
    """Détecte une bande de couleur distincte en haut (couverture, en-tête)."""
    reduite = image.convert("RGB")
    reduite.thumbnail((120, 120))
    largeur, hauteur = reduite.size
    if hauteur < 20 or largeur < 20:
        return None

    def _dominante(bande: Any) -> tuple[str, float]:
        q = bande.quantize(colors=4)
        palette = q.getpalette() or []
        couleurs = q.getcolors(maxcolors=1 << 16) or []
        total = sum(n for n, _ in couleurs) or 1
        nombre, index = max(couleurs)
        base = index * 3
        return _hex((palette[base], palette[base + 1], palette[base + 2])), nombre / total

    haut_n = max(1, int(hauteur * 0.22))
    haut = reduite.crop((0, 0, largeur, haut_n))
    bas = reduite.crop((0, int(hauteur * 0.35), largeur, hauteur))
    couleur_haut, part_haut = _dominante(haut)
    couleur_bas, _ = _dominante(bas)
    if part_haut >= 0.55 and _contraste(couleur_haut, couleur_bas) >= 1.4:
        return {"couleur": couleur_haut, "hauteur_pct": round(100 * haut_n / hauteur)}
    return None


def css_depuis_palette(palette: dict[str, str]) -> str:
    """CSS de thème (variables) dérivé d'une palette extraite."""
    lignes = [
        ":root {",
        f"  --primary: {palette['primary']};",
        f"  --accent: {palette['accent']};",
        f"  --soft: {palette['soft']};",
        f"  --callout: {palette['callout']};",
        f"  --fond: {palette['fond']};",
        f"  --texte: {palette['texte']};",
        "}",
        "body { background-color: var(--fond); color: var(--texte); }",
        ".cover { background-color: var(--primary); }",
    ]
    return "\n".join(lignes)


def analyser_design_image(octets: bytes, *, nom: str = "modele") -> dict[str, Any]:
    """Extrait palette, ambiance et CSS suggéré d'une image de document.

    Raises:
        ValidationError: octets illisibles ou qui ne sont pas une image.
    """
    from PIL import Image

    if not octets:
        raise ValidationError("Image modèle vide : aucun octet à analyser.")
    try:
        with Image.open(io.BytesIO(octets)) as source:
            source.load()
            image = source.copy()
    except Exception as erreur:  # noqa: BLE001 - format inconnu nommé
        raise ValidationError(
            f"Image modèle illisible ({type(erreur).__name__}) : fournir un PNG, "
            "JPEG, GIF ou WebP."
        ) from erreur
    largeur, hauteur = image.size
    if largeur <= 0 or hauteur <= 0:
        raise ValidationError("Image modèle de dimensions nulles.")

    dominantes = _couleurs_dominantes(image, maximum=12)
    if not dominantes:
        raise ValidationError("Image modèle sans couleur exploitable.")
    couleurs = [c for c, _ in dominantes]

    # Le fond est la couleur la plus fréquente (une page est majoritairement
    # son fond). Une affiche sombre reste correctement traitée : le fond est
    # alors sombre et l'encre claire.
    fond = couleurs[0]
    fond_sombre = _luminance(fond) < 128

    # Encre : la couleur fréquente (hors fond) qui contraste le mieux avec lui.
    candidates_encre = [c for c in couleurs[1:] if _contraste(c, fond) >= 2.5]
    if candidates_encre:
        texte = max(
            candidates_encre,
            key=lambda c: (_contraste(c, fond), -abs(_luminance(c) - (255 if fond_sombre else 0))),
        )
    else:
        texte = "#F8FAFC" if fond_sombre else "#1F2937"
    texte = _ajuster_contraste(texte, fond, 4.5)

    # Primaire : couleur présente sur une grande surface (bandeau, titres),
    # de préférence assez contrastée pour porter du texte sur le fond.
    def _score_primaire(couleur: str, part: float) -> float:
        contraste = min(_contraste(couleur, fond), 8.0)
        return part * (1 + 0.8 * _saturation(couleur)) * (0.35 + contraste / 4)

    restantes = [c for c in couleurs if c not in {fond, texte}]
    if restantes:
        parts = dict(dominantes)
        primaire = max(
            restantes,
            key=lambda c: _score_primaire(c, parts.get(c, 0.0)),
        )
    else:
        primaire = texte
    if _contraste(primaire, fond) < 3.0:
        primaire = _ajuster_contraste(primaire, fond, 3.0)

    # Accent : la couleur la plus saturée, distincte du primaire.
    candidates_accent = [
        c for c in couleurs if c not in {fond, texte, primaire} and _saturation(c) >= 0.25
    ]
    if candidates_accent:
        accent = max(
            candidates_accent,
            key=lambda c: (_saturation(c), _contraste(c, fond), dict(dominantes).get(c, 0.0)),
        )
    else:
        accent = primaire
    if _contraste(accent, fond) < 2.0:
        accent = _ajuster_contraste(accent, fond, 2.5)

    soft = _melanger(primaire, fond, 0.10)
    callout = _melanger(accent, fond, 0.12)

    palette = {
        "primary": primaire,
        "accent": accent,
        "soft": soft,
        "callout": callout,
        "fond": fond,
        "texte": texte,
    }
    if largeur > hauteur * 1.15:
        orientation = "paysage"
    elif hauteur > largeur * 1.15:
        orientation = "portrait"
    else:
        orientation = "carre"

    bandeau = _bandeau_haut(image)
    avertissements = [
        "Les polices ne se déduisent pas d'une image : le thème par défaut est "
        "conservé. Pour changer la typographie, ajouter par exemple "
        "« :root { --police-titres: Poppins; --police-texte: Georgia; } » "
        "dans le CSS ou le paramètre css_supplementaire.",
        "La structure fine de l'image (colonnes, encadrés) n'est pas mesurée : "
        "utiliser lire_image pour la voir et composer les sections en conséquence.",
    ]
    if bandeau:
        avertissements.append(
            f"Bandeau de couverture détecté en haut ({bandeau['couleur']}, "
            f"{bandeau['hauteur_pct']} % de la hauteur) : la palette le reprend "
            "comme couleur primaire."
        )

    return {
        "source": nom,
        "dimensions": {"largeur": largeur, "hauteur": hauteur},
        "orientation": orientation,
        "palette": palette,
        "couleurs_dominantes": [
            {"couleur": couleur, "part": round(part, 3)} for couleur, part in dominantes[:6]
        ],
        "bandeau_haut": bandeau,
        "css_suggere": css_depuis_palette(palette),
        "avertissements": avertissements,
    }
