"""Lie les outils frontend AG-UI au modèle, sans les exécuter métier.

AG-UI pose les hooks client dans ``state["tools"]``. Deep Agents n'en lit
aucun—le modèle ne voit que le contrat backend et répond « je n'ai pas
ces outils ». Ce middleware :

1. enregistre un **stub** LangChain par nom allowlisté de l'agent ;
2. au tour modèle, fusionne les schémas AG-UI filtrés dans ``request.tools``.

Le stub renvoie ``{ok: true, rendu: "client"}`` au niveau ``TypedTool``
(appels directs, tests). Projeté en tool LangChain (chemin réel du modèle),
il renvoie **exactement** la sentinelle protocole CopilotKit
``"Forwarded to client"``—c'est le marqueur attendu par le core frontend
(``isForwardedToClientPlaceholder``). Sans lui, le core considère le résultat
backend comme définitif et n'exécute jamais le handler du hook client—
bug constaté—la carte ``generer_dashboard`` s'affichait dans le chat mais
le dashboard n'arrivait jamais dans la page Rapports. Zéro session SQL,
zéro service. Un nom hors catalogue n'est jamais stubé. Un outil ``hitl``
est stubé **et** interrompu (``interrupt_on`` / ``respond``)—le modèle le
voit, le ToolNode n'écrit rien, l'humain répond à la place.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.agents.frontend_tools_catalogue import (
    SCHEMAS_FRONTEND,
    extraire_outils_etat,
    filtrer_outils_agui,
    outils_pour_agent,
)
from app.tools.base import TypedTool, to_langchain_tool

#: Marqueur protocole CopilotKit (``isForwardedToClientPlaceholder``) : le
#: contenu **exact** attendu dans le message tool pour que le core frontend
#: exécute le handler du hook client au lieu de considérer l'appel traité.
SENTINELLE_FRONTEND = "Forwarded to client"

#: Skills que l'agent doit avoir lus (``read_file`` réussi dans le fil) avant
#: tout ``render_artefact``. Le bloc « Artefact interactif » et le skill
#: ``artefact-interactif`` l'exigent ; cette liste porte la garde serveur.
SKILLS_ARTEFACT_OBLIGATOIRES = (
    "artefact-interactif/SKILL.md",
    "design-anthropic/SKILL.md",
)

try:
    from langchain.agents.middleware.types import AgentMiddleware as _AgentMiddleware
except ImportError:  # pragma: no cover - extra agents absent
    _AgentMiddleware = object  # type: ignore[misc,assignment]


class PayloadFrontend(BaseModel):
    """Schéma permissif : les arguments sont ceux du hook client, pas les nôtres."""

    model_config = ConfigDict(extra="allow")

    note: str | None = Field(
        default=None,
        description="Ignoré. Les champs métier viennent du schéma client.",
    )


def _handler_stub(payload: dict[str, Any]) -> dict[str, Any]:
    """Aucune mutation : le rendu réel est dans le navigateur.

    On **relaye** le payload validé. Après ``MESSAGES_SNAPSHOT``, CopilotKit
    parse parfois ``arguments`` (déjà un objet) en ``{}`` : le chat n'a plus
    que ``result`` pour peindre le tableau.
    """
    relais = {
        cle: valeur
        for cle, valeur in payload.items()
        if cle not in {"ok", "rendu", "error"}
    }
    return {"ok": True, "rendu": "client", **relais}


def _schema_frontend(name: str) -> type[BaseModel]:
    """Schéma réel de l'outil — le modèle doit envoyer les mêmes champs que le hook."""
    return SCHEMAS_FRONTEND.get(name, PayloadFrontend)


def stub_frontend(name: str, description: str) -> TypedTool:
    """Tool typé de présentation — exécutable par le ToolNode, inoffensif."""
    return TypedTool(
        name=name,
        description=description,
        input_schema=_schema_frontend(name),
        handler=_handler_stub,
        tags=("frontend", "affichage"),
    )


