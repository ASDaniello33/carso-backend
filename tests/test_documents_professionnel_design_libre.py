"""Design libre de ``generer_document_professionnel`` (CSS, images, modèle image).

Vérifie les quatre formats réellement produits :

- PDF : CSS complet via Chromium (``<style>``, variables, @page) ;
- DOCX : traduction en objets Word natifs (alignement, taille, couleur, police,
  marges, fond de page et de couverture, image de fond, tableaux, runs) ;
- PPTX : variables de thème + style de chaque diapositive (fond, couleur,
  image, police) ;
- XLSX : cellules stylées par attributs ou CSS, couleurs hex, polices, images
  (feuille « Illustrations » ou cellule visée) ;
- IMAGES : URL téléchargée, stockage (``data-image``, ``image:id``, CSS
  ``url(image:id)``), HTML en image (``data-image-html``), chemins disque
  refusés ;
- MODÈLE IMAGE : analyse déterministe d'une image (palette, bandeau, CSS) et
  ``modele_image_id`` qui applique ce design avant le CSS de l'agent.
"""

from __future__ import annotations

import base64
import io
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from docx import Document as LireDocx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt
from openpyxl import load_workbook
from PIL import Image as PILImage
from pptx import Presentation
from pypdf import PdfReader
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.application.dto import DocumentUploadInput
from app.application.perimetre import Perimetre
from app.application.services import DocumentService
from app.documents.professionnel import rendre_professionnel
from app.documents.professionnel.css_agent import sans_regles_page
from app.documents.professionnel.html_builder import construire_html, preparer
from app.documents.professionnel.modele_image import analyser_design_image
from app.documents.professionnel.pdf_renderer import navigateur_disponible
from app.documents.professionnel.verification import verifier
from app.documents.storage import LocalDocumentStorage
from app.domain.base import Base
from app.domain.organization import Organisation
from app.tools.documents import build_document_tools
from app.tools.permissions import AgentIdentity, PermissionPolicy

IDENTITE = AgentIdentity(agent_id="agent_generateur_offre")
POLICY = PermissionPolicy(
    allowed_capabilities=frozenset({"document_read", "document_propose"})
)
NAVIGATEUR_DISPONIBLE, RAISON = navigateur_disponible()
sans_navigateur = pytest.mark.skipif(
    not NAVIGATEUR_DISPONIBLE, reason=f"aucun navigateur Chromium : {RAISON}"
)


# --------------------------------------------------------------------------- fixtures
@pytest.fixture
def session() -> Iterator[Session]:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    with factory() as active:
        yield active
    engine.dispose()


@pytest.fixture
def storage(tmp_path: Path) -> LocalDocumentStorage:
    return LocalDocumentStorage(tmp_path / "carso", max_bytes=8 * 1024 * 1024)


@pytest.fixture
def service(session: Session, storage: LocalDocumentStorage) -> DocumentService:
    return DocumentService(
        session,
        storage=storage,
        actor_id="test",
        perimetre=Perimetre(role="administrateur", utilisateur_id=uuid4(), est_complet=True),
    )


@pytest.fixture
def organisation(session: Session) -> Organisation:
    entite = Organisation(nom="Client Essai")
    session.add(entite)
    session.flush()
    return entite


@pytest.fixture
def outils(service: DocumentService) -> dict[str, Any]:
    return {
        outil.name: outil
        for outil in build_document_tools(
            identite=IDENTITE, policy=POLICY, service_factory=lambda: service
        )
    }


def _png(
    largeur: int = 120,
    hauteur: int = 80,
    couleur: tuple[int, int, int] = (30, 80, 160),
) -> bytes:
    image = PILImage.new("RGB", (largeur, hauteur), couleur)
    tampon = io.BytesIO()
    image.save(tampon, format="PNG")
    return tampon.getvalue()


def _image_modele() -> bytes:
    """Affiche synthétique : fond marine, bandeau or en haut, texte clair."""
    image = PILImage.new("RGB", (240, 360), (16, 32, 64))
    for x in range(240):
        for y in range(0, 100):
            image.putpixel((x, y), (212, 175, 55))
    for x in range(24, 190):
        for y in range(130, 150):
            image.putpixel((x, y), (245, 245, 245))
    tampon = io.BytesIO()
    image.save(tampon, format="PNG")
    return tampon.getvalue()


def _deposer(service: DocumentService, nom: str, octets: bytes) -> Any:
    return service.enregistrer_document(
        DocumentUploadInput(
            type_document="autre", nom=nom, stream=io.BytesIO(octets), created_by="test"
        )
    )


def _medias_docx(octets: bytes) -> list[str]:
    with zipfile.ZipFile(io.BytesIO(octets)) as archive:
        return [n for n in archive.namelist() if n.startswith("word/media/")]


def _xml_docx(octets: bytes, membre: str = "word/document.xml") -> str:
    with zipfile.ZipFile(io.BytesIO(octets)) as archive:
        return archive.read(membre).decode("utf-8")


def _payload(contenu: str, **extra: Any) -> dict[str, Any]:
    return {
        "action": "generer",
        "contenu_html": contenu,
        "titre": "Étude design",
        "type_document": "rapport",
        **extra,
    }


