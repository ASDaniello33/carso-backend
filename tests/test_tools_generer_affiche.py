"""Tests — affiche rendue depuis HTML + CSS + SVG (``generer_affiche``).

Ce que ces tests verrouillent :

1. le PNG déposé correspond à la demande : **largeur** respectée, hauteur
   fournie ou déduite du contenu, `scale` appliqué ;
2. le **CSS est réellement rendu** (couleur de fond mesurée dans les pixels),
   y compris une **image réelle** en data URI et un SVG inline ;
3. ce qui n'a rien à faire dans une affiche est retiré et **signalé** :
   `<script>`, ressource distante neutralisée ;
4. une demande incomplète est refusée avec un message actionnable (`width`
   obligatoire, bornes) ;
5. les six agents exposés portent le tool, et `generer_image` /
   `composer_image` n'existent plus.
"""

from __future__ import annotations

import base64
import io
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from PIL import Image as PILImage
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.application.dto import DocumentUploadInput
from app.application.perimetre import Perimetre
from app.application.services import DocumentService
from app.documents.storage import LocalDocumentStorage
from app.domain.base import Base
from app.domain.organization import Organisation
from app.tools.documents import build_document_tools
from app.tools.permissions import AgentIdentity, PermissionPolicy

IDENTITE = AgentIdentity(agent_id="agent_generateur_offre")
POLICY = PermissionPolicy(
    allowed_capabilities=frozenset({"document_read", "document_propose"})
)
SANS_DEPOT = PermissionPolicy(allowed_capabilities=frozenset({"document_read"}))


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


@pytest.fixture
def organisation(session: Session) -> Organisation:
    entite = Organisation(nom="Client Formation")
    session.add(entite)
    session.flush()
    return entite


def _outils(
    service: DocumentService, *, policy: PermissionPolicy = POLICY
) -> dict[str, Any]:
    construits = build_document_tools(
        identite=IDENTITE, policy=policy, service_factory=lambda: service
    )
    return {outil.name: outil for outil in construits}


def _fichier_depose(service: DocumentService, sortie: dict[str, Any]) -> bytes:
    _nom, chemin = service.telecharger(UUID(str(sortie["document_id"])))
    return Path(chemin).read_bytes()


def _dimensions(octets: bytes) -> tuple[int, int]:
    with PILImage.open(io.BytesIO(octets)) as image:
        return image.size


def _pixel(octets: bytes, x: int, y: int) -> tuple[int, int, int]:
    with PILImage.open(io.BytesIO(octets)) as image:
        return image.convert("RGB").getpixel((x, y))


def _page(corps: str, *, style: str = "", fond: str = "#ffffff") -> str:
    """Page complète minimale : marges nulles, fond explicite."""
    return (
        "<!doctype html><html><head><meta charset=\"utf-8\"><style>"
        f"html,body{{margin:0;padding:0;background:{fond};"
        f"font-family:Arial,sans-serif;}}{style}"
        "</style></head><body>" + corps + "</body></html>"
    )


def _png_data_uri(couleur: tuple[int, int, int], taille: int = 40) -> str:
    tampon = io.BytesIO()
    PILImage.new("RGB", (taille, taille), couleur).save(tampon, format="PNG")
    return "data:image/png;base64," + base64.b64encode(tampon.getvalue()).decode("ascii")


def _image_deposee(
    service: DocumentService,
    couleur: tuple[int, int, int] = (220, 40, 40),
    taille: int = 40,
) -> Any:
    """Une image réellement déposée dans le stockage du compte."""
    tampon = io.BytesIO()
    PILImage.new("RGB", (taille, taille), couleur).save(tampon, format="PNG")
    return service.enregistrer_document(
        DocumentUploadInput(
            type_document="autre",
            nom="photo-salle.png",
            stream=io.BytesIO(tampon.getvalue()),
            created_by="test",
        )
    )


# --- 1. Dimensions demandées ---------------------------------------------------


def test_rendu_depose_le_png_aux_dimensions_demandees(service: DocumentService) -> None:
    sortie = _outils(service)["generer_affiche"].invoke(
        {
            "nom_fichier": "affiche.html",
            "width": 320,
            "height": 200,
            "html": _page("<h1>Affiche</h1>"),
        }
    )

    assert sortie["ok"] is True
    # L'extension annoncée (.html) est remplacée par le format réellement produit.
    assert sortie["nom"] == "affiche.png"
    assert sortie["format"] == "png"
    assert (sortie["largeur_px"], sortie["hauteur_px"]) == (320, 200)
    assert _dimensions(_fichier_depose(service, sortie)) == (320, 200)
    assert "afficher_image" in sortie["message"]
    assert sortie["avertissements"] == []


def test_hauteur_omise_suit_le_contenu(service: DocumentService) -> None:
    """Sans `height`, le cadre prend la hauteur du contenu au lieu de le rogner."""
    sortie = _outils(service)["generer_affiche"].invoke(
        {
            "nom_fichier": "longue",
            "width": 300,
            "html": _page('<div style="height:600px;background:#1e3a5f">Bloc</div>'),
        }
    )

    assert sortie["ok"] is True
    assert sortie["largeur_px"] == 300
    assert sortie["hauteur_px"] >= 500
    assert _dimensions(_fichier_depose(service, sortie)) == (
        sortie["largeur_px"],
        sortie["hauteur_px"],
    )


