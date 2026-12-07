"""Catalogue AG-UI — disponible même sans extra ag-ui-langgraph."""

from fastapi.testclient import TestClient

from app.api.agui import AGENTS_EXPOSES
from app.main import app


def test_catalogue_agui_agents_exposes() -> None:
    client = TestClient(app)
    resp = client.get("/api/v1/agui/")
    assert resp.status_code == 200
    ids = {item["agent_id"] for item in resp.json()}
    attendus = {d.agent_id for d in AGENTS_EXPOSES}
    assert ids == attendus
    assert "agent_analyseur_appel_proposition" not in ids
    assert "agent_generateur_offre" in ids
    for item in resp.json():
        assert item["path"].startswith("/api/v1/agui/")
        assert item["display_name"]


def test_aucun_sous_agent_interne_apres_suppression_analyseur() -> None:
    """L'analyseur a été absorbé par le générateur : plus d'agent interne.

    La structure à deux listes reste le contrat d'un futur agent interne, mais
    aujourd'hui le runtime et le catalogue exposé coïncident.
    """
    from app.agents.catalogue import (
        AGENT_DEFINITIONS,
        AGENT_RUNTIME,
        agent_ids,
        runtime_agent_ids,
    )

    assert "analyseur" not in "".join(runtime_agent_ids())
    assert runtime_agent_ids() == agent_ids()
    assert AGENT_RUNTIME == AGENT_DEFINITIONS
    assert {d.agent_id for d in AGENTS_EXPOSES} == set(agent_ids())


def test_pas_de_coordinateur_dans_le_catalogue() -> None:
    ids = {d.agent_id for d in AGENTS_EXPOSES}
    assert "orchestrateur" not in "".join(ids).lower()
    assert "master" not in "".join(ids).lower()


def test_agents_ui_conversation_libre_via_system_prompt() -> None:
    """Chaque agent UI a un system prompt ; aucun message utilisateur figé."""
    from app.agents.harness import build_system_prompt
    from app.agents.prompt import (
        ASSISTANT_FORMATEUR_SYSTEM_PROMPT,
        GENERALISTE_SYSTEM_PROMPT,
        GENERATEUR_OFFRE_SYSTEM_PROMPT,
        PERSONNEL_SYSTEM_PROMPT,
        RH_SYSTEM_PROMPT,
        STATISTIQUE_SYSTEM_PROMPT,
    )

    attendus = {
        "agent_generateur_offre": GENERATEUR_OFFRE_SYSTEM_PROMPT,
        "agent_rh": RH_SYSTEM_PROMPT,
        "agent_assistant_formateur": ASSISTANT_FORMATEUR_SYSTEM_PROMPT,
        "agent_generaliste_readonly": GENERALISTE_SYSTEM_PROMPT,
        "agent_statistique": STATISTIQUE_SYSTEM_PROMPT,
        "agent_personnel": PERSONNEL_SYSTEM_PROMPT,
    }
    for definition in AGENTS_EXPOSES:
        assert definition.agent_id in attendus
        assert definition.prompt == attendus[definition.agent_id]
        systeme = build_system_prompt(definition)
        assert definition.prompt in systeme
        assert "Cadre CARSO" in systeme
        assert "Pièces jointes du chat" in systeme
        assert "Ne le redemande jamais" in systeme
        # Le harnais n'injecte aucun message utilisateur : AG-UI transmet
        # le message libre de l'humain.
        assert "Consigne complémentaire" not in systeme
        assert "Analyse l'appel" not in systeme


def test_preflight_agui_autorise_en_tetes_copilotkit() -> None:
    """CopilotKit envoie des x-copilotkit-* : le préflight ne doit pas les refuser.

    Une allowlist figée (Authorization + Content-Type) faisait échouer OPTIONS
    et le navigateur annulait le POST → TypeError: network error.
    """
    client = TestClient(app)
    resp = client.options(
        "/api/v1/agui/agent_rh",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": (
                "authorization,content-type,x-copilotkit-runtime-client,last-event-id"
            ),
        },
    )
    assert resp.status_code in {200, 204}
    autorises = resp.headers.get("access-control-allow-headers", "").lower()
    assert autorises == "*" or "x-copilotkit-runtime-client" in autorises
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:3000"