# --------------------------------------------------------------------------- thème & sécurité
def test_variables_css_personnalisent_le_theme_pour_tous_les_formats() -> None:
    css = (
        ":root { --primary: #8b0000; --accent: #ff8800; --soft: #fff3e0;"
        " --callout: #fff8e1; --fond: #fdf6e3; --texte: #222222;"
        " --police-titres: Poppins; --police-texte: Georgia; }"
    )
    contenu = (
        f"<style>{css}</style><section class='cover'><h1 class='cover-title'>Titre</h1></section>"
        "<h1>1. Partie</h1><p>Texte de démonstration.</p>"
        "<table class='data'><thead><tr><th>A</th></tr></thead>"
        "<tbody><tr><td>1</td></tr></tbody></table>"
    )
    docx = rendre_professionnel(contenu, "Étude", format="docx")
    document = LireDocx(io.BytesIO(docx.octets))
    assert document.styles["Heading 1"].font.color.rgb is not None
    assert str(document.styles["Heading 1"].font.color.rgb) == "8B0000"
    assert str(document.styles["Normal"].font.color.rgb) == "222222"
    assert document.styles["Normal"].font.name == "Georgia"
    assert document.styles["Heading 1"].font.name == "Poppins"

    pptx = rendre_professionnel(
        "<style>"
        + css
        + "</style><section class='cover'><h1 class='cover-title'>Titre</h1></section>"
        "<section class='slide'><h1>Partie</h1><p class='lead'>Message.</p></section>",
        "Étude",
        format="pptx",
    )
    prs = Presentation(io.BytesIO(pptx.octets))
    assert len(prs.slides) == 2
    xml_slide = prs.slides[0].shapes._spTree.xml
    assert "Poppins" in xml_slide or "poppins" in xml_slide.lower()

    xlsx = rendre_professionnel(
        contenu, "Étude", format="xlsx"
    )
    wb = load_workbook(io.BytesIO(xlsx.octets))
    feuille = wb[wb.sheetnames[0]]
    assert feuille["A1"].font.name == "Poppins"
    assert str(feuille["A1"].font.color.rgb).endswith("8B0000")
    assert str(feuille["A3"].font.color.rgb).endswith("222222")


@sans_navigateur
def test_pdf_rend_le_css_libre_et_les_variables() -> None:
    contenu = """
    <style>
      @page { margin: 12mm 14mm; }
      :root { --primary: #0f5132; --accent: #d63384; --fond: #fffaf0;
              --police-titres: Georgia; --police-texte: Verdana; }
      .hero { background: #123456; color: #ffffff; padding: 18pt;
              text-align: justify; font-family: Georgia; border-radius: 8pt; }
      h1 { color: #d63384; text-align: right; letter-spacing: 1px; }
      p.center { text-align: center; font-size: 10pt; }
    </style>
    <section class="cover" style="background:#0b132b; color:#f8f9fa">
      <h1 class="cover-title">Rapport annuel</h1>
    </section>
    <nav class="toc" data-niveaux="3"><h2>Sommaire</h2></nav>
    <div class="hero">Un encart libre.</div>
    <h1 id="partie">1. Résultats</h1>
    <p class="center">Texte centré en 10pt.</p>
    <h3>Détail fin</h3>
    """
    rendu = rendre_professionnel(contenu, "Rapport annuel", format="pdf")
    assert rendu.octets[:5] == b"%PDF-"
    assert rendu.pages is not None and rendu.pages >= 1
    assert rendu.avertissements == ()


def test_css_dangereux_est_nettoye_avant_injection() -> None:
    doc = preparer(
        "<style>@import url(https://evil.test/a.css); "
        "p { background-image: url(file:///C:/secret.png); "
        "width: expression(alert(1)); }</style><h1>T</h1><p>X</p>"
    )
    assert "@import" not in doc.css_agent
    assert "expression(" not in doc.css_agent
    html = construire_html(doc.corps, css_agent=doc.css_agent)
    assert "@import" not in html
    assert "expression(" not in html
    constats = verifier(
        "<style>@import url(https://x.test);</style><h1>T</h1>", format="pdf"
    )
    assert any("CSS" in c for c in constats)


# --------------------------------------------------------------------------- DOCX
def test_docx_applique_le_css_natif() -> None:
    contenu = """
    <style>
      @page { margin: 12mm 15mm 14mm 16mm; }
      :root { --fond: #fdf6e3; --police-titres: Poppins; --police-texte: Georgia; }
      .cover { background-color: #005577; }
      .cover-title { color: #ffcc00; font-family: Poppins; font-size: 40pt; }
      h1 { color: #8b0000; font-family: Poppins; text-align: right; }
      p.center { text-align: center; font-family: Georgia; font-size: 12pt;
                 color: #123456; margin-left: 20pt; background-color: #eeeeee; }
      .callout { background-color: #fff0f0; border-left-color: #cc0000; }
    </style>
    <section class="cover">
      <div class="cover-label">Étude</div>
      <h1 class="cover-title">Titre de couverture</h1>
      <div class="cover-meta">Octobre 2026</div>
    </section>
    <nav class="toc" data-niveaux="3"><h2>Sommaire</h2></nav>
    <h1>1. Analyse</h1>
    <p class="center">Ce paragraphe est centré, en Georgia 12 pt et fond gris.</p>
    <div class="callout">Encadré personnalisé.</div>
    <table class="data">
      <thead><tr><th>Poste</th><th class="num">Montant</th></tr></thead>
      <tbody><tr><td>Formation</td><td class="num">4 800 €</td></tr></tbody>
    </table>
    """
    rendu = rendre_professionnel(contenu, "Étude", format="docx")
    document = LireDocx(io.BytesIO(rendu.octets))

    section = document.sections[0]
    assert round(section.top_margin.mm) == 12
    assert round(section.left_margin.mm) == 16
    assert round(section.right_margin.mm) == 15
    assert "fdf6e3" in _xml_docx(rendu.octets, "word/document.xml").lower()
    assert document.styles["Normal"].font.name == "Georgia"
    assert document.styles["Heading 1"].font.name == "Poppins"

    # Couverture : couleur de fond CSS et titre or en Poppins 40 pt.
    table_cover = document.tables[0]
    assert "005577" in table_cover._tbl.xml.lower()
    cover_xml = table_cover._tbl.xml
    assert "FFCC00" in cover_xml
    assert "Poppins" in cover_xml
    # 40 pt = 800 demi-points en OOXML.
    assert 'w:sz w:val="80"' in cover_xml

    # Paragraphe centré, taille, couleur, police, retrait et fond.
    para = next(p for p in document.paragraphs if "centré" in p.text)
    assert para.alignment == WD_ALIGN_PARAGRAPH.CENTER
    assert para.runs[0].font.name == "Georgia"
    assert para.runs[0].font.size == Pt(12)
    assert str(para.runs[0].font.color.rgb) == "123456"
    assert para.paragraph_format.left_indent == Pt(20)
    assert "EEEEEE" in para._p.xml.upper()

    # Titre droit et rouge.
    titre = next(p for p in document.paragraphs if p.text == "1. Analyse")
    assert titre.alignment == WD_ALIGN_PARAGRAPH.RIGHT
    assert str(titre.runs[0].font.color.rgb) == "8B0000"

    # Encadré : fond CSS appliqué à la cellule.
    callout = next(t for t in document.tables if "Encadré personnalisé" in t._tbl.xml)
    assert "fff0f0" in callout._tbl.xml.lower()


