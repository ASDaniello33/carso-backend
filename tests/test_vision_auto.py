"""Repli automatique quand le modèle refuse les images — tests hors ligne.

Constat du 23/12 sur la passerelle configurée (tokenharbor.ai) : un modèle
texte ne reçoit pas une image sans rien dire, il **refuse la requête** :

    HTTP 400 — Model 'deepseek-v4-flash' does not accept image input.

Ces tests fixent le correctif : les images partent toujours, et si le
fournisseur les refuse, le tour est rejoué une fois sans image, puis les tours
suivants du même modèle les retirent avant l'envoi.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

pytest.importorskip("langchain_core")

from langchain_core.messages import HumanMessage, ToolMessage  # noqa: E402

from app.agents.vision_auto import (  # noqa: E402
    TEXTE_IMAGE_RETIREE,
    VisionAutoMiddleware,
    marquer_sans_vision,
    modele_sans_vision,
    refus_image,
    reinitialiser_modeles_sans_vision,
    sans_images,
)

IMAGE: dict[str, str | dict[str, str]] = {
    "type": "image_url",
    "image_url": {"url": "data:image/png;base64,iVBORw0KGgo="},
}

#: Message exact rendu par la passerelle du projet le 23/12 (HTTP 400).
ERREUR_MESUREE = (
    "Error code: 400 - {'error': {'message': \"Model 'deepseek-v4-flash' does "
    "not accept image input. Use 'deepseek-v4.1-flash' instead, or send text "
    "only.\", 'type': 'invalid_request_error', 'code': 'invalid_request_error'}}"
)


@pytest.fixture(autouse=True)
def _cache_vide() -> None:
    reinitialiser_modeles_sans_vision()


class _Requete:
    """Forme minimale d'une ``ModelRequest`` pour le middleware."""

    def __init__(self, messages: list, modele: object | None = None) -> None:
        self.messages = messages
        self.model = modele or SimpleNamespace(
            model_name="deepseek-v4-flash:free",
            openai_api_base="https://tokenharbor.ai/v1",
        )

    def override(self, *, messages: list) -> _Requete:
        return _Requete(messages, self.model)


def _message_outil() -> ToolMessage:
    return ToolMessage(
        content=[{"type": "text", "text": '{"ok": true}'}, IMAGE],
        name="lire_image",
        tool_call_id="appel-1",
    )


# --- 1. Reconnaissance du refus ----------------------------------------------


def test_refus_image_reconnait_le_message_mesure() -> None:
    assert refus_image(RuntimeError(ERREUR_MESUREE)) is True


def test_refus_image_ignore_une_erreur_sans_rapport() -> None:
    assert refus_image(RuntimeError("Error code: 429 - rate limit reached")) is False
    assert refus_image(RuntimeError("Error code: 400 - invalid tool schema")) is False
    assert refus_image(TimeoutError("délai dépassé")) is False


# --- 2. Retrait des images ----------------------------------------------------


def test_sans_images_remplace_l_image_par_un_texte() -> None:
    message = _message_outil()

    propre = sans_images([message])

    contenu = propre[0].content
    assert isinstance(contenu, list)
    assert not any(bloc.get("type") in {"image_url", "image"} for bloc in contenu)
    textes = [bloc["text"] for bloc in contenu if bloc.get("type") == "text"]
    assert '{"ok": true}' in textes
    assert TEXTE_IMAGE_RETIREE in textes
    # Le message d'origine n'est jamais modifié en place.
    assert any(bloc.get("type") == "image_url" for bloc in message.content)


def test_sans_images_sans_image_garde_les_memes_objets() -> None:
    message = HumanMessage(content=[{"type": "text", "text": "bonjour"}])

    propre = sans_images([message])

    assert propre[0] is message


def test_sans_images_plusieurs_images_un_seul_texte() -> None:
    message = HumanMessage(content=[{"type": "text", "text": "voir"}, IMAGE, IMAGE])

    propre = sans_images([message])

    textes = [bloc for bloc in propre[0].content if bloc.get("type") == "text"]
    assert [bloc["text"] for bloc in textes] == ["voir", TEXTE_IMAGE_RETIREE]


# --- 3. Middleware ------------------------------------------------------------


def test_middleware_rejoue_sans_image_apres_un_refus() -> None:
    recus: list[list] = []

    def handler(requete: _Requete):
        recus.append(requete.messages)
        if any(bloc.get("type") == "image_url" for m in requete.messages for bloc in m.content):
            raise RuntimeError(ERREUR_MESUREE)
        return "réponse"

    resultat = VisionAutoMiddleware().wrap_model_call(_Requete([_message_outil()]), handler)

    assert resultat == "réponse"
    assert len(recus) == 2
    assert any(bloc.get("type") == "image_url" for bloc in recus[0][0].content)
    assert not any(bloc.get("type") == "image_url" for bloc in recus[1][0].content)
    assert modele_sans_vision("https://tokenharbor.ai/v1|deepseek-v4-flash:free") is True


def test_middleware_retire_les_images_avant_l_envoi_au_tour_suivant() -> None:
    marquer_sans_vision("https://tokenharbor.ai/v1|deepseek-v4-flash:free")
    recus: list[list] = []

    def handler(requete: _Requete):
        recus.append(requete.messages)
        return "réponse"

    resultat = VisionAutoMiddleware().wrap_model_call(_Requete([_message_outil()]), handler)

    assert resultat == "réponse"
    assert len(recus) == 1
    assert not any(bloc.get("type") == "image_url" for bloc in recus[0][0].content)


def test_middleware_laisse_remonter_une_erreur_sans_rapport() -> None:
    appels = 0

    def handler(_requete: _Requete):
        nonlocal appels
        appels += 1
        raise RuntimeError("Error code: 503 - service unavailable")

    with pytest.raises(RuntimeError, match="503"):
        VisionAutoMiddleware().wrap_model_call(_Requete([_message_outil()]), handler)
    assert appels == 1


def test_middleware_ne_boucle_pas_si_le_refus_persiste() -> None:
    appels = 0

    def handler(_requete: _Requete):
        nonlocal appels
        appels += 1
        raise RuntimeError(ERREUR_MESUREE)

    with pytest.raises(RuntimeError, match="does not accept image"):
        VisionAutoMiddleware().wrap_model_call(_Requete([_message_outil()]), handler)
    assert appels == 2


def test_middleware_chemin_async() -> None:
    recus: list[list] = []

    async def handler(requete: _Requete):
        recus.append(requete.messages)
        if any(bloc.get("type") == "image_url" for m in requete.messages for bloc in m.content):
            raise RuntimeError(ERREUR_MESUREE)
        return "réponse"

    resultat = asyncio.run(
        VisionAutoMiddleware().awrap_model_call(_Requete([_message_outil()]), handler)
    )

    assert resultat == "réponse"
    assert len(recus) == 2
    assert not any(bloc.get("type") == "image_url" for bloc in recus[1][0].content)
