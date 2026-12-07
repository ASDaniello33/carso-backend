"""Service du catalogue MCP — brancher une application **réelle** en un clic.

Ce que le service fait, et pourquoi il est séparé de la route : un clic doit
produire **exactement** ce qu'un formulaire MCP bien rempli produirait. La
connaissance du branchement (application, jeu d'outils) vient du fournisseur
(:mod:`app.infrastructure.composio_client`, ``GET /toolkits``) ; la création, la
validation et l'audit restent ceux de :class:`ServeurMcpService` — aucune
écriture parallèle, aucune règle dupliquée.

Depuis l'incrément 93, **aucune application n'est écrite dans le code** : la
liste populaire est la page par défaut du fournisseur (déjà classée par
popularité), la recherche est la sienne, l'icône est ``meta.logo`` et le clic
valide le slug auprès de lui. Un slug inconnu est donc refusé **avant** toute
écriture, au lieu de produire un connecteur muet.

Quatre garanties portées ici :

1. **le clic aboutit sans configuration chez l'éditeur** — la clé de plateforme
   suffit : le service ouvre la page de consentement hébergée et récupère une
   adresse MCP limitée à cette application ;
2. **idempotence** — recliquer « Connecter » ne casse rien : le connecteur
   existant est retrouvé, son adresse rafraîchie, ses autres réglages conservés ;
3. **les prérequis sont dits avant l'échec** — clé de plateforme absente ou de
   mauvaise famille, clé de chiffrement absente : le motif est rendu avec la
   liste, jamais un 500 découvert plus tard ;
4. **les outils sont enregistrés sans geste** — après le consentement, la
   lecture du catalogue sonde le connecteur une fois et conserve les outils
   obtenus (voir :meth:`CatalogueMcpService._sonder_si_absent`).
"""

from __future__ import annotations

import json
import logging
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.application.services.parametres_service import ServeurMcpService
from app.core.chiffrement import chiffrement_disponible
from app.core.config import get_settings
from app.core.errors import NotFoundError, ServiceExterneError
from app.core.errors import ValidationError as BusinessValidationError
from app.domain.catalogue_mcp import (
    LIMITE_POPULAIRES,
    LIMITE_RECHERCHE,
    RECHERCHE_MIN,
    ApplicationMcp,
    application_depuis_toolkit,
)
from app.domain.mcp import AGENT_CONNECTEURS_PERSONNELS, ServeurMcp
from app.infrastructure.composio_client import (
    ComposioClient,
    ComposioError,
    cle_hors_plateforme,
    cle_plateforme,
    identifiant_utilisateur,
)

_logger = logging.getLogger(__name__)

#: Transport de tous les serveurs MCP distants du catalogue (spécification MCP).
TRANSPORT_RESEAU = "streamable_http"

#: Mode d'authentification des connecteurs du catalogue : la clé de plateforme
#: voyage en en-tête chiffré, jamais un jeton par utilisateur côté CARSO (la
#: passerelle conserve les consentements).
MODE_PLATEFORME = "en_tetes"


