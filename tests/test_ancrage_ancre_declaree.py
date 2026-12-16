"""Ancrage d'un document produit : une ancre déclarée ne se perd plus en silence.

Avant INC-192, ``_kwargs_ancre`` repliait sur ``{}`` — donc « aucun
rattachement » — quand ``ancre`` était fournie sans ``entity_id`` exploitable.
Le document partait en ``non_classe`` et restait invisible sur la fiche de
l'objet (offre financière générée, absente de la page de l'offre).

Tests unitaires : aucune base, aucun stockage.
"""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from app.core.errors import ValidationError
from app.tools.documents.ancrage import _kwargs_ancre


def test_ancre_omise_ne_rattache_rien() -> None:
    """Pas d'ancre : document hors objet métier, par conception."""
    assert _kwargs_ancre({}) == {}
    assert _kwargs_ancre({"ancre": None, "entity_id": None}) == {}


def test_ancre_declaree_sans_entity_id_est_refusee() -> None:
    """Perdre l'ancre en silence cachait le livrable : l'erreur nomme l'action."""
    with pytest.raises(ValidationError) as capture:
        _kwargs_ancre({"ancre": "offre"})
    assert "sans entity_id" in capture.value.message
    assert capture.value.details["action"]

    with pytest.raises(ValidationError, match="sans entity_id"):
        _kwargs_ancre({"ancre": "offre", "entity_id": "   "})


def test_entity_id_mal_forme_est_refuse() -> None:
    """Un UUID inventé ne s'écrit pas : il violerait la clé étrangère."""
    with pytest.raises(ValidationError, match="UUID valide"):
        _kwargs_ancre({"ancre": "offre", "entity_id": "e"})


def test_ancre_et_uuid_reels_rattachent() -> None:
    """Cas nominal : la clé étrangère du champ attendu est rendue."""
    identifiant = uuid4()
    assert _kwargs_ancre({"ancre": "offre", "entity_id": str(identifiant)}) == {
        "offre_id": UUID(str(identifiant))
    }


def test_ancre_hors_vocabulaire_reste_une_erreur() -> None:
    """Une ancre inventée n'est pas un oubli : elle est refusée comme avant."""
    with pytest.raises(ValidationError, match="Ancre inconnue"):
        _kwargs_ancre({"ancre": "facture", "entity_id": str(uuid4())})
