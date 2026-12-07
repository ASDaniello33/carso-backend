"""Bandeau de chiffres clés et lisibilité du classeur.

Trois règles mesurées ici, nées des captures d'un livrable réel :

1. **Aucune carte KPI** — le rendu PPTX ne pose plus de rectangle de fond
   derrière chaque chiffre, et dix chiffres se répartissent en deux rangées
   disjointes au lieu d'une rangée écrasée ;
2. **Aucun ``######``** — la largeur d'une colonne du classeur couvre la valeur
   *affichée* (format devise compris), pas le nombre saisi ;
3. **Tableau bordé** — chaque cellule du tableau porte une grille complète.

Le HTML de l'agent peut écrire dix chiffres dans une seule ``<tr>`` : un
document A4 ou Word ne sait pas la replier, ``preparer`` la découpe donc en
rangées de cinq.
"""

from __future__ import annotations

from pathlib import Path

from bs4 import BeautifulSoup
from openpyxl import load_workbook
from pptx import Presentation
from pptx.util import Emu

from app.documents.professionnel.html_builder import preparer
from app.documents.professionnel.pptx_renderer import rendre_pptx
from app.documents.professionnel.presentation import Bloc, Diapositive
from app.documents.professionnel.themes import get_theme
from app.documents.professionnel.xlsx_renderer import rendre_xlsx

KPI = [(f"{valeur} %", f"Libellé {valeur}") for valeur in range(1, 11)]


def _cellules() -> str:
    return "".join(
        f'<td><span class="kpi-value">{valeur}</span>'
        f'<span class="kpi-label">{label}</span></td>'
        for valeur, label in KPI
    )


HTML_KPI = f'<h1>Marché</h1><table class="kpi"><tr>{_cellules()}</tr></table>'

HTML_CLASSEUR = """
<h1>Détail des lignes de coûts</h1>
<table class="data">
  <thead><tr><th>N°</th><th>Désignation</th><th class="num">Quantité</th>
    <th class="num">Coût unitaire</th><th class="num">Coût total</th></tr></thead>
  <tbody>
    <tr><td>A1</td><td>Coordination</td><td class="num" data-format="entier">12</td>
      <td class="num" data-format="devise:MGA">2 500 000</td>
      <td class="num" data-formule="=C3*D3" data-format="devise:MGA">30 000 000</td></tr>
  </tbody>
</table>
"""


def test_rangee_kpi_decoupee_en_deux() -> None:
    soup = BeautifulSoup(preparer(HTML_KPI).corps, "html.parser")
    rangees = soup.find_all("tr")
    assert [len(tr.find_all(["td", "th"])) for tr in rangees] == [5, 5]


def test_pptx_sans_carte_et_sans_chevauchement(tmp_path: Path) -> None:
    chemin = rendre_pptx(
        (Diapositive(titre="Marché", blocs=(Bloc("kpi", kpis=tuple(KPI)),)),),
        tmp_path / "deck.pptx",
        titre="Contrôle",
    )
    slide = Presentation(str(chemin)).slides[0]
    doux = get_theme("corporate").soft.lstrip("#").upper()
    for forme in slide.shapes:
        try:
            couleur = str(forme.fill.fore_color.rgb).upper()
        except Exception:
            continue
        assert not (couleur == doux and forme.width > Emu(457_200))
    zones = [
        (f.left, f.top, f.left + f.width, f.top + f.height)
        for f in slide.shapes
        if f.has_text_frame and f.text_frame.text.strip() and "%" in f.text_frame.text
    ]
    assert len(zones) == 10
    for index, a in enumerate(zones):
        for b in zones[index + 1:]:
            assert not (a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3])


def test_largeur_couvre_la_valeur_affichee(tmp_path: Path) -> None:
    chemin = rendre_xlsx(HTML_CLASSEUR, tmp_path / "classeur.xlsx", titre="Contrôle")
    feuille = load_workbook(chemin).worksheets[0]
    # 2 500 000 s'affiche « 2,500,000.00 MGA » : 17 caractères.
    assert feuille.column_dimensions["D"].width >= len("2,500,000.00 MGA")
    assert feuille.column_dimensions["E"].width >= len("30,000,000.00 MGA")


def test_chaque_cellule_est_bordee(tmp_path: Path) -> None:
    chemin = rendre_xlsx(HTML_CLASSEUR, tmp_path / "classeur.xlsx", titre="Contrôle")
    feuille = load_workbook(chemin).worksheets[0]
    for row in feuille.iter_rows(min_row=2, max_row=feuille.max_row, max_col=5):
        for cellule in row:
            bords = cellule.border
            assert all(
                cote is not None and cote.style
                for cote in (bords.left, bords.right, bords.top, bords.bottom)
            ), cellule.coordinate
