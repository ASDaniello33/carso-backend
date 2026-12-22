"""Premier fragment d'arguments d'outil — récupération dans le flux AG-UI.

Constat INC-196 : le modèle peut placer le début du JSON d'arguments dans le
tout premier chunk d'un appel d'outil ; ``ag-ui-langgraph`` 0.0.45 émettait
``TOOL_CALL_START`` et jetait ce fragment, rendant les arguments streamés
invalides. Le mixin le ré-émet en ``TOOL_CALL_ARGS`` juste après le START.
"""

from __future__ import annotations

import asyncio
from typing import Any

from app.api.agui_fragments_outils import (
    FragmentsOutilsMixin,
    classe_fragments_outils,
    extraire_fragment_initial,
    retirer_fin_si_fragments,
)


def _type(evenement: Any) -> str:
    brut = getattr(evenement, "type", None)
    if brut is None and isinstance(evenement, dict):
        brut = evenement.get("type")
    return getattr(brut, "value", str(brut))


def _chunk(args: str, *, nom: str = "generateSandboxedUi", ident: str = "call_0") -> dict:
    return {
        "event": "on_chat_model_stream",
        "metadata": {},
        "data": {
            "chunk": {
                "tool_call_chunks": [{"index": 0, "id": ident, "name": nom, "args": args}],
                "response_metadata": {},
            }
        },
    }


class _BaseFactice:
    """Reproduit le strict nécessaire du parent ``LangGraphAGUIAgent``."""

    def __init__(self) -> None:
        self.active_run = {"id": "run-1"}
        self.en_cours: dict[str, Any] | None = None
        self.recus: list[Any] = []
        self.public = "call_0"

    def get_message_in_progress(self, run_id: str) -> dict[str, Any] | None:
        return self.en_cours

    def _resolve_public_tool_call_id(self, upstream_id: str) -> str:
        return self.public

    def _dispatch_event(self, evenement: Any) -> Any:
        return evenement

    async def _handle_single_event(self, event: Any, state: Any):
        self.recus.append(event)
        donnees = event.get("data") if isinstance(event, dict) else None
        chunk = (donnees or {}).get("chunk") or {} if isinstance(donnees, dict) else {}
        reponse = chunk.get("response_metadata") or {}
        if reponse.get("finish_reason"):
            # Comportement du parent : retour immédiat sur le chunk final.
            return
        fragments = chunk.get("tool_call_chunks") or []
        premier = fragments[0] if fragments else {}
        if premier.get("name"):
            self.en_cours = {
                "tool_call_id": self.public,
                "tool_call_name": premier["name"],
            }
            yield {"type": "TOOL_CALL_START", "toolCallId": self.public}
        elif premier.get("args"):
            yield {
                "type": "TOOL_CALL_ARGS",
                "toolCallId": self.public,
                "delta": premier["args"],
            }


class _AgentEssai(FragmentsOutilsMixin, _BaseFactice):
    pass


async def _collecter(generateur: Any) -> list[Any]:
    return [element async for element in generateur]


def test_fragment_initial_separe_du_chunk_de_demarrage() -> None:
    evenement = _chunk('{"initialHeight":420,"css":"')
    resultat = extraire_fragment_initial(
        evenement,
        en_cours_public=None,
        resoudre_public=lambda _ident: "call_0",
    )
    assert resultat is not None
    modifie, fragment = resultat
    assert fragment == '{"initialHeight":420,"css":"'
    assert modifie["data"]["chunk"]["tool_call_chunks"][0]["args"] == ""
    # L'événement d'origine n'est jamais muté.
    assert evenement["data"]["chunk"]["tool_call_chunks"][0]["args"] == (
        '{"initialHeight":420,"css":"'
    )
    # Le nom et l'id restent visibles par le parent (il doit émettre le START).
    assert modifie["data"]["chunk"]["tool_call_chunks"][0]["name"] == "generateSandboxedUi"
    assert modifie["data"]["chunk"]["tool_call_chunks"][0]["id"] == "call_0"


def test_fragment_initial_ignore_les_suites_et_les_cas_normaux() -> None:
    # Suite d'arguments du même appel : le parent émet le delta tel quel.
    assert (
        extraire_fragment_initial(
            _chunk('{"css":"x"}'),
            en_cours_public="call_0",
            resoudre_public=lambda _ident: "call_0",
        )
        is None
    )
    # Premier chunk avec arguments vides : comportement normal, rien à faire.
    assert (
        extraire_fragment_initial(
            _chunk(""),
            en_cours_public=None,
            resoudre_public=lambda _ident: "call_0",
        )
        is None
    )
    # Fragment sans nom : ce n'est pas un démarrage d'appel.
    assert (
        extraire_fragment_initial(
            {
                "event": "on_chat_model_stream",
                "metadata": {},
                "data": {
                    "chunk": {
                        "tool_call_chunks": [{"index": 0, "id": "call_0", "args": "{}"}],
                        "response_metadata": {},
                    }
                },
            },
            en_cours_public=None,
            resoudre_public=lambda _ident: "call_0",
        )
        is None
    )
    # Chunk final (finish_reason) : le parent ne l'émet pas.
    fin = _chunk('{"a":1}')
    fin["data"]["chunk"]["response_metadata"] = {"finish_reason": "tool_calls"}
    assert (
        extraire_fragment_initial(
            fin, en_cours_public=None, resoudre_public=lambda _ident: "call_0"
        )
        is None
    )
    # Émission d'outils coupée par la métadonnée : rien à récupérer.
    muet = _chunk('{"a":1}')
    muet["metadata"] = {"emit-tool-calls": False}
    assert (
        extraire_fragment_initial(
            muet, en_cours_public=None, resoudre_public=lambda _ident: "call_0"
        )
        is None
    )
    # Un autre type d'événement traverse sans traitement.
    assert (
        extraire_fragment_initial(
            {"event": "on_chat_model_end", "data": {"chunk": {"tool_call_chunks": []}}},
            en_cours_public=None,
            resoudre_public=lambda _ident: "call_0",
        )
        is None
    )


