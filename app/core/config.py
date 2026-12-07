"""Centralized, validated application configuration (instruction/09 §10)."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

#: Racine du paquet backend (``backend/``), indépendante du répertoire courant.
RACINE_BACKEND = Path(__file__).resolve().parents[2]



class Settings(BaseSettings):
    """Application settings loaded from environment / backend/.env.

    ``env_file`` est **absolu** : un chemin relatif (``.env``) est résolu contre
    le répertoire courant. Lancé depuis la racine du dépôt —
    ``uvicorn app.main:app --app-dir backend``, un script, un service systemd —
    le fichier n'était pas lu : ``CORS_ORIGINS`` retombait silencieusement sur
    les seules origines locales, le préflight du frontend déployé recevait 400
    et le navigateur annulait la connexion. Les autres réglages (base, secret
    JWT) retombaient de la même manière sur leurs valeurs par défaut.
    """

    model_config = SettingsConfigDict(
        env_file=str(RACINE_BACKEND / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "CARSO AI"
    environment: str = Field(default="development")
    debug: bool = Field(default=True)

    api_v1_prefix: str = "/api/v1"

    # --- Adresses publiques (OAuth des connecteurs MCP, incr. 47) -----------
    # L'URI de redirection déclarée au serveur d'autorisation doit être **celle
    # que le navigateur de l'utilisateur peut atteindre** : c'est le backend qui
    # reçoit le code et échange le jeton (jamais le JavaScript), puis renvoie le
    # navigateur vers l'interface. Ces valeurs sont des adresses de déploiement,
    # pas des règles métier : surchargeables par BACKEND_PUBLIC_URL /
    # FRONTEND_PUBLIC_URL sans toucher au code.
    backend_public_url: str = Field(default="http://127.0.0.1:8000")
    frontend_public_url: str = Field(default="http://localhost:3000")

    # --- Origines CORS (CORS_ORIGINS, séparées par des virgules) ------------
    # Allowlist explicite : une origine absente voit son préflight CORS refusé
    # (400 « Disallowed CORS origin ») et le navigateur annule la requête. Les
    # défauts couvrent le développement local ; pour tester via un tunnel
    # Cloudflare ou déployer, ajouter l'origine **publique du frontend** (et non
    # celle du backend : c'est l'origine de la PAGE qui est vérifiée).
    # Annotation ``NoDecode`` : sans elle, pydantic-settings tente un
    # ``json.loads`` sur la valeur d'environnement AVANT le validateur et
    # lève SettingsError sur ``CORS_ORIGINS=a,b`` (constaté au démarrage réel).
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default=[
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:3950",
            "http://127.0.0.1:3950",
        ],
        description=(
            "Origines autorisées par le middleware CORS "
            "(CORS_ORIGINS, séparées par des virgules)."
        ),
    )

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _scinder_origins(cls, valeur: object) -> object:
        """Accepte ``https://a,https://b`` (et un tableau JSON) en plus d'une liste."""
        if isinstance(valeur, str):
            if valeur.lstrip().startswith("["):
                import json

                lu = json.loads(valeur)
                if isinstance(lu, list):
                    return lu
            return [origine.strip() for origine in valeur.split(",") if origine.strip()]
        return valeur

    # PostgreSQL (ADR 0001: local PG 17, base carso_dev, credentials in backend/.env)
    database_url: str = Field(
        default="postgresql+psycopg://carso:carso@localhost:5432/carso_dev",
        description="SQLAlchemy URL, e.g. postgresql+psycopg://user:pass@host:5432/db",
    )
    db_echo: bool = Field(default=False)

    # Root of the managed document storage tree (instruction/06).
    storage_root: str = Field(default="/storage/carso")

    # Phase 4 (instruction/11) — bornes de l'infrastructure documentaire.
    # Plafond d'upload et taille maximale de texte retourné par l'extraction
    # (bornes de service, pas des règles métier).
    max_upload_bytes: int = Field(default=25 * 1024 * 1024, ge=1)
    extraction_max_chars: int = Field(default=200_000, ge=1)

    # Rapatriement d'un **média externe** (image ou vidéo trouvée sur le web,
    # importée par un utilisateur depuis l'écran de lecture) : plafond de taille
    # et durée d'attente propres à ce geste, plus serrés que le dépôt humain
    # (une vidéo de 15 Mo est déjà longue à rapatrier). Bornes de service
    # (anti-abus), pas des règles métier — surchargeables par l'environnement.
    media_import_max_bytes: int = Field(default=15 * 1024 * 1024, ge=1)
    media_import_timeout_seconds: float = Field(default=20.0, gt=0, le=120)
    # Lecture d'une vidéo du web (extra « video » : yt-dlp) : métadonnées et
    # adresses de flux. **Aucun plafond de taille** — rien n'est téléchargé ni
    # conservé côté serveur : le client télécharge depuis la source, sur son
    # disque. Il ne reste donc qu'une borne de temps pour la lecture elle-même.
    video_analyse_timeout_seconds: float = Field(default=60.0, gt=0, le=600)
    #: Binaire ffmpeg utilisé **uniquement** pour assembler, à la volée, une piste
    #: vidéo et une piste son en un fichier lisible (mesuré le 09/10/2026 : les
    #: plateformes n'en publient plus, et leurs liens combinés directs exigent un
    #: PO Token anti-bot que CARSO ne peut pas produire). Chemin explicite sinon :
    #: ``ffmpeg`` du PATH, puis le binaire fourni par ``imageio-ffmpeg`` (extra
    #: ``video``). Absent partout ⇒ l'écran rend les deux fichiers séparés et le
    #: dit, sans jamais inventer.
    video_ffmpeg_path: str | None = Field(default=None)
    #: Borne d'un assemblage en flux : le temps de la retransmission, pas d'un
    #: stockage (rien n'est écrit sur le disque du serveur).
    video_muxage_timeout_seconds: float = Field(default=3600.0, gt=0, le=86_400)

    # Police Unicode optionnelle pour le rendu PDF (chemin d'un fichier .ttf).
    # Absente : les polices de base du PDF sont utilisées et le texte est
    # translittéré (tirets longs, puces, « € ») — aucun caractère ne casse un
    # rendu (app.documents.renderers.pdf).
    document_police_ttf: str | None = Field(default=None)

    # Artefacts dérivés (PDF de rendu, images de pages) : sous-dossier du
    # stockage, jamais des ``documents`` en base (ADR 0005).
    previews_subdir: str = Field(default="previews")

    # --- Corbeille documentaire (ADR 0006) ---------------------------------
    # Durée de conservation d'une **fiche** supprimée avant que sa purge
    # définitive ne soit proposée à un administrateur. Le fichier, lui, quitte
    # le stockage dès la suppression (règle 23/09) : cette fenêtre ne concerne
    # que la trace documentaire (référence, auteur, motif, date).
    # Aucune politique de rétention CARSO n'est confirmée [?] : 30 jours est une
    # valeur de travail, surchargeable par ``DOCUMENTS_CORBEILLE_JOURS`` sans
    # toucher au code. La date d'échéance est **écrite** sur chaque fiche au
    # moment de la suppression : changer ce réglage ne déplace pas les échéances
    # déjà annoncées à l'utilisateur.
    documents_corbeille_jours: int = Field(default=30, ge=1, le=3650)

    # Résolution des images de page pour l'inspection visuelle (DPI).
    previews_dpi: int = Field(default=110, ge=40, le=300)

    # Nombre maximal de pages rendues en images (garde-fou de volume).
    previews_max_pages: int = Field(default=40, ge=1, le=500)

    # Exécutable de rasterisation PDF (pdftoppm, paquet poppler). Absent :
    # recherche dans le PATH ; introuvable : l'aperçu visuel est refusé par une
    # erreur explicite (le document et sa validation restent disponibles).
    pdftoppm_path: str | None = Field(default=None)

    # --- Agents (Deep Agents / LangChain) ---------------------------------
    # Provider sélectionnable au runtime, sans changer le code des agents :
    #   openai            -> langchain-openai (ChatOpenAI)
    #   google_genai      -> langchain-google-genai
    #   openai_compatible -> endpoint compatible OpenAI (base_url custom)
    agent_provider: str = Field(default="openai_compatible")
    agent_model: str = Field(default="")
    # Modèle de **secours** (``AGENT_MODEL_SECOURS``) : rejoue un tour dont
    # l'échec vient du fournisseur (5xx, 429, flux coupé, ``APIError`` sans
    # statut), sur le même endpoint et avec la même clé. Constat du 25/11 : un
    # run de sept minutes a fini en ``RUN_ERROR`` après un ``APIError`` à
    # 269 s, alors que la passerelle servait d'autres modèles. Vide (défaut) :
    # aucun repli, comportement historique. Une erreur **de requête** (4xx
    # hors 408/409/425/429) n'est jamais rejouée — voir
    # ``app/agents/repli_modele.py``.
    agent_model_secours: str | None = Field(default=None)
    agent_base_url: str | None = Field(default=None)
    # SecretStr : la clé ne peut pas fuir via un log ou un repr accidentel
    # (instruction/08 §6). Jamais de clé dans le code, les prompts ou la base.
    agent_api_key: SecretStr | None = Field(default=None)
    # Clé de chiffrement au repos des secrets administrables (clé du provider
    # saisie depuis la page Paramètres, en-têtes de connecteurs MCP). Clé Fernet
    # URL-safe base64. Absente ⇒ dérivation depuis ``AUTH_SECRET``
    # (``app.core.chiffrement``) ; les deux absentes ⇒ l'enregistrement d'un
    # secret est refusé, jamais stocké en clair.
    parametres_chiffrement_key: SecretStr | None = Field(default=None)
    agent_temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    # Vision du modèle (``AGENT_VISION``). Faux par défaut : la plupart des
    # modèles configurés ne voient pas les images, et une image envoyée à un
    # modèle aveugle est silencieusement ignorée (« Inconnue » sur un carré
    # rouge, constaté 08/11). Depuis le 09/11, ``lire_image`` reste actif
    # malgré ce réglage : il rend l'image **et sa valeur base64**, et
    # ``vision_activee=false`` dit la vérité au modèle (aucune description
    # inventée).
    #
    # Ce réglage est **déclaratif** : il n'est pas déduit du nom du modèle (un
    # même nom peut être servi par plusieurs backends). Ne le passer à ``true``
    # qu'après avoir **vérifié** la vision : envoyer une image portant un mot
    # impossible à deviner (ex. « ZORBLAK-7742 ») et demander ce mot. Une réponse
    # exacte prouve que le modèle voit ; une description plausible mais fausse
    # prouve le contraire. Le 09/11, ``deepseek-v4.1-flash`` via tokenharbor.ai a
    # répondu le mot exact 3 fois sur 3 : la vision est réelle, d'où
    # ``AGENT_VISION=true`` dans ``.env``.
    #
    # Deux conditions sont nécessaires pour que le modèle voie réellement : (1)
    # le provider transmet les blocs ``image_url`` — c'est le cas de la
    # passerelle ici ; (2) l'image arrive dans un message **utilisateur**, les
    # passerelles compatibles OpenAI ignorant une image dans un message d'outil
    # (``app/agents/images_outils.py`` s'en charge).
    agent_vision: bool = Field(default=False)
    # Attente maximale (secondes) entre deux chunks de streaming du LLM. Les
    # modèles raisonneurs (grok, o1…) peuvent rester silencieux longtemps
    # pendant leur raisonnement interne ; le défaut de langchain-openai (120 s)
    # interrompt alors des runs valides. 0 désactive la garde.
    agent_stream_chunk_timeout: float = Field(default=300.0, ge=0.0)
    # Vérification du certificat TLS du provider LLM. Défaut sécurisé : vrai.
    # Un agrégateur auto-signé ou à certificat expiré (cas logfare.ai courant)
    # demande AGENT_SSL_VERIFY=false explicitement — jamais un contournement
    # silencieux dans le code.
    agent_ssl_verify: bool = Field(default=True)
    # Vérification du certificat TLS des **connecteurs MCP**. Défaut sécurisé :
    # vrai. Une passerelle auto-hébergée à certificat auto-signé (cas d'un
    # « Personal MCP Gateway » en https) demande une décision **explicite** :
    # ``MCP_SSL_CA_BUNDLE`` (on fait confiance à ce certificat-là — recommandé)
    # ou ``MCP_SSL_VERIFY=false`` (plus aucune vérification : développement
    # uniquement, avertissement journalisé une fois). Jamais un contournement
    # silencieux.
    mcp_ssl_verify: bool = Field(default=True)
    # Chemin d'un certificat (PEM) ou d'un dossier de certificats ajouté aux
    # autorités de confiance pour les connecteurs MCP uniquement.
    mcp_ssl_ca_bundle: str | None = Field(default=None)
    # --- Passerelle Composio (catalogue MCP en un clic, incr. 91) -----------
    # Composio expose **un** serveur MCP qui découvre et autorise les
    # applications à la demande. Sa clé de projet est un secret de plateforme :
    # elle n'est jamais saisie par un collaborateur, jamais renvoyée par l'API,
    # et le connecteur la conserve chiffrée au repos (en-tête ``x-api-key``).
    # Vide, l'entrée « Composio » du catalogue reste affichée mais indisponible,
    # avec le nom exact du réglage à poser.
    composio_api_key: str | None = Field(default=None)
    # Adresse du serveur MCP Composio. Surchargeable pour une autre région ou un
    # proxy : la valeur du catalogue n'est qu'un défaut documenté.
    composio_mcp_url: str = Field(default="https://connect.composio.dev/mcp")
    # Base de l'API REST de Composio (v3.1) : c'est elle qui ouvre le
    # consentement hébergé de chaque application et rend une adresse MCP limitée
    # à cette application. Réglage de déploiement (région, mandataire, recette) :
    # la valeur par défaut est celle de la documentation du fournisseur.
    composio_api_base_url: str = Field(default="https://backend.composio.dev/api/v3.1")
    # Borne d'itérations du graphe LangGraph (``recursion_limit``). Passée
    # à chaque run AG-UI. 25 (défaut LangGraph) coupe un parcours outils
    # réaliste ; surchargeable via ``AGENT_MAX_ITERATIONS`` dans ``.env``.
    # Pas de borne basse : couper un run en cours jette le travail déjà payé
    # (contexte, lectures, documents produits) et le tour suivant repart de
    # zéro. La valeur haute reste un garde-fou contre la boucle infinie, pas
    # une limite de production.
    agent_max_iterations: int = Field(default=1000, ge=1, le=10_000)
    # **Repli** pour la fenêtre d'entrée du modèle (jetons), quand le
    # fournisseur ne la publie pas. La vérité vient de ``/models``
    # (``context_length``) : la passerelle de CARSO l'expose (constaté le 15/11 :
    # ``deepseek-v4.1-flash:free`` → 1 048 576, ``qwen3.8-27b`` → 1 000 000,
    # ``deepseek-v3.2`` → 128 000). Cette valeur n'est donc **pas** une limite
    # imposée à tous les modèles : c'est ce qu'on utilise faute de mieux, et ce
    # repli est journalisé en `WARNING` — jamais appliqué en silence.
    agent_max_input_tokens: int = Field(default=200_000, ge=1_000)
    # Fenêtre d'entrée **déclarée par l'administrateur** dans Paramètres, pour un
    # modèle dont le fournisseur ne publie pas ``context_length``. Elle ne
    # remplace jamais une valeur publiée ; vide (défaut), le repli
    # ``AGENT_MAX_INPUT_TOKENS`` s'applique comme avant. Le manager la pose
    # depuis la configuration administrée : ce n'est pas un réglage de
    # déploiement, même si la variable d'environnement homonyme reste lisible.
    agent_fenetre_contexte_manuelle: int | None = Field(default=None, ge=1_000)
    # Résumé d'historique (Deep Agents), en fractions de cette fenêtre. Sans
    # réglage, la bibliothèque déclenchait à 170 000 jetons **en se fiant aussi
    # au ``total_tokens`` du fournisseur**, qui inclut la sortie et le
    # raisonnement du tour précédent : le 15/11, un résumé de 331 s a démarré
    # sur ~157 000 caractères d'entrée (~39 000 jetons réels). Le harnais compte
    # désormais l'entrée réelle et déclenche sur elle seule
    # (``docs/validation/LATENCE-RESUME-HISTORIQUE-2026-11-15.md``).
    agent_resume_historique_fraction: float = Field(default=0.75, gt=0.0, le=1.0)
    # Part de la fenêtre conservée telle quelle après un résumé (le reste est
    # résumé, jamais supprimé : l'historique évincé est archivé dans le backend
    # et le résumé en porte le chemin).
    agent_resume_historique_fraction_gardee: float = Field(default=0.10, gt=0.0, le=1.0)
    # Persistance LangGraph des threads d'agents (ADR 0009) : un PostgresSaver
    # partagé remplace le MemorySaver process (contexte conservé entre les
    # redémarrages). ``0`` force le fallback mémoire — la suite de tests le
    # pose pour ne jamais toucher la base réelle.
    #
    # L'état réel se lit toujours par ``etat_checkpointer()`` (exposé sur
    # ``/api/v1/health``) et **jamais** par la valeur de ce réglage : une base
    # injoignable ou un extra absent retombe en ``memoire`` sans changer le
    # réglage (le plancher ``langgraph-checkpoint>=4.3.0`` du ``pyproject.toml``
    # couvre le cas d'incompatibilité de versions rencontré le 15/11/2026).
    agent_checkpoint_persistant: bool = Field(default=True)
    # Initialisation au démarrage (restauration de la configuration d'agents,
    # premier administrateur) : exécutée en tâche de fond pour que l'API réponde
    # sans attendre PostgreSQL. ``0`` la désactive (suite de tests, qui ne doit
    # jamais toucher la base réelle ni payer son délai de connexion).
    demarrage_initialise_runtime: bool = Field(default=True)
    # Balayage du cycle de vie mission/session (ADR 0012) : applique
    # périodiquement les transitions automatiques (« en cours » au jour J,
    # « clôturé » après la fin). ``0`` le désactive (suite de tests) ;
    # l'intervalle minimal est d'une seconde.
    cycle_de_vie_balayage_actif: bool = Field(default=True)
    cycle_de_vie_intervalle_secondes: int = Field(default=300, ge=1)
    # Extrait de texte injecté dans le ``context`` AG-UI pour chaque pièce
    # jointe du tour (caractères). Les octets ne passent jamais au modèle ;
    # la suite se lit via les tools du contrat.
    agent_attachment_excerpt_chars: int = Field(default=4000, ge=200, le=50_000)

    # --- Base de connaissance (RAG) ----------------------------------------
    # Répertoire des fichiers d'ouvrages (PDF, DOCX, XLSX, TXT/MD/CSV). Par
    # défaut il vit **sous** ``STORAGE_ROOT`` : la convention documentaire du
    # projet reste une seule racine sauvegardée. ``KNOWLEDGE_STORAGE_PATH``
    # (absolu ou relatif) prime sur ``knowledge_directory`` — le chemin
    # littéral ``/storage/connaissances`` est donc obtenu en le renseignant,
    # sans déplacer la racine documentaire.
    knowledge_storage_path: str | None = Field(default=None)
    knowledge_directory: str = Field(default="connaissances")
    #: Plafond de taille d'un ouvrage (un livre numérisé dépasse le plafond
    #: d'un document métier : 25 Mo). Borne de service, pas une règle métier.
    knowledge_max_upload_bytes: int = Field(default=100 * 1024 * 1024, ge=1)
    #: Sous-dossier des vecteurs (Qdrant local), dans le répertoire ci-dessus.
    knowledge_vectors_subdir: str = Field(default="_vecteurs")
    #: Plafond de texte indexé par ouvrage (caractères). Une encyclopédie de
    #: 2000 pages dépasse ce plafond : l'ouvrage est indexé jusqu'à la borne et
    #: le signalement reste visible (aucun texte inventé).
    knowledge_max_caracteres: int = Field(default=2_000_000, ge=10_000)
    knowledge_chunk_taille: int = Field(default=1200, ge=200, le=8000)
    knowledge_chunk_chevauchement: int = Field(default=200, ge=0, le=2000)
    #: Garde-fou de volume par ouvrage (un PDF de 5000 pages reste indexable).
    knowledge_max_chunks: int = Field(default=8000, ge=1)
    #: Résultats renvoyés par une recherche d'agent (le service resserre).
    knowledge_recherche_max_resultats: int = Field(default=8, ge=1, le=20)
    #: Indexation en tâche de fond : un thread démon, une prise par
    #: ``FOR UPDATE SKIP LOCKED``. ``0`` la désactive (suite de tests).
    knowledge_indexation_active: bool = Field(default=True)
    knowledge_indexation_intervalle_secondes: int = Field(default=20, ge=1)

    # --- Modèle d'embedding (repli quand l'administration n'a rien réglé) ---
    # Même philosophie que le provider de chat : un réglage de **déploiement**,
    # surchargeable à chaud depuis Paramètres. Seuls les endpoints compatibles
    # OpenAI sont branchés (OpenAI, Azure, Mistral, Ollama, LM Studio…) ; un
    # provider inconnu est refusé explicitement, jamais approximé.
    embedding_provider: str = Field(default="openai_compatible")
    embedding_model: str = Field(default="")
    embedding_base_url: str | None = Field(default=None)
    embedding_api_key: SecretStr | None = Field(default=None)
    #: Dimensions **réelles** du modèle. Jamais devinées : l'enregistrement
    #: depuis Paramètres exécute un appel réel et mesure le vecteur. ``0``
    #: signifie « non mesuré » et rend l'indexation indisponible.
    embedding_dimensions: int = Field(default=0, ge=0, le=8192)

    # --- Collaboration inter-agent (instruction/05 §5/§7, instruction/10 §8) ---
    # Garde-fou anti-boucle : profondeur maximale d'une chaîne de délégation
    # partageant le même ``correlation_id``. Une chaîne plus profonde est refusée
    # (``AgentLoopError``) — aucun coordinateur central ne compte les tours.
    agent_max_collaboration_depth: int = Field(default=3, ge=1)
    # Budget de temps d'une tâche inter-agent. Il est *mesuré après* l'appel
    # (aucune interruption préemptive en cours de processus : voir
    # docs/agents/INTER_AGENT_COLLABORATION.md §5).
    # Un run deep-agent (analyseur via A2A) dépasse souvent 60 s : le budget
    # s'aligne sur le timeout de streaming LLM (modèles raisonneurs).
    agent_task_timeout_seconds: float = Field(default=300.0, gt=0)

    # Set to "1" to enable DB-dependent tests once backend/.env is configured.
    run_db_tests: bool = Field(default=False)

    # Set to "1" to enable agent tests that call a real LLM (network + clé).
    run_agent_tests: bool = Field(default=False)

    # --- Outils communs des agents (Lot 1, docs/agents/TOOLS_COMMUNS.md) ----
    # Recherche web (D4 : LangSearch). SecretStr : la clé ne fuit ni dans les
    # logs ni dans les prompts (instruction/08 §6). Absente => erreur explicite
    # à l'INVOCATION du tool (jamais au démarrage de l'application).
    langsearch_api_key: SecretStr | None = Field(default=None)
    langsearch_base_url: str = Field(
        default="https://api.langsearch.com",
        description="Endpoint de l'API LangSearch (v1).",
    )
    # Plafond de résultats par requête : le tool serre la borne, jamais l'inverse.
    web_search_max_results: int = Field(default=5, ge=1, le=10)
    # Nombre d'appels à ``langsearch_web_search`` autorisés **par tour** de
    # conversation (anti-boucle). Le prompt fixe les paliers utiles (8, 15, 25) ;
    # cette borne est le plafond exécutable, réglable sans redéploiement.
    web_search_max_calls_per_turn: int = Field(default=25, ge=1, le=50)
    # Nombre de requêtes distinctes acceptées par **un** appel de recherche :
    # regrouper les mots-clés évite la rafale d'appels quasi identiques.
    web_search_max_queries: int = Field(default=5, ge=1, le=10)
    # Mode texte officiel LangSearch (contents.text) — pas un scraping libre.
    web_search_text_max_chars: int = Field(default=3000, ge=200, le=5000)
    # Géographie (demande du 22/10) : recherche Photon et itinéraires
    # OpenRouteService. Aucune clé n'est exposée au frontend — la recherche et
    # le calcul passent par des routes du backend. ``heigit_base_url`` est
    # surchargeable : le certificat de ``api.heigit.org`` est expiré (22/10),
    # l'API officielle ORS reste atteignable via
    # ``https://api.openrouteservice.org`` avec la même clé et la même forme
    # de chemins (``/v2/directions/{profil}/geojson``).
    photon_base_url: str = Field(
        default="https://photon.komoot.io/api",
        description="Endpoint de recherche de lieux (API Photon, sans clé).",
    )
    photon_timeout_s: float = Field(default=8.0, ge=1, le=30)
    heigit_api_key: SecretStr | None = Field(default=None)
    heigit_base_url: str = Field(
        default="https://api.heigit.org/openrouteservice",
        description="Base des itinéraires OpenRouteService (chemins /v2/...).",
    )
    itineraires_timeout_s: float = Field(default=15.0, ge=1, le=60)
    #: Durée de validité d'un itinéraire en cache (quotas gratuits) : un
    #: résultat expiré est recalculé, jamais servi. Les coordonnées font partie
    #: de la clé, donc déplacer un marqueur invalide immédiatement le trajet.
    itineraires_cache_jours: int = Field(default=30, ge=1, le=365)
    # Tags OSM des voies (qualité des routes) — Overpass, service public.
    overpass_base_url: str = Field(
        default="https://overpass-api.de/api/interpreter",
        description="Endpoint Overpass pour les tags OSM des voies traversées.",
    )
    #: Overpass est un service public **saturé** (502 « at capacity », 30 s et
    #: plus par requête mesurés) : un délai trop court classerait tout en
    #: « qualité inconnue » alors que la réponse arrive. Un échec reste
    #: silencieux pour l'itinéraire (estimation par extras ORS).
    overpass_timeout_s: float = Field(default=45.0, ge=5, le=120)
    #: Durée de validité des tags d'une voie : OSM évolue, un itinéraire non.
    osm_tags_cache_jours: int = Field(default=30, ge=1, le=365)

    # --- Météo, imagerie satellite et veille cyclonique ---------------------
    # Sources **publiques et sans clé**. La météo est une aide à la préparation
    # d'un déplacement, jamais une garantie de sécurité : ces réglages bornent
    # l'usage des services, ils ne changent aucune règle métier. Chaque source
    # se désactive indépendamment (un fournisseur en panne ne vide pas l'écran).
    meteo_actif: bool = Field(
        default=True, description="Active le module météo (conditions et prévisions)."
    )
    #: Fournisseur de conditions. Interchangeable : ajouter une implémentation
    #: dans ``app.geo.meteo`` et son nom ici, sans toucher à la carte.
    meteo_fournisseur: str = Field(default="open-meteo")
    open_meteo_base_url: str = Field(
        default="https://api.open-meteo.com/v1",
        description="Base de l'API Open-Meteo (chemins /forecast).",
    )
    open_meteo_timeout_s: float = Field(default=12.0, gt=0, le=120)
    #: Une prévision horaire change lentement : 10 minutes de cache suffisent et
    #: absorbent les clics répétés sans servir une valeur périmée.
    meteo_conditions_ttl_s: int = Field(default=600, ge=30, le=86_400)

    meteo_satellite_actif: bool = Field(
        default=True, description="Active les couches d'imagerie satellite."
    )
    eumetview_wms_url: str = Field(
        default="https://view.eumetsat.int/geoserver/wms",
        description="WMS EUMETSAT EUMETView (MSG Indian Ocean, sans clé).",
    )
    #: Le rendu d'un GetMap a été mesuré entre 3 et 40 s côté fournisseur :
    #: une borne courte classerait une image en échec alors qu'elle arrive.
    eumetview_timeout_s: float = Field(default=60.0, ge=5, le=180)
    #: GetCapabilities pèse 282 Ko et sert à connaître le **dernier créneau
    #: publié** : relu toutes les 6 h, il reste valable bien plus longtemps.
    eumetview_capacites_ttl_s: int = Field(default=21_600, ge=300, le=172_800)
    #: Une image d'un créneau passé est immuable : le cache peut vivre longtemps.
    meteo_satellite_ttl_s: int = Field(default=3_600, ge=60, le=86_400)
    #: Nombre d'images conservées (≈ 250 Ko chacune) — borne mémoire volontaire.
    meteo_satellite_images_max: int = Field(default=40, ge=4, le=200)
    #: Côté de l'image demandée. Mesuré le 29/10/2026 : 22 s à 512 px contre
    #: 74 s à 1024 px pour le même créneau — le rendu côté fournisseur domine,
    #: et 512 px couvre déjà la région à ~6 km/pixel. L'image est ensuite
    #: servie depuis notre cache.
    meteo_satellite_taille: int = Field(default=512, ge=256, le=2048)

    gibs_actif: bool = Field(
        default=True, description="Active le fournisseur secondaire NASA GIBS."
    )
    gibs_wms_url: str = Field(
        default="https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi",
        description="WMS NASA GIBS (réflectance vraie couleur journalière).",
    )
    gibs_timeout_s: float = Field(default=25.0, ge=5, le=120)

    meteo_cyclones_actif: bool = Field(
        default=True, description="Active la veille cyclonique (GDACS)."
    )
    gdacs_api_url: str = Field(
        default="https://www.gdacs.org/gdacsapi/api",
        description="API publique GDACS (systèmes tropicaux, sans clé).",
    )
    #: Mesuré entre 4 et 11 s en régime normal, avec des connexions coupées ou
    #: des attentes de 60 s et plus. La borne est volontairement **plus courte
    #: que ce pire cas** : la météo du trajet attend la veille, et un service
    #: bloqué ne doit pas faire expirer la requête entière (météo ~15 s +
    #: veille 20 s reste sous la borne de 40 s du client). Un dépassement
    #: dégrade l'affichage au lieu de le vider.
    gdacs_timeout_s: float = Field(default=20.0, ge=5, le=180)
    #: Un avis cyclonique doit rester frais : 15 minutes, pas davantage.
    meteo_cyclones_ttl_s: int = Field(default=900, ge=60, le=21_600)
    #: Fenêtre de recherche des épisodes (jours) — assez large pour un système
    #: qui vient de se dissiper et reste dans les bulletins.
    meteo_cyclones_jours: int = Field(default=7, ge=1, le=30)

    #: Plafond d'appels externes par minute (toutes sources météo confondues) :
    #: l'animation satellite demande plusieurs images d'affilée, sans quoi une
    #: rafale consommerait le quota de toute l'instance.
    meteo_requetes_par_minute: int = Field(default=40, ge=5, le=600)

    # Emprise de référence des images satellite : Madagascar et l'océan Indien
    # sud-ouest. Une image plus large diluerait la résolution utile.
    meteo_region_sud: float = Field(default=-30.0, ge=-60, le=10)
    meteo_region_ouest: float = Field(default=30.0, ge=-20, le=120)
    meteo_region_nord: float = Field(default=2.0, ge=-40, le=30)
    meteo_region_est: float = Field(default=60.0, ge=0, le=180)
    # Lecture d'une page web par un agent (tools ``fetch_url`` / ``read_urls``) :
    # bornes de service (anti-abus), pas des règles métier. Le texte rendu est un
    # **extrait** : un agent ne doit pas tirer une page entière dans le contexte.
    web_fetch_max_chars: int = Field(default=20_000, ge=200, le=200_000)
    #: Plafond d'octets lus sur une page : le corps est lu en flux et jamais
    #: entier — une adresse qui sert un fichier de plusieurs gigaoctets ne
    #: remplit pas la mémoire du serveur pour finir en « type non supporté ».
    web_fetch_max_bytes: int = Field(default=2_000_000, ge=1024, le=20_000_000)
    web_fetch_timeout_seconds: float = Field(default=15.0, gt=0, le=120)
    #: Nombre d'adresses lues en un appel ``read_urls``. Au-delà, le tool refuse
    #: explicitement (jamais une liste silencieusement tronquée).
    web_read_urls_max: int = Field(default=5, ge=1, le=8)
    #: Budget de caractères d'un appel ``read_urls``, toutes pages confondues.
    web_read_urls_total_chars: int = Field(default=60_000, ge=1_000, le=500_000)

    # Shell contrôlé (D1 : jamais de shell brut). Deny par défaut : une commande
    # hors allowlist est refusée ; un chemin hors des racines autorisées aussi.
    # Noms de commandes en minuscules, séparés par des virgules. La allowlist
    # par défaut ne contient que des commandes d'inspection sans mutation.
    shell_allowed_commands: str = Field(
        default="python,pip,git,get-childitem,get-content,get-item,select-string",
        description="Allowlist CSV des exécutables/cmdlets autorisés (deny par défaut).",
    )
    # Racines de travail autorisées, CSV. Vide => shell désactivé (le tool
    # refuse toute exécution) : activer le shell est une décision explicite.
    shell_allowed_roots: str = Field(
        default="",
        description="CSV des répertoires racines autorisés pour cwd et chemins.",
    )
    # Plafond de sortie renvoyée à l'agent (octets) et durée max par commande.
    shell_max_output_bytes: int = Field(default=100_000, ge=1)
    shell_timeout_seconds: int = Field(default=30, ge=1, le=600)

    # --- Skills Deep Agents + scripts contrôlés (Lot T1) -------------------
    # Répertoire racine des ``SKILL.md`` (clinrules 08 : skills = instructions
    # chargées à la demande, jamais du code exécuté implicitement).
    skills_root: str = Field(
        default="",
        description="Racine des skills agents (vide = app/agents/skills, livrée avec le paquet).",
    )
    # Sandbox des scripts Python lancés par ``run_python_script``. Vide =
    # <storage_root>/_scripts — jamais le disque hôte entier.
    scripts_root: str = Field(
        default="",
        description="Racine sandbox historique des scripts Python d'agent.",
    )
    # Espaces de travail **par compte** (INC-116) : chaque exécution de script
    # se fait dans ``workdirs_root/user-<uuid>`` ; les fichiers y persistent.
    # Vide = <storage_root>/../workdirs (ex. backend/var/storage/workdirs) —
    # jamais un dossier partagé entre comptes.
    workdirs_root: str = Field(
        default="",
        description="Racine des espaces de travail par compte (workdirs).",
    )
    scripts_timeout_seconds: int = Field(default=120, ge=1, le=600)
    scripts_max_output_bytes: int = Field(default=80_000, ge=1)
    scripts_max_source_chars: int = Field(default=60_000, ge=1)
    # Niveau de confiance accordé au modèle pour écrire ses scripts (INC-118).
    # ``standard`` : l'agent ne peut mettre en forme et analyser que des
    # données ; ``eleve`` : il peut en plus structurer un **utilitaire** (écrire
    # dans un dossier de travail, renommer, refuser explicitement). Aucun niveau
    # ne lève les interdits : réseaux, sous-processus, secrets, fichiers hors de
    # l'espace du compte, arrêt/redémarrage de l'application restent refusés à
    # l'exécution par la garde d'audit. Le niveau est un réglage d'exploitation,
    # jamais un réglage de compte.
    scripts_confiance: Literal["standard", "eleve"] = Field(
        default="eleve",
        description="SCRIPTS_CONFIANCE : standard | eleve.",
    )

    # --- Authentification humaine (Lot AUTH) --------------------------------
    auth_secret: SecretStr | None = Field(
        default=None,
        description="Secret JWT (AUTH_SECRET). Absent ⇒ login refuse explicitement.",
    )
    # Durée de vie du jeton de session. Défaut validé : **un mois** (30 jours) —
    # surchargeable par AUTH_TOKEN_MINUTES dans .env sans toucher au code. Le
    # frontend décode l'``exp`` du jeton et déconnecte l'utilisateur à
    # l'expiration (retour automatique sur la page de connexion).
    auth_token_minutes: int = Field(
        default=30 * 24 * 60,
        ge=5,
        le=366 * 24 * 60,
        description="Durée de vie du JWT en minutes (AUTH_TOKEN_MINUTES, défaut 1 mois).",
    )
    bootstrap_admin_email: str | None = Field(default=None)
    bootstrap_admin_password: SecretStr | None = Field(default=None)

    # --- Envoi d'email (SMTP) — secrets exclusivement dans .env -------------
    # Utilisé par la réinitialisation de mot de passe (« mot de passe oublié »).
    # ``smtp_host`` absent : en développement l'email part sur la console
    # (journaux), en production l'envoi refuse explicitement — jamais un code
    # jeté silencieusement.
    smtp_host: str | None = Field(
        default=None, description="Serveur SMTP (SMTP_HOST). Absent ⇒ mode console en dev."
    )
    smtp_port: int = Field(default=587, ge=1, le=65535, description="Port SMTP (SMTP_PORT).")
    smtp_utilisateur: SecretStr | None = Field(
        default=None, description="Identifiant SMTP (SMTP_UTILISATEUR) — secret .env."
    )
    smtp_mot_de_passe: SecretStr | None = Field(
        default=None, description="Mot de passe SMTP (SMTP_MOT_DE_PASSE) — secret .env."
    )
    smtp_from: str | None = Field(
        default=None, description="Adresse émettrice (SMTP_FROM), ex. no-reply@carso.mg."
    )
    smtp_tls: bool = Field(default=True, description="STARTTLS activé (SMTP_TLS).")
    # Plafond **total** des pièces jointes d'un email sortant (borne de service,
    # pas une règle métier) : plusieurs documents peuvent accompagner un message,
    # un envoi trop lourd est refusé explicitement, jamais tronqué en silence.
    email_pieces_jointes_max_octets: int = Field(
        default=10 * 1024 * 1024,
        ge=1,
        description="Poids total max des pièces jointes (EMAIL_PIECES_JOINTES_MAX_OCTETS).",
    )

    # --- Mot de passe oublié (code à usage unique envoyé par email) ---------
    mot_de_passe_oublie_code_minutes: int = Field(
        default=15,
        ge=1,
        le=120,
        description="Durée de vie du code en minutes (MOT_DE_PASSE_OUBLIE_CODE_MINUTES).",
    )
    mot_de_passe_oublie_tentatives_max: int = Field(
        default=5,
        ge=1,
        le=20,
        description="Essais max par code (MOT_DE_PASSE_OUBLIE_TENTATIVES_MAX).",
    )
    mot_de_passe_oublie_delai_secondes: int = Field(
        default=60,
        ge=0,
        le=3600,
        description="Délai entre deux demandes de code (MOT_DE_PASSE_OUBLIE_DELAI_SECONDES).",
    )


@lru_cache
def get_settings() -> Settings:
    """Return the cached Settings singleton."""
    return Settings()
