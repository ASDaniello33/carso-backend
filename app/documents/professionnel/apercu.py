"""Aperçu PDF d'une présentation : une page par diapositive interprétée.

Un PPTX n'est pas relisible par ``render_document`` (qui ne lit que des PDF) :
l'agent et l'utilisateur ne pouvaient donc voir le deck qu'en ouvrant
PowerPoint. Ce module construit le HTML d'aperçu à partir des diapositives
**déjà interprétées** (``presentation.Diapositive``) — pas du HTML d'origine :
l'aperçu montre ce que le PPTX contient réellement (texte, blocs, couleurs,
image de fond).

L'aperçu est un rendu de contrôle, pas un livrable : il ne remplace pas le
fichier PowerPoint, et sa police ou ses retours à la ligne peuvent différer de
quelques millimètres.
"""

from __future__ import annotations

from html import escape
from typing import Any

from .presentation import couleur_texte_lisible

__all__ = ["construire_pages_apercu"]


def _attributs(diapositive: Any, base_dir: Any = None) -> str:
    """Style de page d'une diapositive : fond, couleur du texte, image de fond."""
    declarations: list[str] = []
    if diapositive.fond:
        declarations.append(f"background-color:{diapositive.fond}")
    couleur = diapositive.couleur_texte or couleur_texte_lisible(
        diapositive.fond, diapositive.image_fond, base_dir
    )
    if couleur:
        declarations.append(f"color:{couleur}")
    if diapositive.image_fond:
        declarations.append(
            f"background-image:url('{diapositive.image_fond}');"
            "background-size:cover;background-position:center"
        )
    if diapositive.police:
        declarations.append(f"font-family:{diapositive.police}")
    return f' style="{escape(";".join(declarations))}"' if declarations else ""


def _encadre(bloc: Any) -> str:
    """Encadré d'une diapositive : variante en classe, couleurs portées en style."""
    declarations = [
        f"background-color:{bloc.fond_encadre}" if bloc.fond_encadre else "",
        f"border:1px solid {bloc.bordure_encadre}" if bloc.bordure_encadre else "",
        f"border-left:4px solid {bloc.bordure_encadre}" if bloc.bordure_encadre else "",
        f"color:{bloc.couleur_encadre}" if bloc.couleur_encadre else "",
    ]
    style = "".join(f"{d};" for d in declarations if d)
    classe = f"callout {bloc.variante}".strip()
    titre = getattr(bloc, "titre", "")
    entete = f"<strong>{escape(titre)}</strong> " if titre else ""
    return (
        f'<div class="{escape(classe)}" style="{escape(style)}">'
        f"{entete}{escape(bloc.texte)}</div>"
    )


def _tableau(tableau: Any) -> str:
    entetes = "".join(f"<th>{escape(str(t))}</th>" for t in tableau.entetes)
    lignes: list[str] = []
    for ligne in tableau.lignes:
        cellules: list[str] = []
        for index, valeur in enumerate(ligne):
            classe = ' class="num"' if index in tableau.colonnes_num else ""
            cellules.append(f"<td{classe}>{escape(str(valeur))}</td>")
        lignes.append(f"<tr>{''.join(cellules)}</tr>")
    corps = "".join(lignes)
    return f"<table><thead><tr>{entetes}</tr></thead><tbody>{corps}</tbody></table>"


def _bloc(bloc: Any) -> str:
    """Un bloc interprété en HTML d'aperçu (même contenu, même ordre)."""
    if bloc.genre == "sous_titre":
        return f"<h2>{escape(bloc.texte)}</h2>"
    if bloc.genre == "paragraphe":
        return f"<p>{escape(bloc.texte)}</p>"
    if bloc.genre == "puces":
        items = "".join(f"<li>{escape(str(item))}</li>" for item in bloc.items)
        return f"<ul>{items}</ul>"
    if bloc.genre == "kpi":
        cellules = "".join(
            f"<div><b>{escape(str(valeur))}</b><span>{escape(str(libelle))}</span></div>"
            for valeur, libelle in bloc.kpis
        )
        return f'<div class="kpi">{cellules}</div>'
    if bloc.genre == "tableau" and bloc.tableau is not None:
        return _tableau(bloc.tableau)
    if bloc.genre == "encadre":
        return _encadre(bloc)
    return ""


def _page(diapositive: Any, base_dir: Any = None) -> str:
    """HTML d'une diapositive : titre, contenu puis visuel."""
    # Sur un fond (couleur ou image), titres et textes héritent de la couleur
    # lisible de la page au lieu de la couleur de titre du thème (invisible sur
    # fond sombre).
    sur_fond = bool(diapositive.fond or diapositive.image_fond)
    classe = "deck-page deck-page--fond" if sur_fond else "deck-page"
    morceaux: list[str] = [
        f'<section class="{classe}"{_attributs(diapositive, base_dir)}>'
    ]
    if diapositive.surtitre:
        morceaux.append(f'<div class="deck-surtitre">{escape(diapositive.surtitre)}</div>')
    if diapositive.titre:
        morceaux.append(f"<h1>{escape(diapositive.titre)}</h1>")
    if diapositive.sous_titre:
        morceaux.append(f"<p class=\"lead\">{escape(diapositive.sous_titre)}</p>")
    if diapositive.lead:
        morceaux.append(f'<p class="lead">{escape(diapositive.lead)}</p>')
    for bloc in diapositive.blocs:
        morceaux.append(_bloc(bloc))
    if diapositive.figure is not None:
        legende = (
            f"<figcaption>{escape(diapositive.figure.libelle)}</figcaption>"
            if diapositive.figure.libelle
            else ""
        )
        morceaux.append(
            f'<figure><img src="{escape(diapositive.figure.src)}" alt="">'
            f"{legende}</figure>"
        )
    if diapositive.meta:
        morceaux.append(f'<p class="reference">{escape(diapositive.meta)}</p>')
    morceaux.append("</section>")
    return "".join(morceaux)


def construire_pages_apercu(
    diapositives: tuple[Any, ...], base_dir: Any = None
) -> list[str]:
    """HTML des pages d'aperçu, une par diapositive, dans l'ordre du deck.

    Args:
        diapositives: diapositives interprétées par ``lire_presentation``.
        base_dir: dossier des images de fond relatives (pour leur luminosité).

    Returns:
        Les fragments HTML des pages (vide si le deck est vide).
    """
    return [
        _page(diapositive, base_dir)
        for diapositive in diapositives
        if diapositive is not None
    ]
