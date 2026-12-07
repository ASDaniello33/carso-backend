"""Tests — catalogue MCP en un clic, branché par application (incrément 91).

Ce que ces tests protègent :

1. **un clic produit un connecteur correct** — adresse MCP de l'application,
   transport réseau, mode « en-têtes » (clé de plateforme), et **uniquement**
   l'agent personnel du compte ;
2. **le consentement reste humain et hébergé** — le service rend la page
   d'autorisation du fournisseur, il ne stocke aucun jeton d'éditeur ;
3. **le clic aboutit sans configuration chez l'éditeur** — aucune application
   OAuth locale, aucun identifiant saisi par le collaborateur : la clé de
   plateforme suffit ;
4. **les prérequis sont dits avant l'échec** — clé de plateforme absente,
   application refusée par le fournisseur, connecteur homonyme déclaré à la
   main : le message nomme le réglage ou le connecteur, jamais un 500 ;
5. **aucun nom d'application ne peut être détourné** — la route de rappel ne
   redirige que vers une page de l'interface, jamais vers une URL fournie.
"""

from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_current_user
from app.application.services import catalogue_mcp_service as module_service
from app.application.services import mcp_oauth_service
from app.application.services.catalogue_mcp_service import CatalogueMcpService
from app.core.config import get_settings
from app.core.errors import NotFoundError, ServiceExterneError
from app.core.errors import ValidationError as BusinessValidationError
from app.domain.enums import RoleUtilisateur
from app.domain.identity import Utilisateur
from app.infrastructure import composio_client as module_client
from app.infrastructure.composio_client import ComposioClient, ComposioError
from tests.conftest import seed


def _ligne_toolkit(
    slug: str, nom: str, description: str, categorie: str, outils: int
) -> dict[str, object]:
    """Ligne ``GET /toolkits`` telle que le fournisseur la rend (forme réelle)."""
    return {
        "slug": slug,
        "name": nom,
        "deprecated": False,
        "meta": {
            "description": description,
            "logo": f"https://logos.composio.dev/api/{slug}",
            "categories": [{"id": categorie, "name": categorie}],
            "tools_count": outils,
        },
    }


#: Applications **réelles** simulées : aucune n'est écrite dans le code de
#: production (le catalogue est lu chez le fournisseur).
TOOLKITS_TEST: tuple[dict[str, object], ...] = (
    _ligne_toolkit("gmail", "Gmail", "Gmail is Google's email service", "email", 61),
    _ligne_toolkit("github", "GitHub", "GitHub hosts repositories", "developer-tools", 210),
    _ligne_toolkit("vercel", "Vercel", "Deploy frontends", "developer-tools", 24),
    _ligne_toolkit("linear", "Linear", "Track issues", "productivity", 40),
    _ligne_toolkit("slack", "Slack", "Team chat", "team-chat", 165),
)


class ClientFactice:
    """Client Composio sans réseau : les appels sont tracés, pas envoyés."""

    def __init__(
        self,
        statut: str | None = None,
        *,
        panne: str | None = None,
        panne_statut: int | None = None,
    ) -> None:
        self.statut = statut
        self._panne = panne
        #: Statut HTTP du fournisseur simulé : distingue un refus d'authentification
        #: (401/403, qui porte sur notre clé) d'un refus de la demande (422).
        self._panne_statut = panne_statut
        self.statuts_appeles = 0
        self.toolkits_appeles = 0
        self.recherches: list[str] = []
        self.liens: list[tuple[str, str]] = []
        self.sessions: list[tuple[str, str]] = []

    def statuts(self, utilisateur: str) -> dict[str, str]:
        self.statuts_appeles += 1
        if self._panne:
            raise self._refus()
        if not self.statut:
            return {}
        return {str(ligne["slug"]): self.statut for ligne in TOOLKITS_TEST}

    def toolkits(
        self, *, recherche: str | None = None, limite: int = 20
    ) -> list[dict[str, object]]:
        """Page par défaut ou recherche, comme le vrai client."""
        self.toolkits_appeles += 1
        self.recherches.append(recherche or "")
        if self._panne:
            raise self._refus()
        terme = (recherche or "").lower()
        lignes = [
            ligne
            for ligne in TOOLKITS_TEST
            if not terme
            or terme in str(ligne["slug"])
            or terme in str(ligne["name"]).lower()
        ]
        return lignes[:limite]

    def toolkit(self, slug: str) -> dict[str, object] | None:
        """Application unitaire : ``None`` si le fournisseur ne la connaît pas."""
        if self._panne:
            raise self._refus()
        return next(
            (ligne for ligne in TOOLKITS_TEST if ligne["slug"] == slug), None
        )

    def _refus(self) -> ComposioError:
        """Refus du fournisseur, avec le statut HTTP comme le vrai client."""
        details = (
            {"statut_http": self._panne_statut} if self._panne_statut is not None else {}
        )
        return ComposioError(self._panne or "", statut=self._panne_statut, details=details)

    def lien(self, toolkit: str, utilisateur: str) -> str | None:
        self.liens.append((toolkit, utilisateur))
        if self._panne:
            raise self._refus()
        if self.statut == "ACTIVE":
            return None
        return f"https://connect.composio.test/{toolkit}"

    def session(self, toolkit: str, utilisateur: str) -> tuple[str, dict[str, str]]:
        self.sessions.append((toolkit, utilisateur))
        return (
            f"https://mcp.composio.test/{toolkit}",
            {"x-api-key": "cle-plateforme-test", "x-session-id": "trs_test"},
        )