def test_docx_image_de_fond_couverture_et_page_ancrees() -> None:
    data_uri = "data:image/png;base64," + base64.b64encode(_png()).decode("ascii")
    contenu = f"""
    <style>
      body {{ background-image: url({data_uri}); background-color: #f5f5f5; }}
      .cover {{ background-image: url({data_uri}); background-color: #101820; }}
    </style>
    <section class="cover"><h1 class="cover-title">Couverture</h1></section>
    <h1>1. Partie</h1><p>Texte.</p>
    """
    rendu = rendre_professionnel(contenu, "Étude", format="docx")
    xml = _xml_docx(rendu.octets)
    assert xml.count("wp:anchor") >= 2
    assert xml.count('behindDoc="1"') >= 2
    assert len(_medias_docx(rendu.octets)) >= 1
    assert "F5F5F5" in xml.upper()


# --------------------------------------------------------------------------- PPTX
def test_pptx_style_par_diapositive_et_variables() -> None:
    data_uri = "data:image/png;base64," + base64.b64encode(_png()).decode("ascii")
    deck = f"""
    <style>
      :root {{ --primary: #7c2d12; --accent: #f59e0b; --police-titres: Poppins;
              --police-texte: Georgia; }}
    </style>
    <section class="cover" style="background-color:#112233; color:#ffcc00;
             background-image:url({data_uri})">
      <h1 class="cover-title">Couverture</h1>
      <p class="cover-subtitle">Sous-titre</p>
    </section>
    <section class="slide" style="background-color:#f0f0f0; color:#222222;
             font-family:Georgia">
      <h1>Diapositive claire</h1>
      <p class="lead">Un message clé.</p>
      <ul><li>Point un.</li><li>Point deux.</li></ul>
    </section>
    <section class="slide" style="background-color:#0b132b; color:#f8f9fa">
      <h1>Diapositive sombre</h1>
      <div class="callout">Encadré.</div>
    </section>
    """
    rendu = rendre_professionnel(deck, "Deck", format="pptx")
    prs = Presentation(io.BytesIO(rendu.octets))
    assert len(prs.slides) == 3
    cover_xml = prs.slides[0].shapes._spTree.xml
    assert "112233" in cover_xml.upper()
    assert "FFCC00" in cover_xml.upper()
    assert "Poppins" in cover_xml
    # Image de fond présente sur la couverture (picture shape) et posée
    # APRÈS le rectangle de couleur, sinon celui-ci la masque.
    shapes = list(prs.slides[0].shapes)
    assert any(shape.shape_type == 13 for shape in shapes)  # PICTURE
    fond_index = next(
        index
        for index, shape in enumerate(shapes)
        if shape.shape_type == 1
        and str(shape.fill.fore_color.rgb).upper() == "112233"
    )
    image_index = next(
        index for index, shape in enumerate(shapes) if shape.shape_type == 13
    )
    assert image_index > fond_index
    clair_xml = prs.slides[1].shapes._spTree.xml
    assert "F0F0F0" in clair_xml.upper()
    assert "Georgia" in clair_xml
    sombre_xml = prs.slides[2].shapes._spTree.xml
    assert "0B132B" in sombre_xml.upper()
    # La palette de base --primary reste utilisée pour les accents.
    assert "7C2D12" in prs.slides[1].shapes._spTree.xml.upper()


# --------------------------------------------------------------------------- XLSX
def test_xlsx_css_couleurs_hex_polices_et_images() -> None:
    data_uri = "data:image/png;base64," + base64.b64encode(_png()).decode("ascii")
    contenu = f"""
    <style>
      td.highlight {{ background-color: #ffeeaa; color: #aa0000;
                      font-family: Poppins; text-align: center; }}
    </style>
    <h1>Budget prévisionnel</h1>
    <table class="data">
      <thead><tr><th>Poste</th><th class="num">Montant</th></tr></thead>
      <tbody>
        <tr>
          <td class="highlight" style="font-weight:bold">Formation</td>
          <td class="num" data-couleur="#00aa00" data-fond="#eeeeee"
              data-police="Georgia" data-italique="1" data-souligne="1">4 800</td>
        </tr>
      </tbody>
    </table>
    <figure data-image-html data-width="320" data-height="120">
      <div style="background:#123456;color:#fff;padding:10px">HTML en image</div>
    </figure>
    <img src="{data_uri}" alt="Pastille">
    """
    rendu = rendre_professionnel(contenu, "Budget", format="xlsx")
    wb = load_workbook(io.BytesIO(rendu.octets))
    assert "Budget prévisionnel" in wb.sheetnames
    assert "Illustrations" in wb.sheetnames
    feuille = wb["Budget prévisionnel"]
    cellule = feuille["A3"]
    assert cellule.value == "Formation"
    assert cellule.font.bold is True
    assert cellule.font.name == "Poppins"
    assert str(cellule.font.color.rgb).endswith("AA0000")
    assert str(cellule.fill.start_color.rgb).endswith("FFEEAA")
    assert cellule.alignment.horizontal == "center"
    montant = feuille["B3"]
    assert montant.font.name == "Georgia"
    assert montant.font.italic is True
    assert montant.font.underline == "single"
    assert str(montant.font.color.rgb).endswith("00AA00")
    assert str(montant.fill.start_color.rgb).endswith("EEEEEE")
    assert montant.alignment.horizontal == "right"


