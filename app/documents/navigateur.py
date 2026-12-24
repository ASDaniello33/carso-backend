"""Lancement de Chromium et garde-fous communs aux rendus HTML/PDF/artefacts.

Mutualisé entre le moteur PDF (``app/documents/professionnel/pdf_renderer``)
et le rendu de vérification des artefacts interactifs
(``app/documents/artefact_visuel``) : mêmes canaux de navigateur, mêmes
bornes de temps, même masquage des chemins d'erreur et même blocage réseau.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import re
from collections.abc import Callable
from typing import Any

from playwright.sync_api import Error as PlaywrightError

CANAUX = ("msedge", "chrome", None)  # None = Chromium installé par « playwright install »

#: Borne de lancement du navigateur : un Chromium qui ne répond pas ne doit
#: jamais figer l'appel de tool.
TIMEOUT_LANCEMENT_MS = 20_000

#: Motifs de chemins absolus (Windows et POSIX) à masquer dans les messages
#: d'erreur renvoyés à l'agent : la cause reste lisible (« Edge introuvable »),
#: l'arborescence du serveur ne fuit pas (AGENTS.md §9).
_RE_CHEMIN = re.compile(r"(?:[A-Za-z]:[\\/][^\s'\";)]*|/(?:usr|home|opt|var|tmp|mnt)/[^\s'\";)]*)")


def sans_chemin(texte: str) -> str:
    """Remplace les chemins absolus par ``<chemin>`` dans un message d'erreur."""
    return _RE_CHEMIN.sub("<chemin>", texte)


def href_carso() -> str:
    """Consigne d'installation du navigateur (cause réelle, jamais un renvoi à uv)."""
    return (
        "Dans l'environnement du backend, executer `python -m playwright install "
        "--with-deps chromium` (serveur Linux/conteneur : --with-deps installe "
        "aussi les bibliotheques systeme du navigateur) ; sur un poste de "
        "developpement, Microsoft Edge ou Google Chrome installe suffit."
    )


class NavigateurIndisponible(RuntimeError):
    """Aucun navigateur Chromium utilisable n'a été trouvé."""


def executer_hors_boucle(fonction: Any, *args: Any, **kwargs: Any) -> Any:
    """Exécute une fonction Playwright sync, dans un thread si une boucle asyncio tourne."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return fonction(*args, **kwargs)
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(fonction, *args, **kwargs).result()


def lancer_navigateur(playwright: Any, *, timeout_ms: int = TIMEOUT_LANCEMENT_MS) -> Any:
    """Lance Edge, Chrome ou le Chromium de Playwright, avec une cause lisible."""
    erreurs = []
    for canal in CANAUX:
        try:
            if canal:
                return playwright.chromium.launch(channel=canal, timeout=timeout_ms)
            return playwright.chromium.launch(timeout=timeout_ms)
        except PlaywrightError as exc:
            motif = sans_chemin(str(exc).strip().splitlines()[0])
            erreurs.append(f"{canal or 'chromium'}: {motif}")
    raise NavigateurIndisponible(
        "Aucun navigateur Chromium trouve (Edge, Chrome ou Chromium de Playwright). "
        f"{href_carso()} " + " | ".join(erreurs)
    )


def bloquer_reseau(
    page: Any,
    sur_blocage: Callable[[str], None] | None = None,
) -> None:
    """Aucune requête réseau pendant un rendu : le contenu doit rester autonome.

    Laisse passer uniquement les schémas locaux (``file:``, ``data:``,
    ``about:``, ``blob:``). Toute autre requête est interrompue et signalée via
    ``sur_blocage(url)`` : une page écrite par un modèle ne doit pas ouvrir de
    SSRF ni aller chercher des ressources côté serveur.
    """

    def _routeur(route: Any) -> None:
        url = route.request.url
        if url.startswith(("file:", "data:", "about:", "blob:")):
            route.continue_()
            return
        if sur_blocage is not None:
            sur_blocage(url)
        route.abort()

    page.route("**/*", _routeur)


__all__ = [
    "CANAUX",
    "NavigateurIndisponible",
    "TIMEOUT_LANCEMENT_MS",
    "bloquer_reseau",
    "executer_hors_boucle",
    "href_carso",
    "lancer_navigateur",
    "sans_chemin",
]
