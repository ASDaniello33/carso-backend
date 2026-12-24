"""AgentStatistique (clinrules 05).

Chiffres uniquement via le service déterministe. Aucune mutation.
Lecture seule sur toutes les tables (matrice d'accès validée) ; le périmètre
outils vit dans ``app/agents/tools/agent_statistique_tools.py``.

**Lecture des documents** (demande 04/10)—l'agent statistique lit aussi les
pièces documentaires (PDF, DOCX, XLSX…) pour en extraire les données à
tabuler—capacité ``document_read`` ; ``lire_image`` lui fait voir une image
(scan de tableau, capture).

**Aucune mutation des données métier** : ``generer_document_professionnel``
produit un **nouveau** livrable en statut ``proposed`` (validation humaine),
il ne modifie aucun enregistrement existant.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from sqlalchemy.orm import Session

from app.agents import prompt
from app.agents.base import AgentDefinition
from app.agents.runtime import AgentTaskService
from app.agents.toolkit import KIT_CAPABILITY, ouvrir_trace
from app.agents.tools.agent_statistique_tools import (
    SCENARIOS_HITL,
    construire_tools_statistique,
)
from app.infrastructure.database import SessionLocal
from app.tools.permissions import PermissionPolicy

AGENT_ID = "agent_statistique"
TASK_TYPE = "produire_statistiques"

PROMPT = prompt.STATISTIQUE_SYSTEM_PROMPT

DEFINITION = AgentDefinition(
    agent_id=AGENT_ID,
    display_name="Agent Statistique",
    description="KPI déterministes + synthèse. Strictement lecture.",
    prompt=PROMPT,
    policy=PermissionPolicy(
        allowed_capabilities=frozenset(
            {
                KIT_CAPABILITY,
                "web_search",
                "document_read",
                "document_propose",
                # Scripts confinés dans l'espace de travail du compte (INC-116) :
                # le calcul reste déterministe, aucune donnée métier n'est écrite.
                "script_python",
            }
        )
    ),
    capabilities=(
        KIT_CAPABILITY,
        "web_search",
        "document_read",
        "document_propose",
        "script_python",
    ),
    tools=(
        # Lieux : chercher une adresse, calculer un trajet (lecture seule).
        "rechercher_lieu",
        "calculer_itineraire",
        "query_analytics",
        # Lecture documentaire : fiche, structure (feuilles/pages), plage
        # (lignes/paragraphes/pages) et tableau XLSX prêt à tabuler. Tous
        # exigent ``document_read`` et n'écrivent rien.
        "lire_document",
        "get_document_structure",
        "read_document_range",
        "chercher_dans_document",        "lire_element_document",
        # Vision : un scan de tableau se lit dans l'image, pas dans un texte
        # qui n'existe pas.
        "lire_image",
        # Vérification visuelle de l'application (onglet Application, largeur 1000).
        "render_artefact",
        "corriger_artefact",
        # Renommage et suppression d'un document existant : contenu jamais
        # régénéré ; la suppression passe par une validation humaine.
                "renommer_document",
        "supprimer_document",
        # Livrable (rapport, synthèse) : déposé en proposition, jamais approuvé.
        "generer_document",
        "generer_document_professionnel",
        # Correction d'une section du livrable produit : le reste est conservé,
        # au lieu de régénérer tout le rapport pour une faute ponctuelle.
        "modifier_section_document",
        # Image (INC-135) : graphique fourni en base64, sinon dessiné en SVG et
        # rasterisé ; même dépôt en proposition, affichage par ``afficher_image``.
        "generer_affiche",
        "verifier_image_svg",
        "importer_tableau_xlsx",
        # Traitements statistiques ponctuels (CSV/XLSX) dans SON espace de travail.
        "run_python_script",
        "search_organisations",
        "search_appels",
        "search_lots",
        "search_offres",
        "search_missions",
        "search_sessions",
        "search_beneficiaires",
        "search_equipes",
        "search_affectations",
        "search_documents",
        # Base de connaissance : la méthode ou l'étude qui explique un chiffre
        # se cite (ouvrage, page) au lieu d'être supposée.
        "search_knowledge_base",
        "langsearch_web_search",
        # Lecture d'une page trouvée (``app.tools.web``) : la donnée est lue dans
        # la source et citée, jamais estimée. Même capacité ``web_search``.
            "read_urls",
        # Recherche de vidéos : même capacité ``web_search``.
        "rechercher_video",
    ),
    collaboration=(),
    approval_required=("supprimer_document",),
    output_schema_name="StatistiqueReponse",
    # Il lit des classeurs, calcule par script confiné et produit des
    # livrables : ces trois guides sont ceux de ses outils réels.
    skills=(
        "xlsx-officiels",
        "pdf-officiels",
        "generation-document",
        # Direction artistique des livrables (documents, affiches, visuels).
        "design-anthropic",
        # Applications interactives (render_artefact, corriger_artefact).
        "artefact-interactif",
        "scripts-python",
        # Playbooks de format (Anthropic adaptés).
        "docx",
        "pdf",
        "xlsx",
        "pptx",
    ),
    hitl_scenarios=SCENARIOS_HITL,
)


class AgentStatistique:
    """Lecture seule. Le service calcule, l'agent explique."""

    def __init__(
        self,
        session: Session,
        *,
        session_factory: Callable[[], Session] | None = None,
        extra_tools: tuple[Any, ...] = (),
        read_document_tool: Any | None = None,
    ) -> None:
        self._session = session
        self.definition = DEFINITION
        self._tasks = AgentTaskService(session)
        self._session_factory = session_factory or SessionLocal
        self._extra_tools = extra_tools
        # L'outil de lecture (``lire_document``) est injecté par l'appelant
        # (manager) : l'agent reste indépendant du câblage documentaire, comme
        # le généraliste. Le paramètre garde son nom historique.
        self._read_document_tool = read_document_tool

    def kpi(self, metrique: str, **params: Any) -> dict[str, Any]:
        self.definition.policy.require(self.definition.agent_id, KIT_CAPABILITY)
        task = ouvrir_trace(
            self._tasks,
            from_agent=self.definition.agent_id,
            task_type=TASK_TYPE,
            payload={"metrique": metrique},
            requires_approval=False,
        )
        try:
            from app.agents.tools.agent_statistique_tools import executer_agregation

            with self._session_factory() as session:
                resultat = executer_agregation(session, {"metrique": metrique, **params})
            self._tasks.complete(task, {"metrique": metrique})
        except Exception as exc:
            self._tasks.fail(task, type(exc).__name__)
            raise
        reponse = AgentTaskService.as_response(task)
        reponse["kpi"] = resultat
        return reponse

    def deep_tools(self) -> tuple[Any, ...]:
        from app.agents.outillage import tools_scripts_pour

        outils = construire_tools_statistique(
            self.definition,
            self._session_factory,
            read_document_tool=self._read_document_tool,
        )
        # Script ancré (INC-124) : le statisticien peut produire un classeur
        # rattaché à une mission ou une session, déposé en ``proposed``.
        scripts = tools_scripts_pour(
            self.definition, session_factory=self._session_factory
        )
        return tuple(outils) + scripts

    def build_agent(
        self, *, runtime: Any | None = None, system_prompt_extra: str | None = None
    ) -> Any:
        from app.agents.harness import create_carso_deep_agent

        return create_carso_deep_agent(
            definition=self.definition,
            tools=self.deep_tools(),
            runtime=runtime,
            system_prompt_extra=system_prompt_extra,
        )


def build_statistique(
    session: Session,
    *,
    session_factory: Callable[[], Session] | None = None,
    extra_tools: tuple[Any, ...] = (),
    read_document_tool: Any | None = None,
) -> AgentStatistique:
    return AgentStatistique(
        session,
        session_factory=session_factory,
        extra_tools=extra_tools,
        read_document_tool=read_document_tool,
    )


__all__ = ["AGENT_ID", "DEFINITION", "AgentStatistique", "build_statistique"]