def test_xlsx_image_vers_une_cellule_et_feuille_illustrations() -> None:
    contenu = (
        "<h1>Plan</h1>"
        "<table class='data'><thead><tr><th>Zone</th></tr></thead>"
        "<tbody><tr><td>A</td></tr></tbody></table>"
        "<figure data-image='plan' data-feuille='Plan' data-cellule='C5'></figure>"
        "<figure data-image='logo'></figure>"
    )
    # Rendu direct : images en data URI déjà embarquées par l'outil en usage réel.
    data_uri = "data:image/png;base64," + base64.b64encode(_png()).decode("ascii")
    contenu = contenu.replace(
        "<figure data-image='plan' data-feuille='Plan' data-cellule='C5'></figure>",
        f"<img src='{data_uri}' data-feuille='Plan' data-cellule='C5' alt='Plan'>",
    ).replace(
        "<figure data-image='logo'></figure>", f"<img src='{data_uri}' alt='Logo'>"
    )
    rendu = rendre_professionnel(contenu, "Classeur", format="xlsx")
    wb = load_workbook(io.BytesIO(rendu.octets))
    assert len(wb["Plan"]._images) == 1
    assert len(wb["Illustrations"]._images) == 1


# --------------------------------------------------------------------------- Modèle image
def test_analyse_image_modele_extrait_palette_et_css() -> None:
    analyse = analyser_design_image(_image_modele(), nom="affiche.png")
    palette = analyse["palette"]
    assert analyse["orientation"] == "portrait"
    assert palette["fond"] == "#102040"
    assert analyse["bandeau_haut"] is not None
    assert analyse["bandeau_haut"]["couleur"] == "#d4af37"
    assert palette["primary"].startswith("#")
    assert palette["primary"] != palette["fond"]
    assert "--primary:" in analyse["css_suggere"]
    assert any("polices" in a.lower() for a in analyse["avertissements"])


def test_outil_copie_le_design_d_une_image_modele(
    service: DocumentService, outils: dict[str, Any]
) -> None:
    modele = _deposer(service, "modele-affiche.png", _image_modele())
    sortie = outils["generer_document_professionnel"].invoke(
        _payload(
            "<h1>1. Rapport</h1><p>Texte réel.</p>",
            format="docx",
            modele_image_id=str(modele.id),
        )
    )
    assert sortie.get("ok") is True, sortie
    assert sortie["design_modele"]["palette"]["fond"] == "#102040"
    assert "--primary:" in sortie["design_modele"]["css_suggere"]
    document = service.obtenir(UUID(sortie["documents"]["principal"]))
    docx = LireDocx(io.BytesIO(service.storage.read(docx_path := document.storage_path)))
    del docx_path
    attendu = sortie["design_modele"]["palette"]["primary"].lstrip("#").upper()
    couleur_titre = str(docx.styles["Heading 1"].font.color.rgb)
    assert couleur_titre.upper().endswith(attendu)


def test_analyse_reference_accepte_une_image(
    service: DocumentService, outils: dict[str, Any]
) -> None:
    modele = _deposer(service, "modele.png", _image_modele())
    sortie = outils["analyze_document_reference"].invoke({"document_id": str(modele.id)})
    assert sortie.get("ok") is True, sortie
    assert sortie["format"] == "png"
    assert sortie["content_structure"]["type"] == "image"
    assert sortie["style_spec"]["palette"]["fond"] == "#102040"
    assert "--primary:" in sortie["style_spec"]["css_suggere"]