def test_scale_double_les_dimensions(service: DocumentService) -> None:
    sortie = _outils(service)["generer_affiche"].invoke(
        {
            "nom_fichier": "haute-densite",
            "width": 240,
            "height": 120,
            "scale": 2.0,
            "html": _page("<p>Net</p>"),
        }
    )

    assert sortie["ok"] is True
    assert (sortie["largeur_px"], sortie["hauteur_px"]) == (480, 240)


# --- 2. Le CSS et les images sont réellement rendus ----------------------------


def test_le_css_est_applique(service: DocumentService) -> None:
    """La couleur de fond vient du CSS : un rendu blanc signalerait un échec."""
    sortie = _outils(service)["generer_affiche"].invoke(
        {
            "nom_fichier": "fond",
            "width": 320,
            "height": 120,
            "html": _page("<div style='height:120px'>CARSO</div>", fond="#0b1f33"),
        }
    )

    # Coin bas-droit : loin du texte, donc la couleur de fond seule.
    rouge, vert, bleu = _pixel(_fichier_depose(service, sortie), 300, 110)
    assert (rouge, vert, bleu) == pytest.approx((11, 31, 51), abs=6)


def test_image_reelle_en_data_uri_est_rendue(service: DocumentService) -> None:
    """Une image réelle entre dans l'affiche par une data URI, sans réseau."""
    sortie = _outils(service)["generer_affiche"].invoke(
        {
            "nom_fichier": "photo",
            "width": 240,
            "height": 240,
            "html": _page(
                f'<img src="{_png_data_uri((220, 40, 40))}" '
                'style="display:block;width:80px;height:80px">'
            ),
        }
    )

    assert sortie["ok"] is True
    rouge, vert, bleu = _pixel(_fichier_depose(service, sortie), 5, 5)
    assert rouge > 180 and vert < 90 and bleu < 90


def test_image_du_stockage_est_embarquee_par_document_id(
    service: DocumentService,
) -> None:
    """L'image entre par référence : le modèle n'a jamais à recopier de base64."""
    document = _image_deposee(service)
    sortie = _outils(service)["generer_affiche"].invoke(
        {
            "nom_fichier": "affiche-photo",
            "width": 240,
            "height": 240,
            "html": _page(
                '<img data-image="photo" '
                'style="display:block;width:80px;height:80px;margin:0">'
            ),
            "images": [{"id": "photo", "document_id": str(document.id)}],
        }
    )

    assert sortie["ok"] is True, sortie
    assert sortie["images"] == 1
    assert sortie["avertissements"] == []
    rouge, vert, bleu = _pixel(_fichier_depose(service, sortie), 5, 5)
    assert rouge > 180 and vert < 90 and bleu < 90


def test_image_trop_grande_reduite_et_signalee(service: DocumentService) -> None:
    """Une photo de 2000 px est réduite avant embarquement, et le dit."""
    document = _image_deposee(service, taille=2000)
    sortie = _outils(service)["generer_affiche"].invoke(
        {
            "nom_fichier": "affiche-reduite",
            "width": 300,
            "height": 200,
            "html": _page(
                '<img data-image="photo" '
                'style="display:block;width:120px;height:120px;margin:0">'
            ),
            "images": [{"id": "photo", "document_id": str(document.id)}],
        }
    )

    assert sortie["ok"] is True, sortie
    assert any("réduite" in phrase for phrase in sortie["avertissements"])


def test_ancre_sans_declaration_d_image_refusee(service: DocumentService) -> None:
    sortie = _outils(service)["generer_affiche"].invoke(
        {
            "nom_fichier": "sans-declaration",
            "width": 240,
            "height": 120,
            "html": _page('<figure data-image="photo"></figure>'),
        }
    )

    assert sortie["ok"] is False
    assert "paramètre `images`" in sortie["error"]["message"]


def test_svg_inline_est_rendu(service: DocumentService) -> None:
    sortie = _outils(service)["generer_affiche"].invoke(
        {
            "nom_fichier": "schema",
            "width": 320,
            "height": 120,
            "html": _page(
                '<svg viewBox="0 0 200 120" width="200" height="120">'
                '<rect width="200" height="120" fill="#f2b705"/></svg>'
            ),
        }
    )

    assert sortie["ok"] is True
    rouge, vert, bleu = _pixel(_fichier_depose(service, sortie), 10, 10)
    assert rouge > 220 and vert > 150 and bleu < 60


# --- 3. Nettoyage, et ce qui est dit à l'agent ---------------------------------


def test_script_retire_et_signale(service: DocumentService) -> None:
    sortie = _outils(service)["generer_affiche"].invoke(
        {
            "nom_fichier": "script",
            "width": 320,
            "height": 100,
            "html": _page("<script>alert(1)</script><p>Texte</p>"),
        }
    )

    assert sortie["ok"] is True
    assert any("script" in phrase for phrase in sortie["avertissements"])