def test_config_agui_passe_recursion_limit() -> None:
    """Sans ce config, LangGraph pose recursion_limit=25 et coupe le stream."""
    from app.api.agui import _ajouter_endpoint, _config_agui

    config = _config_agui()
    assert config["recursion_limit"] >= 1000

    recus: list[dict] = []

    class _Wrapper:
        def __init__(self, **kwargs) -> None:
            recus.append(kwargs)

    class _Paquet:
        LangGraphAgent = _Wrapper

        @staticmethod
        def add_langgraph_fastapi_endpoint(**_kwargs) -> None:
            return None

    class _Def:
        agent_id = "agent_test"
        description = "d"

    _ajouter_endpoint(app, _Def(), graph=object(), path="/x", agui=_Paquet())
    assert recus
    assert recus[0]["config"]["recursion_limit"] == config["recursion_limit"]
    assert recus[0]["emit_interrupt_outcome"] is True


def test_le_montage_agui_place_la_purge_dans_le_pont_run_error() -> None:
    """Ordre de montage : une panne de la purge doit devenir un RUN_ERROR.

    ``PurgeInterruptOrphelin`` relance les pannes de run (fournisseur, quota,
    transport) au lieu de les avaler — mais seulement si ``StreamingRunError``
    l'**enveloppe**. Inverser les deux lignes de ``_ajouter_endpoint`` rendrait
    l'échec de nouveau silencieux sans qu'aucun autre test ne rougisse : cette
    garde fige l'ordre, pas seulement l'existence des deux décorateurs.
    """
    from app.api.agui import (
        PurgeInterruptOrphelin,
        StreamingRunError,
        _ajouter_endpoint,
        _code_erreur,
    )

    captes: list[object] = []

    class _Wrapper:
        """Double de ``LangGraphAgent`` : retient le graphe, ne lit rien."""

        def __init__(self, **_kwargs) -> None:
            self.graph = None

    class _Paquet:
        LangGraphAgent = _Wrapper

        @staticmethod
        def add_langgraph_fastapi_endpoint(*_args, **kwargs) -> None:
            captes.append(kwargs["agent"])

    class _Def:
        agent_id = "agent_test"
        description = "d"

    _ajouter_endpoint(app, _Def(), graph=object(), path="/x", agui=_Paquet())
    assert captes, "aucun agent monté"

    # Chaîne réelle, de l'extérieur vers l'intérieur (les décorateurs du projet
    # délèguent tous par ``_interne``).
    couche: object | None = captes[0]
    chaine: list[object] = []
    while couche is not None:
        chaine.append(couche)
        couche = getattr(couche, "_interne", None)
    noms = [type(element).__name__ for element in chaine]

    assert StreamingRunError in [type(e) for e in chaine], noms
    assert PurgeInterruptOrphelin in [type(e) for e in chaine], noms
    rang_pont = next(i for i, e in enumerate(chaine) if isinstance(e, StreamingRunError))
    rang_purge = next(
        i for i, e in enumerate(chaine) if isinstance(e, PurgeInterruptOrphelin)
    )
    assert rang_pont < rang_purge, (
        "la purge doit être montée DANS le pont RUN_ERROR (plus profond que "
        f"StreamingRunError) : {noms}"
    )
    # Le classificateur de production, et non le défaut « tout avaler ».
    assert chaine[rang_purge]._classer_erreur is _code_erreur  # noqa: SLF001


def test_catalogue_agui_expose_scenarios_hitl() -> None:
    """Le catalogue AG-UI transporte les scénarios HITL (contrat CopilotKit)."""
    client = TestClient(app)
    resp = client.get("/api/v1/agui/")
    assert resp.status_code == 200

    par_id = {item["agent_id"]: item for item in resp.json()}
    assert par_id["agent_rh"]["hitl_scenarios"], "Agent RH sans scénario HITL"
    scenario = par_id["agent_rh"]["hitl_scenarios"][0]
    assert scenario["id"] == "proposition_affectation"
    assert any(r["valeur"] == "annuler" for r in scenario["reponses"])
    for item in par_id.values():
        assert isinstance(item["hitl_scenarios"], list)


# --- Pont d'erreurs : la fin brutale d'un run devient un RUN_ERROR -----------


