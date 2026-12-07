"""Production et contrôle d'images.

Handlers qui rendent une **affiche** (HTML + CSS + SVG) en PNG et qui contrôlent
un SVG avant dépôt. Les helpers de diagnostic restent ici : ils ne servent qu'à
ces handlers.

Extrait de ``build_document_tools`` sans modification de contenu.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _generer_affiche(ctx: Any, payload: dict[str, Any]) -> dict[str, Any]:
    """Rend le HTML fourni en PNG (``blitz_py``) et le dépose.

    Les images du stockage entrent par **référence** (``data-image`` + le
    paramètre ``images``) : ``lire_image`` ne livre jamais de base64 en texte,
    et le rendu n'ouvre aucun fichier. Le serveur résout donc l'image dans le
    périmètre du compte, la réduit et l'embarque (contrat d'INC-177).
    """
    ctx.policy.require(ctx.identite.agent_id, "document_propose")
    from app.documents.affiche import depuis_html
    from app.tools.documents.redaction import _injecter_images

    html, avertissements_images = _injecter_images(
        ctx, payload["html"], payload.get("images"), reduire_images=True
    )
    etiquette = _designation_image(payload)
    hauteur = payload.get("height")
    affiche = depuis_html(
        html,
        width=int(payload["width"]),
        height=None if hauteur is None else int(hauteur),
        scale=float(payload.get("scale") or 1.0),
        designation=etiquette,
    )
    extension = f".{affiche.extension}"
    # HTML et images sont des contenus, pas des métadonnées de la fiche.
    contenus = {"html", "images"}
    metadonnees = {cle: valeur for cle, valeur in payload.items() if cle not in contenus}
    depot = ctx.deposer(
        affiche.octets,
        {
            **metadonnees,
            "nom_fichier": _nom_image(ctx, payload["nom_fichier"], extension),
        },
        extension,
    )
    sortie = _sortie_image(ctx, depot, affiche, etiquette=etiquette)
    sortie["avertissements"] = [*avertissements_images, *sortie["avertissements"]]
    if payload.get("images"):
        sortie["images"] = len(payload["images"])
    return sortie


def _verifier_image_svg(ctx: Any, payload: dict[str, Any]) -> dict[str, Any]:
    """Contrôle un SVG **sans le déposer** : la boucle de correction (INC-136)."""
    ctx.policy.require(ctx.identite.agent_id, "document_propose")
    from app.documents.image_generee import depuis_svg

    image = depuis_svg(payload["svg"], designation="Image")
    diagnostics = _diagnostics_svg(ctx, image)
    bloquants = _bloquants(ctx, diagnostics)
    sortie: dict[str, Any] = {
        "largeur_px": image.largeur,
        "hauteur_px": image.hauteur,
        "octets": image.octets_finis,
        "diagnostics": diagnostics,
        "pret_a_deposer": not bloquants,
    }
    if bloquants:
        sortie["message"] = (
            f"{len(bloquants)} défaut(s) bloquant(s) : corriger le SVG puis "
            "recontrôler. Rien n'a été déposé."
        )
    elif diagnostics:
        sortie["message"] = (
            "Aucun défaut bloquant. Les avertissements restants sont à "
            "corriger si possible. Rien n'a été déposé : reprendre le SVG "
            "corrigé dans l'affiche."
        )
    else:
        sortie["message"] = (
            "Aucun défaut mesurable : le SVG peut être intégré dans l'affiche "
            "(`generer_affiche`), puis affiché."
        )
    return sortie


def _nom_image(ctx: Any, nom: str, extension: str) -> str:
    """Nom du fichier image : l'extension **réelle** remplace celle annoncée.

    Un ``logo.svg`` ou une page ``affiche.html`` fournis à ``generer_affiche``
    deviennent ``logo.png`` / ``affiche.png`` : le dépôt n'écrit jamais un PNG
    sous un nom qui promet du vectoriel ou du HTML.
    """
    tige = Path(str(nom).strip())
    if tige.suffix.lower() in {
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".webp",
        ".svg",
        ".html",
        ".htm",
    }:
        tige = tige.with_suffix("")
    return f"{tige}{extension}"


def _sortie_image(ctx: Any,
    sortie: dict[str, Any], image: Any, *, etiquette: str = "Image"
) -> dict[str, Any]:
    """Retour commun des tools d'image : fichier réel, taille, avertissements.

    Le message dit **où cliquer ensuite** : une image déposée mais jamais
    affichée serait un fichier que l'utilisateur ne voit pas.
    """
    sortie.update(
        {
            "format": image.extension,
            "largeur_px": image.largeur,
            "hauteur_px": image.hauteur,
            "octets": image.octets_finis,
            "avertissements": list(image.avertissements),
        }
    )
    texte = (
        f"{etiquette} déposée en statut '{sortie.get('statut')}' (validation "
        f"humaine requise) : {image.largeur}×{image.hauteur} px, format "
        f"{image.extension}, {image.octets_finis} octets."
    )
    if sortie.get("non_classe"):
        texte += " Aucune ancre : rangée dans le dossier du compte."
    texte += (
        " Pour que l'utilisateur la voie et la télécharge, appeler "
        "afficher_image avec ce document_id."
    )
    sortie["message"] = texte
    return sortie


def _diagnostics_svg(ctx: Any, image: Any) -> list[dict[str, str]]:
    """Contrôle de design du SVG rendu (INC-136).

    L'analyse porte sur le SVG **assaini** — celui qui a réellement été
    rasterisé — et dans ses coordonnées d'origine (avant réduction), pour
    que « hors cadre » veuille dire quelque chose.
    """
    from app.documents.controle_image import diagnostiquer
    from app.documents.professionnel.rasterisation import taille_svg

    if not getattr(image, "source_svg", None):
        return []
    # Les coordonnées des `<text>` sont celles du SVG, pas celles du PNG
    # (rasterisé à l'échelle 2 puis réduit) : on mesure dans SON espace.
    largeur, hauteur = taille_svg(image.source_svg)
    constats = diagnostiquer(
        image.source_svg,
        largeur=int(largeur),
        hauteur=int(hauteur),
        png=image.octets,
    )
    return [constat.en_dict() for constat in constats]


def _bloquants(ctx: Any, diagnostics: list[dict[str, str]]) -> list[dict[str, str]]:
    return [diag for diag in diagnostics if diag.get("niveau") == "bloquant"]


def _designation_image(payload: dict[str, Any]) -> str:
    """Libellé d'une image dans les avertissements (``Image`` par défaut)."""
    libelle = str(payload.get("designation") or "").strip()
    return libelle or "Image"
