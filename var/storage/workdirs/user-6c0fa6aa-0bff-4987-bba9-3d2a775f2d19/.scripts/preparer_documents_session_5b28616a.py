from pathlib import Path
from docx import Document
from docx.shared import Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
import classeur
from fpdf import FPDF

# 1) Fiche technique (DOCX)
doc = Document()
doc.add_heading("Fiche technique de la session", level=0)
doc.add_paragraph("Session de formation - Accompagnement entrepreneurial des chercheurs (HI-LAB)")
paires = [
    ("Intitulé de la session", "Formation à l'entrepreneuriat scientifique"),
    ("Référence de session", "db96dbd1-0a3d-4723-9322-c6e97c5389cd"),
    ("Mission de rattachement", "MISSION-AMI-UNIPOD-2026-LHI-LAB"),
    ("Projet / programme", "AMI UNIPOD - HI-LAB"),
    ("Type de session", "Formation"),
    ("Dates", "Du 1er au 5 décembre 2026"),
    ("Lieu", "(à compléter)"),
    ("Responsable de session", "(à compléter)"),
    ("Formateur / animateur", "(à compléter)"),
    ("Participants attendus", "(à compléter)"),
    ("Nombre de participants prévus", "(à compléter)"),
    ("Activités programmées", "(à compléter)"),
    ("Résultats attendus", "(à compléter)"),
    ("Ressources nécessaires", "Salle, vidéoprojecteur, supports pédagogiques, feuilles de présence (à compléter)"),
]
t = doc.add_table(rows=0, cols=2)
t.style = 'Light Grid Accent 1'
for k, v in paires:
    row = t.add_row().cells
    row[0].text = k
    row[1].text = v
doc.save("fiche_technique_session.docx")

# 2) Fiche de présence (XLSX via classeur)
lignes = [
    ["Nom", "Prénom", "Présence", "Arrivée", "Départ", "Organisation d'origine"],
    ["Aina", "Daniello", "", "", "", "Organisation Internationale de la Francophonie"],
]
classeur.ecrire_classeur("fiche_presence_session.xlsx", "Presence", lignes, titre="Fiche de présence - 01/12/2026")

# 3) Checklist (PDF)
pdf = FPDF()
pdf.add_page()
pdf.set_font("Arial", "B", 16)
pdf.cell(0, 10, "Checklist de preparation de session", ln=True)
pdf.set_font("Arial", "", 11)
items = [
    "Programme verifie et coherent avec les objectifs",
    "Intervenants identifies et disponibles",
    "Liste des participants preparee",
    "Salle et materiel reserves",
    "Supports pedagogiques prets",
    "Fiches de presence imprimees",
]
for it in items:
    pdf.cell(0, 8, f"[ ] {it}", ln=True)
pdf.output("checklist_session.pdf")

print("OK")