class CatalogueMcpService:
    """Catalogue et branchement des applications pour **un** compte.

    Args:
        session: session SQLAlchemy de la requête (une transaction).
        utilisateur_id: propriétaire des connecteurs créés — jamais un autre
            compte, jamais l'espace global partagé.
        client: client Composio injecté (les tests n'ont pas de réseau) ; par
            défaut, un client construit avec les réglages du déploiement.
    """

    def __init__(
        self,
        session: Session,
        utilisateur_id: UUID,
        *,
        client: ComposioClient | None = None,
    ) -> None:
        self._session = session
        self._utilisateur_id = utilisateur_id
        self._client = client
        self.serveurs = ServeurMcpService(session, actor_id=str(utilisateur_id))

    # --- lecture -------------------------------------------------------------

    def lister(self) -> dict[str, Any]:
        """Applications réelles du fournisseur, populaires d'abord.

        L'écran n'a pas à recouper deux réponses : la liste porte son état de
        disponibilité et, pour chaque application, l'état de branchement du
        compte (connecteur existant, consentement donné chez l'éditeur).

        Une seule requête de consentement pour tout le catalogue. Une panne du
        fournisseur **ne casse pas** l'écran : la liste revient vide, et le clic
        suivant redemandera la vérité — jamais un « Connecté » supposé.

        Returns:
            ``{"disponible": bool, "motif_indisponible": str | None,
            "applications": [...]}``. Quand un prérequis manque (clé Composio,
            clé de chiffrement), ``applications`` est vide et le motif est dit :
            la liste ne peut pas être fabriquée sans le fournisseur.
        """
        disponible, motif = self._disponibilite()
        if not disponible:
            return {
                "disponible": False,
                "motif_indisponible": motif,
                "applications": [],
            }
        return {
            "disponible": True,
            "motif_indisponible": None,
            "applications": self._vues(self._populaires()),
        }

    def rechercher(self, q: str) -> list[dict[str, Any]]:
        """Recherche une application **réelle** chez le fournisseur.

        Args:
            q: terme libre (nom ou slug). En dessous de :data:`RECHERCHE_MIN`
                caractères, aucun appel n'est fait : le fournisseur rendrait
                tout son catalogue.

        Returns:
            Les applications trouvées, avec l'état du compte pour chacune.

        Raises:
            BusinessValidationError: catalogue indisponible (prérequis manquant)
                ou terme trop court côté fournisseur.
            ServiceExterneError: la passerelle refuse **notre** clé (401/403).
        """
        terme = (q or "").strip()
        if len(terme) < RECHERCHE_MIN:
            return []
        disponible, motif = self._disponibilite()
        if not disponible:
            raise BusinessValidationError(
                motif or "Catalogue indisponible.",
                details={"champ": "recherche"},
            )
        try:
            lignes = self._composio().toolkits(
                recherche=terme, limite=LIMITE_RECHERCHE
            )
        except ComposioError as erreur:
            raise self._refus(erreur, terme) from erreur
        return self._vues(self._applications(lignes))

    # --- écriture ------------------------------------------------------------

    def connecter(
        self, slug: str, *, retour: str = "parametres"
    ) -> tuple[ServeurMcp, str | None]:
        """Crée (ou retrouve) le connecteur personnel de cette application.

        Args:
            slug: identifiant de l'application chez le fournisseur — celui que
                la liste ou la recherche vient de rendre, jamais un slug forgé.
            retour: page de l'interface à rouvrir après le consentement (le
                catalogue vit dans le profil ; conservé pour la route de rappel).

        Returns:
            Le connecteur et, si le consentement manque encore, la page
            d'autorisation à ouvrir. ``None`` signifie « déjà autorisé » : le
            connecteur est utilisable en l'état.

        Raises:
            NotFoundError: le fournisseur ne connaît pas ce slug.
            ServiceExterneError: la passerelle refuse **notre** clé de
                plateforme (401/403). Ce n'est pas une faute de la demande de
                l'utilisateur : répondre 422 ferait chercher un corps d'appel
                invalide, alors que seul ``COMPOSIO_API_KEY`` est en cause.
            BusinessValidationError: prérequis manquant (clé de plateforme, clé
                de chiffrement), refus du fournisseur pour une autre raison, ou
                nom déjà pris par un connecteur déclaré à la main.
        """
        _ = retour
        propre = (slug or "").strip().lower()
        disponible, motif = self._disponibilite()
        if not disponible:
            raise BusinessValidationError(
                motif or "Application indisponible.",
                details={"application": propre, "champ": "catalogue"},
            )

        client = self._composio()
        application: ApplicationMcp | None = None
        try:
            # Validation **chez le fournisseur** : c'est elle qui empêche une
            # application fictive de devenir un connecteur sans outils.
            charge = client.toolkit(propre)
            application = application_depuis_toolkit(charge) if charge else None
            if application is None:
                raise NotFoundError(
                    f"Application inconnue chez Composio : {propre!r}"
                )
            utilisateur = identifiant_utilisateur(self._utilisateur_id)
            lien = client.lien(application.toolkit, utilisateur)
            url, entetes = client.session(application.toolkit, utilisateur)
            # La clé de plateforme voyage avec les en-têtes de session : sans
            # elle, le serveur MCP rendu répond 401 à l'agent.
            entetes = {**self._entete_plateforme(), **entetes}
        except ComposioError as erreur:
            # Un 401/403 du fournisseur porte sur l'authentification de CARSO,
            # jamais sur la requête du collaborateur : c'est une dépendance qui
            # refuse (502), pas une validation (422). Le message reste le même ;
            # seul le statut cesse de faire chercher une erreur de payload.
            nom = application.nom if application is not None else propre
            raise self._refus(erreur, nom) from erreur

        existant = self.serveurs.serveurs.get_par_nom(
            application.slug, utilisateur_id=self._utilisateur_id
        )
        if existant is not None and existant.mode_authentification != MODE_PLATEFORME:
            # Le nom est unique par propriétaire et sert de préfixe d'outils :
            # écraser un connecteur déclaré à la main changerait le contrat vu
            # par l'agent sans le dire.
            raise BusinessValidationError(
                f"Un connecteur personnel « {application.slug} » existe déjà avec "
                "un autre mode d'authentification : renommez-le ou supprimez-le "
                "avant de brancher cette application.",
                details={"nom": application.slug, "url_existante": existant.url},
            )

        ligne = self.serveurs.enregistrer(
            nom=application.slug,
            transport=TRANSPORT_RESEAU,
            url=url,
            commande=None,
            arguments=[],
            # Un connecteur personnel n'alimente que l'agent personnel du compte
            # (règle du 10/10, appliquée par le service).
            agents=[AGENT_CONNECTEURS_PERSONNELS],
            # La clé de plateforme et les en-têtes de session sont chiffrés au
            # repos comme tout secret de connecteur ; l'API n'en rend que les
            # noms. Ils sont réécrits à chaque clic parce que l'adresse MCP est
            # une session : une adresse neuve peut exiger un en-tête neuf.
            en_tetes=entetes,
            actif=True,
            modifie_par=str(self._utilisateur_id),
            utilisateur_id=self._utilisateur_id,
            mode_authentification=MODE_PLATEFORME,
            oauth_client_id=None,
        )
        if lien is None:
            # Consentement déjà donné : le clic est le moment où le connecteur
            # devient utilisable, sa sonde est donc posée tout de suite — les
            # outils sont enregistrés sans passer par « Tester » puis
            # « Enregistrer ».
            self._sonder_si_absent(ligne)
        return ligne, lien

    # --- interne -------------------------------------------------------------

    def _composio(self) -> ComposioClient:
        """Client de la passerelle (celui injecté, sinon celui du déploiement)."""
        if self._client is not None:
            return self._client
        return ComposioClient()

    def _populaires(self) -> list[ApplicationMcp]:
        """Page par défaut du fournisseur, dans son ordre de popularité."""
        try:
            lignes = self._composio().toolkits(limite=LIMITE_POPULAIRES)
        except ComposioError as erreur:
            # Une panne du fournisseur ne doit pas vider l'écran en silence :
            # elle est journalisée, et le prochain clic redemandera la vérité.
            _logger.info("Catalogue Composio indisponible : %s", erreur)
            return []
        return self._applications(lignes)

    @staticmethod
    def _applications(lignes: list[dict[str, Any]]) -> list[ApplicationMcp]:
        """Lignes brutes → applications exploitables (les illisibles écartées)."""
        applications: list[ApplicationMcp] = []
        for ligne in lignes:
            application = application_depuis_toolkit(ligne)
            if application is not None:
                applications.append(application)
        return applications

    def _vues(self, applications: list[ApplicationMcp]) -> list[dict[str, Any]]:
        """Projection d'affichage : application + état du compte."""
        statuts = self._statuts()
        existants = {
            serveur.nom: serveur
            for serveur in self.serveurs.lister(utilisateur_id=self._utilisateur_id)
        }
        vues: list[dict[str, Any]] = []
        for application in applications:
            connecteur = existants.get(application.slug)
            autorise = statuts.get(application.toolkit) == "ACTIVE"
            if autorise and connecteur is not None:
                # Consentement donné (le plus souvent dans l'onglet qui vient de
                # se fermer) : la sonde est faite ici, une fois, pour que
                # l'écran affiche les outils sans que le compte ait à cliquer
                # « Tester ». Une seule fois : le résultat — réussi ou non — est
                # conservé, donc une panne n'est pas réinterrogée à chaque
                # lecture, et un nouveau clic sur « Tester » reste possible.
                self._sonder_si_absent(connecteur)
            if autorise:
                statut = "autorise"
            elif connecteur is not None:
                statut = "jamais"
            else:
                statut = "non_requis"
            vues.append(
                {
                    "slug": application.slug,
                    "nom": application.nom,
                    "description": application.description,
                    "categorie": application.categorie,
                    "fournisseur": application.fournisseur,
                    "logo": application.logo,
                    "outils": application.outils,
                    "url": self._url(application),
                    "connecte": connecteur is not None,
                    "nom_connecteur": connecteur.nom if connecteur is not None else None,
                    "oauth_statut": statut,
                }
            )
        return vues

    def _statuts(self) -> dict[str, str]:
        """États de consentement par application, ou ``{}`` si indisponible."""
        cle = cle_plateforme()
        # Clé absente **ou** de la mauvaise famille : aucun appel, il serait
        # refusé (401) et l'écran afficherait une panne au lieu du motif.
        if cle is None or cle_hors_plateforme(cle) is not None:
            return {}
        try:
            return self._composio().statuts(
                identifiant_utilisateur(self._utilisateur_id)
            )
        except ComposioError as erreur:
            # Une panne du fournisseur ne doit pas vider l'écran : l'état local
            # reste affiché, et le clic suivant redemandera la vérité.
            _logger.info("État Composio indisponible : %s", erreur)
            return {}

    def _sonder_si_absent(self, serveur: ServeurMcp) -> None:
        """Sonde **réelle** d'un connecteur qui n'en a pas encore, une seule fois.

        Pourquoi ici : après le consentement, le collaborateur devait découvrir
        « Tester » puis « Enregistrer » pour que le connecteur soit utilisable —
        deux gestes que rien n'exige côté serveur (les outils se chargent au
        montage du graphe). La sonde est donc posée par le serveur, et le
        résultat — outils obtenus ou erreur dépliée — sert l'écran.

        Aucun appel réseau n'est déclenché quand un client a été injecté : un
        test doit rester déterministe et hors ligne.
        """
        if serveur.derniere_sonde or self._client is not None:
            return
        from app.agents.mcp import sonder_serveur

        serveur.derniere_sonde = json.dumps(
            sonder_serveur(serveur), ensure_ascii=False
        )
        # Le même objet est relu par la projection de la réponse : sans ce
        # flush, la ligne relue porterait encore « jamais testé ».
        self._session.flush()

    def _url(self, application: ApplicationMcp) -> str:
        """Adresse d'affichage : la passerelle configurée.

        ``COMPOSIO_MCP_URL`` existe parce qu'une organisation peut être servie
        par une autre région ou un proxy : la valeur publiée par le catalogue
        reste le défaut documenté, jamais une vérité figée dans le code.
        """
        return (get_settings().composio_mcp_url or application.url).strip()

    @staticmethod
    def _entete_plateforme() -> dict[str, str]:
        """En-tête d'authentification de la plateforme (jamais rendu par l'API)."""
        cle = cle_plateforme()
        return {"x-api-key": cle} if cle else {}

    @staticmethod
    def _refus(erreur: ComposioError, nom: str) -> Exception:
        """Erreur de branchement : 502 si c'est **notre** clé, 422 sinon."""
        refus = (
            ServiceExterneError
            if erreur.statut in (401, 403)
            else BusinessValidationError
        )
        return refus(
            f"{nom} : {erreur}",
            details={
                "application": nom,
                "fournisseur": "composio",
                **erreur.details,
            },
        )

    @staticmethod
    def _disponibilite() -> tuple[bool, str | None]:
        """Prérequis du branchement, dits **avant** le clic.

        Une application indisponible reste affichée : la masquer laisserait
        croire que CARSO ne la propose pas, alors qu'il manque un réglage.
        """
        if not chiffrement_disponible():
            return False, (
                "Aucune clé de chiffrement : renseigner PARAMETRES_CHIFFREMENT_KEY "
                "(ou AUTH_SECRET) avant de brancher une application."
            )
        cle = cle_plateforme()
        if cle is None:
            return False, (
                "Passerelle Composio non configurée : un administrateur doit "
                "enregistrer COMPOSIO_API_KEY (Paramètres → Secrets)."
            )
        # Une clé de mauvaise famille ne se découvre pas au clic : elle est dite
        # ici, avant l'appel réseau, parce que le refus du fournisseur (401)
        # parle de « clé invalide » sans jamais nommer la clé attendue.
        # Motif **court** : l'écran le montre à la place de la liste. Le détail
        # long (deux familles de clés) est dans le message d'erreur du client.
        if cle_hors_plateforme(cle) is not None:
            return False, (
                "Clé Composio « ck_ » (consommateur) : remplacer COMPOSIO_API_KEY "
                "par la clé de projet « ak_ » (Settings → Project Settings → "
                "API Keys) dans Paramètres → Secrets."
            )
        return True, None


__all__ = [
    "CatalogueMcpService",
    "MODE_PLATEFORME",
    "TRANSPORT_RESEAU",
]
