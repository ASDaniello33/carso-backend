"""Schémas API—paramètres d'administration (surcharges d'agent, skills, MCP).

Deux règles, appliquées partout ici :

- un **secret entre, ne sort jamais**. Les en-têtes d'authentification d'un
  connecteur MCP sont acceptés en écriture (``en_tetes``) et la réponse n'en
  donne que les **noms** ;
- une **surcharge ne remplace pas un contrat**—elle le complète. Les schémas
  portent donc le contrat *et* la surcharge, pour que l'interface affiche les
  outils disponibles avant de proposer d'en désactiver un.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class SecretEnvRead(BaseModel):
    """Variable du fichier ``.env``, **sans sa valeur** : elle n'est jamais relue."""

    cle: str
    present_environnement: bool = Field(
        default=False,
        description=(
            "La variable est aussi posée dans l'environnement du processus : "
            "elle y est prioritaire sur le fichier."
        ),
    )


class SecretsEnvEtatRead(BaseModel):
    """Variables déclarées dans le fichier d'environnement du backend."""

    fichier: str = Field(description="Chemin du fichier modifié, relatif au dépôt")
    entrees: list[SecretEnvRead] = Field(default_factory=list)


class SecretEnvUpdate(BaseModel):
    """Nouvelle valeur d'une variable (jamais relue ensuite)."""

    valeur: str = Field(max_length=4000)


class SurchargeAgentRead(BaseModel):
    """Réglages administrés effectifs d'un agent."""

    agent_id: str
    outils_desactives: list[str] = Field(default_factory=list)
    instructions_supplementaires: str | None = None
    skills_ajoutes: list[str] = Field(default_factory=list)
    actif: bool = True
    modifie_par: str | None = None
    updated_at: datetime | None = None


class SurchargeAgentUpdate(BaseModel):
    """Nouvelle surcharge d'un agent (remplace la précédente)."""

    outils_desactives: list[str] = Field(default_factory=list)
    instructions_supplementaires: str | None = Field(default=None, max_length=20_000)
    skills_ajoutes: list[str] = Field(default_factory=list)


class AgentParametrableRead(BaseModel):
    """Agent vu par l'écran Paramètres : contrat, surcharge, disponibilité."""

    agent_id: str
    display_name: str
    description: str
    expose_ui: bool = Field(description="Agent du catalogue AG-UI (les autres sont internes)")
    outils_du_contrat: list[str]
    outils_effectifs: list[str]
    outils_desactives: list[str] = Field(default_factory=list)
    skills_du_contrat: list[str] = Field(default_factory=list)
    skills_effectifs: list[str] = Field(default_factory=list)
    instructions_supplementaires: str | None = None
    approval_required: list[str] = Field(default_factory=list)
    surcharge_active: bool = False
    connecteurs_mcp: list[str] = Field(default_factory=list)


class SkillsDisponiblesRead(BaseModel):
    """Skills installables (un répertoire ``SKILL.md`` par skill)."""

    racine: str
    disponibles: list[str] = Field(default_factory=list)


class SkillFichierRead(BaseModel):
    """Skill ``SKILL.md`` tel que l'écran d'administration le montre.

    ``origine`` distingue un skill **livré avec le paquet** (lecture seule : il
    voyage avec le code) d'un skill **écrit depuis cet écran** (modifiable et
    supprimable). ``agents`` dit quels agents le reçoivent déjà — sans cela, on
    ne saurait pas si décocher une case aurait un effet.
    """

    nom: str
    description: str = ""
    origine: str = Field(default="paquet", description="`admin` ou `paquet`")
    agents: list[str] = Field(default_factory=list)


class SkillFichierDetailRead(SkillFichierRead):
    """Skill complet : description, corps du guide et rattachement."""

    corps: str = ""
    #: Contenu exact du ``SKILL.md``. L'aperçu de l'écran l'affiche tel quel :
    #: un rendu recomposé côté interface pourrait diverger de ce que lit l'agent.
    apercu: str = ""


class SkillFichierCreate(BaseModel):
    """Création d'un skill : son nom (le dossier), quand le charger, son corps.

    Les bornes exactes vivent dans le service (message actionnable) ; ici, on
    refuse seulement un corps absurde avant de lire la requête en entier.
    """

    nom: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=800)
    corps: str = Field(min_length=1, max_length=40_000)
    #: Agents qui doivent recevoir ce skill. Vide = installé mais rattaché à
    #: personne (il apparaîtra dans l'onglet Agents pour être coché).
    agents: list[str] = Field(default_factory=list)