import asyncio  # noqa: E402
import logging  # noqa: E402

import pytest  # noqa: E402

from app.api.agui import StreamingRunError, _code_erreur, _message_erreur  # noqa: E402


def _evenement(nom: str) -> dict:
    return {"type": nom}


def _types(events: list) -> list[str]:
    """Types d'événements : dicts (flux interne) ou modèles AG-UI (RUN_ERROR)."""
    return [e["type"] if isinstance(e, dict) else e.type for e in events]


def _message_de(event) -> str:
    return event["message"] if isinstance(event, dict) else event.message


class _InterneFlux:
    """Double minimal : délègue à un générateur, expose ``clone`` comme l'agent."""

    def __init__(self, fabrique) -> None:
        self._fabrique = fabrique

    def clone(self) -> "_InterneFlux":
        return self

    def run(self, entree):
        return self._fabrique(entree)


def test_le_flux_normal_traverse_le_pont_sans_modification() -> None:
    """Aucune exception : le pont est transparent (mêmes événements, même ordre)."""

    async def _flux(entree):
        yield _evenement("RUN_STARTED")
        yield {"type": "TEXT_MESSAGE_CONTENT", "delta": str(entree)}
        yield _evenement("RUN_FINISHED")

    pont = StreamingRunError(_InterneFlux(_flux))

    async def _collecter() -> list:
        return [e async for e in pont.run({"thread_id": "t1"})]

    sortis = asyncio.run(_collecter())
    assert _types(sortis) == [
        "RUN_STARTED",
        "TEXT_MESSAGE_CONTENT",
        "RUN_FINISHED",
    ]


def test_exception_en_cours_de_run_devient_run_error() -> None:
    """Le provider coupe en plein stream : le client reçoit RUN_ERROR, pas un flux tronqué."""

    async def _flux(_entree):
        yield _evenement("RUN_STARTED")
        yield _evenement("TEXT_MESSAGE_START")
        raise ConnectionError("Connection error. [Errno 11001] getaddrinfo failed")

    pont = StreamingRunError(_InterneFlux(_flux))

    async def _collecter() -> list:
        return [e async for e in pont.run({})]

    sortis = asyncio.run(_collecter())
    assert _types(sortis) == [
        "RUN_STARTED",
        "TEXT_MESSAGE_START",
        "RUN_ERROR",
    ]
    erreur = sortis[-1]
    assert "injoignable" in _message_de(erreur)
    assert "getaddrinfo" not in _message_de(erreur)  # détail technique filtré


