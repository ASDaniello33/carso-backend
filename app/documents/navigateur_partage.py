"""Navigateur Chromium partagé par les rendus successifs (un seul lancement).

**Constat (23/12).** Chaque rendu d'artefact relançait tout de zéro : démarrage
de Playwright, lancement de Chromium, création du contexte, puis fermeture.
Mesuré sur un artefact trivial (1 000 px) : **8,6 s** au premier appel, **4,5 s**
au second, alors que le travail de rendu lui-même (contenu, scripts, mesure,
capture) ne coûte que **0,3 s**. Le lancement et la fermeture du navigateur
valaient donc ~4 s par appel, et l'agent appelle ``render_artefact`` deux fois
par run (vérification puis second thème ou correction).

**Correctif.** Un Chromium chaud est gardé pour l'application : le premier rendu
le lance, les suivants ouvrent seulement un contexte et une page. Mesuré après
le correctif : rendus chauds de **0,87 à 1,31 s**.

**Ce qui n'est pas changé.** Chaque rendu garde son propre contexte (thème,
largeur, JavaScript, blocage réseau) : aucun état d'un artefact ne fuit vers un
autre. Un contexte est toujours fermé, même en cas d'erreur. Ajouter un délai
plus long n'est pas nécessaire : la relance est décidée par le composant, ce
module ne fait que porter le navigateur partagé.
"""

from __future__ import annotations

import concurrent.futures
import logging
import threading
from typing import Any

_logger = logging.getLogger(__name__)

#: Délai laissé au processus pour disparaître (le verrou évite deux lancements).
FermetureMaxS = 10.0


class NavigateurPartage:
    """Chromium relancé à la demande, réutilisé par les rendus suivants.

    Le verrou sérialise les rendus : Playwright **sync** ne s'utilise pas depuis
    deux threads à la fois. C'est acceptable ici — un rendu dure moins d'une
    seconde — et cela empêche deux Chromium concurrents sur la même machine.
    """

    def __init__(self) -> None:
        self._verrou = threading.RLock()
        self._playwright: Any = None
        self._navigateur: Any = None
        # Playwright **sync** est lié au thread qui l'a lancé : tous les rendus
        # passent donc par un thread unique et durable. Un thread neuf par
        # appel échoue avec « Cannot switch to a different thread ».
        self._thread = concurrent.futures.ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="carso-rendu"
        )

    def _fermer_sans_lever(self) -> None:
        navigateur, playwright = self._navigateur, self._playwright
        self._navigateur = self._playwright = None
        for objet in (navigateur, playwright):
            if objet is None:
                continue
            try:
                if objet is navigateur:
                    objet.close()
                else:
                    objet.stop()
            except Exception:  # noqa: BLE001 - arrêt best effort, jamais fatal
                pass

    def rendre(self, fonction: Any, *args: Any, **kwargs: Any) -> Any:
        """Exécute ``fonction(navigateur, *args, **kwargs)`` sur le Chromium chaud.

        Le travail s'exécute toujours dans le même thread (celui qui détient
        Playwright). ``fonction`` reçoit le navigateur et ouvre son propre
        contexte. Une erreur ferme le navigateur partagé : l'appel suivant
        repart d'un processus sain au lieu de réutiliser un état douteux.
        """
        return self._thread.submit(self._rendre, fonction, *args, **kwargs).result()

    def _rendre(self, fonction: Any, *args: Any, **kwargs: Any) -> Any:
        with self._verrou:
            if self._navigateur is None:
                self._ouvrir()
            try:
                return fonction(self._navigateur, *args, **kwargs)
            except Exception:
                _logger.warning("navigateur partagé relancé après une erreur de rendu")
                self._fermer_sans_lever()
                raise

    def _ouvrir(self) -> None:
        from app.documents.navigateur import lancer_navigateur
        from playwright.sync_api import sync_playwright

        self._playwright = sync_playwright().start()
        try:
            self._navigateur = lancer_navigateur(self._playwright)
        except Exception:
            self._fermer_sans_lever()
            raise

    def fermer(self) -> None:
        """Arrête le navigateur partagé (arrêt du serveur ou tests)."""
        with self._verrou:
            self._fermer_sans_lever()


#: Instance unique de l'application.
_navigateur_partage = NavigateurPartage()


def rendre_avec_navigateur_partage(fonction: Any, *args: Any, **kwargs: Any) -> Any:
    """Rend avec le Chromium partagé (thread dédié, donc utilisable en async)."""
    return _navigateur_partage.rendre(fonction, *args, **kwargs)


def fermer_navigateur_partage() -> None:
    """Arrête le Chromium partagé (fin de processus, tests)."""
    _navigateur_partage.fermer()


__all__ = [
    "FermetureMaxS",
    "NavigateurPartage",
    "fermer_navigateur_partage",
    "rendre_avec_navigateur_partage",
]
