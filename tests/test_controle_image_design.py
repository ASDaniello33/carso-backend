"""Tests — contrôle de design d'un SVG avant dépôt (INC-136).

Ce que ces tests verrouillent :

1. **le contrôle mesure des défauts réels** : texte hors cadre, police
   illisible, contraste insuffisant, image uniforme, fond transparent — avec la
   nuance WCAG sur le grand texte (3:1 au lieu de 4,5:1) ;
2. **`verifier_image_svg` ne dépose rien** : c'est une boucle de correction,
   pas une deuxième porte de livraison ;
3. les six agents exposés portent ce contrôle.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.application.perimetre import Perimetre
from app.application.services import DocumentService
from app.documents.controle_image import diagnostiquer
from app.documents.image_generee import depuis_svg
from app.documents.storage import LocalDocumentStorage
from app.domain.base import Base
from app.domain.document import Document
from app.tools.documents import build_document_tools
from app.tools.permissions import AgentIdentity, PermissionPolicy

IDENTITE = AgentIdentity(agent_id="agent_generateur_offre")
POLICY = PermissionPolicy(
    allowed_capabilities=frozenset({"document_read", "document_propose"})
)

#: SVG volontairement fautif : texte qui sort du cadre, gris sur gris, police 9 px.
SVG_FAUTIF = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="100" '
    'viewBox="0 0 200 100">'
    '<rect width="200" height="100" fill="#808080"/>'
    '<text x="10" y="50" font-size="30" fill="#909090">'
    "Un titre beaucoup trop long pour ce cadre</text>"
    '<text x="10" y="90" font-size="9" fill="#909090">mention</text>'
    "</svg>"
)

#: SVG sain : deux couleurs, contraste élevé, texte dans le cadre.
SVG_PROPRE = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="600" height="300" '
    'viewBox="0 0 600 300">'
    '<rect width="600" height="300" fill="#ffffff"/>'
    '<text x="40" y="150" font-size="48" fill="#12233B">CARSO</text>'
    "</svg>"
)


# --- Fixtures -----------------------------------------------------------------


@pytest.fixture
def session() -> Iterator[Session]:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine)() as active:
        yield active
    engine.dispose()


@pytest.fixture
def service(session: Session, tmp_path: Path) -> DocumentService:
    storage = LocalDocumentStorage(tmp_path / "carso", max_bytes=16 * 1024 * 1024)
    return DocumentService(
        session,
        storage=storage,
        actor_id="test",
        perimetre=Perimetre(role="administrateur", utilisateur_id=uuid4(), est_complet=True),
    )


def _outils(service: DocumentService) -> dict[str, Any]:
    construits = build_document_tools(
        identite=IDENTITE, policy=POLICY, service_factory=lambda: service
    )
    return {outil.name: outil for outil in construits}


def _constats(svg: str) -> list[Any]:
    image = depuis_svg(svg, echelle=1.0)
    largeur, hauteur = image.rendu or (image.largeur, image.hauteur)
    return diagnostiquer(image.source_svg, largeur=largeur, hauteur=hauteur, png=image.octets)


def _diagnostics(svg: str) -> list[str]:
    return [constat.code for constat in _constats(svg)]


# --- 1. Le contrôle mesure des défauts réels ----------------------------------


def test_svg_propre_ne_produit_aucun_constat() -> None:
    assert _diagnostics(SVG_PROPRE) == []


def test_texte_hors_cadre_est_bloquant() -> None:
    constats = diagnostiquer(
        SVG_FAUTIF,
        largeur=200,
        hauteur=100,
        png=depuis_svg(SVG_FAUTIF).octets,
    )

    bloquants = [constat for constat in constats if constat.niveau == "bloquant"]
    assert any(constat.code == "texte_hors_cadre" for constat in bloquants)


def test_contraste_gris_sur_gris_est_bloquant() -> None:
    codes = {constat.code for constat in diagnostiquer(SVG_FAUTIF, largeur=200, hauteur=100)}

    assert "contraste_insuffisant" in codes


def test_grand_texte_tolere_le_seuil_wcag_de_3() -> None:
    """Un titre de 26 px en gras sur bleu institutionnel (≈ 4,3:1) est conforme."""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="600" height="200" '
        'viewBox="0 0 600 200">'
        '<rect width="600" height="200" fill="#0070D8"/>'
        '<text x="30" y="110" font-size="26" font-weight="bold" fill="#EAF3FD">'
        "Renforcer les capacités</text>"
        "</svg>"
    )

    assert "contraste_insuffisant" not in _diagnostics(svg)


def test_petit_texte_en_contraste_insuffisant_reste_signale() -> None:
    """Le même couple de couleurs en 14 px passe sous le seuil du texte courant."""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="600" height="200" '
        'viewBox="0 0 600 200">'
        '<rect width="600" height="200" fill="#0070D8"/>'
        '<text x="30" y="110" font-size="14" fill="#E6F1FC">mention légale</text>'
        "</svg>"
    )

    assert "contraste_insuffisant" in set(_diagnostics(svg))


def test_texte_trop_petit_signale() -> None:
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="400" height="200" '
        'viewBox="0 0 400 200"><rect width="400" height="200" fill="white"/>'
        '<text x="20" y="100" font-size="9" fill="black">minuscule</text></svg>'
    )

    assert "texte_trop_petit" in set(_diagnostics(svg))


def test_image_uniforme_signalee() -> None:
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="300" height="200" '
        'viewBox="0 0 300 200"><rect width="300" height="200" fill="#123456"/></svg>'
    )

    codes = set(_diagnostics(svg))

    assert "image_vide" in codes
    assert "aucun_texte" in codes


def test_fond_transparent_signale() -> None:
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="300" height="200" '
        'viewBox="0 0 300 200"><circle cx="150" cy="100" r="60" fill="#0070D8"/></svg>'
    )

    assert "fond_transparent" in set(_diagnostics(svg))


def test_sans_png_le_controle_reste_utilisable() -> None:
    """Le contrôle des textes ne dépend pas du rendu : il marche sur le SVG seul."""
    constats = diagnostiquer(SVG_FAUTIF, largeur=200, hauteur=100)

    assert any(constat.code == "texte_hors_cadre" for constat in constats)


# --- 2. Le tool ne dépose rien ------------------------------------------------


def test_verifier_image_svg_ne_depose_rien(
    service: DocumentService, session: Session
) -> None:
    sortie = _outils(service)["verifier_image_svg"].invoke({"svg": SVG_FAUTIF})

    assert sortie["ok"] is True
    assert sortie["pret_a_deposer"] is False
    assert any(diag["niveau"] == "bloquant" for diag in sortie["diagnostics"])
    assert session.scalar(select(func.count()).select_from(Document)) == 0


def test_verifier_image_svg_accepte_un_svg_propre(service: DocumentService) -> None:
    sortie = _outils(service)["verifier_image_svg"].invoke({"svg": SVG_PROPRE})

    assert sortie["ok"] is True
    assert sortie["diagnostics"] == []
    assert sortie["pret_a_deposer"] is True


# --- 3. Périmètre des agents --------------------------------------------------


def test_les_six_agents_portent_le_controle_de_design() -> None:
    from app.agents.catalogue import AGENT_RUNTIME

    for definition in AGENT_RUNTIME:
        noms = set(definition.tools)
        assert "verifier_image_svg" in noms, definition.agent_id
        assert "composer_image" not in noms, definition.agent_id