def test_une_annulation_client_est_journalisee_sans_pile(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Onglet fermé en plein stream : une ligne d'info, sans pile, et l'annulation remonte.

    Constat du 05/12/2026 : chaque déconnexion cliente écrivait un WARNING avec la
    pile complète de ``RequestResponseCycle.run_asgi``. Le flux n'a plus de
    lecteur : rien à annoncer (pas de RUN_ERROR), rien à diagnostiquer (pas de
    pile), et ``CancelledError`` doit continuer sa route pour que la tâche ASGI se
    termine vraiment.
    """

    async def _flux(_entree):
        yield _evenement("RUN_STARTED")
        raise asyncio.CancelledError("Cancelled via cancel scope")

    pont = StreamingRunError(_InterneFlux(_flux))

    async def _collecter() -> list:
        return [e async for e in pont.run({})]

    with caplog.at_level(logging.INFO, logger="app.api.agui"):
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(_collecter())

    lignes = [r for r in caplog.records if r.name == "app.api.agui"]
    assert lignes, "l'annulation doit laisser une trace"
    derniere = lignes[-1]
    assert derniere.levelno == logging.INFO
    assert derniere.exc_info is None, "une déconnexion cliente n'a pas de pile à montrer"
    assert "par le client" in derniere.getMessage()
    assert "CancelledError" in derniere.getMessage()


def test_erreur_metier_passe_telle_quelle() -> None:
    """Un message métier explicite atteint l'utilisateur sans réécriture."""

    async def _flux(_entree):
        yield _evenement("RUN_STARTED")
        raise RuntimeError("Tool 'generer_document' non déclaré dans le contrat")

    pont = StreamingRunError(_InterneFlux(_flux))

    async def _collecter() -> list:
        return [e async for e in pont.run({})]

    sortis = asyncio.run(_collecter())
    assert sortis[-1].type == "RUN_ERROR"
    assert "generer_document" in sortis[-1].message


def test_message_erreur_vide_retombe_sur_le_nom_d_exception() -> None:
    assert _message_erreur(RuntimeError()) == "RuntimeError"
    assert _message_erreur(RuntimeError("panne réseau: Connection error"))[:5] == "Le mo"


def _refus(statut: int, corps: str) -> Exception:
    """Erreur de fournisseur telle que les SDK la lèvent (statut + corps)."""
    exc = RuntimeError(corps)
    exc.status_code = statut  # type: ignore[attr-defined]
    return exc


def test_un_quota_epuise_dit_quand_il_revient() -> None:
    """Constat utilisateur : « erreur réseau ou config agent IA » au lieu du 429.

    Trace réelle (var/serveur_parcours.log, 09/11) : le fournisseur annonçait
    ``free allowance ... used up. It comes back on 16 Nov 2026 at 06:51 UTC``
    et l'utilisateur lisait « injoignable, vérifiez la configuration ». Le
    message du fournisseur doit atteindre l'écran : c'est lui qui dit la cause
    et l'échéance.
    """
    exc = _refus(
        429,
        "Error code: 429 - {'error': {'message': \"Your free allowance for "
        "':free' models is used up. It comes back on 16 Nov 2026 at 06:51 UTC.\"}}",
    )

    message = _message_erreur(exc)

    assert "429" in message
    assert "free allowance" in message
    assert "16 Nov 2026" in message
    assert "injoignable" not in message
    assert _code_erreur(exc) == "quota_fournisseur"


def test_un_quota_sans_statut_http_reste_un_quota() -> None:
    """Certaines passerelles n'exposent pas ``status_code`` : le texte suffit."""
    exc = RuntimeError(
        "Your requests to gpt-5-mini for gpt-5-mini in eastus have exceeded "
        "token rate limit."
    )

    message = _message_erreur(exc)

    assert "token rate limit" in message
    assert "injoignable" not in message
    assert _code_erreur(exc) == "quota_fournisseur"


def test_un_modele_inconnu_dit_quel_modele_est_refuse() -> None:
    exc = _refus(
        400,
        "Error code: 400 - {'error': {'message': 'The model foo does not "
        "exist or you do not have access to it.'}}",
    )

    message = _message_erreur(exc)

    assert "The model foo does not exist" in message
    assert "injoignable" not in message
    assert _code_erreur(exc) == "requete_refusee"


def test_une_cle_refusee_ne_divulgue_jamais_la_cle() -> None:
    """Le fournisseur cite parfois la clé refusée : elle ne doit pas sortir."""
    exc = _refus(401, "Error code: 401 - Incorrect API key provided: sk-live-ABC123.")

    message = _message_erreur(exc)

    assert "sk-live-ABC123" not in message
    assert "***" in message
    assert _code_erreur(exc) == "cle_refusee"


def test_une_erreur_5xx_du_fournisseur_est_nommee_telle_quelle() -> None:
    exc = _refus(502, "Error code: 502 - upstream connect error before headers")

    message = _message_erreur(exc)

    # Un 502 est un refus du fournisseur, pas un DNS cassé côté serveur.
    assert "502" in message
    assert "injoignable" not in message
    assert _code_erreur(exc) == "fournisseur_en_erreur"


def test_une_erreur_metier_qui_parle_de_quota_n_est_pas_un_quota_llm() -> None:
    """« quota » est aussi un mot du domaine : une erreur d'outil reste la sienne.

    Sans cette borne, un refus métier citant le quota d'un lot serait réécrit
    en « quota du fournisseur », et l'utilisateur irait attendre un quota IA
    qui n'existe pas.
    """
    exc = RuntimeError("Le quota du lot 2 est dépassé : 4 500 000 MGA sur 4 000 000")

    message = _message_erreur(exc)

    assert "quota du lot 2" in message
    assert "fournisseur du modèle" not in message
    assert _code_erreur(exc) == "erreur_run"


def test_une_vraie_panne_dns_reste_traduite_en_reseau() -> None:
    """Le correctif ne doit pas transformer une panne réseau en refus."""
    exc = ConnectionError("Connection error. [Errno 11001] getaddrinfo failed")

    message = _message_erreur(exc)

    assert "injoignable" in message
    assert "getaddrinfo" not in message
    assert _code_erreur(exc) == "modele_injoignable"


def test_silence_du_flux_n_est_pas_une_panne_reseau() -> None:
    """Un flux qui se tait est nommé comme tel, pas « fournisseur injoignable ».

    ``StreamChunkTimeoutError`` (langchain_openai, borné par
    ``AGENT_STREAM_CHUNK_TIMEOUT``) signifie que la connexion est vivante et que
    le fournisseur a cessé d'émettre : envoyer l'utilisateur vérifier son réseau
    serait un faux diagnostic. Le type ou le message du SDK doivent suffire.
    """
    par_sa_classe = type("StreamChunkTimeoutError", (Exception,), {}) (
        "No streaming chunk received for 300.0s (model=qwen-3.8-27b, chunks_received=0)"
    )
    for exc in (
        par_sa_classe,
        RuntimeError(
            "No streaming chunk received for 12.0s (model=grok, chunks_received=4)"
        ),
    ):
        message = _message_erreur(exc)
        assert "silence du fournisseur" in message
        assert "injoignable" not in message
        assert "qwen" not in message and "grok" not in message  # aucun détail
        assert "No streaming chunk" not in message


class _MessageOutil:
    """Message de graphe minimal (ToolMessage / AIMessage)."""

    def __init__(self, type_: str, nom: str | None, contenu: str) -> None:
        self.type = type_
        self.name = nom
        self.content = contenu


def test_echec_d_outil_documentaire_est_nomme_dans_le_run_error() -> None:
    """Un outil refusé puis un flux muet : l'erreur nomme l'outil, pas le réseau.

    Constaté en recette : ``generer_document_professionnel`` refuse longtemps
    une entrée (borne de corps, schéma), le modèle ré-essaie, le flux se tait —
    et l'utilisateur lisait « modèle injoignable », sans rapport avec la cause.
    """

    class _Silence(type("StreamChunkTimeoutError", (Exception,), {})):  # type: ignore[misc]
        pass

    async def _flux(_entree):
        yield _evenement("RUN_STARTED")
        raise _Silence("No streaming chunk received for 300.0s (chunks_received=13331)")

    messages = [
        _MessageOutil("human", None, "Rédige l'offre technique"),
        _MessageOutil("ai", "generer_document_professionnel", ""),
        _MessageOutil(
            "tool",
            "generer_document_professionnel",
            '{"ok": false, "error": {"code": "business_validation_error"}}',
        ),
    ]
    pont = StreamingRunError(_InterneFlux(_flux))

    async def _collecter() -> list:
        return [e async for e in pont.run({"messages": messages})]

    sortis = asyncio.run(_collecter())
    message = _message_de(sortis[-1])
    assert "generer_document_professionnel" in message
    assert "injoignable" not in message
    assert "silence du fournisseur" not in message


def test_silence_apres_un_outil_reussi_garde_le_diagnostic_du_silence() -> None:
    """Un outil réussi ne doit pas être accusé : c'est bien le flux qui s'est tu."""

    async def _flux(_entree):
        yield _evenement("RUN_STARTED")
        raise type("StreamChunkTimeoutError", (Exception,), {}) (
            "No streaming chunk received for 300.0s"
        )

    messages = [
        _MessageOutil(
            "tool",
            "lire_document",
            '{"ok": true, "nb_caracteres": 120}',
        )
    ]
    pont = StreamingRunError(_InterneFlux(_flux))

    async def _collecter() -> list:
        return [e async for e in pont.run({"messages": messages})]

    message = _message_de(asyncio.run(_collecter())[-1])
    assert "silence du fournisseur" in message
    assert "lire_document" in message
    assert "injoignable" not in message


def test_clone_du_pont_isole_par_requete() -> None:
    """``clone()`` traverse la chaîne de décorateurs (un état par requête SSE)."""

    class _Cible:
        clones = 0

        def clone(self):
            _Cible.clones += 1
            return self

    cible = _Cible()
    pont = StreamingRunError(cible)
    clone_pont = pont.clone()
    assert isinstance(clone_pont, StreamingRunError)
    assert _Cible.clones == 1
