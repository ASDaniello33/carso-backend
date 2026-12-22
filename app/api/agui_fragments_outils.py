"""Premier fragment d'arguments d'outil : récupéré au lieu d'être perdu.

**Constat de recette INC-196.** ``ag-ui-langgraph`` 0.0.45 (``_handle_single_event``)
traite le premier chunk d'un appel d'outil comme un simple démarrage : il émet
``TOOL_CALL_START`` puis ``return`` **sans émettre les arguments portés par ce
chunk**. Les fournisseurs OpenAI-compat placent d'habitude des arguments vides
dans ce premier chunk ; avec le modèle configuré sur CARSO, le premier chunk
de ``generateSandboxedUi`` porte déjà le début du JSON (``{"initialHeight":…,
"css":"``). Résultat observé : le flux AG-UI commence au milieu de la chaîne
CSS, le JSON reconstitué est invalide et le rendu progressif du sandbox ne peut
jamais démarrer (même perte possible pour ``generer_dashboard``).

**Correctif.** Un mixin, appliqué à la classe d'agent montée par
``app/api/agui.py``, enveloppe ``_handle_single_event`` :

1. si le chunk démarre un appel d'outil (nom présent, aucun appel du même id
   déjà ouvert) et porte déjà une chaîne d'arguments non vide, il est transmis
   au parent **avec un fragment vide** (le parent émet alors ``TOOL_CALL_START``
   et ouvre le suivi comme d'habitude) ;
2. le fragment retiré est émis juste après en ``TOOL_CALL_ARGS``, avec l'id
   public choisi par le parent — l'ordre START → ARGS et les ids restent
   exactement ceux d'``ag-ui-langgraph``.

Portée : le flux seulement. Ni le graphe, ni le checkpoint, ni la validation
des arguments ne changent. Si ``ag_ui_langgraph`` corrige ce comportement, le
mixin reste inoffensif (arguments déjà vides dans le premier chunk = aucun
fragment à récupérer).
"""

from __future__ import annotations

import copy
from collections.abc import AsyncGenerator, Callable
from typing import Any

try:  # pragma: no cover - dépend de l'installation de l'extra
    from ag_ui.core import EventType, ToolCallArgsEvent
except ImportError:  # pragma: no cover - extra absent
    EventType = None  # type: ignore[assignment,misc]
    ToolCallArgsEvent = None  # type: ignore[assignment,misc]

try:  # pragma: no cover - utilitaire interne d'ag-ui-langgraph
    from ag_ui_langgraph.utils import resolve_reasoning_content
except ImportError:  # pragma: no cover - version sans cet utilitaire

    def resolve_reasoning_content(chunk: Any) -> Any:  # type: ignore[misc]
        return None


_EVENT_STREAM_MODELE = "on_chat_model_stream"
_CACHE_CLASSES: dict[type, type] = {}


def _valeur(objet: Any, cle: str, defaut: Any = None) -> Any:
    """Lit une clé de dict ou un attribut, comme l'agent parent."""
    if objet is None:
        return defaut
    if isinstance(objet, dict):
        return objet.get(cle, defaut)
    return getattr(objet, cle, defaut)


def _copie_chunk(chunk: Any, tool_call_chunks: list[Any]) -> Any:
    """Copie le chunk en remplaçant ses fragments de tool calls."""
    if isinstance(chunk, dict):
        return {**chunk, "tool_call_chunks": tool_call_chunks}
    if hasattr(chunk, "model_copy"):
        return chunk.model_copy(update={"tool_call_chunks": tool_call_chunks})
    copie = copy.copy(chunk)
    try:
        copie.tool_call_chunks = tool_call_chunks
    except AttributeError:  # pragma: no cover - objet figé improbable
        return chunk
    return copie


def _copie_fragment(fragment: Any) -> Any:
    if isinstance(fragment, dict):
        return {**fragment, "args": ""}
    copie = copy.copy(fragment)
    try:
        copie["args"] = ""
    except TypeError:  # pragma: no cover - fragment objet
        try:
            copie.args = ""
        except AttributeError:
            return fragment
    return copie


def extraire_fragment_initial(
    evenement: Any,
    *,
    en_cours_public: str | None,
    resoudre_public: Callable[[str], str],
) -> tuple[Any, str] | None:
    """Sépare le fragment d'arguments perdu du chunk qui démarre un outil.

    Returns:
        ``(événement_modifié, fragment)`` si ce chunk est le **démarrage** d'un
        appel portant déjà des arguments ; ``None`` dans tous les autres cas
        (le parent gère alors l'événement tel quel).
    """
    if not isinstance(evenement, dict) or evenement.get("event") != _EVENT_STREAM_MODELE:
        return None
    metadata = evenement.get("metadata") or {}
    if isinstance(metadata, dict) and metadata.get("emit-tool-calls", True) is False:
        return None
    donnees = evenement.get("data")
    if not isinstance(donnees, dict):
        return None
    chunk = donnees.get("chunk")
    if chunk is None:
        return None
    reponse_metadata = _valeur(chunk, "response_metadata") or {}
    if _valeur(reponse_metadata, "finish_reason"):
        return None
    if resolve_reasoning_content(chunk):
        return None
    fragments = _valeur(chunk, "tool_call_chunks") or []
    if not fragments:
        return None
    premier = fragments[0]
    nom = _valeur(premier, "name")
    brut_id = _valeur(premier, "id")
    args = _valeur(premier, "args")
    if not nom or not isinstance(args, str) or not args:
        return None
    # Suite d'arguments d'un appel déjà ouvert : le parent émet le delta.
    if en_cours_public and brut_id and resoudre_public(brut_id) == en_cours_public:
        return None
    nouveaux = [_copie_fragment(premier), *fragments[1:]]
    chunk_modifie = _copie_chunk(chunk, nouveaux)
    evenement_modifie = {
        **evenement,
        "data": {**donnees, "chunk": chunk_modifie},
    }
    return evenement_modifie, args


