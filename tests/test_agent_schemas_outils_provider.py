"""Schémas d'outils envoyés au fournisseur — tests **hors ligne**.

Constat du 07/12 (``agent_generateur_offre``) : la passerelle répondait 400
« Image, video and audio inputs must be http(s) or data: URLs; local files and
paths are not accepted » alors que le corps ne portait aucun média. La cause
réelle a été isolée en bissectant les 81 outils : dès que ``generer_document``
est présent, le refus arrive ; dans son schéma, c'est le mot-clé
``discriminator`` de l'union ``document_spec.blocs`` qui le déclenche (le même
schéma sans cette clé passe). Pydantic l'émet pour toute union discriminée, et
le sous-ensemble JSON Schema du function calling ne le connaît pas.

Ces tests fixent la garde : les branches gardent leur ``const`` sur le champ
discriminant, seule la clé non reconnue disparaît.
"""

from __future__ import annotations

import json
from typing import Annotated, Any, Literal

import pytest

pytest.importorskip("langchain_core")
pytest.importorskip("langchain_openai")

from langchain_core.messages import HumanMessage  # noqa: E402
from langchain_core.utils.function_calling import convert_to_openai_tool  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

from app.agents.providers import (  # noqa: E402
    _outils_sans_discriminant,
    _sans_discriminant,
    build_chat_model,
)


class _Titre(BaseModel):
    type: Literal["titre"] = "titre"
    texte: str = ""


class _Image(BaseModel):
    type: Literal["image"] = "image"
    document_id: str | None = None


_Bloc = Annotated[_Titre | _Image, Field(discriminator="type")]


class _Spec(BaseModel):
    blocs: list[_Bloc] = Field(default_factory=list)


def _outil() -> dict[str, Any]:
    return convert_to_openai_tool(_Spec)


def _cles(valeur: object) -> set[str]:
    """Toutes les clés d'une structure JSON."""
    if isinstance(valeur, dict):
        trouvees = set(valeur)
        for sous in valeur.values():
            trouvees |= _cles(sous)
        return trouvees
    if isinstance(valeur, list):
        trouvees: set[str] = set()
        for element in valeur:
            trouvees |= _cles(element)
        return trouvees
    return set()


def _const_discriminant(valeur: object) -> set[str]:
    """Valeurs ``const`` d'un champ ``type`` rencontrées dans la structure."""
    valeurs: set[str] = set()
    if isinstance(valeur, dict):
        proprietes = valeur.get("properties")
        if isinstance(proprietes, dict):
            champ = proprietes.get("type")
            if isinstance(champ, dict) and isinstance(champ.get("const"), str):
                valeurs.add(champ["const"])
        for sous in valeur.values():
            valeurs |= _const_discriminant(sous)
    elif isinstance(valeur, list):
        for element in valeur:
            valeurs |= _const_discriminant(element)
    return valeurs


class TestSansDiscriminant:
    def test_le_schema_pydantic_porte_bien_le_mot_cle(self) -> None:
        """Le point de départ du constat : Pydantic l'émet réellement."""
        assert "discriminator" in _cles(_outil())

    def test_le_mot_cle_est_retire_partout(self) -> None:
        assert "discriminator" not in _cles(_sans_discriminant(_outil()))

    def test_les_branches_gardent_leur_const(self) -> None:
        propre = _sans_discriminant(_outil())
        assert {"titre", "image"} <= _const_discriminant(propre)

    def test_un_schema_sans_mot_cle_traverse_tel_quel(self) -> None:
        schema = {
            "type": "object",
            "properties": {"nom": {"type": "string"}},
            "required": ["nom"],
        }

        assert _sans_discriminant(schema) == schema


class TestChargeUtileEnvoyee:
    """Ce que le fournisseur reçoit réellement, pas ce qu'on croit lui envoyer."""

    def test_le_payload_ne_porte_plus_discriminator(self) -> None:
        modele = build_chat_model()

        charge = modele._get_request_payload([HumanMessage("bonjour")], tools=[_outil()])

        assert charge["tools"], "l'outil doit rester dans la requête"
        assert "discriminator" not in json.dumps(charge["tools"])
        assert {"titre", "image"} <= _const_discriminant(charge["tools"])

    def test_sans_mot_cle_le_payload_est_inchange(self) -> None:
        payload = {
            "tools": [
                {
                    "type": "function",
                    "function": {
                        "name": "outil_simple",
                        "parameters": {"type": "object", "properties": {}},
                    },
                }
            ]
        }

        assert _outils_sans_discriminant(payload) == 0
        assert "discriminator" not in _cles(payload)