def test_mixin_emet_le_start_puis_le_fragment_perdu() -> None:
    agent = _AgentEssai()
    evenement = _chunk('{"initialHeight":420,"css":"')
    sortie = asyncio.run(_collecter(agent._handle_single_event(evenement, {})))

    assert [_type(e) for e in sortie] == ["TOOL_CALL_START", "TOOL_CALL_ARGS"]
    args = sortie[1]
    assert args.delta == '{"initialHeight":420,"css":"'
    assert args.tool_call_id == "call_0"
    # Le parent a bien reçu le chunk nettoyé (sinon il n'aurait pas reconnu le
    # démarrage dans les mêmes conditions), et l'original reste intact.
    assert agent.recus[0]["data"]["chunk"]["tool_call_chunks"][0]["args"] == ""
    assert evenement["data"]["chunk"]["tool_call_chunks"][0]["args"].startswith('{"initial')


def test_mixin_laisse_passer_une_suite_sans_rien_ajouter() -> None:
    agent = _AgentEssai()
    agent.en_cours = {"tool_call_id": "call_0", "tool_call_name": "generateSandboxedUi"}
    suite = _chunk('"html":"<p>x</p>"')
    # Un delta de suite réel ne porte ni nom ni id (le fournisseur ne les
    # répète pas), seulement des arguments.
    suite["data"]["chunk"]["tool_call_chunks"][0].pop("name")
    suite["data"]["chunk"]["tool_call_chunks"][0].pop("id")
    sortie = asyncio.run(_collecter(agent._handle_single_event(suite, {})))
    assert [_type(e) for e in sortie] == ["TOOL_CALL_ARGS"]
    assert sortie[0]["delta"] == '"html":"<p>x</p>"'
    assert agent.recus[0] is suite
    assert agent.recus[0]["data"]["chunk"]["tool_call_chunks"][0]["args"] == ('"html":"<p>x</p>"')


def test_chunk_final_portant_un_fragment_n_est_pas_jeté() -> None:
    agent = _AgentEssai()
    agent.en_cours = {"tool_call_id": "call_0", "tool_call_name": "generateSandboxedUi"}
    fin = _chunk("")
    fin["data"]["chunk"]["tool_call_chunks"] = [{"index": 0, "args": '["init()"]}'}]
    fin["data"]["chunk"]["response_metadata"] = {"finish_reason": "tool_calls"}

    sortie = asyncio.run(_collecter(agent._handle_single_event(fin, {})))
    assert [_type(e) for e in sortie] == ["TOOL_CALL_ARGS"]
    assert sortie[0]["delta"] == '["init()"]}'
    recu = agent.recus[0]
    assert not recu["data"]["chunk"]["response_metadata"].get("finish_reason")
    assert recu["data"]["chunk"]["tool_call_chunks"][0]["args"] == '["init()"]}'
    # L'événement d'origine reste intact.
    assert fin["data"]["chunk"]["response_metadata"]["finish_reason"] == "tool_calls"


def test_retirer_fin_si_fragments_selon_le_contenu() -> None:
    # Chunk final standard (aucun argument) : inchangé, identité conservée.
    standard = _chunk("")
    standard["data"]["chunk"]["response_metadata"] = {"finish_reason": "tool_calls"}
    assert retirer_fin_si_fragments(standard) is standard
    # Chunk final avec fragment : finish_reason neutralisé, arguments gardés.
    avec = _chunk('["init()"]}')
    avec["data"]["chunk"]["response_metadata"] = {"finish_reason": "tool_calls"}
    modifie = retirer_fin_si_fragments(avec)
    assert modifie is not avec
    assert not modifie["data"]["chunk"]["response_metadata"].get("finish_reason")
    assert modifie["data"]["chunk"]["tool_call_chunks"][0]["args"] == '["init()"]}'
    # Autre type d'événement : inchangé.
    autre = {"event": "on_chat_model_end", "data": {}}
    assert retirer_fin_si_fragments(autre) is autre


def test_classe_fragments_outils_est_idempotente_et_herite_du_wrapper() -> None:
    classe = classe_fragments_outils(_BaseFactice)
    assert issubclass(classe, FragmentsOutilsMixin)
    assert issubclass(classe, _BaseFactice)
    assert classe_fragments_outils(classe) is classe
    assert classe_fragments_outils(_BaseFactice) is classe


def test_classe_sans_gestion_evenement_n_est_pas_modifiee() -> None:
    class Autre:
        pass

    assert classe_fragments_outils(Autre) is Autre