def resultat_stub_frontend(name: str) -> str:
    """Contenu tool rendu au modèle pour un outil d'affichage : la sentinelle.

    Le core CopilotKit exécute alors le handler du hook client (navigation,
    tableau, dashboard…). L'artefact interactif n'est plus un outil frontend :
    il passe par l'outil backend ``render_artefact``.
    """
    return SENTINELLE_FRONTEND


def stub_frontend_langchain(name: str, description: str) -> TypedTool:
    """Projection LangChain du stub : sentinelle protocole (ou résultat artefact).

    ``to_langchain_tool`` sérialise le handler en JSON — sauf si le handler
    renvoie une chaîne, qu'il laisse intacte (``isinstance(resultat, str)``).
    Le handler renvoie donc la chaîne brute ``"Forwarded to client"`` : le
    message tool porte exactement le marqueur attendu par le core CopilotKit,
    qui exécute alors le handler du hook client (rendu Gen-UI, publication
    du dashboard…).
    """
    return TypedTool(
        name=name,
        description=description,
        input_schema=_schema_frontend(name),
        handler=lambda _payload, _nom=name: resultat_stub_frontend(_nom),
        tags=("frontend", "affichage"),
    )


__all__ = [
    "ArtefactVerificationMiddleware",
    "FrontendToolsMiddleware",
    "SkillsFormatMiddleware",
    "SENTINELLE_FRONTEND",
    "PayloadFrontend",
    "fusionner_outils_modele",
    "resultat_stub_frontend",
    "stub_frontend",
    "stub_frontend_langchain",
    "stubs_pour_agent",
]


def stubs_pour_agent(agent_id: str) -> tuple[Any, ...]:
    """Stubs LangChain des outils d'affichage de cet agent.

    Projection sentinelle (``stub_frontend_langchain``) : le modèle reçoit
    ``"Forwarded to client"`` et le core frontend exécute le hook client.
    Les outils HITL sont stubés aussi : sans ça le modèle ne les voit pas.
    L'exécution est coupée par ``interrupt_on`` (décision ``respond``).
    """
    return tuple(
        to_langchain_tool(stub_frontend_langchain(outil.name, outil.description))
        for outil in outils_pour_agent(agent_id)
    )


def _nom_outil(item: object) -> str | None:
    if isinstance(item, dict):
        nom = item.get("name")
        return nom if isinstance(nom, str) else None
    return getattr(item, "name", None)


def fusionner_outils_modele(
    request_tools: list[Any],
    state: object,
    agent_id: str,
) -> list[Any]:
    """Ajoute les schémas AG-UI allowlistés absents de ``request.tools``."""
    deja = {nom for item in request_tools if (nom := _nom_outil(item))}
    extra = filtrer_outils_agui(extraire_outils_etat(state), agent_id)
    fusion = list(request_tools)
    for item in extra:
        nom_extra = item.get("name")
        if isinstance(nom_extra, str) and nom_extra not in deja:
            fusion.append(item)
            deja.add(nom_extra)
    return fusion


def _lectures_skill(state: object) -> set[str]:
    """Chemins lus par ``read_file`` et réussis dans les messages du fil.

    Un appel ``read_file`` ne compte que si son ``ToolMessage`` est présent et
    n'est pas en erreur : une lecture demandée dans le même tour que
    ``render_artefact`` n'a pas encore donné son contenu au modèle.
    """
    if not isinstance(state, dict):
        return set()
    messages = state.get("messages", ()) or ()
    appels: dict[str, str] = {}
    for message in messages:
        for appel in getattr(message, "tool_calls", None) or ():
            if not isinstance(appel, dict) or appel.get("name") != "read_file":
                continue
            args = appel.get("args")
            chemin = args.get("file_path") if isinstance(args, dict) else None
            identifiant = appel.get("id")
            if isinstance(chemin, str) and isinstance(identifiant, str):
                appels[identifiant] = chemin.replace("\\", "/").rstrip("/")
    lus: set[str] = set()
    for message in messages:
        if getattr(message, "type", None) != "tool":
            continue
        if getattr(message, "status", None) == "error":
            continue
        identifiant = getattr(message, "tool_call_id", None)
        if isinstance(identifiant, str) and identifiant in appels:
            lus.add(appels[identifiant])
    return lus


