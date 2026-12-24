"""Moteur de visualisation de l'agent statistique (INC-196) — hors ligne.

Ce qui doit rester vrai :

1. le mode choisi dans l'interface est lu sur le contexte AG-UI, validé contre
   une liste fermée, et retransmis en ligne technique devant le dernier message
   utilisateur seulement ; sans choix, le payload est inchangé (défaut :
   dashboard classique) ;
2. les lignes d'un tour antérieur ne font plus foi (un seul moteur par tour) ;
3. ``generateSandboxedUi`` n'est plus déclaré : l'artefact passe par l'outil
   backend ``render_artefact`` (rendu, vérifié, puis affiché par l'interface) ;
4. le prompt de l'agent statistique nomme les deux moteurs et l'ordre imposé
   des paramètres de ``render_artefact`` ; tous les prompts limitent
   l'artefact aux données complexes et interactives.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage

from app.agents.catalogue import AGENT_DEFINITIONS
from app.agents.frontend_tools_catalogue import (
    AGENT_STATISTIQUE,
    OUTILS_FRONTEND,
    SCHEMAS_FRONTEND,
    TOUS_LES_AGENTS_UI,
    noms_pour_agent,
    outils_pour_agent,
)
from app.agents.mode_visualisation import (
    DESCRIPTION_MODE,
    MODE_ARTIFACT,
    MODE_DASHBOARD,
    EnteteModeVisualisationMiddleware,
    entete_mode,
    injecter_mode_dans_payload,
    mode_depuis_payload,
    retirer_entetes_anciennes,
)
from app.agents.prompt import STATISTIQUE_SYSTEM_PROMPT
from app.api.agui_pieces_jointes import reecrire_corps


def _payload(
    texte: str = "Presente les statistiques des missions sous forme de tableau de bord.",
    *,
    mode: Any = None,
    avec_description: bool = True,
) -> dict[str, Any]:
    contextes: list[dict[str, Any]] = []
    if mode is not None:
        contextes.append(
            {
                "description": DESCRIPTION_MODE if avec_description else "Autre chose",
                "value": json.dumps({"mode": mode}),
            }
        )
    return {
        "threadId": "fil-1",
        "runId": "run-1",
        "context": contextes,
        "messages": [{"id": "m1", "role": "user", "content": texte}],
    }


# --- Lecture du mode --------------------------------------------------------


def test_sans_contexte_le_mode_est_absent() -> None:
    assert mode_depuis_payload(_payload()) is None


def test_lit_le_mode_dashboard_et_artifact() -> None:
    assert mode_depuis_payload(_payload(mode=MODE_DASHBOARD)) == MODE_DASHBOARD
    assert mode_depuis_payload(_payload(mode=MODE_ARTIFACT)) == MODE_ARTIFACT


def test_lit_un_objet_json_autant_qu_une_chaine() -> None:
    payload = _payload()
    payload["context"] = [{"description": DESCRIPTION_MODE, "value": {"mode": MODE_ARTIFACT}}]
    assert mode_depuis_payload(payload) == MODE_ARTIFACT


def test_ignore_un_mode_inconnu() -> None:
    assert mode_depuis_payload(_payload(mode="dashboard-3d")) is None
    assert mode_depuis_payload(_payload(mode=42)) is None
    assert mode_depuis_payload(_payload(mode=None)) is None


def test_ignore_une_autre_description() -> None:
    assert mode_depuis_payload(_payload(mode=MODE_ARTIFACT, avec_description=False)) is None


def test_le_dernier_mode_valide_gagne() -> None:
    payload = _payload(mode=MODE_DASHBOARD)
    payload["context"].append(
        {"description": DESCRIPTION_MODE, "value": json.dumps({"mode": MODE_ARTIFACT})}
    )
    payload["context"].append(
        {"description": DESCRIPTION_MODE, "value": json.dumps({"mode": "inexistant"})}
    )
    assert mode_depuis_payload(payload) == MODE_ARTIFACT


# --- Injection dans le dernier message --------------------------------------


def test_injecte_une_ligne_devant_le_dernier_message() -> None:
    enrichi = injecter_mode_dans_payload(_payload(mode=MODE_ARTIFACT))
    assert enrichi["messages"][0]["content"] == (
        "[Moteur de visualisation : artifact]\n"
        "Presente les statistiques des missions sous forme de tableau de bord."
    )


def test_injection_idempotente() -> None:
    une = injecter_mode_dans_payload(_payload(mode=MODE_ARTIFACT))
    deux = injecter_mode_dans_payload(une)
    assert deux is une


def test_sans_mode_le_payload_est_inchange() -> None:
    payload = _payload()
    assert injecter_mode_dans_payload(payload) is payload


def test_ne_touche_que_le_dernier_message_utilisateur() -> None:
    payload = _payload(mode=MODE_DASHBOARD)
    payload["messages"] = [
        {"id": "m1", "role": "user", "content": "Premier message"},
        {"id": "m2", "role": "assistant", "content": "Reponse"},
        {"id": "m3", "role": "user", "content": "Second message"},
    ]
    enrichi = injecter_mode_dans_payload(payload)
    assert enrichi["messages"][0]["content"] == "Premier message"
    assert enrichi["messages"][2]["content"] == (
        "[Moteur de visualisation : dashboard]\nSecond message"
    )


def test_injecte_dans_un_contenu_multipart() -> None:
    payload = _payload(mode=MODE_ARTIFACT)
    payload["messages"][0]["content"] = [
        {"type": "text", "text": "Construis un simulateur."},
        {"type": "image", "url": "x"},
    ]
    enrichi = injecter_mode_dans_payload(payload)
    contenu = enrichi["messages"][0]["content"]
    assert contenu[0] == {"type": "text", "text": "[Moteur de visualisation : artifact]"}
    assert contenu[1] == {"type": "text", "text": "Construis un simulateur."}
    assert contenu[2] == {"type": "image", "url": "x"}


def test_reecrire_corps_applique_le_mode() -> None:
    corps = json.dumps(_payload(mode=MODE_ARTIFACT)).encode("utf-8")
    reecrit = reecrire_corps(corps)
    charge = json.loads(reecrit)
    assert charge["messages"][0]["content"].startswith("[Moteur de visualisation : artifact]\n")


def test_mode_reserve_a_l_agent_statistique() -> None:
    payload = _payload(mode=MODE_ARTIFACT)
    assert injecter_mode_dans_payload(payload, agent_id="agent_statistique") is not payload
    autre = injecter_mode_dans_payload(payload, agent_id="agent_rh")
    assert autre is payload
    corps = json.dumps(payload).encode("utf-8")
    assert reecrire_corps(corps, agent_id="agent_rh") == corps
    charge = json.loads(reecrire_corps(corps, agent_id="agent_statistique"))
    assert charge["messages"][0]["content"].startswith("[Moteur de visualisation : artifact]\n")


# --- Nettoyage des tours antérieurs -----------------------------------------


def test_entetes_page_et_mode_stables_et_uniques() -> None:
    """Régression INC-196 : les deux en-têtes ne s'empilent plus à chaque tour.

    La page et le moteur sont posés devant le même message ; chacun retirait
    sa ligne seulement si elle était en tête, ce qui la reposait derrière
    l'autre famille à chaque POST — contenu différent à chaque tour, réédition
    et run rejoué sans fin.
    """
    from app.agents.page_courante import injecter_page_dans_payload

    payload = _payload("Creer un simple application interactive.", mode=MODE_ARTIFACT)
    payload["context"].append(
        {
            "description": "Page ouverte dans l'interface CARSO",
            "value": json.dumps({"type": "page", "id": None, "route": "/rapports"}),
        }
    )
    premier = injecter_mode_dans_payload(injecter_page_dans_payload(payload))
    contenu = premier["messages"][0]["content"]
    assert contenu == (
        "[Moteur de visualisation : artifact]\n"
        "[Page ouverte : page (route /rapports)]\n"
        "Creer un simple application interactive."
    )
    # Deux tours plus tard : contenu strictement identique (même objet payload).
    second = injecter_mode_dans_payload(injecter_page_dans_payload(premier))
    assert second is premier
    assert second["messages"][0]["content"].count("[Moteur de visualisation") == 1
    assert second["messages"][0]["content"].count("[Page ouverte") == 1


def test_entetes_anterieurs_retires_seul_le_dernier_reste() -> None:
    premier = HumanMessage(content=f"{entete_mode(MODE_DASHBOARD)}\nPremier")
    second = HumanMessage(content=f"{entete_mode(MODE_ARTIFACT)}\nSecond")
    messages = [premier, AIMessage(content="Reponse"), second]
    propres = retirer_entetes_anciennes(messages)
    assert propres[0].content == "Premier"
    assert propres[2].content == f"{entete_mode(MODE_ARTIFACT)}\nSecond"


def test_sans_entete_la_liste_est_inchangee() -> None:
    messages = [HumanMessage(content="Bonjour"), AIMessage(content="Salut")]
    assert retirer_entetes_anciennes(messages) is messages


def test_middleware_nettoie_la_requete_modele() -> None:
    requete = SimpleNamespace(
        messages=[
            HumanMessage(content=f"{entete_mode(MODE_DASHBOARD)}\nPremier"),
            HumanMessage(content=f"{entete_mode(MODE_ARTIFACT)}\nSecond"),
        ],
        override=lambda **champs: SimpleNamespace(**{**vars(requete), **champs}),
    )
    propre = EnteteModeVisualisationMiddleware()._nettoyer(requete)
    assert propre is not requete
    assert propre.messages[0].content == "Premier"
    assert propre.messages[1].content.startswith("[Moteur de visualisation : artifact]")


# --- Catalogue frontend et outillage ----------------------------------------


def test_artefact_n_est_plus_un_outil_frontend() -> None:
    """L'artefact passe par l'outil backend ``render_artefact`` uniquement.

    L'ancien outil frontend ``generateSandboxedUi`` n'est plus déclaré au
    modèle : le code s'écrit une seule fois (rendu, vérifié, puis affiché).
    """
    assert all(outil.name != "generateSandboxedUi" for outil in OUTILS_FRONTEND)
    assert "generateSandboxedUi" not in SCHEMAS_FRONTEND
    for definition in AGENT_DEFINITIONS:
        noms = noms_pour_agent(definition.agent_id)
        assert "generateSandboxedUi" not in noms, definition.agent_id
        assert "generateSandboxedUi" not in {
            outil.name for outil in outils_pour_agent(definition.agent_id)
        }, definition.agent_id
        assert "render_artefact" in definition.allowed_tools(), definition.agent_id
    assert "generateSandboxedUi" not in noms_pour_agent(AGENT_STATISTIQUE)
    assert TOUS_LES_AGENTS_UI  # les six agents UI restent la surface de l'artefact


def test_render_artefact_a_son_schema_reel() -> None:
    from app.tools.artefact import RenderArtefactInput, build_render_artefact_tool

    outil = build_render_artefact_tool()
    schema = outil.input_schema
    assert schema is RenderArtefactInput
    champs = schema.model_fields
    attendus = {"css", "html", "jsFunctions", "jsExpressions", "largeur", "theme"}
    assert attendus <= set(champs)
    valide = schema.model_validate(
        {
            "css": ".carte { color: var(--carso-texte); }",
            "html": '<div class="carte"><input type="range" id="prix"></div>',
            "jsFunctions": "function recalculer() {}",
            "jsExpressions": ["recalculer()"],
            "largeur": 1000,
            "theme": "sombre",
        }
    )
    assert valide.largeur == 1000
    assert valide.theme == "sombre"
    assert valide.jsExpressions == ["recalculer()"]


def test_prompt_statistique_nomme_les_deux_moteurs_et_l_ordre() -> None:
    prompt = STATISTIQUE_SYSTEM_PROMPT
    assert "generer_dashboard" in prompt
    assert "render_artefact" in prompt
    section = prompt.index("### 3.2 Application interactive")
    extrait = prompt[section:]
    ordre = ["`css`", "`html`", "`jsFunctions`", "`jsExpressions`"]
    positions = [extrait.index(champ) for champ in ordre]
    assert positions == sorted(positions)
    assert "[Moteur de visualisation : dashboard]" in prompt
    assert "[Moteur de visualisation : artifact]" in prompt
    # Le skill de design est lu avant toute application interactive (INC-196).
    assert "/skills/design-anthropic/SKILL.md" in prompt
    assert section < prompt.index("/skills/design-anthropic/SKILL.md")


def test_tous_les_prompts_limitent_l_artefact_aux_donnees_complexes_et_interactives() -> None:
    """Tous les agents peuvent générer un artefact, mais pas pour du simple.

    L'artefact interactif représente des données complexes et interactives ;
    un tableau, une liste ou un texte simple garde son outil d'affichage dédié.
    Le skill de design est lu avant l'appel.
    """
    from pathlib import Path

    prompts = Path(__file__).resolve().parents[1] / "app" / "agents" / "prompts"
    for nom in (
        "agent_statistique.md",
        "agent_generateur_offre.md",
        "agent_assistant_formateur.md",
        "agent_personnel.md",
        "agent_rh.md",
        "agent_generaliste_readonly.md",
    ):
        texte = (prompts / nom).read_text(encoding="utf-8")
        assert "render_artefact" in texte, nom
        assert "données complexes et interactives" in texte, nom
        assert "/skills/design-anthropic/SKILL.md" in texte, nom


def test_bloc_artefact_interactif_injecte_pour_tous_les_agents_ui() -> None:
    """Le bloc « Artefact interactif » (largeur, thème) suit l'outil réel.

    Injecté à chaque agent qui possède ``generateSandboxedUi`` ; absent d'un
    agent sans cet outil (aucun mode d'emploi d'outil inexistant).
    """
    from app.agents.base import AgentDefinition
    from app.agents.harness import build_system_prompt
    from app.agents.prompt import BLOC_ARTEFACT_INTERACTIF
    from app.tools.permissions import PermissionPolicy

    assert "--carso-fond" in BLOC_ARTEFACT_INTERACTIF
    assert "overflow-x: auto" in BLOC_ARTEFACT_INTERACTIF
    assert "sendMessage" in BLOC_ARTEFACT_INTERACTIF
    assert "Envoyer à l'agent" in BLOC_ARTEFACT_INTERACTIF
    for definition in AGENT_DEFINITIONS:
        prompt = build_system_prompt(definition)
        assert BLOC_ARTEFACT_INTERACTIF.strip() in prompt, definition.agent_id
    sans_outil = AgentDefinition(
        agent_id="agent_sans_artefact",
        display_name="Agent sans artefact",
        description="test",
        policy=PermissionPolicy(allowed_capabilities=frozenset({"c"})),
        tools=(),
    )
    assert BLOC_ARTEFACT_INTERACTIF.strip() not in build_system_prompt(sans_outil)


def test_outil_artifact_documente_le_retour_formulaire_et_l_affichage() -> None:
    """Le bloc documente le retour formulaire ; l'outil, l'affichage unique."""
    from app.agents.prompt import BLOC_ARTEFACT_INTERACTIF
    from app.tools.artefact import build_render_artefact_tool

    assert "sendMessage" in BLOC_ARTEFACT_INTERACTIF
    assert "Envoyer à l'agent" in BLOC_ARTEFACT_INTERACTIF
    description = build_render_artefact_tool().description or ""
    assert "UNE SEULE FOIS" in description
    assert "affiche" in description.lower()