@pytest.fixture
def utilisateur(api_session_factory: sessionmaker[Session]) -> Utilisateur:
    """Un collaborateur ordinaire — pas un administrateur."""
    compte = Utilisateur(
        email=f"collaborateur-{uuid4().hex[:8]}@carso.test",
        nom="Rakoto",
        prenom="Soa",
        password_hash="x",
        role=RoleUtilisateur.COLLABORATEUR.value,
    )
    seed(api_session_factory, compte)
    return compte


@pytest.fixture
def client_composio(monkeypatch: pytest.MonkeyPatch) -> ClientFactice:
    """Clé de plateforme posée : le catalogue est disponible."""
    monkeypatch.setenv("COMPOSIO_API_KEY", "cle-plateforme-test")
    get_settings.cache_clear()
    return ClientFactice()


@pytest.fixture
def service(
    api_session_factory: sessionmaker[Session],
    utilisateur: Utilisateur,
    client_composio: ClientFactice,
):
    """Service du catalogue branché sur le faux client, session refermée après."""
    session = api_session_factory()
    try:
        yield CatalogueMcpService(session, utilisateur.id, client=client_composio)
    finally:
        session.close()


# --- 1. Catalogue ---------------------------------------------------------------


def test_le_catalogue_est_celui_du_fournisseur(
    service: CatalogueMcpService, client_composio: ClientFactice, cle_chiffrement: str
) -> None:
    """Aucune liste locale : slugs, noms, icônes et comptes d'outils viennent de l'API."""
    vue = service.lister()

    assert vue["disponible"] is True
    assert vue["motif_indisponible"] is None
    assert [a["slug"] for a in vue["applications"]] == [
        ligne["slug"] for ligne in TOOLKITS_TEST
    ]
    gmail = vue["applications"][0]
    assert gmail["nom"] == "Gmail"
    assert gmail["logo"] == "https://logos.composio.dev/api/gmail"
    assert gmail["outils"] == 61
    assert gmail["categorie"] == "email"
    assert gmail["connecte"] is False
    # Un appel de liste et un de statuts pour tout le catalogue — jamais un par
    # application.
    assert client_composio.toolkits_appeles == 1
    assert client_composio.statuts_appeles == 1


def test_la_recherche_interroge_le_fournisseur(
    service: CatalogueMcpService, client_composio: ClientFactice, cle_chiffrement: str
) -> None:
    """Le terme part chez le fournisseur ; un slug inconnu ne rend rien."""
    assert [a["slug"] for a in service.rechercher("git")] == ["github"]
    assert service.rechercher("application-inexistante") == []
    assert client_composio.recherches == ["git", "application-inexistante"]


def test_une_recherche_trop_courte_ne_part_pas(
    service: CatalogueMcpService, client_composio: ClientFactice, cle_chiffrement: str
) -> None:
    """En dessous de deux caractères, aucun appel : le fournisseur rendrait tout."""
    assert service.rechercher("g") == []
    assert client_composio.recherches == []