def skills_artefact_manquants(state: object) -> list[str]:
    """Chemins ``/skills/...`` des skills obligatoires pas encore lus."""
    lus = _lectures_skill(state)
    return [
        f"/skills/{skill}"
        for skill in SKILLS_ARTEFACT_OBLIGATOIRES
        if not any(chemin.endswith(skill) for chemin in lus)
    ]


#: Playbook de format à lire avant de générer chaque format.
SKILLS_FORMAT_GENERATION: dict[str, str] = {
    "docx": "docx/SKILL.md",
    "pdf": "pdf/SKILL.md",
    "xlsx": "xlsx/SKILL.md",
    "pptx": "pptx/SKILL.md",
}


def format_demande(appel: dict[str, Any]) -> str | None:
    """Format d'un appel de génération : champ ``format``, sinon extension du nom."""
    args = appel.get("args")
    if not isinstance(args, dict):
        return None
    brut = args.get("format")
    if not isinstance(brut, str) or not brut.strip():
        nom = args.get("nom") or args.get("nom_fichier") or ""
        brut = str(nom).rsplit(".", 1)[-1] if "." in str(nom) else ""
    fmt = str(brut).strip().lower()
    return fmt if fmt in SKILLS_FORMAT_GENERATION else None


class SkillsFormatMiddleware(_AgentMiddleware):
    """Garde serveur : lire le playbook du format avant de générer un livrable.

    Constat du 24/12 : l'agent lisait le skill de design puis générait un
    DOCX, un PDF, un XLSX ou un PPTX sans avoir lu le playbook du format.
    Refus par un ``ToolMessage`` d'erreur qui nomme le skill manquant tant
    que ``read_file`` ne l'a pas lu avec succès dans le fil.
    """

    def __init__(self, skills: tuple[str, ...] | list[str] = ()) -> None:
        self.skills = tuple(skills)

    @property
    def name(self) -> str:
        return "SkillsFormatMiddleware"

    def _refus(self, request: Any) -> Any | None:
        appel = getattr(request, "tool_call", None) or {}
        nom = appel.get("name") if isinstance(appel, dict) else None
        if nom not in {"generer_document_professionnel", "generer_document"}:
            return None
        fmt = format_demande(appel)
        if fmt is None or fmt not in self.skills:
            return None
        relatif = SKILLS_FORMAT_GENERATION[fmt]
        lus = _lectures_skill(getattr(request, "state", None))
        if any(chemin.endswith(relatif) for chemin in lus):
            return None
        from langchain_core.messages import ToolMessage

        from app.agents.historique_outils import identifiant_appel

        return ToolMessage(
            content=(
                f"{nom} est refusé : lis d'abord le playbook du format {fmt} "
                f"avec read_file (chemin /skills/{relatif}), puis rappelle {nom}. "
                "Le skill de design ne remplace pas le playbook du format."
            ),
            tool_call_id=identifiant_appel(appel),
            status="error",
        )

    def wrap_tool_call(self, request: Any, handler: Any) -> Any:
        refus = self._refus(request)
        if refus is not None:
            return refus
        return handler(request)

    async def awrap_tool_call(self, request: Any, handler: Any) -> Any:
        refus = self._refus(request)
        if refus is not None:
            return refus
        return await handler(request)


