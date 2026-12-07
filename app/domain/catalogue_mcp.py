"""Applications branchables en un clic — **lues chez le fournisseur**.

Pourquoi ce module ne porte plus de liste écrite à la main : jusqu'à
l'incrément 93, le catalogue était une constante locale. Plusieurs slugs
n'existaient pas chez Composio (``google_calendar`` au lieu de
``googlecalendar``, ``google_sheets``, ``google_drive``, ``google_chat``…) :
l'application s'affichait, puis le clic répondait 404 — une application
fictive, exactement ce qu'un catalogue ne doit pas proposer.

La vérité est donc ``GET /toolkits`` (:mod:`app.infrastructure.composio_client`) :
ce module ne garde que

- le **modèle** d'une application (:class:`ApplicationMcp`) ;
- la **lecture** d'une ligne réelle (:func:`application_depuis_toolkit`), y
  compris son icône (``meta.logo``, servie par le fournisseur) ;
- les bornes d'affichage (populaires, recherche).

Aucun slug n'est nommé ici : ajouter une application chez Composio la rend
visible sans toucher au code, et une application retirée disparaît de
l'écran au lieu de rester en 404.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

#: Adresse de la passerelle, quand ``COMPOSIO_MCP_URL`` n'est pas configurée.
PASSERELLE = "https://connect.composio.dev/mcp"

#: Applications affichées sans recherche : l'ordre **du fournisseur** (sa page
#: par défaut est déjà classée par popularité — constaté le 6 décembre 2026 :
#: gmail, composio, github, googlecalendar, notion, googlesheets, slack…).
LIMITE_POPULAIRES = 20

#: Résultats d'une recherche.
LIMITE_RECHERCHE = 20

#: Longueur minimale d'une recherche : en dessous, le fournisseur rend tout.
RECHERCHE_MIN = 2


@dataclass(frozen=True)
class ApplicationMcp:
    """Une application **réelle** de la passerelle.

    Attributes:
        slug: identifiant chez le fournisseur — sert aussi de **nom** au
            connecteur créé, donc de préfixe d'outils pour l'agent personnel.
        nom: libellé publié par le fournisseur.
        description: texte publié par le fournisseur (anglais, tel quel : le
            traduire serait inventer). Peut être vide.
        categorie: première catégorie publiée, ou ``None``.
        fournisseur: famille de branchement — ``composio`` aujourd'hui.
        logo: URL de l'icône **officielle** (``meta.logo``), ou ``None``.
        outils: nombre d'outils publié par le fournisseur, ou ``None``.
        url: adresse d'affichage (passerelle). L'adresse effective du
            connecteur est la session MCP rendue par l'API, limitée à
            ``toolkit``.
        toolkit: identifiant de l'application chez la passerelle — toujours
            celui du slug, puisqu'une ligne ``GET /toolkits`` en a un.
    """

    slug: str
    nom: str
    description: str
    categorie: str | None
    fournisseur: str
    logo: str | None
    outils: int | None
    url: str
    toolkit: str


def _texte(valeur: Any) -> str:
    """Texte d'une valeur, espaces repliés (jamais ``None``)."""
    return " ".join(str(valeur or "").split())


def application_depuis_toolkit(charge: Mapping[str, Any]) -> ApplicationMcp | None:
    """Application réelle à partir d'une ligne ``GET /toolkits``.

    Une ligne sans slug n'est pas exploitable et vaut ``None`` : mieux vaut
    l'écarter que fabriquer un identifiant.

    L'icône vient de ``meta.logo`` — c'est la **vraie** icône, celle que le
    fournisseur publie. À défaut, le repli est l'URL dérivée du slug, jamais une
    icône inventée.
    """
    slug = _texte(charge.get("slug")).lower()
    if not slug:
        return None
    meta = charge.get("meta")
    meta = meta if isinstance(meta, Mapping) else {}

    categorie: str | None = None
    categories = meta.get("categories")
    if isinstance(categories, list) and categories:
        premiere = categories[0]
        if isinstance(premiere, Mapping):
            categorie = _texte(premiere.get("name")) or None

    outils = meta.get("tools_count")
    return ApplicationMcp(
        slug=slug,
        nom=_texte(charge.get("name")) or slug,
        description=_texte(meta.get("description")),
        categorie=categorie,
        fournisseur="composio",
        # À défaut de ``meta.logo``, l'URL dérivée du slug reste l'icône du
        # fournisseur : jamais une icône inventée.
        logo=_texte(meta.get("logo")) or f"https://logos.composio.dev/api/{slug}",
        outils=outils if isinstance(outils, int) and outils >= 0 else None,
        url=PASSERELLE,
        toolkit=slug,
    )


__all__ = [
    "LIMITE_POPULAIRES",
    "LIMITE_RECHERCHE",
    "PASSERELLE",
    "RECHERCHE_MIN",
    "ApplicationMcp",
    "application_depuis_toolkit",
]