def test_seule_une_depreciation_explicite_ecarte_une_application(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """L'API rend parfois ``deprecated`` en objet : seule la valeur ``True`` écarte.

    Constaté sur l'API réelle : ``{"deprecated": {"toolkitId": …}}`` sur Gmail,
    Composio et GitHub, des applications parfaitement actives. Tester la
    véracité de ce champ vidait donc tout le catalogue « populaires ».
    """
    monkeypatch.setenv("COMPOSIO_API_KEY", "ak_test")
    get_settings.cache_clear()
    module_client._CACHE_TOOLKITS.clear()

    client = module_client.ComposioClient()
    monkeypatch.setattr(
        client,
        "_appel",
        lambda *args, **kwargs: {
            "items": [
                {"slug": "gmail", "name": "Gmail", "deprecated": {"toolkitId": "x"}},
                {"slug": "vieux", "name": "Vieux", "deprecated": True},
                {"slug": "slack", "name": "Slack", "deprecated": False},
                {"name": "ligne sans slug"},
            ]
        },
    )

    assert [ligne["slug"] for ligne in client.toolkits(limite=4)] == ["gmail", "slack"]


def test_lister_rend_l_etat_du_compte_et_la_disponibilite(
    api_session_factory: sessionmaker[Session],
    utilisateur: Utilisateur,
    cle_chiffrement: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sans clé de plateforme, **toutes** les lignes restent affichées, indisponibles."""
    # Valeur vide plutôt que variable absente : ``backend/.env`` peut porter une
    # vraie clé sur le poste, et l'environnement a priorité sur ce fichier.
    monkeypatch.setenv("COMPOSIO_API_KEY", "")
    get_settings.cache_clear()
    session = api_session_factory()
    try:
        vue = CatalogueMcpService(session, utilisateur.id).lister()
    finally:
        session.close()

    assert vue["disponible"] is False
    assert "COMPOSIO_API_KEY" in (vue["motif_indisponible"] or "")
    assert vue["applications"] == [], "aucune application ne peut être fabriquée"


def test_lister_suit_le_consentement_donne_chez_l_editeur(
    service: CatalogueMcpService, client_composio: ClientFactice, cle_chiffrement: str
) -> None:
    """Un compte ACTIVE côté passerelle affiche « autorisé », sans rien écrire."""
    client_composio.statut = "ACTIVE"

    vues = {vue["slug"]: vue for vue in service.lister()["applications"]}

    gmail = vues["gmail"]
    assert gmail["connecte"] is False
    assert gmail["oauth_statut"] == "autorise"
    assert client_composio.statuts_appeles == 1, "un seul appel pour tout le catalogue"


# --- 2. Branchement en un clic ---------------------------------------------------


def test_connecter_cree_un_connecteur_limite_a_l_application(
    service: CatalogueMcpService,
    utilisateur: Utilisateur,
    client_composio: ClientFactice,
    cle_chiffrement: str,
) -> None:
    """Un clic : connecteur personnel à l'adresse MCP de l'application + consentement."""
    ligne, url = service.connecter("gmail", retour="profil")

    assert ligne.nom == "gmail"
    assert ligne.url == "https://mcp.composio.test/gmail"
    assert ligne.transport == "streamable_http"
    assert ligne.mode_authentification == "en_tetes"
    assert ligne.agents == ["agent_personnel"]
    assert ligne.utilisateur_id == utilisateur.id
    assert ligne.actif is True
    assert url == "https://connect.composio.test/gmail"
    assert client_composio.liens == [("gmail", f"carso-{utilisateur.id}")]
    assert client_composio.sessions == [("gmail", f"carso-{utilisateur.id}")]


def test_la_cle_de_plateforme_est_chiffree_et_jamais_rendue(
    service: CatalogueMcpService, client_composio: ClientFactice, cle_chiffrement: str
) -> None:
    """Les en-têtes sont chiffrés au repos ; la projection n'en donne que les noms."""
    ligne, _url = service.connecter("slack")

    assert service.serveurs.noms_en_tetes(ligne) == ["x-api-key", "x-session-id"]
    assert "cle-plateforme-test" not in str(ligne.resume())
    assert ligne.en_tetes_chiffres and "cle-plateforme-test" not in ligne.en_tetes_chiffres


def test_un_second_clic_ne_redemande_pas_d_autorisation(
    service: CatalogueMcpService, client_composio: ClientFactice, cle_chiffrement: str
) -> None:
    """Consentement déjà donné : aucune page à ouvrir, même connecteur."""
    ligne, _url = service.connecter("linear")
    client_composio.statut = "ACTIVE"

    relu, url = service.connecter("linear")

    assert url is None
    assert relu.id == ligne.id
    assert relu.nom == "linear"


def _sonde_factice(serveur: object) -> dict[str, object]:
    """Sonde de test : aucun réseau, un outil nommé comme le vrai."""
    return {
        "le": "2026-12-06T12:00:00+00:00",
        "ok": True,
        "duree_ms": 12,
        "nb_outils": 1,
        "outils": ["gmail_COMPOSIO_SEARCH_TOOLS"],
        "erreur": None,
        "causes": [],
    }


def test_le_catalogue_sonde_le_connecteur_autorise_sans_clic(
    api_session_factory: sessionmaker[Session],
    utilisateur: Utilisateur,
    cle_chiffrement: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Consentement déjà donné : les outils sont enregistrés sans « Tester ».

    Le collaborateur devait sinon découvrir deux gestes — « Tester » puis
    « Enregistrer » — que rien n'exige côté serveur, pour que son connecteur
    passe de « jamais testé » à utilisable (constaté le 6 décembre 2026).
    """
    monkeypatch.setenv("COMPOSIO_API_KEY", "cle-plateforme-test")
    get_settings.cache_clear()
    monkeypatch.setattr("app.agents.mcp.sonder_serveur", _sonde_factice)
    client = ClientFactice()
    monkeypatch.setattr(module_service, "ComposioClient", lambda *a, **k: client)

    session = api_session_factory()
    try:
        service = CatalogueMcpService(session, utilisateur.id)
        # Premier clic : le consentement manque encore, rien n'est sondé — une
        # sonde à cet instant dirait « échec » d'un connecteur simplement pas
        # encore autorisé.
        service.connecter("gmail")
        ligne = service.serveurs.serveurs.get_par_nom(
            "gmail", utilisateur_id=utilisateur.id
        )
        assert ligne is not None
        assert ligne.derniere_sonde is None

        # Retour du consentement : la lecture suivante du catalogue sonde.
        client.statut = "ACTIVE"
        vues = {vue["slug"]: vue for vue in service.lister()["applications"]}

        assert vues["gmail"]["oauth_statut"] == "autorise"
        assert ligne.derniere_sonde is not None
        assert "COMPOSIO_SEARCH_TOOLS" in ligne.derniere_sonde
    finally:
        session.close()


def test_un_client_injecte_ne_sonde_jamais_le_reseau(
    service: CatalogueMcpService, client_composio: ClientFactice, cle_chiffrement: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """La sonde automatique n'appartient qu'au déploiement réel (tests hors ligne)."""
    client_composio.statut = "ACTIVE"
    monkeypatch.setattr(
        "app.agents.mcp.sonder_serveur",
        lambda serveur: (_ for _ in ()).throw(AssertionError("sonde réseau inattendue")),
    )

    ligne, url = service.connecter("gmail")

    assert url is None
    assert ligne.derniere_sonde is None


def test_un_connecteur_declare_a_la_main_est_refuse(
    service: CatalogueMcpService, client_composio: ClientFactice, cle_chiffrement: str
) -> None:
    """Le nom sert de préfixe d'outils : l'écraser changerait le contrat en silence."""
    service.serveurs.enregistrer(
        nom="gmail",
        transport="streamable_http",
        url="https://mcp.exemple.test/mail",
        commande=None,
        arguments=[],
        agents=["agent_personnel"],
        actif=True,
        utilisateur_id=service._utilisateur_id,
        mode_authentification="aucune",
    )

    with pytest.raises(BusinessValidationError) as refus:
        service.connecter("gmail")

    assert "existe déjà" in str(refus.value)
    assert refus.value.details["url_existante"] == "https://mcp.exemple.test/mail"


def test_un_slug_inconnu_est_refuse(
    service: CatalogueMcpService, cle_chiffrement: str
) -> None:
    """Une application que le fournisseur ne connaît pas ne crée rien."""
    with pytest.raises(NotFoundError):
        service.connecter("application-inventee")


def test_sans_cle_de_plateforme_rien_n_est_ecrit(
    api_session_factory: sessionmaker[Session],
    utilisateur: Utilisateur,
    cle_chiffrement: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pas de clé de plateforme : refus explicite, avant toute écriture."""
    monkeypatch.setenv("COMPOSIO_API_KEY", "")
    get_settings.cache_clear()
    session = api_session_factory()
    try:
        service = CatalogueMcpService(session, utilisateur.id, client=ClientFactice())
        with pytest.raises(BusinessValidationError) as refus:
            service.connecter("composio")
        assert "COMPOSIO_API_KEY" in str(refus.value)
        assert (
            service.serveurs.serveurs.get_par_nom(
                "composio", utilisateur_id=utilisateur.id
            )
            is None
        )
    finally:
        session.close()


def test_un_refus_du_fournisseur_est_traduit_sans_ecrire(
    api_session_factory: sessionmaker[Session],
    utilisateur: Utilisateur,
    cle_chiffrement: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Un refus de la passerelle : message clair, aucun connecteur créé."""
    monkeypatch.setenv("COMPOSIO_API_KEY", "cle-plateforme-test")
    get_settings.cache_clear()
    session = api_session_factory()
    panne = ClientFactice(panne="Composio ne connaît pas cette application.")
    try:
        service = CatalogueMcpService(session, utilisateur.id, client=panne)
        with pytest.raises(BusinessValidationError) as refus:
            service.connecter("notion")
        assert "notion" in str(refus.value)
        assert (
            service.serveurs.serveurs.get_par_nom(
                "notion", utilisateur_id=utilisateur.id
            )
            is None
        )
    finally:
        session.close()


# --- 3. Routes -------------------------------------------------------------------


def test_la_route_expose_le_catalogue_et_branche_en_un_clic(
    api_client: TestClient,
    api_session_factory: sessionmaker[Session],
    utilisateur: Utilisateur,
    cle_chiffrement: str,
    client_composio: ClientFactice,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GET puis POST : l'écran reçoit de quoi afficher et la page d'autorisation."""
    api_client.app.dependency_overrides[get_current_user] = lambda: utilisateur
    # La route construit son service : on remplace le client par défaut, jamais
    # la règle — le service reste celui du catalogue.
    monkeypatch.setattr(module_service, "ComposioClient", lambda *a, **k: client_composio)

    liste = api_client.get("/api/v1/parametres/mcp/catalogue")
    assert liste.status_code == 200, liste.text
    payload = liste.json()
    assert payload["disponible"] is True
    assert {vue["slug"] for vue in payload["applications"]} == {
        ligne["slug"] for ligne in TOOLKITS_TEST
    }

    reponse = api_client.post("/api/v1/parametres/mcp/catalogue/vercel/connecter")
    assert reponse.status_code == 200, reponse.text
    corps = reponse.json()
    assert corps["connecteur"]["nom"] == "vercel"
    assert corps["connecteur"]["personnel"] is True
    assert corps["connecteur"]["mode_authentification"] == "en_tetes"
    assert corps["connecteur"]["url"] == "https://mcp.composio.test/vercel"
    assert corps["url_autorisation"] == "https://connect.composio.test/vercel"

    apres = api_client.get("/api/v1/parametres/mcp/catalogue").json()
    vercel = next(vue for vue in apres["applications"] if vue["slug"] == "vercel")
    assert vercel["connecte"] is True
    assert vercel["nom_connecteur"] == "vercel"


def test_le_retour_ne_redirige_que_vers_une_page_de_l_interface(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Un ``retour`` inconnu (ou forgé) retombe sur la page d'administration."""
    monkeypatch.setattr(
        mcp_oauth_service,
        "terminer",
        lambda **_: {"ok": True, "nom": "gmail", "retour": "https://exemple.test/piege"},
    )
    reponse = api_client.get(
        "/api/v1/parametres/mcp/personnel/oauth/callback",
        params={"state": "etat", "code": "code"},
        follow_redirects=False,
    )
    assert reponse.status_code == 303
    assert reponse.headers["location"].split("?")[0].endswith("/parametres")


def test_le_retour_va_au_profil_quand_le_consentement_vient_du_catalogue(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Le catalogue vit dans le profil : un collaborateur n'a pas la page d'administration."""
    monkeypatch.setattr(
        mcp_oauth_service,
        "terminer",
        lambda **_: {"ok": True, "nom": "gmail", "retour": "profil"},
    )
    reponse = api_client.get(
        "/api/v1/parametres/mcp/personnel/oauth/callback",
        params={"state": "etat", "code": "code"},
        follow_redirects=False,
    )
    assert reponse.headers["location"].split("?")[0].endswith("/profil")


# --- 4. Contrat HTTP du fournisseur ----------------------------------------------
#
# Ces tests tiennent la forme **exacte** des corps envoyés à Composio v3.1 : une
# clé mal orthographiée (``enabled`` au lieu de ``enable``) ne casse pas le code
# Python, elle casse le fournisseur — 422 à la première session, et le clic
# n'aboutit jamais. Le schéma de référence est ``/api/v3.1/openapi.json``.


def test_la_session_mcp_demande_une_liste_blanche_de_toolkits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``toolkits`` n'accepte que ``enable`` (liste blanche) ou ``disable``."""
    client = ComposioClient(cle="cle-test", base_url="https://api.test")
    appels: list[tuple[str, str, dict]] = []

    def faux_appel(methode, chemin, *, params=None, corps=None):
        appels.append((methode, chemin, corps or {}))
        return {"session_id": "trs_x", "mcp": {"type": "http", "url": "https://mcp.test/gmail"}}

    monkeypatch.setattr(client, "_appel", faux_appel)
    url, entetes = client.session("gmail", "carso-1")

    assert url == "https://mcp.test/gmail"
    assert appels == [
        ("POST", "tool_router/session", {"user_id": "carso-1", "toolkits": {"enable": ["gmail"]}})
    ]
    assert entetes["x-api-key"] == "cle-test"


def test_la_configuration_d_authentification_suit_le_schema(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Création : ``toolkit.slug`` et ``auth_config.type``, aucune application OAuth."""
    client = ComposioClient(cle="cle-test", base_url="https://api.test")
    corps_envoyes: list[dict] = []

    def faux_appel(methode, chemin, *, params=None, corps=None):
        corps_envoyes.append(corps or {})
        return {"toolkit": {"slug": "gmail"}, "auth_config": {"id": "ac_cree"}}

    monkeypatch.setattr(client, "_auth_config_existante", lambda toolkit: None)
    monkeypatch.setattr(client, "_appel", faux_appel)
    monkeypatch.setattr(module_client, "_CACHE_AUTH_CONFIG", {})

    assert client.auth_config("gmail-schema") == "ac_cree"
    assert corps_envoyes == [
        {
            "toolkit": {"slug": "gmail-schema"},
            "auth_config": {"type": "use_composio_managed_auth", "name": "gmail-schema"},
        }
    ]


def test_le_lien_de_consentement_envoie_la_configuration_et_l_utilisateur(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Page hébergée : ``auth_config_id`` + ``user_id``, jamais de jeton d'éditeur."""
    client = ComposioClient(cle="cle-test", base_url="https://api.test")
    appels: list[tuple[str, str, dict]] = []

    def faux_appel(methode, chemin, *, params=None, corps=None):
        appels.append((methode, chemin, corps or {}))
        return {
            "redirect_url": "https://connect.test/gmail",
            "link_token": "lien",
            "expires_at": "2099-01-01T00:00:00Z",
            "connected_account_id": "ca_1",
        }

    monkeypatch.setattr(client, "statuts", lambda utilisateur: {})
    monkeypatch.setattr(client, "auth_config", lambda toolkit: "ac_test")
    monkeypatch.setattr(client, "_appel", faux_appel)

    url = client.lien("gmail", "carso-1")

    assert url == "https://connect.test/gmail"
    assert appels == [
        (
            "POST",
            "connected_accounts/link",
            {"auth_config_id": "ac_test", "user_id": "carso-1"},
        )
    ]


def test_une_cle_refusee_par_le_fournisseur_est_un_service_externe(
    api_session_factory: sessionmaker[Session],
    utilisateur: Utilisateur,
    cle_chiffrement: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Un 401 du fournisseur ne se lit pas comme un corps d'appel invalide.

    Le 6 décembre, ce refus sortait en **422** : le message parlait de clé, mais
    le statut faisait chercher un payload vide côté navigateur. La clé de
    plateforme appartient au déploiement, pas à la requête : c'est la dépendance
    qui refuse (502), et le statut du fournisseur reste dans les détails.
    """
    monkeypatch.setenv("COMPOSIO_API_KEY", "ak_cle_refusee")
    get_settings.cache_clear()
    session = api_session_factory()
    panne = ClientFactice(
        panne="La clé de plateforme Composio est refusée (401) : vérifier COMPOSIO_API_KEY.",
        panne_statut=401,
    )
    try:
        service = CatalogueMcpService(session, utilisateur.id, client=panne)
        with pytest.raises(ServiceExterneError) as refus:
            service.connecter("gmail")
        assert refus.value.status_code == 502
        assert refus.value.details["statut_http"] == 401
        assert refus.value.details["application"] == "gmail"
        assert (
            service.serveurs.serveurs.get_par_nom(
                "gmail", utilisateur_id=utilisateur.id
            )
            is None
        )
    finally:
        session.close()


def test_le_refus_d_une_cle_cite_la_cle_masquee_du_fournisseur() -> None:
    """Le détail du fournisseur est gardé : il dit *quelle* clé est chargée."""
    import httpx

    reponse = httpx.Response(
        401,
        json={"message": "Invalid API key: ck_**E209", "code": 801},
    )
    message = module_client._message_erreur(reponse, secret="ck_XE0123456789ABCDEE209")

    assert "401" in message
    assert "COMPOSIO_API_KEY" in message
    assert "ck_**E209" in message


def test_une_cle_entiere_ne_sort_jamais_dans_un_message_d_erreur() -> None:
    """Même si le fournisseur la cite en entier, elle est masquée."""
    import httpx

    cle = "ck_XE0123456789ABCDEE209"
    reponse = httpx.Response(401, json={"message": f"Invalid API key: {cle}"})
    message = module_client._message_erreur(reponse, secret=cle)

    assert cle not in message
    assert "ck_**E209" in message


def test_une_cle_consommateur_est_diagnostiquee_comme_telle() -> None:
    """``ck_…`` (Connect / For You) n'ouvre pas l'API de plateforme.

    Le 6 décembre, la clé copiée depuis dashboard.composio.dev → Connect →
    Sessions & API Key répondait 401 « Invalid API key » : le message doit dire
    qu'il s'agit d'une clé **consommateur** et où prendre la clé de projet.
    """
    import httpx

    cle = "ck_XE0123456789ABCDEE209"
    reponse = httpx.Response(
        401, json={"message": "Invalid API key: ck_**E209", "code": 801}
    )
    message = module_client._message_erreur(reponse, secret=cle)

    assert cle not in message
    assert "consommateur" in message
    assert "x-consumer-api-key" in message
    assert "ak_" in message
    assert "Project Settings" in message


def test_le_catalogue_signale_une_cle_consommateur_avant_le_clic(
    api_session_factory: sessionmaker[Session],
    utilisateur: Utilisateur,
    cle_chiffrement: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """La mauvaise famille de clé est dite à l'écran, sans appeler le fournisseur."""
    monkeypatch.setenv("COMPOSIO_API_KEY", "ck_cle_consommateur")
    get_settings.cache_clear()
    session = api_session_factory()
    try:
        client = ClientFactice()
        vue = CatalogueMcpService(session, utilisateur.id, client=client).lister()
        assert client.statuts_appeles == 0, "aucun appel réseau pour une clé inutilisable"
        assert client.toolkits_appeles == 0
    finally:
        session.close()

    assert vue["disponible"] is False
    assert vue["applications"] == []
    assert "consommateur" in (vue["motif_indisponible"] or "")
    assert "ak_" in (vue["motif_indisponible"] or "")


def test_un_422_du_fournisseur_nomme_le_champ_refuse() -> None:
    """Le détail ``errors`` du 422 est repris : sans lui, rien ne dit quoi corriger."""
    import httpx

    reponse = httpx.Response(
        422,
        json={
            "error": {
                "message": "Invalid request body",
                "code": 422,
                "slug": "invalid_request",
                "status": 422,
                "errors": ["body.toolkits.enable: Field required"],
            }
        },
    )
    message = module_client._message_erreur(reponse)
    assert "422" in message
    assert "body.toolkits.enable: Field required" in message