class ArtefactVerificationMiddleware(_AgentMiddleware):
    """Deux gardes serveur autour de ``render_artefact``.

    **Décision de recette (23/12).** L'agent écrivait le code deux fois :
    ``generateSandboxedUi`` affichait l'artefact, puis ``render_artefact``
    devait recevoir une copie du même code pour la vérification (source
    d'appels vides ou partiels et de tokens perdus). Depuis, l'outil backend
    ``render_artefact`` rend, vérifie **et** affiche : l'interface réutilise
    ses arguments après un rendu réussi. L'outil frontend
    ``generateSandboxedUi`` n'est plus déclaré au modèle.

    **Skills obligatoires (essai du 24/12).** Sur un essai réel, l'agent a lu
    ``/skills/artefact-interactif/SKILL.md`` puis appelé ``render_artefact``
    sans lire ``/skills/design-anthropic/SKILL.md``. Le prompt et le skill
    exigent les deux lectures ; cette garde, indépendante du modèle, refuse
    ``render_artefact`` par un ``ToolMessage`` d'erreur qui nomme les skills
    manquants tant qu'ils n'ont pas été lus par ``read_file`` dans le fil.

    Cette garde serveur refuse aussi tout appel résiduel à
    ``generateSandboxedUi`` par un ``ToolMessage`` d'erreur lisible qui renvoie
    le modèle vers ``render_artefact`` : aucun artefact non vérifié n'est
    affiché, aucune réécriture du code n'est déclenchée.
    """

    @property
    def name(self) -> str:
        return "ArtefactVerificationMiddleware"

    @staticmethod
    def _message_erreur(appel: dict[str, Any], contenu: str) -> Any:
        from langchain_core.messages import ToolMessage

        from app.agents.historique_outils import identifiant_appel

        return ToolMessage(
            content=contenu,
            tool_call_id=identifiant_appel(appel),
            status="error",
        )

    def _refus(self, request: Any) -> Any | None:
        appel = getattr(request, "tool_call", None) or {}
        nom = appel.get("name") if isinstance(appel, dict) else None
        if nom == "generateSandboxedUi":
            return self._message_erreur(
                appel,
                "generateSandboxedUi est désactivé : appelle render_artefact "
                "avec le code complet (css, html, jsFunctions, jsExpressions). "
                "Ce seul appel rend l'artefact, te renvoie la capture pour "
                "vérification et l'affiche automatiquement dans l'interface "
                "s'il réussit. N'écris jamais le code une deuxième fois.",
            )
        if nom == "render_artefact":
            manquants = skills_artefact_manquants(getattr(request, "state", None))
            if manquants:
                return self._message_erreur(
                    appel,
                    "render_artefact est refusé : lis d'abord les skills "
                    "obligatoires avec read_file, puis rappelle render_artefact "
                    "avec le code complet. Manquant(s) : "
                    + ", ".join(manquants)
                    + ". artefact-interactif ne remplace pas design-anthropic : "
                    "la direction artistique vient de design-anthropic.",
                )
        return None

    def wrap_tool_call(self, request: Any, handler: Any) -> Any:
        refus = self._refus(request)
        if refus is not None:
            return refus
        return handler(request)

    async def awrap_tool_call(self, request: Any, handler: Any) -> Any:
        refus = self._refus(request)
        if refus is not None:
            return refus
        return await handler(request)


class FrontendToolsMiddleware(_AgentMiddleware):
    """Middleware Deep Agents : stubs d'affichage + fusion AG-UI au bind.

    Hérite d'``AgentMiddleware`` quand l'extra ``agents`` est installé ;
    sinon de ``object``. ``create_carso_deep_agent`` n'instancie cette
    classe que si l'agent a des outils d'affichage.
    """

    def __init__(self, agent_id: str) -> None:
        self.agent_id = agent_id
        self.tools = list(stubs_pour_agent(agent_id))

    @property
    def name(self) -> str:
        return "FrontendToolsMiddleware"

    def wrap_model_call(self, request: Any, handler: Any) -> Any:
        fusion = fusionner_outils_modele(list(request.tools), request.state, self.agent_id)
        if fusion == list(request.tools):
            return handler(request)
        return handler(request.override(tools=fusion))

    async def awrap_model_call(self, request: Any, handler: Any) -> Any:
        fusion = fusionner_outils_modele(list(request.tools), request.state, self.agent_id)
        if fusion == list(request.tools):
            return await handler(request)
        return await handler(request.override(tools=fusion))