def test_ressource_distante_neutralisee_et_signalee(service: DocumentService) -> None:
    sortie = _outils(service)["generer_affiche"].invoke(
        {
            "nom_fichier": "distante",
            "width": 320,
            "height": 100,
            "html": _page('<img src="https://exemple.test/photo.png"><p>Texte</p>'),
        }
    )

    assert sortie["ok"] is True
    assert any("distante" in phrase for phrase in sortie["avertissements"])


# --- 4. Demandes incomplètes, refusées explicitement ---------------------------


def test_width_est_obligatoire(service: DocumentService) -> None:
    sortie = _outils(service)["generer_affiche"].invoke(
        {"nom_fichier": "sans-largeur", "html": _page("<p>Texte</p>")}
    )

    assert sortie["ok"] is False
    assert "width" in sortie["error"]["message"]


def test_width_hors_bornes_refusee(service: DocumentService) -> None:
    sortie = _outils(service)["generer_affiche"].invoke(
        {"nom_fichier": "minuscule", "width": 20, "html": _page("<p>Texte</p>")}
    )

    assert sortie["ok"] is False
    assert "width" in sortie["error"]["message"]


def test_html_sans_balise_refuse(service: DocumentService) -> None:
    sortie = _outils(service)["generer_affiche"].invoke(
        {"nom_fichier": "vide", "width": 300, "html": "un simple texte, pas une page"}
    )

    assert sortie["ok"] is False
    assert "balise" in sortie["error"]["message"]


# --- 5. Permissions et périmètre des agents -----------------------------------


def test_ancre_range_l_affiche_sous_l_objet(
    service: DocumentService, organisation: Organisation
) -> None:
    sortie = _outils(service)["generer_affiche"].invoke(
        {
            "nom_fichier": "couverture",
            "width": 320,
            "height": 100,
            "html": _page("<h1>Couverture</h1>"),
            "type_document": "justificatif",
            "ancre": "organisation",
            "entity_id": str(organisation.id),
        }
    )

    assert sortie["ok"] is True
    assert "non_classe" not in sortie
    document = service.obtenir(UUID(str(sortie["document_id"])))
    assert document.organisation_id == organisation.id


def test_depot_refuse_sans_capacite(service: DocumentService) -> None:
    outils = _outils(service, policy=SANS_DEPOT)

    sortie = outils["generer_affiche"].invoke(
        {"nom_fichier": "affiche", "width": 320, "html": _page("<p>Texte</p>")}
    )

    assert sortie["ok"] is False
    assert "document_propose" in sortie["error"]["message"]


def test_tous_les_agents_portent_l_affiche_et_plus_les_anciens_tools() -> None:
    from app.agents.agent_personnel import DEFINITION as PERSONNEL
    from app.agents.agent_rh import DEFINITION as RH
    from app.agents.agent_statistique import DEFINITION as STAT
    from app.agents.assistant_formateur import DEFINITION as ASSISTANT
    from app.agents.generaliste_readonly import DEFINITION as GENERALISTE
    from app.agents.generateur_offre import DEFINITION as GENERATEUR

    for definition in (GENERALISTE, GENERATEUR, RH, ASSISTANT, STAT, PERSONNEL):
        assert "generer_affiche" in definition.tools, definition.agent_id
        # Les anciennes voies ont disparu : plus deux outils pour le même geste.
        assert "generer_image" not in definition.tools, definition.agent_id
        assert "composer_image" not in definition.tools, definition.agent_id
        # Le dépôt d'une affiche est une proposition : la capacité doit suivre.
        assert "document_propose" in definition.capabilities, definition.agent_id


def test_chaque_agent_monte_les_tools_de_son_contrat(session: Session) -> None:
    """Déclarer un tool ne suffit pas : il doit être **monté** pour le modèle."""
    import importlib

    cas: tuple[tuple[str, str], ...] = (
        ("app.agents.generaliste_readonly", "build_generaliste"),
        ("app.agents.generateur_offre", "build_generateur"),
        ("app.agents.agent_rh", "build_rh"),
        ("app.agents.assistant_formateur", "build_assistant"),
        ("app.agents.agent_statistique", "build_statistique"),
        ("app.agents.agent_personnel", "build_agent_personnel"),
    )

    def fabrique() -> Session:
        return session

    for nom_module, nom_builder in cas:
        module = importlib.import_module(nom_module)
        agent = getattr(module, nom_builder)(session, session_factory=fabrique)
        montes = {outil.name for outil in agent.deep_tools()}
        manquants = sorted(set(module.DEFINITION.tools) - montes)
        assert manquants == [], (module.DEFINITION.agent_id, manquants)


def test_outil_d_affichage_declare_pour_tous_les_agents_ui() -> None:
    from app.agents.frontend_tools_catalogue import OUTILS_PAR_NOM, TOUS_LES_AGENTS_UI

    outil = OUTILS_PAR_NOM["afficher_image"]
    assert outil.agents == TOUS_LES_AGENTS_UI