class SkillFichierUpdate(BaseModel):
    """Correction d'un skill administré : ``None`` conserve, ``nom`` est immuable."""

    description: str | None = Field(default=None, min_length=1, max_length=800)
    corps: str | None = Field(default=None, min_length=1, max_length=40_000)
    #: Remplace intégralement le rattachement ; ``None`` le conserve.
    agents: list[str] | None = None


class SondeMcpRead(BaseModel):
    """Dernier résultat **réel** de connexion à un connecteur (lecture seule).

    Une sonde ne dit pas ce qui *devrait* marcher : elle dit ce qui a répondu.
    C'est la seule façon de distinguer un connecteur sain d'un connecteur
    enregistré mais jamais utilisable — l'écart constaté le 05/10 sur un serveur
    exigeant OAuth (401 à chaque chargement, connecteur affiché « actif »).
    """

    le: datetime
    ok: bool
    duree_ms: int = 0
    nb_outils: int = 0
    outils: list[str] = Field(default_factory=list)
    erreur: str | None = None
    causes: list[str] = Field(default_factory=list)


class AutorisationMcpRead(BaseModel):
    """Autorisation OAuth à ouvrir dans le navigateur.

    ``url_autorisation`` est l'URL de consentement du serveur MCP (déjà porteuse
    du client, du PKCE et de l'état) ; ``expire_le`` borne l'attente côté
    backend. Aucun secret n'y figure : un jeton n'existera qu'après le retour du
    navigateur sur la route de rappel.
    """

    url_autorisation: str
    expire_le: datetime


class ServeurMcpRead(BaseModel):
    """Connecteur MCP tel qu'exposé à l'interface (en-têtes par leur nom).

    Construit explicitement depuis ``ServeurMcp.resume()`` : ``en_tetes`` ne
    correspond à aucune colonne, c'est la liste des noms déchiffrables.
    """

    id: UUID
    nom: str
    transport: str
    url: str | None = None
    commande: str | None = None
    arguments: list[str] = Field(default_factory=list)
    agents: list[str] = Field(default_factory=list)
    en_tetes: list[str] = Field(default_factory=list)
    actif: bool = True
    modifie_par: str | None = None
    updated_at: datetime | None = None
    #: Connecteur **personnel** (incr. 46) : la reponse melange les globaux
    #: herites et ceux du compte appelant, ce booleen dit lesquels sont
    #: modifiables. L'identite du proprietaire n'est volontairement pas exposee
    #: : un compte ne voit que les connecteurs d'autrui a travers son perimetre,
    #: et l'administration ne liste que ce qu'elle peut agir dessus.
    personnel: bool = False
    #: ``aucune`` | ``en_tetes`` | ``oauth`` (incr. 47).
    mode_authentification: str = "aucune"
    #: Client OAuth **pré-enregistré** — public par nature (jamais un secret).
    oauth_client_id: str | None = None
    #: ``non_requis`` | ``jamais`` | ``en_attente`` | ``autorise`` | ``erreur``.
    oauth_statut: str = "non_requis"
    oauth_derniere_erreur: str | None = None
    #: Dernière sonde réellement exécutée, ou ``None`` si aucune.
    sonde: SondeMcpRead | None = None


class McpPersonnelRead(BaseModel):
    """Surface **personnelle** : ce que le compte a déclaré, plus ce qu'il hérite.

    Réponse d'un objet et non d'une liste : l'écran doit aussi savoir s'il
    peut saisir un en-tête d'authentification. Sans ce drapeau, le collaborateur
    composerait son jeton pour se le faire refuser — l'écart est expliquable
    avant la saisie, pas après.
    """

    chiffrement_disponible: bool = Field(
        description="Un en-tête d'authentification peut être chiffré au repos."
    )
    #: URI de rappel OAuth du backend (incr. 47). Affichée dans le mode OAuth :
    #: un serveur qui n'accepte que des clients connus (Meta) exige qu'on la lui
    #: déclare, et la faire deviner serait la seule étape non vérifiable.
    uri_redirection: str = ""
    connecteurs: list[ServeurMcpRead] = Field(
        default_factory=list,
        description="Globaux hérités + personnels du compte, triés par nom. "
        "`personnel` distingue ce que l'écran peut modifier.",
    )


