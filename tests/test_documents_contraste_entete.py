"""Contraste des en-têtes de tableau : un fond foncé impose un texte clair.

Vérifié dans les octets réels du DOCX (``word/document.xml``) : le run de
l'en-tête porte ``w:color`` clair, pas seulement un fond sombre.
"""

from __future__ import annotations

import io
import re
import zipfile

from app.documents.html_to_docx import html_string_to_docx_bytes
from app.documents.renderers import rendre
from app.documents.spec import DocumentSpec, Metadonnees, Tableau
from app.documents.styles import DocumentStyle, StyleTableau


def _document_xml(octets: bytes) -> str:
    return zipfile.ZipFile(io.BytesIO(octets)).read("word/document.xml").decode("utf-8")


def _lignes(xml: str) -> list[str]:
    return re.findall(r"<w:tr[ >].*?</w:tr>", xml, re.S)


def test_entete_fond_fonce_prend_un_texte_clair() -> None:
    spec = DocumentSpec(
        metadata=Metadonnees(titre="Contraste"),
        style=DocumentStyle(
            tableau=StyleTableau(entete_fond="#1A2332", entete_couleur="#111111")
        ),
        blocs=[Tableau(entete=["Nom", "Rôle"], lignes=[["Alaoui", "formateur"]])],
    )
    xml = _document_xml(rendre(spec, format="docx"))
    entete = _lignes(xml)[0]

    assert 'w:fill="1A2332"' in entete
    assert '<w:color w:val="FFFFFF"/>' in entete


def test_entete_html_fond_fonce_prend_un_texte_clair() -> None:
    html = (
        '<html><body><table>'
        '<tr><th style="background-color:#1a2332;color:#111111">Phase</th>'
        '<th style="background-color:#1a2332;color:#111111">Durée</th></tr>'
        '<tr><td>1</td><td>3 mois</td></tr>'
        '</table></body></html>'
    )
    xml = _document_xml(html_string_to_docx_bytes(html))
    entete = _lignes(xml)[0]

    assert 'w:fill="1a2332"' in entete or 'w:fill="1A2332"' in entete
    assert '<w:color w:val="FFFFFF"/>' in entete
