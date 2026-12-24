"""Agent généraliste en lecture seule (clinrules 06, Lot A1, Phase 6).

``agent_generaliste_readonly`` est un agent **indépendant** de consultation :
il n'est PAS un coordinateur, ne supervise aucun agent, ne route rien
(clinrules 06 §Position). Son périmètre—rechercher, consulter, agréger.

Sécurité (clinrules 06 §Sécurité) :

- **lecture seule sur toutes les tables** (matrice d'accès validée)—le kit
  est construit en ``readonly=True``—toute opération de mutation lèverait
  ``PermissionDeniedError`` à la construction, avant tout appel de modèle ;
- ``query_analytics`` n'expose que des agrégations nommées, calculées par le
  service (instruction/10 §9)—jamais de SQL libre (clinrules 08) ;
- ``lire_document`` renvoie le texte extrait, soumis à la permission
  ``document_read`` (traçage, type autorisé) ; ``lire_image`` fait **voir**
  l'image au modèle (scan, capture, schéma) ;
- ``generer_document_professionnel`` dépose un livrable en **proposition**
  (``proposed``) : il ne modifie aucune donnée métier, il n'approuve rien et
  n'officialise rien — c'est la même règle que pour les autres agents.

Le périmètre outils vit dans ``app/agents/tools/agent_generaliste_tools.py``
(un lieu par agent, refactor outils)—cette classe ne porte que le contrat,
le chemin déterministe ``consulter`` et ``build_agent``.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents import prompt
from app.agents.base import AgentDefinition
from app.agents.runtime import AgentTaskService
from app.agents.toolkit import KIT_CAPABILITY, ouvrir_trace
from app.agents.tools.agent_generaliste_tools import (
    ANALYTIQUES_AUTORISEES,
    SCENARIOS_HITL,
    AnalyticsInput,
    construire_tools_generaliste,
    executer_analytique,
)
from app.infrastructure.database import SessionLocal
from app.tools.permissions import PermissionPolicy

#: Identifiant de l'agent (clinrules 06).
AGENT_ID = "agent_generaliste_readonly"

#: Nom du tool de lecture documentaire (fourni par ``app.tools.documents``).
#: Un seul nom exposé : ``read_document`` n'existe plus comme second outil.
READ_DOCUMENT_TOOL = "lire_document"

TASK_TYPE = "consultation_generale"


class QuestionInput(BaseModel):
    """Entrée de consultation (chemin déterministe et chemin Deep Agents)."""

    question: str = Field(min_length=1, max_length=2000)
    limite: int = Field(default=20, ge=1, le=100)


DEFINITION = AgentDefinition(
    agent_id=AGENT_ID,
    display_name="Agent Généraliste (lecture seule)",
    description=(
        "Assistant généraliste indépendant : recherche, consultation et "
        "analyse des données et documents CARSO autorisés. Strictement "
        "READ-ONLY — aucune mutation, approbation ou affectation."
    ),
    policy=PermissionPolicy(
        allowed_capabilities=frozenset(
            {KIT_CAPABILITY, "web_search", "document_read", "document_propose"}
        )
    ),
    capabilities=(KIT_CAPABILITY, "web_search", "document_read", "document_propose"),
    tools=(
        # Lieux : chercher une adresse puis calculer un trajet (lecture seule).
        "rechercher_lieu",
        "calculer_itineraire",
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
        # Journal d'audit : « qui a fait quoi » sur un dossier. Réservé au
        # compte **administrateur** — la garde est appliquée à l'appel
        # (agent_audit_tools), pas au montage : le graphe est partagé.
        "consulter_journal_audit",
        # Base de connaissance : consulter une méthode, un cadre de référence,
        # une expertise CARSO — passages sourcés (ouvrage, page, section).
        "search_knowledge_base",
        READ_DOCUMENT_TOOL,
        # Une pièce jointe image (scan, capture) se lit en la **voyant** : le
        # texte extrait d'une image n'existe pas.
        "lire_image",
        # Vérification visuelle d'un artefact interactif : rendu Chromium hors ligne.
        "render_artefact",
        "corriger_artefact",
        # Renommage et suppression d'un document existant : contenu jamais
        # régénéré ; la suppression passe par une validation humaine.
        "renommer_document",
        "supprimer_document",
        # Génération d'un livrable à thème CARSO : déposé en proposition,
        # jamais approuvé. La voie HTML libre (`generer_document`) reste aux
        # agents producteurs (générateur, RH, assistant, statistique, personnel).
        "generer_document_professionnel",
        # Correction d'une section du livrable qu'il vient de produire : le
        # reste du document est conservé. Sans cet outil, une faute obligeait à
        # tout régénérer (temps et jetons perdus).
        "modifier_section_document",
        # Image (INC-135) : l'image réelle en base64 quand le modèle en émet,
        # sinon un SVG rasterisé — même dépôt en proposition, affichage en chat.
        "generer_affiche",
        "verifier_image_svg",
        "query_analytics",
        "langsearch_web_search",
        # Lecture d'une page trouvée (``app.tools.web``) : le contenu est lu, pas
        # résumé de mémoire. Bornée (extrait) et strictement en lecture seule.
            "read_urls",
        # Recherche de vidéos (``app.tools.recherche_video``) : trouver une
        # vidéo hors de CARSO. Même capacité ``web_search`` que la recherche
        # texte — un agent qui n'a pas le droit de chercher ne l'obtient pas ici.
        "rechercher_video",
    ),
    # Supprimer un document est une décision humaine : HITL avant exécution.
    approval_required=("supprimer_document",),
    collaboration=(),
    prompt=prompt.GENERALISTE_SYSTEM_PROMPT,
    output_schema_name="GeneralistAnswer",
    # L'agent lit des DOCX/PDF et produit un livrable professionnel : il lui
    # manquait les guides correspondants (lecture fine, génération).
    skills=(
        "pdf-officiels",
        "docx-officiels",
        "generation-document",
        "design-anthropic",
        # Applications interactives (render_artefact, corriger_artefact).
        "artefact-interactif",
        # Playbooks de format (Anthropic adaptés).
        "docx",
        "pdf",
        "xlsx",
        "pptx",
    ),
    hitl_scenarios=SCENARIOS_HITL,
)


class AgentGeneralisteReadOnly:
    """Agent généraliste : recherches métier + agrégations + lecture document.

    Deux chemins : ``consulter`` déterministe (sans LLM, testable) et
    ``build_agent`` Deep Agents. La trace ``agent_tasks`` vit dans la
    transaction de l'appelant ; les tools ouvrent leur session via le kit.
    """

    def __init__(
        self,
        session: Session,
        *,
        session_factory: Callable[[], Session] | None = None,
        read_document_tool: Any | None = None,
    ) -> None:
        """
        Args:
            session: session de l'appelant (trace ``agent_tasks`` uniquement).
            session_factory: sessions des tools (défaut : fabrique applicative).
            read_document_tool: tool ``lire_document`` câblé sur
                ``DocumentService`` — fourni par l'appelant pour garder
                l'agent indépendant du câblage documentaire.
        """
        self._session = session
        self.definition = DEFINITION
        self._tasks = AgentTaskService(session)
        self._session_factory = session_factory or SessionLocal
        self._read_document_tool = read_document_tool

    # --- Chemin déterministe (sans LLM) ---------------------------------

    def consulter(
        self,
        question: str,
        *,
        correlation_id: str | None = None,
    ) -> dict[str, Any]:
        """Répond en balayant les recherches métier (sans LLM).

        Prouve l'intégration base + tools + agent + sécurité : chaque
        recherche bornée est exécutée, les résultats agrégés. La réponse
        porte ``requires_approval=False`` — une consultation ne décide rien
        (aucune donnée officielle n'est écrite, par construction).
        """
        self.definition.policy.require(self.definition.agent_id, KIT_CAPABILITY)
        entree = QuestionInput.model_validate({"question": question})
        task = ouvrir_trace(
            self._tasks,
            from_agent=self.definition.agent_id,
            task_type=TASK_TYPE,
            payload={"question": entree.question},
            correlation_id=correlation_id,
            requires_approval=False,
        )
        try:
            from app.agents.consultation import (
                rechercher_appels,
                rechercher_documents,
                rechercher_equipes,
                rechercher_missions,
                rechercher_organisations,
            )

            # Chemin déterministe : la transaction appartient à l'appelant,
            # comme ``analyse_rfp`` de l'analyseur (une consultation ne
            # committe rien — le commit du trace appartient à la route).
            session = self._session
            bornes = {"recherche": entree.question, "limite": entree.limite}
            resultat = {
                "question": entree.question,
                **rechercher_organisations(session, dict(bornes)),
                **rechercher_appels(session, dict(bornes)),
                **rechercher_missions(session, dict(bornes)),
                **rechercher_equipes(session, dict(bornes)),
                **rechercher_documents(session, dict(bornes)),
                **executer_analytique(session, {"metrique": "missions_par_statut"}),
                **executer_analytique(session, {"metrique": "affectations_par_role"}),
            }
            self._tasks.complete(task, {"question": entree.question})
        except Exception as exc:
            self._tasks.fail(task, f"{type(exc).__name__}")
            raise
        reponse = AgentTaskService.as_response(task)
        reponse["consultation"] = resultat
        return reponse

    def executer_analytique(self, metrique: str, **parametres: Any) -> dict[str, Any]:
        """Exécute une agrégation nommée (périmètre fermé, pas de SQL libre).

        Raises:
            ValidationError: métrique inconnue ou paramètre manquant (clinrules
                10 : refus technique, jamais de chiffre inventé).
            NotFoundError: entité cible absente (ex. session inconnue).
        """
        with self._session_factory() as session:
            return executer_analytique(session, {"metrique": metrique, **parametres})

    # --- Chemin Deep Agents (LLM) ----------------------------------------

    def build_agent(
        self,
        *,
        runtime: Any | None = None,
        system_prompt_extra: str | None = None,
    ) -> Any:
        """Construit le deep agent (harnais partagé, allow-list du contrat).

        Le mot-clé ``system_prompt_extra`` porte les instructions administrées
        (Paramètres) : **tous** les agents du runtime partagent cette signature
        — le manager l'appelle de façon uniforme (incrément 13 : ce paramètre
        s'appelait ``extra_prompt`` ici et le montage AG-UI échouait en
        ``TypeError``).
        """
        from app.agents.harness import create_carso_deep_agent

        return create_carso_deep_agent(
            definition=self.definition,
            tools=self.deep_tools(),
            runtime=runtime,
            system_prompt_extra=system_prompt_extra,
        )

    def deep_tools(self) -> tuple[Any, ...]:
        """Tools exposés au modèle : délégués au module du même périmètre."""
        return construire_tools_generaliste(
            self.definition,
            self._session_factory,
            read_document_tool=self._read_document_tool,
        )


def build_generaliste(
    session: Session,
    *,
    session_factory: Callable[[], Session] | None = None,
    read_document_tool: Any | None = None,
) -> AgentGeneralisteReadOnly:
    """Fabrique l'agent généraliste (symétrique de ``build_analyseur``)."""
    return AgentGeneralisteReadOnly(
        session,
        session_factory=session_factory,
        read_document_tool=read_document_tool,
    )


__all__ = [
    "AGENT_ID",
    "ANALYTIQUES_AUTORISEES",
    "DEFINITION",
    "READ_DOCUMENT_TOOL",
    "TASK_TYPE",
    "AnalyticsInput",
    "AgentGeneralisteReadOnly",
    "build_generaliste",
]
