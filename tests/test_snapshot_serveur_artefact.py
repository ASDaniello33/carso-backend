"""L'instantané serveur (``MESSAGES_SNAPSHOT``) porte l'appel ``render_artefact``.

Le bloc d'artefact de l'interface est porté côté client par un message
d'activité ``open-generative-ui``. Le serveur ne connaît pas ce message : le
client retire ``role:"activity"`` de l'historique envoyé, et l'instantané final
n'en contient aucun. La reconstruction du bloc depuis l'historique
(``activites-artefact.ts``) repose donc entièrement sur ce que l'instantané
**contient réellement** : le message assistant qui porte l'appel
``render_artefact`` avec ses arguments complets, et le résultat d'outil.

Ce test rejoue un tour à travers ``ag_ui_langgraph`` avec le graphe de
production de ``agent_rh`` et un modèle scripté (aucun réseau, aucun Chromium :
``render_artefact`` est remplacé par un double léger). Il vérifie que
l'instantané émis en fin de run contient l'appel ``render_artefact`` complet et
qu'il ne contient aucune activité — condition nécessaire et suffisante pour que
la reconstruction côté client fonctionne.
"""

from __future__ import annotations

import json
from typing import Any

from ag_ui_langgraph import LangGraphAgent, add_langgraph_fastapi_endpoint
from fastapi import FastAPI
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import MemorySaver
from pydantic import BaseModel

from app.agents.agent_rh import DEFINITION
from app.agents.harness import AgentRuntimeConfig, create_carso_deep_agent
from app.tools.base import TypedTool
from tests.agent_fixtures import ScriptedChatModel, final_message, tool_call

HTML_ARTEFACT = "<main><h1>Suivi</h1><p>Bonjour</p></main>"


class _EntreeRendu(BaseModel):
    """Mêmes champs utiles que ``RenderArtefactInput`` pour le double de test."""

    artefact_id: str | None = None
    css: str = ""
    html: str
    jsFunctions: str | None = None
    jsExpressions: list[str] = []
    largeur: int = 360
    theme: str = "clair"


def _outil_rendu() -> TypedTool:
    """Double léger de ``render_artefact`` : aucun Chromium dans un test unitaire."""
    return TypedTool(
        name="render_artefact",
        description="Double de test de render_artefact (diagnostic fixe).",
        handler=lambda _payload: {"ok": True, "hauteur_totale": 120},
        input_schema=_EntreeRendu,
        tags=("artefact", "inspection"),
        multimodal=False,
    )


def _client(modele: ScriptedChatModel) -> TestClient:
    graphe = create_carso_deep_agent(
        definition=DEFINITION,
        tools=[_outil_rendu()],
        runtime=AgentRuntimeConfig(model=modele, checkpointer=MemorySaver()),
    )
    agent = LangGraphAgent(name="agent_rh", graph=graphe, description="test")
    application = FastAPI()
    add_langgraph_fastapi_endpoint(application, agent, path="/agui/test")
    return TestClient(application)


def _evenements(reponse: Any) -> list[dict[str, Any]]:
    evenements: list[dict[str, Any]] = []
    for ligne in reponse.text.splitlines():
        if not ligne.startswith("data:"):
            continue
        contenu = ligne[5:].strip()
        if not contenu or contenu == "[DONE]":
            continue
        evenements.append(json.loads(contenu))
    return evenements


def _tour(client: TestClient, thread_id: str) -> list[dict[str, Any]]:
    charge = {
        "threadId": thread_id,
        "runId": "run-snapshot-artefact",
        "messages": [
            {
                "id": "m1",
                "role": "user",
                "content": "Affiche une petite application.",
            }
        ],
        "tools": [],
        "context": [],
        "forwardedProps": {},
        "state": {},
        "resume": [],
    }
    reponse = client.post(
        "/agui/test", json=charge, headers={"Accept": "text/event-stream"}
    )
    assert reponse.status_code == 200, reponse.text[:400]
    evenements = _evenements(reponse)
    erreurs = [e for e in evenements if e.get("type") == "RUN_ERROR"]
    assert not erreurs, erreurs[0].get("message")
    snapshots = [e for e in evenements if e.get("type") == "MESSAGES_SNAPSHOT"]
    assert snapshots, "aucun MESSAGES_SNAPSHOT dans le flux"
    return list(snapshots[-1].get("messages") or [])


def test_instantane_serveur_contient_l_appel_render_artefact() -> None:
    modele = ScriptedChatModel(
        responses=[
            tool_call(
                "render_artefact",
                {
                    "artefact_id": "suivi_rh",
                    "css": ".carte { padding: 8px; }",
                    "html": HTML_ARTEFACT,
                    "jsFunctions": "function init() {}",
                    "jsExpressions": ["init()"],
                    "largeur": 360,
                    "theme": "clair",
                },
            ),
            final_message("L'application est affichée."),
        ]
    )
    client = _client(modele)

    messages = _tour(client, "fil-snapshot-artefact")

    # L'instantané serveur ne contient aucune activité : le bloc affiché à
    # l'écran n'existe que côté client.
    assert all(m.get("role") != "activity" for m in messages)
    roles = [m.get("role") for m in messages]
    assert roles == ["user", "assistant", "tool", "assistant"], roles

    # Le message assistant porte l'appel render_artefact avec le HTML complet :
    # c'est de là que la reconstruction côté client recrée le bloc.
    assistants = [m for m in messages if m.get("role") == "assistant"]
    appels = [
        appel
        for assistant in assistants
        for appel in (assistant.get("toolCalls") or assistant.get("tool_calls") or [])
    ]
    rendus = [
        appel
        for appel in appels
        if (appel.get("function") or {}).get("name") == "render_artefact"
    ]
    assert len(rendus) == 1, appels
    arguments = json.loads(rendus[0]["function"]["arguments"])
    assert arguments["artefact_id"] == "suivi_rh"
    assert arguments["html"] == HTML_ARTEFACT
    assert arguments["jsExpressions"] == ["init()"]

    # Le résultat de l'outil est présent, rattaché à l'appel.
    resultats = [m for m in messages if m.get("role") == "tool"]
    assert len(resultats) == 1
    rattachement = resultats[0].get("toolCallId") or resultats[0].get("tool_call_id")
    assert rattachement == rendus[0]["id"]
