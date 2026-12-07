"""Client HTTP de la plateforme Composio (catalogue MCP en un clic).

Pourquoi ce module existe : brancher « Gmail » en un clic suppose trois gestes
que seul le fournisseur peut faire à notre place — trouver la configuration
d'authentification de l'application, ouvrir une page de consentement hébergée,
et obtenir une adresse MCP limitée à cette application. Ces trois appels sont
groupés ici, avec **une** clé de plateforme (``COMPOSIO_API_KEY``) ; aucune
application OAuth n'est à enregistrer chez Google, GitHub ou Slack, et le
collaborateur ne saisit jamais d'identifiant technique.

Ce que le client ne fait pas : il ne stocke rien, ne décide d'aucune règle
métier et ne touche pas à la base. Les erreurs du fournisseur (401, 404, 5xx)
remontent en :class:`ComposioError` avec un message actionnable — le service du
catalogue les traduit en refus explicite, jamais en 500.

Deux identifiants à ne pas confondre :

- la **clé de plateforme** (``x-api-key``) authentifie CARSO auprès de Composio ;
- l'**identifiant d'utilisateur** (``carso-<uuid>``) rattache les comptes
  connectés à un compte CARSO. C'est l'UUID interne, jamais l'email : le
  fournisseur n'a pas besoin de l'identité civile du collaborateur.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from typing import Any
from uuid import UUID

import httpx

from app.core.config import get_settings

_logger = logging.getLogger(__name__)

#: En-tête d'authentification de la plateforme (documentation Composio).
ENTETE_CLE = "x-api-key"
#: Base de l'API REST v3.1 (surchargeable par ``COMPOSIO_API_BASE_URL``).
BASE_PAR_DEFAUT = "https://backend.composio.dev/api/v3.1"
#: Durée maximale d'un appel (secondes) : l'écran attend ce clic.
DELAI_S = 20.0
#: Durée de validité d'une configuration d'authentification retrouvée
#: (secondes). Elle ne change pas d'un clic à l'autre ; la relire à chaque fois
#: coûterait un appel par application.
CACHE_AUTH_CONFIG_S = 3600.0

#: Durée de validité de la liste des applications (secondes). Les slugs
#: changent rarement ; une recherche tapée lettre par lettre ne doit pas être
#: un appel réseau par caractère.
CACHE_TOOLKITS_S = 600.0

#: Cache en mémoire du processus : ``toolkit -> (date, auth_config_id)``.
_CACHE_AUTH_CONFIG: dict[str, tuple[float, str]] = {}
#: Cache des listes ``/toolkits`` : ``recherche|limite -> (date, lignes)``.
_CACHE_TOOLKITS: dict[str, tuple[float, list[dict[str, Any]]]] = {}
#: Cache des applications unitaires : ``slug -> (date, ligne)``.
_CACHE_TOOLKIT: dict[str, tuple[float, dict[str, Any]]] = {}
_VERROU = threading.Lock()


class ComposioError(RuntimeError):
    """Échec d'un appel Composio, avec ce qu'il faut pour le dire à l'écran."""

    def __init__(
        self,
        message: str,
        *,
        statut: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.statut = statut
        self.details = details or {}


def cle_plateforme() -> str | None:
    """Clé de plateforme configurée, ou ``None`` (le catalogue le dit alors)."""
    return (get_settings().composio_api_key or "").strip() or None


def identifiant_utilisateur(utilisateur_id: UUID) -> str:
    """Identifiant du compte chez Composio — stable, opaque, sans donnée civile."""
    return f"carso-{utilisateur_id}"


class ComposioClient:
    """Trois appels Composio dont dépend le branchement d'une application."""

    def __init__(
        self,
        *,
        cle: str | None = None,
        base_url: str | None = None,
        timeout: float = DELAI_S,
    ) -> None:
        self._cle = (cle or cle_plateforme() or "").strip()
        if not self._cle:
            raise ComposioError(
                "Passerelle non configurée : un administrateur doit enregistrer "
                "COMPOSIO_API_KEY (Paramètres → Secrets).",
                details={"champ": "COMPOSIO_API_KEY"},
            )
        reglages = get_settings()
        self._base = (
            base_url or reglages.composio_api_base_url or BASE_PAR_DEFAUT
        ).rstrip("/")
        self._timeout = timeout
        self._verifier = bool(reglages.mcp_ssl_verify)
        self._ca = reglages.mcp_ssl_ca_bundle or None

    # --- transport -----------------------------------------------------------

    def _appel(
        self,
        methode: str,
        chemin: str,
        *,
        params: dict[str, Any] | None = None,
        corps: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Requête JSON ; les erreurs deviennent des :class:`ComposioError`."""
        url = f"{self._base}/{chemin.lstrip('/')}"
        try:
            with httpx.Client(
                timeout=self._timeout,
                verify=self._ca or self._verifier,
            ) as client:
                reponse = client.request(
                    methode,
                    url,
                    params=params,
                    json=corps,
                    headers={ENTETE_CLE: self._cle, "Accept": "application/json"},
                )
        except httpx.HTTPError as erreur:
            _logger.warning("Composio injoignable (%s %s) : %s", methode, url, erreur)
            raise ComposioError(
                "La plateforme Composio est injoignable pour le moment : "
                "réessayez dans un instant.",
                details={"cause": type(erreur).__name__},
            ) from erreur

        if reponse.status_code >= 400:
            message = _message_erreur(reponse, secret=self._cle)
            _logger.warning(
                "Composio %s %s → %s : %s", methode, url, reponse.status_code, message
            )
            raise ComposioError(
                message,
                statut=reponse.status_code,
                details={"statut_http": reponse.status_code},
            )
        if not reponse.content:
            return {}
        try:
            charge = reponse.json()
        except ValueError as erreur:
            raise ComposioError(
                "Réponse inattendue de la plateforme Composio.",
                details={"statut_http": reponse.status_code},
            ) from erreur
        return charge if isinstance(charge, dict) else {"items": charge}

    # --- catalogue réel du fournisseur ---------------------------------------

    def toolkits(
        self, *, recherche: str | None = None, limite: int = 20
    ) -> list[dict[str, Any]]:
        """Applications **réelles**, dans l'ordre de popularité du fournisseur.

        Sans ``recherche``, la page par défaut de Composio est déjà classée par
        popularité : c'est elle qui sert de liste « populaires », au lieu d'une
        sélection locale qui finit par citer des applications inexistantes.
        Avec ``recherche``, le fournisseur filtre lui-même — un slug inconnu
        rend simplement une liste vide.

        Args:
            recherche: terme libre (nom ou slug), ou ``None`` pour la page
                par défaut.
            limite: nombre de lignes demandées.

        Returns:
            Les lignes brutes (``slug``, ``name``, ``meta``…), applications
            dépréciées écartées. Une liste vide n'est jamais une erreur.
        """
        terme = (recherche or "").strip()
        cle = f"{terme.lower()}|{limite}"
        maintenant = time.monotonic()
        with _VERROU:
            cache = _CACHE_TOOLKITS.get(cle)
        if cache is not None and maintenant - cache[0] < CACHE_TOOLKITS_S:
            return list(cache[1])

        params: dict[str, Any] = {"limit": limite}
        if terme:
            params["search"] = terme
        charge = self._appel("GET", "toolkits", params=params)
        # ``deprecated`` n'est pas toujours un booléen : l'API le rend parfois
        # sous forme d'objet (``{"toolkitId": …}``). Seul ``True`` écarte une
        # application — tester la véracité vidait tout le catalogue.
        lignes = [
            ligne
            for ligne in _elements(charge)
            if isinstance(ligne.get("slug"), str) and ligne.get("deprecated") is not True
        ]
        with _VERROU:
            _CACHE_TOOLKITS[cle] = (maintenant, lignes)
        return list(lignes)

    def toolkit(self, slug: str) -> dict[str, Any] | None:
        """Une application réelle par son slug, ou ``None`` si elle n'existe pas.

        C'est la **validation** du clic : un slug absent du fournisseur est
        refusé avant toute écriture, au lieu de créer un connecteur muet qui
        n'aurait jamais d'outils.
        """
        propre = (slug or "").strip().lower()
        if not propre:
            return None
        maintenant = time.monotonic()
        with _VERROU:
            cache = _CACHE_TOOLKIT.get(propre)
        if cache is not None and maintenant - cache[0] < CACHE_TOOLKITS_S:
            return dict(cache[1])

        try:
            charge = self._appel("GET", f"toolkits/{propre}")
        except ComposioError as erreur:
            # 404 = le fournisseur ne connaît pas ce slug : c'est une réponse,
            # pas une panne. Tout autre statut (401, 5xx) remonte.
            if erreur.statut == 404:
                return None
            raise
        if not isinstance(charge.get("slug"), str):
            return None
        with _VERROU:
            _CACHE_TOOLKIT[propre] = (maintenant, charge)
        return dict(charge)

    # --- configuration d'authentification ------------------------------------

    def auth_config(self, toolkit: str) -> str:
        """Identifiant de configuration pour cette application.

        On réutilise d'abord la configuration **gérée par Composio** (aucune
        application OAuth à créer de notre côté). Absente, elle est créée : c'est
        le seul geste que la plateforme exige pour un éditeur qui n'a pas encore
        d'application partagée.
        """
        maintenant = time.monotonic()
        with _VERROU:
            cache = _CACHE_AUTH_CONFIG.get(toolkit)
        if cache is not None and maintenant - cache[0] < CACHE_AUTH_CONFIG_S:
            return cache[1]

        trouvee = self._auth_config_existante(toolkit)
        if trouvee is None:
            trouvee = self._creer_auth_config(toolkit)

        with _VERROU:
            _CACHE_AUTH_CONFIG[toolkit] = (maintenant, trouvee)
        return trouvee

    def _auth_config_existante(self, toolkit: str) -> str | None:
        charge = self._appel(
            "GET",
            "auth_configs",
            params={
                "toolkit_slug": toolkit,
                "is_composio_managed": "true",
                "limit": 1,
            },
        )
        for item in _elements(charge):
            identifiant = _identifiant_auth_config(item)
            if identifiant:
                return identifiant
        return None

    def _creer_auth_config(self, toolkit: str) -> str:
        charge = self._appel(
            "POST",
            "auth_configs",
            corps={
                "toolkit": {"slug": toolkit},
                "auth_config": {"type": "use_composio_managed_auth", "name": toolkit},
            },
        )
        identifiant = _identifiant_auth_config(charge)
        if not identifiant:
            raise ComposioError(
                f"Composio n'a pas renvoyé de configuration d'authentification "
                f"pour « {toolkit} ».",
                details={"toolkit": toolkit},
            )
        return identifiant

    # --- comptes connectés ---------------------------------------------------

    def statuts(self, utilisateur: str) -> dict[str, str]:
        """État des comptes connectés de ce compte CARSO, par application.

        Une seule requête pour tout le catalogue : l'écran affiche « Connecté »
        sans vingt appels réseau.
        """
        charge = self._appel(
            "GET",
            "connected_accounts",
            params={"user_ids": [utilisateur], "limit": 200},
        )
        statuts: dict[str, str] = {}
        for item in _elements(charge):
            toolkit = _slug_toolkit(item)
            statut = str(item.get("status") or "").upper()
            if not toolkit or not statut:
                continue
            # Un compte révoqué ne doit pas masquer un autre compte actif de la
            # même application (Composio en autorise plusieurs par utilisateur).
            if statuts.get(toolkit) == "ACTIVE":
                continue
            statuts[toolkit] = statut
        return statuts

    def lien(self, toolkit: str, utilisateur: str) -> str | None:
        """Page de consentement hébergée, ou ``None`` si déjà autorisé.

        C'est le cœur du « un clic » : le collaborateur s'authentifie chez
        l'éditeur sur une page servie par Composio. Ni CARSO ni l'utilisateur
        n'enregistrent d'application OAuth, et le jeton ne traverse jamais
        notre application.
        """
        if self.statuts(utilisateur).get(toolkit) == "ACTIVE":
            return None
        charge = self._appel(
            "POST",
            "connected_accounts/link",
            corps={
                "auth_config_id": self.auth_config(toolkit),
                "user_id": utilisateur,
            },
        )
        url = str(charge.get("redirect_url") or "").strip()
        if not self._url_autorisation_acceptable(url):
            raise ComposioError(
                "Composio n'a pas fourni de page d'autorisation pour cette application.",
                details={"toolkit": toolkit},
            )
        return url

    def _url_autorisation_acceptable(self, url: str) -> bool:
        """HTTPS en production ; HTTP toléré seulement vers une API locale.

        La relâche ne vaut que pour un déploiement de recette dont l'API est
        elle-même en clair : ouvrir une page de consentement en HTTP depuis une
        API en HTTPS serait une régression silencieuse.
        """
        if url.startswith("https://"):
            return True
        return url.startswith("http://") and self._base.startswith("http://")

    # --- serveur MCP de l'application ---------------------------------------

    def session(self, toolkit: str, utilisateur: str) -> tuple[str, dict[str, str]]:
        """Adresse MCP limitée à **cette** application, et ses en-têtes.

        Sans cette restriction, toutes les lignes du catalogue porteraient le
        même point d'entrée et donc les mêmes outils. Une session par
        application garde des jeux d'outils distincts, sous la clé de plateforme.

        La forme du corps suit le schéma publié de l'API v3.1
        (``/openapi.json``) : ``toolkits`` accepte **soit** une liste blanche
        ``enable`` **soit** une liste noire ``disable``, et rien d'autre — un
        ``enabled`` (au pluriel) ou un champ inventé fait répondre 422 au
        fournisseur avant même de créer la session.
        """
        charge = self._appel(
            "POST",
            "tool_router/session",
            corps={
                "user_id": utilisateur,
                "toolkits": {"enable": [toolkit]},
            },
        )
        mcp = charge.get("mcp") or {}
        url = str(mcp.get("url") or "").strip()
        if not url.startswith(("https://", "http://")):
            raise ComposioError(
                "Composio n'a pas fourni d'adresse MCP pour cette application.",
                details={"toolkit": toolkit},
            )
        entetes = {
            str(cle): str(valeur)
            for cle, valeur in (mcp.get("headers") or {}).items()
            if str(cle).strip()
        }
        entetes.setdefault(ENTETE_CLE, self._cle)
        return url, entetes


# --- utilitaires --------------------------------------------------------------


def _elements(charge: dict[str, Any]) -> list[dict[str, Any]]:
    """Liste d'objets d'une réponse Composio (``items``, ``data`` ou tableau)."""
    for cle in ("items", "data", "connected_accounts", "auth_configs"):
        valeur = charge.get(cle)
        if isinstance(valeur, list):
            return [element for element in valeur if isinstance(element, dict)]
    if isinstance(charge, list):
        return [element for element in charge if isinstance(element, dict)]
    return []


def _identifiant_auth_config(charge: dict[str, Any]) -> str | None:
    """``auth_config.id`` d'une réponse de création ou d'une ligne de liste."""
    candidats: list[Any] = []
    auth_config = charge.get("auth_config")
    if isinstance(auth_config, dict):
        candidats.append(auth_config.get("id"))
    candidats.append(charge.get("id"))
    for candidat in candidats:
        if isinstance(candidat, str) and candidat.strip():
            return candidat.strip()
    return None


def _slug_toolkit(item: dict[str, Any]) -> str | None:
    """Slug de l'application d'un compte connecté (deux formes selon la version)."""
    toolkit = item.get("toolkit")
    if isinstance(toolkit, dict):
        slug = toolkit.get("slug")
        if isinstance(slug, str) and slug.strip():
            return slug.strip().lower()
    direct = item.get("toolkit_slug")
    if isinstance(direct, str) and direct.strip():
        return direct.strip().lower()
    return None


#: Une clé d'API telle qu'un fournisseur peut la citer dans un refus.
_MOTIF_CLE_API = re.compile(r"\bck_[A-Za-z0-9_-]{6,}\b")
#: Préfixes publiés par Composio : ``ak_`` ouvre la plateforme (``x-api-key``),
#: ``ck_`` n'ouvre que les clients MCP grand public (``x-consumer-api-key``).
PREFIXE_PROJET = "ak_"
PREFIXE_CONSOMMATEUR = "ck_"


def cle_hors_plateforme(cle: str) -> str | None:
    """Diagnostic d'une clé qui n'ouvre pas l'API de plateforme, sinon ``None``.

    Les deux secrets portent le nom de « clé API » dans l'interface du
    fournisseur, et le second est le plus facile à trouver : la page
    « Sessions & API Key » de l'espace Connect (dashboard.composio.dev →
    Connect) affiche une clé ``ck_…`` qui ne sert qu'aux clients MCP, envoyée en
    ``x-consumer-api-key``. Interrogée sur l'API de plateforme (``x-api-key``,
    ``auth_configs``, ``tool_router/session``), elle répond 401 « Invalid API
    key ». C'est l'écart qui a coûté deux diagnostics (5 et 6 décembre 2026) :
    le catalogue dit désormais **quelle** clé est chargée et où prendre l'autre.
    """
    if not cle.startswith(PREFIXE_CONSOMMATEUR):
        return None
    return (
        "COMPOSIO_API_KEY est à remplacer : cette clé commence par « ck_ », "
        "c'est une clé « consommateur » (Connect → Sessions & API Key), "
        "réservée aux clients MCP via l'en-tête x-consumer-api-key. L'API de "
        "plateforme attend la clé de « projet » (préfixe « ak_ ») : "
        "dashboard.composio.dev → Settings → Project Settings → API Keys."
    )


def _empreinte(cle: str) -> str:
    """Forme masquée d'une clé : de quoi la reconnaître, pas de quoi l'utiliser."""
    return f"{cle[:3]}**{cle[-4:]}" if len(cle) > 8 else "**"


def _masquer(texte: str, secret: str | None = None) -> str:
    """Retire toute clé d'API d'un message destiné à l'écran et au journal.

    Un fournisseur cite volontiers la clé qu'il refuse (« Invalid API key:
    ck_**E209 »). Ce détail est **le seul** qui distingue la clé réellement
    chargée de celle qu'on croit avoir enregistrée : on le garde, mais masqué —
    une clé entière ne doit jamais traverser une réponse d'erreur ni un journal.
    """
    if secret:
        texte = texte.replace(secret, _empreinte(secret))
    return _MOTIF_CLE_API.sub(lambda trouve: _empreinte(trouve.group(0)), texte)


def _message_erreur(reponse: httpx.Response, *, secret: str | None = None) -> str:
    """Message d'erreur actionnable, tiré de la réponse du fournisseur."""
    detail = ""
    try:
        charge = reponse.json()
    except ValueError:
        charge = None
    if isinstance(charge, dict):
        for cle in ("error", "message", "detail"):
            valeur = charge.get(cle)
            if isinstance(valeur, str) and valeur.strip():
                detail = valeur.strip()
                break
            if isinstance(valeur, dict):
                sous = valeur.get("message")
                if isinstance(sous, str) and sous.strip():
                    detail = sous.strip()
                    # ``errors`` porte le détail champ par champ d'un 422 :
                    # c'est la seule information qui dit quoi corriger.
                    erreurs = valeur.get("errors")
                    if isinstance(erreurs, list) and erreurs:
                        detail = f"{detail} (" + "; ".join(
                            str(element) for element in erreurs if str(element).strip()
                        ) + ")"
                    break
    if detail:
        detail = _masquer(detail, secret)
    if reponse.status_code in (401, 403):
        # Le fournisseur masque déjà la clé refusée ; la citer est ce qui permet
        # de voir qu'il s'agit de l'ANCIENNE clé et non de celle qu'on vient
        # d'enregistrer — l'écart qui a coûté un diagnostic le 6 décembre.
        citee = f" — le fournisseur indique « {detail} »" if detail else ""
        souci = cle_hors_plateforme(secret) if secret else None
        piste = (
            f" {souci[0].upper()}{souci[1:]}"
            if souci
            else " Vérifier COMPOSIO_API_KEY dans Paramètres → Secrets"
            " (le `.env` est relu au redémarrage du backend s'il a été modifié à la main)."
        )
        return (
            f"La clé de plateforme Composio est refusée ({reponse.status_code})"
            f"{citee} :{piste}"
        )
    if reponse.status_code == 404:
        return (
            "Composio ne connaît pas cette application"
            + (f" ({detail})" if detail else "")
            + " : vérifier son identifiant dans le catalogue."
        )
    if reponse.status_code == 429:
        return "Composio limite le débit (429) : réessayer dans un instant."
    suffixe = f" — {detail}" if detail else ""
    return f"Composio a refusé la demande ({reponse.status_code}){suffixe}."


__all__ = [
    "BASE_PAR_DEFAUT",
    "CACHE_TOOLKITS_S",
    "ENTETE_CLE",
    "ComposioClient",
    "ComposioError",
    "cle_hors_plateforme",
    "cle_plateforme",
    "identifiant_utilisateur",
]