# --------------------------------------------------------------------------- Images & outil
def test_outil_embarque_images_url_stockage_et_html_en_image(
    service: DocumentService, outils: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from types import SimpleNamespace

    image = _deposer(service, "logo.png", _png())
    data_uri = "data:image/png;base64," + base64.b64encode(_png()).decode("ascii")

    def _faux_recuperer(url: str) -> Any:
        assert url == "https://exemple.test/photo.png"
        return SimpleNamespace(data_uri=data_uri)

    monkeypatch.setattr("app.documents.images_distantes.recuperer_image", _faux_recuperer)
    contenu = """
    <style>
      .hero { background-image: url(https://exemple.test/photo.png); }
      .bandeau { background-image: url(image:logo); }
    </style>
    <h1>1. Illustrations</h1>
    <div class="hero">Fond distant</div>
    <div class="bandeau">Fond stockage</div>
    <img src="image:logo" alt="Logo">
    <figure data-image="plan"></figure>
    <figure data-image-html data-width="320" data-height="120">
      <div style="display:flex;background:#123456;color:#fff;padding:10px">HTML en image</div>
      <figcaption>Schéma généré</figcaption>
    </figure>
    """
    sortie = outils["generer_document_professionnel"].invoke(
        _payload(
            contenu,
            format="docx",
            images=[
                {"id": "plan", "document_id": str(image.id)},
                {"id": "logo", "document_id": str(image.id)},
            ],
        )
    )
    assert sortie.get("ok") is True, sortie
    document = service.obtenir(UUID(sortie["documents"]["principal"]))
    octets = service.storage.read(document.storage_path)
    # Les images identiques sont dédupliquées par Word : au moins deux médias
    # (le logo et le PNG issu du HTML en image).
    assert len(_medias_docx(octets)) >= 2
    avertissements = " ".join(sortie.get("avertissements") or [])
    assert "refusée" not in avertissements.lower()
    assert "Image de fond CSS d'un bloc" in avertissements
    # Les images utilisées par CSS ou <img src="image:id"> ne sont pas des
    # images « sans ancre ».
    assert "sans ancre" not in avertissements
    # Le HTML de la figure n'est plus laissé à côté du PNG, ni son flex.
    xml = _xml_docx(octets)
    assert "HTML en image" not in xml
    assert "flex/grid" not in avertissements
    assert "Schéma généré" in xml


def test_outil_refuse_les_chemins_disque_et_signale(
    service: DocumentService, outils: dict[str, Any]
) -> None:
    sortie = outils["generer_document_professionnel"].invoke(
        _payload(
            "<h1>1. Rapport</h1><p>Texte.</p>"
            "<img src='file:///C:/Windows/win.ini' alt='secret'>",
            format="docx",
        )
    )
    assert sortie.get("ok") is True, sortie
    assert any("refusée" in a or "refusé" in a for a in sortie.get("avertissements") or [])
    document = service.obtenir(UUID(sortie["documents"]["principal"]))
    xml = _xml_docx(service.storage.read(document.storage_path))
    assert "win.ini" not in xml


def test_outil_xlsx_accepte_images_et_css(
    service: DocumentService, outils: dict[str, Any]
) -> None:
    image = _deposer(service, "photo.png", _png())
    contenu = (
        "<style>td.highlight { background-color: #ffeeaa; color: #aa0000; }</style>"
        "<h1>Budget</h1>"
        "<table class='data'><thead><tr><th>Poste</th><th class='num'>Montant</th></tr></thead>"
        "<tbody><tr><td class='highlight'>Formation</td>"
        "<td class='num'>4 800</td></tr></tbody></table>"
        "<figure data-image='plan'></figure>"
    )
    sortie = outils["generer_document_professionnel"].invoke(
        _payload(
            contenu,
            format="xlsx",
            images=[{"id": "plan", "document_id": str(image.id)}],
        )
    )
    assert sortie.get("ok") is True, sortie
    principal = service.obtenir(UUID(sortie["documents"]["principal"]))
    wb = load_workbook(io.BytesIO(service.storage.read(principal.storage_path)))
    assert "Illustrations" in wb.sheetnames
    assert len(wb["Illustrations"]._images) == 1
    assert str(wb["Budget"]["A3"].font.color.rgb).endswith("AA0000")


def test_outil_pptx_et_pdf_avec_css_et_image(
    service: DocumentService, outils: dict[str, Any]
) -> None:
    image = _deposer(service, "fond.png", _png())
    deck = (
        "<style>:root { --primary: #14532d; --police-titres: Poppins; }</style>"
        "<section class='cover' style='background-color:#052e16;color:#ffffff'>"
        "<h1 class='cover-title'>Couverture</h1></section>"
        "<section class='slide' style='background-color:#ecfdf5;color:#064e3b'>"
        "<h1>Diapositive</h1><p class='lead'>Message clé.</p></section>"
    )
    sortie = outils["generer_document_professionnel"].invoke(
        _payload(deck, format="pptx")
    )
    assert sortie.get("ok") is True, sortie
    principal = service.obtenir(UUID(sortie["documents"]["principal"]))
    prs = Presentation(io.BytesIO(service.storage.read(principal.storage_path)))
    assert len(prs.slides) == 2
    assert "052E16" in prs.slides[0].shapes._spTree.xml.upper()

    # PDF avec image du stockage en fond de section.
    if NAVIGATEUR_DISPONIBLE:
        pdf = outils["generer_document_professionnel"].invoke(
            _payload(
                "<style>.hero { background: #1e293b; color: #fff; padding: 16pt; }</style>"
                "<h1>1. Rapport</h1><div class='hero'>Encart.</div>"
                "<figure data-image='plan'></figure>",
                format="pdf",
                images=[{"id": "plan", "document_id": str(image.id)}],
            )
        )
        assert pdf.get("ok") is True, pdf
        assert pdf["format"] == "pdf"
        assert pdf["pages"] >= 1


# ------------------------------------------------------------------ Défauts de l'essai réel
def test_sans_regles_page_retire_les_blocs_page() -> None:
    css = (
        ".cover { color: red; }\n"
        "@page { margin: 12mm;\n"
        "  @top-center { content: 'x'; } }\n"
        "body { color: blue; }"
    )
    resultat = sans_regles_page(css)
    assert "@page" not in resultat
    assert "@top-center" not in resultat
    assert ".cover" in resultat and "body" in resultat


def test_figure_html_en_image_n_est_plus_dupliquee(
    service: DocumentService, outils: dict[str, Any]
) -> None:
    contenu = """
    <h1>1. Essai</h1>
    <figure data-image-html data-width="300" data-height="100">
      <div style="display:flex;gap:4px"><span>CONTENU-BRUT</span></div>
      <figcaption>Légende conservée</figcaption>
    </figure>
    """
    sortie = outils["generer_document_professionnel"].invoke(
        _payload(contenu, format="docx")
    )
    assert sortie.get("ok") is True, sortie
    principal = service.obtenir(UUID(sortie["documents"]["principal"]))
    xml = _xml_docx(service.storage.read(principal.storage_path))
    assert "CONTENU-BRUT" not in xml
    assert "display:flex" not in xml
    assert "Légende conservée" in xml
    assert not any(
        "flex/grid" in constat for constat in sortie.get("avertissements") or []
    )

    if NAVIGATEUR_DISPONIBLE:
        pdf = outils["generer_document_professionnel"].invoke(
            _payload(contenu, format="pdf")
        )
        assert pdf.get("ok") is True, pdf
        principal_pdf = service.obtenir(UUID(pdf["documents"]["principal"]))
        octets = service.storage.read(principal_pdf.storage_path)
        pages = PdfReader(io.BytesIO(octets)).pages
        texte = "".join(page.extract_text() or "" for page in pages)
        assert "CONTENU-BRUT" not in texte
        assert "Légende conservée" in texte


@sans_navigateur
def test_couverture_sans_page_blanche_et_meta_visible() -> None:
    contenu = """
    <style>@page { margin: 15mm 17mm; }</style>
    <section class="cover">
      <h1 class="cover-title">Titre de couverture</h1>
      <div class="cover-meta">META-BAS-COUVERTURE</div>
    </section>
    <div class="page-break"></div>
    <nav class="toc"><h2>Sommaire</h2></nav>
    <div class="page-break"></div>
    <h1>1. Partie</h1><p>Texte réel.</p>
    """
    doc = preparer(contenu)
    assert doc.corps.lstrip().startswith("<nav")
    rendu = rendre_professionnel(contenu, "Essai", format="pdf")
    pages = PdfReader(io.BytesIO(rendu.octets)).pages
    assert len(pages) == 3
    assert "META-BAS-COUVERTURE" in (pages[0].extract_text() or "")


def test_css_supplementaire_image_stockage_sans_faux_avertissement(
    service: DocumentService, outils: dict[str, Any]
) -> None:
    image = _deposer(service, "fond.png", _png())
    sortie = outils["generer_document_professionnel"].invoke(
        _payload(
            "<h1>1. Rapport</h1><p>Texte réel.</p>",
            format="docx",
            images=[{"id": "fond", "document_id": str(image.id)}],
            css_supplementaire="body { background-image: url(image:fond); }",
        )
    )
    assert sortie.get("ok") is True, sortie
    avertissements = " ".join(sortie.get("avertissements") or [])
    assert "sans ancre" not in avertissements
    assert "PAS conforme" not in sortie["message"]


@sans_navigateur
def test_outil_pdf_puis_docx_meme_nom_sans_conflit(
    service: DocumentService, outils: dict[str, Any], organisation: Organisation
) -> None:
    base = {
        "action": "generer",
        "contenu_html": "<h1>1. Rapport</h1><p>Texte réel.</p>",
        "titre": "Essai même nom",
        "nom_fichier": "essai_meme_nom",
        "type_document": "rapport",
        "ancre": "organisation",
        "entity_id": str(organisation.id),
        "propose_par": IDENTITE.agent_id,
    }
    premier = outils["generer_document_professionnel"].invoke(
        {**base, "format": "pdf"}
    )
    assert premier.get("ok") is True, premier
    second = outils["generer_document_professionnel"].invoke(
        {**base, "format": "docx"}
    )
    assert second.get("ok") is True, second
    assert second["nom"] == "essai_meme_nom.docx"
    assert second["version"] == premier["version"] + 1
    assert "PAS conforme" not in second["message"]
    jumeau = service.obtenir(UUID(second["documents"]["pdf"]))
    assert jumeau.version == second["version"]
    assert jumeau.nom == "essai_meme_nom.pdf"


def test_avertissement_non_bloquant_ne_rend_pas_le_message_non_conforme(
    service: DocumentService, outils: dict[str, Any]
) -> None:
    deck = (
        "<section class='cover'><h1 class='cover-title'>Titre</h1></section>"
        "<section class='slide'><h1>1. Partie</h1><p>Texte réel.</p></section>"
    )
    sortie = outils["generer_document_professionnel"].invoke(
        _payload(deck, format="pptx")
    )
    assert sortie.get("ok") is True, sortie
    assert any("notes" in a for a in sortie.get("avertissements") or [])
    assert "PAS conforme" not in sortie["message"]
    assert "erreurs listées dans 'validation'" not in sortie["message"]
    assert "avertissements" in sortie["message"]


def test_pptx_traduit_les_couleurs_css_des_encadres() -> None:
    css = (
        ":root { --accent: #C9A227; --callout: #FFF8E3; --soft: #EAF0F6; --texte: #12363F; }\n"
        ".callout { background: var(--callout); border-left: 4pt solid var(--accent); "
        "color: #3A2F0B; }\n"
        ".callout.success { background-color: var(--soft); "
        "border-left-color: var(--accent); color: var(--texte); }\n"
    )
    deck = (
        f"<style>{css}</style>"
        "<section class='cover'><h1 class='cover-title'>Titre</h1></section>"
        "<section class='slide'><h1>1. Test</h1><p>Texte.</p>"
        "<div class='callout success'>Encadré réussi.</div></section>"
    )
    rendu = rendre_professionnel(deck, "Essai", format="pptx")
    prs = Presentation(io.BytesIO(rendu.octets))
    xml = prs.slides[1].shapes._spTree.xml.upper()
    assert "EAF0F6" in xml
    assert "C9A227" in xml
    assert "12363F" in xml
    assert "ECFDF5" not in xml
    assert "059669" not in xml

    # css_supplementaire garde la priorité, comme en PDF/DOCX.
    rendu2 = rendre_professionnel(
        "<section class='cover'><h1 class='cover-title'>Titre</h1></section>"
        "<section class='slide'><h1>1. Test</h1><p>Texte.</p>"
        "<div class='callout success'>Encadré réussi.</div></section>",
        "Essai",
        format="pptx",
        css_supplementaire=(
            ".callout.success { background-color: #F0F0FF; "
            "border-left-color: #112233; color: #223344; }"
        ),
    )
    prs2 = Presentation(io.BytesIO(rendu2.octets))
    xml2 = prs2.slides[1].shapes._spTree.xml.upper()
    assert "F0F0FF" in xml2
    assert "112233" in xml2
    assert "223344" in xml2


def test_couverture_image_personnalisee_plein_cadre_et_sans_ornement() -> None:
    contenu = (
        "<style>.cover { background-image: url(data:image/png;base64,AAAA); }"
        " .cover::after { display: block; }</style>"
        "<section class='cover'><h1 class='cover-title'>Titre</h1></section>"
    )
    doc = preparer(contenu)
    html = construire_html(doc.couverture or "", couverture=True, css_agent=doc.css_agent)
    assert "background-size: cover" in html
    assert "background-repeat: no-repeat" in html
    assert ".cover::after{display:none}" in html
    premier = html.index(".cover::after{display:none}")
    assert html.find(".cover::after", premier + 1) > premier

    defaut = construire_html(doc.couverture or "", couverture=True)
    assert ".cover::after{display:none}" not in defaut


def test_bg_image_html_et_alias_posent_un_fond_de_section() -> None:
    """``data-bg-image-html`` (alias ``bg-image-html``) rend un décor PNG de fond."""
    from app.tools.documents.redaction import _inliner_images_document

    deck = (
        "<section class='cover'>"
        "<div data-bg-image-html width='240' height='150' "
        "style='background:#123456'>"
        "<div style='height:150px;border:8px solid #ffcc00;box-sizing:border-box'>"
        "</div></div><h1 class='cover-title'>Titre</h1></section>"
        "<section class='slide'>"
        "<div bg-image-html data-width='240' data-height='150' "
        "style='background:#f0f0f0'></div><h1>Suite</h1></section>"
    )
    avertissements: list[str] = []
    corps = _inliner_images_document(None, deck, None, avertissements)
    assert avertissements == []
    assert corps.count("background-image:url('data:image/png;base64,") == 2
    assert "data-bg-image-html" not in corps
    assert "bg-image-html" not in corps

    prs = Presentation(
        io.BytesIO(rendre_professionnel(corps, "Fond", format="pptx").octets)
    )
    for slide in prs.slides:
        assert any(shape.shape_type == 13 for shape in slide.shapes)  # PICTURE

    # Hors section cover/slide : l'élément est ignoré et signalé.
    alertes: list[str] = []
    hors = _inliner_images_document(
        None,
        "<div data-bg-image-html width='240' height='150'>x</div>",
        None,
        alertes,
    )
    assert alertes and "data-bg-image-html" in alertes[0]
    assert "data-bg-image-html" not in hors

    # DOCX : la couverture reçoit l'image de fond.
    cover = _inliner_images_document(
        None,
        "<section class='cover'>"
        "<div data-bg-image-html width='240' height='150' "
        "style='background:#123456'></div>"
        "<h1 class='cover-title'>Titre</h1></section>",
        None,
        [],
    )
    docx = rendre_professionnel(cover, "Fond", format="docx")
    assert len(_medias_docx(docx.octets)) >= 1


def test_pptx_conteneurs_div_transitions_et_animations() -> None:
    from app.core.errors import ValidationError

    deck = (
        "<section class='cover'><h1 class='cover-title'>Titre</h1></section>"
        "<section class='slide' data-transition='fade' data-transition-speed='fast' "
        "data-animation='rise' data-animation-trigger='auto' "
        "data-animation-duration='400' data-animation-delay='50' "
        "data-animation-stagger='100'>"
        "<h1>Diapositive animée</h1>"
        "<div style='background-color:#EEF4FF;border-left:4px solid #2255AA;"
        "color:#112233'>Boîte div stylée.</div>"
        "<div class='carte'><p>Paragraphe dans un div simple.</p></div>"
        "</section>"
    )
    prs = Presentation(
        io.BytesIO(rendre_professionnel(deck, "Anim", format="pptx").octets)
    )
    slide = prs.slides[1]
    xml = slide.shapes._spTree.xml
    assert "EEF4FF" in xml.upper()
    assert "2255AA" in xml.upper()
    assert "112233" in xml.upper()
    assert "Boîte div stylée." in xml
    assert "Paragraphe dans un div simple." in xml
    slide_xml = slide._element.xml
    assert "<p:transition" in slide_xml
    assert 'spd="fast"' in slide_xml
    assert "<p:timing" in slide_xml
    assert "animEffect" in slide_xml or "<p:anim" in slide_xml
    assert "afterEffect" in slide_xml

    with pytest.raises(ValidationError, match="Animation PowerPoint inconnue"):
        rendre_professionnel(
            "<section class='cover'><h1>Titre</h1></section>"
            "<section class='slide' data-animation='tourne'>"
            "<h1>Texte</h1><p>Contenu.</p></section>",
            "Anim",
            format="pptx",
        )
    with pytest.raises(ValidationError, match="Transition PowerPoint inconnue"):
        rendre_professionnel(
            "<section class='cover'><h1>Titre</h1></section>"
            "<section class='slide' data-transition='morph'>"
            "<h1>Texte</h1><p>Contenu.</p></section>",
            "Anim",
            format="pptx",
        )


def test_professionnel_accepte_illustrations_ancrees(
    service: DocumentService, outils: dict[str, Any]
) -> None:
    contenu = (
        "<section class='cover'><h1 class='cover-title'>Rapport</h1></section>"
        "<section class='slide'><h1>Démarche</h1>"
        '<figure data-illustration="dem"></figure></section>'
    )
    sortie = outils["generer_document_professionnel"].invoke(
        _payload(
            contenu,
            format="docx",
            illustrations=[
                {
                    "id": "dem",
                    "type": "etapes",
                    "items": [{"titre": "A"}, {"titre": "B"}],
                    "legende": "Figure 1 – Démarche",
                }
            ],
        )
    )
    assert sortie.get("ok") is True, sortie
    assert sortie["illustrations"]["nombre"] == 1
    _nom, chemin = service.telecharger(UUID(sortie["document_id"]))
    assert len(_medias_docx(chemin.read_bytes())) >= 1


# ----------------------------------------------------------------- retours réels 19/12/2026
def _haut(slide: Any, extrait: str) -> int:
    """Position verticale (EMU) de la forme qui contient un texte donné."""
    for shape in sorted(slide.shapes, key=lambda s: (s.top, s.left)):
        if shape.has_text_frame and extrait.lower() in shape.text_frame.text.lower():
            return int(shape.top)
    raise AssertionError(f"texte introuvable dans la diapositive : {extrait}")


def test_pptx_empile_cartes_kpi_boite_et_bandeau_sans_bloc_unique() -> None:
    """Capture 1 : tout le contenu fusionnait dans un encadré collé en bas.

    Chaque bloc a désormais sa zone, empilé dans l'ordre du HTML (chiffres clés
    → boîte → bandeau), et une liste de polices CSS retient une police système
    (plus de « Police manquante » dans PowerPoint).
    """
    deck = (
        "<style>"
        ':root { --police-titres: "FreeSerif", Georgia, serif; '
        '--police-texte: "FreeSans", Arial, sans-serif; }'
        ".kpi { background: #f4f6ef; border: 1px solid #a4ac86; "
        "border-top: 4px solid #2d4a2b; }"
        ".boite { background: #f4f6ef; border: 1px solid #a4ac86; }"
        ".boite h2 { color: #2d4a2b; }"
        ".bandeau { background: #2d4a2b; color: #ffffff; }"
        "</style>"
        "<section class='cover'><h1 class='cover-title'>Synthèse</h1></section>"
        "<section class='slide'><h1>L'appel en bref</h1>"
        "<div class='kpi-ligne'>"
        "<div class='kpi'><span class='valeur'>4</span>"
        "<span class='libelle'>Lots indépendants</span></div>"
        "<div class='kpi'><span class='valeur'>62</span>"
        "<span class='libelle'>OP cibles</span></div>"
        "</div>"
        "<div class='boite'><h2>Qui, quoi, où</h2>"
        "<p>FAO Madagascar, Projet TEFIALA.</p></div>"
        "<div class='bandeau'>Clôture : 2 avril 2026.</div>"
        "</section>"
    )
    prs = Presentation(
        io.BytesIO(rendre_professionnel(deck, "Synthèse", format="pptx").octets)
    )
    toute_police = "".join(slide._element.xml for slide in prs.slides)
    assert "FreeSerif" not in toute_police and "FreeSans" not in toute_police
    assert "Georgia" in toute_police and "Arial" in toute_police
    slide = prs.slides[1]
    textes = " ".join(
        shape.text_frame.text for shape in slide.shapes if shape.has_text_frame
    ).lower()
    for attendu in ("lots indépendants", "op cibles", "qui, quoi, où", "2 avril 2026"):
        assert attendu in textes, attendu
    # Ordre vertical : chiffres clés → boîte → bandeau, chacun à sa hauteur,
    # au-dessus du pied de page et sans grand vide central.
    y_kpi = _haut(slide, "Lots indépendants")
    y_boite = _haut(slide, "Qui, quoi, où")
    y_bandeau = _haut(slide, "2 avril 2026")
    assert 2.0 * 914400 < y_kpi < y_boite < y_bandeau < 6.72 * 914400
    assert y_boite < 5.5 * 914400


def test_pptx_couverture_sur_image_sombre_prend_un_texte_blanc() -> None:
    """Sans ``color`` explicite sur une image de fond sombre, le titre de
    couverture était écrit en sombre sur sombre (invisible)."""
    tampon = io.BytesIO()
    PILImage.new("RGB", (16, 16), (45, 74, 43)).save(tampon, format="PNG")
    data_uri = "data:image/png;base64," + base64.b64encode(tampon.getvalue()).decode("ascii")
    deck = (
        f"<section class='cover' style=\"background-image:url({data_uri})\">"
        "<h1 class='cover-title'>Couverture sombre</h1></section>"
    )
    prs = Presentation(
        io.BytesIO(rendre_professionnel(deck, "Deck", format="pptx").octets)
    )
    couleurs = [
        str(run.font.color.rgb)
        for shape in prs.slides[0].shapes
        if shape.has_text_frame
        for paragraphe in shape.text_frame.paragraphs
        for run in paragraphe.runs
        if "Couverture sombre" in run.text
    ]
    assert couleurs == ["FFFFFF"]


def test_docx_couverture_image_sans_ombrage_et_ancre_derriere_texte() -> None:
    """Capture 2 : le fond de couverture était masqué par la cellule (ombrage)."""
    data_uri = "data:image/png;base64," + base64.b64encode(_png()).decode("ascii")
    contenu = (
        "<style>.cover { background-color: #2d4a2b; "
        f"background-image: url({data_uri}); color: #ffffff; }}</style>"
        "<section class='cover'><div class='cover-label'>Offre technique</div>"
        "<h1 class='cover-title'>Incubation des entreprises vertes</h1>"
        "<p class='cover-subtitle'>Lot 3</p></section>"
    )
    rendu = rendre_professionnel(contenu, "Offre", format="docx")
    doc = LireDocx(io.BytesIO(rendu.octets))
    xml_couverture = doc.tables[0]._tbl.xml
    assert 'behindDoc="1"' in xml_couverture
    assert "wp:anchor" in xml_couverture
    assert "w:shd" not in xml_couverture
    # L'ancre ignore la cellule : WPS la rognait aux marges de la cellule
    # (bande blanche en haut de couverture).
    assert 'layoutInCell="0"' in xml_couverture
    # Le libellé garde sa casse, comme dans l'aperçu PDF (plus de capitales).
    textes = [p.text for p in doc.tables[0].cell(0, 0).paragraphs]
    assert "Offre technique" in textes
    assert len(_medias_docx(rendu.octets)) >= 1


def test_docx_cartes_kpi_et_images_flottantes_ou_ancrees() -> None:
    """DOCX : cartes KPI natives, images ``float`` (carré) et ``absolute``
    (devant/derrière le texte), police système retenue dans une liste CSS,"""
    data_uri = "data:image/png;base64," + base64.b64encode(_png()).decode("ascii")
    contenu = (
        "<style>"
        'body { font-family: "FreeSerif", Georgia, serif; }'
        ".kpi-ligne { display: flex; }"
        ".flottante { float: left; width: 40mm; }"
        ".derriere { position: absolute; left: 10mm; top: 20mm; width: 60mm; z-index: -1; }"
        ".devant { position: fixed; right: 5mm; top: 30mm; width: 30mm; z-index: 5; }"
        "</style>"
        "<h1>1. Images</h1><p>Un texte.</p>"
        "<div class='kpi-ligne'>"
        "<div class='kpi'><span class='valeur'>20</span>"
        "<span class='libelle'>OP cibles</span></div>"
        "<div class='kpi'><span class='valeur'>45</span>"
        "<span class='libelle'>Incubés</span></div>"
        "</div>"
        f"<p><img class='flottante' src='{data_uri}' alt='flottante'></p>"
        f"<img class='derriere' src='{data_uri}' alt='derriere'>"
        f"<img class='devant' src='{data_uri}' alt='devant'>"
    )
    rendu = rendre_professionnel(contenu, "Images", format="docx")
    doc = LireDocx(io.BytesIO(rendu.octets))
    assert doc.styles["Normal"].font.name == "Georgia"
    xml = _xml_docx(rendu.octets)
    assert xml.count("<wp:anchor ") == 3
    assert 'behindDoc="1"' in xml and 'behindDoc="0"' in xml
    assert "wrapSquare" in xml
    kpi = [t for t in doc.tables if len(t.rows) == 1 and len(t.columns) == 2]
    assert kpi, [f"{len(t.rows)}x{len(t.columns)}" for t in doc.tables]
    cellules = kpi[0].rows[0].cells
    assert "20" in cellules[0].text and "OP cibles" in cellules[0].text
    assert "45" in cellules[1].text
    # Ce qui est traduit (cartes KPI, images float/absolute en DOCX) n'est plus signalé.
    assert not any(
        "flex/grid/absolute/float" in alerte for alerte in rendu.avertissements
    ), rendu.avertissements


def test_avertissement_mise_en_page_ignore_cartes_kpi_et_images_docx() -> None:
    from app.documents.professionnel.verification import verifier

    html = (
        "<style>.kpi-ligne { display: flex; gap: 10pt; }"
        " .photo { float: left; }</style>"
        "<h1>Titre</h1><div class='kpi-ligne'><div class='kpi'>4</div></div>"
        "<img class='photo' src='https://exemple.test/p.png' alt='p'>"
    )
    assert not any("flex/grid/absolute/float" in a for a in verifier(html, "docx"))
    assert any("flex/grid/absolute/float" in a for a in verifier(html, "pptx"))
    grille = (
        "<style>.grille { display: flex; }</style>"
        "<h1>T</h1><div class='grille'>x</div>"
    )
    assert any("flex/grid/absolute/float" in a for a in verifier(grille, "docx"))