def retirer_fin_si_fragments(evenement: Any) -> Any:
    """Chunk final portant encore des arguments d'outil : garde les arguments.

    Le parent retourne immédiatement dès qu'il voit ``finish_reason`` : un
    fournisseur qui place les derniers arguments (ou leur fragment) dans ce
    chunk final les verrait jetés. On retire alors seulement ``finish_reason``
    pour que le parent traite ce chunk comme un delta ordinaire. Les chunks
    finaux sans fragment d'arguments (cas standard) ne sont pas modifiés.
    """
    if not isinstance(evenement, dict) or evenement.get("event") != _EVENT_STREAM_MODELE:
        return evenement
    donnees = evenement.get("data")
    if not isinstance(donnees, dict):
        return evenement
    chunk = donnees.get("chunk")
    if chunk is None:
        return evenement
    reponse = _valeur(chunk, "response_metadata")
    if not reponse or not _valeur(reponse, "finish_reason"):
        return evenement
    fragments = _valeur(chunk, "tool_call_chunks") or []
    porteurs = any(
        isinstance(_valeur(fragment, "args"), str) and bool(_valeur(fragment, "args"))
        for fragment in fragments
    )
    if not porteurs:
        return evenement
    if isinstance(reponse, dict):
        reponse_copie = {**reponse, "finish_reason": None}
    elif hasattr(reponse, "model_copy"):
        reponse_copie = reponse.model_copy(update={"finish_reason": None})
    else:  # pragma: no cover - forme inattendue
        return evenement
    if isinstance(chunk, dict):
        chunk_copie = {**chunk, "response_metadata": reponse_copie}
    elif hasattr(chunk, "model_copy"):
        chunk_copie = chunk.model_copy(update={"response_metadata": reponse_copie})
    else:  # pragma: no cover - forme inattendue
        return evenement
    return {**evenement, "data": {**donnees, "chunk": chunk_copie}}


class FragmentsOutilsMixin:
    """Mixin d'agent AG-UI : aucun premier fragment d'arguments n'est perdu.

    À placer devant la classe ``LangGraphAGUIAgent`` (voir
    ``app/api/agui_fragments_outils.py`` et ``app/api/agui.py``).
    """

    async def _handle_single_event(self, event: Any, state: Any) -> AsyncGenerator[Any, Any]:
        parent = super()
        en_cours_public: str | None = None
        run_id: str | None = None
        active_run = getattr(self, "active_run", None)
        if active_run:
            run_id = active_run.get("id")
        if run_id:
            en_cours = self.get_message_in_progress(run_id)  # type: ignore[attr-defined]
            en_cours_public = _valeur(en_cours, "tool_call_id")

        # Chunk final qui porte encore un fragment d'arguments : le parent
        # s'arrêterait sur finish_reason avant de les émettre.
        event = retirer_fin_si_fragments(event)
        separateur = extraire_fragment_initial(
            event,
            en_cours_public=en_cours_public,
            resoudre_public=self._resolve_public_tool_call_id,  # type: ignore[attr-defined]
        )
        if separateur is None:
            async for sortie in parent._handle_single_event(event, state):  # type: ignore[misc]
                if sortie is not None:
                    yield sortie
            return

        evenement_modifie, fragment = separateur
        async for sortie in parent._handle_single_event(  # type: ignore[misc]
            evenement_modifie, state
        ):
            if sortie is not None:
                yield sortie

        if ToolCallArgsEvent is None or EventType is None:  # pragma: no cover - extra absent
            return
        identifiant: str | None = None
        if run_id:
            nouvel = self.get_message_in_progress(run_id)  # type: ignore[attr-defined]
            identifiant = _valeur(nouvel, "tool_call_id")
        if not identifiant:
            return
        evenement_args = ToolCallArgsEvent(
            type=EventType.TOOL_CALL_ARGS,
            tool_call_id=identifiant,
            delta=fragment,
        )
        envoye = self._dispatch_event(evenement_args)  # type: ignore[attr-defined]
        if envoye is not None:
            yield envoye


def classe_fragments_outils(wrapper: type) -> type:
    """Sous-classe ``wrapper`` équipée du mixin (une seule par classe)."""
    if issubclass(wrapper, FragmentsOutilsMixin) or not hasattr(wrapper, "_handle_single_event"):
        return wrapper
    existante = _CACHE_CLASSES.get(wrapper)
    if existante is None:
        existante = type(f"{wrapper.__name__}FragmentsOutils", (FragmentsOutilsMixin, wrapper), {})
        _CACHE_CLASSES[wrapper] = existante
    return existante


__all__ = [
    "FragmentsOutilsMixin",
    "classe_fragments_outils",
    "extraire_fragment_initial",
    "retirer_fin_si_fragments",
]