class ApplicationCatalogueMcpRead(BaseModel):
    """Une application **réelle** du fournisseur, avec l'état du compte.

    Rien n'est écrit dans le code : ``slug``, ``nom``, ``description``,
    ``logo`` et ``outils`` viennent de ``GET /toolkits`` (incrément 93).
    ``connecte`` et ``oauth_statut`` viennent du connecteur personnel existant,
    jamais d'un état local à l'interface.
    """

    slug: str
    nom: str
    description: str
    categorie: str | None = None
    fournisseur: str = Field(description="`composio` aujourd'hui")
    logo: str | None = Field(
        default=None, description="Icône officielle publiée par le fournisseur."
    )
    outils: int | None = Field(
        default=None, description="Nombre d'outils publié par le fournisseur."
    )
    url: str
    connecte: bool = False
    nom_connecteur: str | None = None
    oauth_statut: str = "non_requis"


class CatalogueMcpRead(BaseModel):
    """Catalogue du compte : prérequis, puis applications populaires.

    ``disponible`` et ``motif_indisponible`` sont calculés **avant** le clic :
    sans clé Composio ou sans clé de chiffrement, la liste est vide et la
    raison est dite à l'écran — la masquer ferait croire que CARSO ne propose
    aucune application. La liste ne peut pas être fabriquée sans le
    fournisseur : elle n'existe plus dans le code.
    """

    disponible: bool = True
    motif_indisponible: str | None = None
    applications: list[ApplicationCatalogueMcpRead] = Field(default_factory=list)


class ConnexionCatalogueRead(BaseModel):
    """Résultat d'un branchement en un clic.

    ``url_autorisation`` est absente quand il n'y a rien à autoriser (connecteur
    déjà autorisé, ou mode à clé) : l'écran peut alors considérer l'application
    comme branchée. Aucun jeton ne transite par cette réponse.
    """

    connecteur: ServeurMcpRead
    url_autorisation: str | None = None


class ServeurMcpUpdate(BaseModel):
    """Déclaration d'un connecteur MCP (écriture seule pour les en-têtes).

    ``en_tetes`` remplace intégralement les en-têtes existants ; laisser ``None``
    les conserve tels quels (changer d'URL ne doit pas obliger à ressaisir un
    jeton). Même règle pour ``mode_authentification`` et ``oauth_client_id`` :
    ``None`` conserve, une chaîne vide **efface** le client pré-enregistré.

    ``mode_authentification = "oauth"`` suppose un transport réseau : un serveur
    lancé localement (``stdio``) reçoit ses identifiants de l'environnement, il
    n'y a pas de navigateur à ouvrir (spécification MCP, autorisation).
    """

    transport: str = Field(min_length=1, max_length=30)
    url: str | None = Field(default=None, max_length=1000)
    commande: str | None = Field(default=None, max_length=500)
    arguments: list[str] = Field(default_factory=list)
    agents: list[str] = Field(default_factory=list)
    en_tetes: dict[str, str] | None = None
    mode_authentification: str | None = Field(default=None, max_length=20)
    oauth_client_id: str | None = Field(default=None, max_length=255)
    actif: bool = True


class ParametresEtatRead(BaseModel):
    """Ce dont l'écran a besoin pour savoir quoi afficher dès l'ouverture."""

    chiffrement_disponible: bool = Field(
        description="Un secret peut être enregistré (clé de chiffrement configurée)"
    )
    fournisseurs_supportes: list[str] = Field(default_factory=list)
    agents: list[AgentParametrableRead] = Field(default_factory=list)
    connecteurs_mcp: list[ServeurMcpRead] = Field(default_factory=list)
    skills: SkillsDisponiblesRead


__all__ = [
    "AgentParametrableRead",
    "AutorisationMcpRead",
    "CatalogueMcpRead",
    "ConnexionCatalogueRead",
    "ParametresEtatRead",
    "ServeurMcpRead",
    "ServeurMcpUpdate",
    "SkillFichierCreate",
    "SkillFichierDetailRead",
    "SkillFichierRead",
    "SkillFichierUpdate",
    "SkillsDisponiblesRead",
    "SondeMcpRead",
    "SurchargeAgentRead",
    "SurchargeAgentUpdate",
]
