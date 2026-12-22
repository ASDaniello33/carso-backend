# Presentation PPTX detaillee - Projet d'incubation Ranomainty (Lot 4, RFP 2026/ULA/097)
try:
    from pptx import Presentation
    from pptx.util import Inches, Pt, Emu
    from pptx.dml.color import RGBColor
    from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
    from pptx.enum.shapes import MSO_SHAPE
except ImportError as e:
    print("MODULE_MANQUANT:", e)
    raise SystemExit(1)

VERT_F = RGBColor(0x2D, 0x4A, 0x2B)
VERT_M = RGBColor(0x4A, 0x6B, 0x48)
VERT_C = RGBColor(0x7D, 0x84, 0x71)
SABLE  = RGBColor(0xA4, 0xAC, 0x86)
FOND   = RGBColor(0xFA, 0xF9, 0xF6)
BLANC  = RGBColor(0xFF, 0xFF, 0xFF)
ENCRE  = RGBColor(0x2B, 0x2B, 0x26)
AMBRE  = RGBColor(0xB0, 0x8A, 0x3E)

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
BLANK = prs.slide_layouts[6]
W, H = prs.slide_width, prs.slide_height

def slide_vide(fond=FOND):
    s = prs.slides.add_slide(BLANK)
    r = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, W, H)
    r.fill.solid(); r.fill.fore_color.rgb = fond
    r.line.fill.background()
    r.shadow.inherit = False
    return s

def bandeau(s, titre, sous=None):
    b = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, W, Inches(1.15))
    b.fill.solid(); b.fill.fore_color.rgb = VERT_F
    b.line.fill.background(); b.shadow.inherit = False
    tf = b.text_frame; tf.margin_left = Inches(0.5); tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]; p.text = titre
    p.font.size = Pt(30); p.font.bold = True; p.font.color.rgb = BLANC
    if sous:
        p2 = tf.add_paragraph(); p2.text = sous
        p2.font.size = Pt(13); p2.font.color.rgb = SABLE

def boite(s, x, y, w, h, titre, lignes, fond=BLANC, titre_couleur=VERT_F, taille=13):
    c = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h)
    c.fill.solid(); c.fill.fore_color.rgb = fond
    c.line.color.rgb = VERT_C; c.line.width = Pt(1)
    c.shadow.inherit = False
    tf = c.text_frame; tf.word_wrap = True
    tf.margin_left = Inches(0.2); tf.margin_top = Inches(0.12)
    p = tf.paragraphs[0]; p.text = titre
    p.font.size = Pt(15); p.font.bold = True; p.font.color.rgb = titre_couleur
    for l in lignes:
        pp = tf.add_paragraph(); pp.text = l
        pp.font.size = Pt(taille); pp.font.color.rgb = ENCRE
        pp.space_after = Pt(4)
    return c

def kpi(s, x, y, w, valeur, label):
    c = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, Inches(1.5))
    c.fill.solid(); c.fill.fore_color.rgb = VERT_F
    c.line.fill.background(); c.shadow.inherit = False
    tf = c.text_frame; tf.word_wrap = True
    p = tf.paragraphs[0]; p.text = valeur; p.alignment = PP_ALIGN.CENTER
    p.font.size = Pt(36); p.font.bold = True; p.font.color.rgb = BLANC
    p2 = tf.add_paragraph(); p2.text = label; p2.alignment = PP_ALIGN.CENTER
    p2.font.size = Pt(12); p2.font.color.rgb = SABLE

def notes(s, texte):
    s.notes_slide.notes_text_frame.text = texte

def pied(s, n):
    t = s.shapes.add_textbox(W - Inches(1.2), H - Inches(0.45), Inches(1.0), Inches(0.35))
    p = t.text_frame.paragraphs[0]; p.text = str(n)
    p.font.size = Pt(10); p.font.color.rgb = VERT_C; p.alignment = PP_ALIGN.RIGHT

# ---------- 1. Couverture ----------
s = slide_vide(fond=VERT_F)
band = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, Inches(2.2), W, Inches(3.1))
band.fill.solid(); band.fill.fore_color.rgb = VERT_M
band.line.fill.background(); band.shadow.inherit = False
tf = band.text_frame; tf.word_wrap = True
tf.margin_left = Inches(0.8); tf.vertical_anchor = MSO_ANCHOR.MIDDLE
p = tf.paragraphs[0]; p.text = "INCUBATION DES ENTREPRISES VERTES"
p.font.size = Pt(40); p.font.bold = True; p.font.color.rgb = BLANC
p2 = tf.add_paragraph(); p2.text = "Paysage Ranomainty - Lot 4"
p2.font.size = Pt(26); p2.font.color.rgb = SABLE
p3 = tf.add_paragraph(); p3.text = "RFP 2026/ULA/097 - Projet TEFIALA GEF-7 (GCP/MAG/090/GFF)"
p3.font.size = Pt(15); p3.font.color.rgb = BLANC
t = s.shapes.add_textbox(Inches(0.8), Inches(5.7), Inches(11), Inches(1.2))
tf2 = t.text_frame
q = tf2.paragraphs[0]; q.text = "CARSO - Centre d'Affaires de la Région Sud-Ouest (GIE)"
q.font.size = Pt(16); q.font.bold = True; q.font.color.rgb = BLANC
q2 = tf2.add_paragraph(); q2.text = "Destinataire : FAO - Représentation Madagascar  |  District Lalangina, Région Haute Matsiatra  |  18 décembre 2026"
q2.font.size = Pt(12); q2.font.color.rgb = SABLE
notes(s, "Presentation du projet d'incubation du Lot 4 : Paysage Ranomainty, communes d'Ampatsy Ampangabe et Alatsinainy Ialamarina.")

# ---------- 2. Synthese ----------
s = slide_vide(); bandeau(s, "Le projet en une phrase", "Synthese executif")
kpi(s, Inches(0.6), Inches(1.6), Inches(2.9), "10", "OP cibles")
kpi(s, Inches(3.7), Inches(1.6), Inches(2.9), "45", "Incubes (50% femmes et jeunes)")
kpi(s, Inches(6.8), Inches(1.6), Inches(2.9), "375", "Beneficiaires indirects")
kpi(s, Inches(9.9), Inches(1.6), Inches(2.9), "10", "Mois maximum")
boite(s, Inches(0.6), Inches(3.4), Inches(12.1), Inches(3.4), "L'essentiel", [
    "Un programme d'incubation d'entreprises vertes dans les chaines de valeurs prioritaires du Paysage Ranomainty :",
    "bois et energie, legumineuses, produits halieutiques, fruits, culture de rente, elevage a cycle court.",
    "Parcours structure : ciblage, 5 bootcamps de formation, coaching-mentoring personnalise, mise en relation avec le marche et le financement.",
    "Objectif : une cohorte d'entreprises vertes pretes a affronter le marche d'ici fin aout 2026.",
    "2 OP mises en relation fonctionnelle avec des mentors et acteurs economiques.",
])
notes(s, "Cibles reprises du document de consultation RFP 2026/ULA/097, section resultats attendus.")
pied(s, 2)

# ---------- 3. Contexte TEFIALA ----------
s = slide_vide(); bandeau(s, "Le contexte : le Projet TEFIALA", "Comprehension du besoin")
boite(s, Inches(0.6), Inches(1.5), Inches(6.0), Inches(5.3), "Le projet", [
    "TEFIALA GEF-7, code FAO GCP/MAG/090/GFF.",
    "Mise en oeuvre 2023-2028 (5 ans).",
    "Objectif : ameliorer les services ecosystemiques et l'intensification durable.",
    "Approche paysage et bassin versant (Restauration des Paysages et des Forets, RPF).",
    "Trois paysages : Bas Mangoky (Atsimo Andrefana), Volanony-Matsiatra et Ranomainty (Haute Matsiatra).",
])
boite(s, Inches(6.9), Inches(1.5), Inches(5.8), Inches(5.3), "La demande (RFP 2026/ULA/097)", [
    "La FAO recherche des Structures d'Appui a l'Entrepreneuriat (SAE) qualifiees.",
    "4 lots independants ; offre technique et financiere distincte par lot.",
    "Lot 4 : Paysage Ranomainty, District Lalangina, communes d'Ampatsy Ampangabe et Alatsinainy Ialamarina.",
    "Coordination aussi a Antananarivo (FAO, MEDD, MINAE) et Fianarantsoa (DREDD, DRAE).",
    "Programme de 10 mois maximum a compter de la signature du contrat.",
])
notes(s, "Le soumissionnaire peut postuler a un seul lot ou aux quatre ; CARSO propose le Lot 4.")
pied(s, 3)

# ---------- 4. Le Lot 4 ----------
s = slide_vide(); bandeau(s, "Le Lot 4 : Paysage Ranomainty", "Cibles par commune")
# tableau manuel
cols = ["Commune", "OP cibles", "Incubes", "Membres indirects"]
rows = [["Ampatsy Ampangabe", "5", "15", "125"],
        ["Alatsinainy Ialamarina", "5", "15", "125"],
        ["TOTAL Lot 4", "10", "45", "375"]]
x0, y0 = Inches(0.8), Inches(1.6)
cw = [Inches(4.6), Inches(2.2), Inches(2.2), Inches(2.6)]
rh = Inches(0.55)
for j, c in enumerate(cols):
    cell = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, x0 + sum(cw[:j], Emu(0)), y0, cw[j], rh)
    cell.fill.solid(); cell.fill.fore_color.rgb = VERT_F; cell.line.color.rgb = BLANC
    cell.shadow.inherit = False
    pp = cell.text_frame.paragraphs[0]; pp.text = c
    pp.font.size = Pt(14); pp.font.bold = True; pp.font.color.rgb = BLANC
    pp.alignment = PP_ALIGN.CENTER if j else PP_ALIGN.LEFT
for i, row in enumerate(rows):
    for j, v in enumerate(row):
        cell = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, x0 + sum(cw[:j], Emu(0)), y0 + rh * (i + 1), cw[j], rh)
        cell.fill.solid(); cell.fill.fore_color.rgb = BLANC if i < 2 else SABLE
        cell.line.color.rgb = VERT_C; cell.shadow.inherit = False
        pp = cell.text_frame.paragraphs[0]; pp.text = v
        pp.font.size = Pt(13); pp.font.bold = (i == 2)
        pp.font.color.rgb = ENCRE
        pp.alignment = PP_ALIGN.CENTER if j else PP_ALIGN.LEFT
boite(s, Inches(0.8), Inches(4.4), Inches(11.6), Inches(2.3), "Chaines de valeurs prioritaires du paysage", [
    "Bois et energie  |  Legumineuses  |  Produits halieutiques  |  Fruits  |  Culture de rente  |  Elevage a cycle court",
    "Au moins 50% des incubes sont des femmes et des jeunes.",
    "Les incubes sont selectionnes parmi les membres des 10 OP cibles, sur critere d'engagement dans les chaines de valeurs cibles.",
])
notes(s, "Ventilation par lot et par programme d'incubation, reprise du tableau du document de consultation.")
pied(s, 4)

# ---------- 5. Resultats attendus ----------
s = slide_vide(); bandeau(s, "Les resultats attendus", "Repris du document de consultation")
res = [("R1", "Un programme d'incubation concu, harmonise et mis en oeuvre pour le Paysage Ranomainty"),
       ("R2", "45 incubes suivent un parcours structure de renforcement de capacites entrepreneuriales"),
       ("R3", "2 OP mises en relation fonctionnelle avec des mentors et acteurs economiques"),
       ("R4", "Liens operationnels entre OP, mentors, centre d'incubation et acteurs de marche en fin de programme")]
y = Inches(1.5)
for code, txt in res:
    b = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.6), y, Inches(1.1), Inches(0.95))
    b.fill.solid(); b.fill.fore_color.rgb = VERT_M; b.line.fill.background(); b.shadow.inherit = False
    pp = b.text_frame.paragraphs[0]; pp.text = code; pp.alignment = PP_ALIGN.CENTER
    pp.font.size = Pt(20); pp.font.bold = True; pp.font.color.rgb = BLANC
    c = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(1.9), y, Inches(10.8), Inches(0.95))
    c.fill.solid(); c.fill.fore_color.rgb = BLANC; c.line.color.rgb = VERT_C; c.shadow.inherit = False
    tf = c.text_frame; tf.word_wrap = True; tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    pp = tf.paragraphs[0]; pp.text = txt; pp.font.size = Pt(14); pp.font.color.rgb = ENCRE
    y = Emu(y + Inches(1.1))
boite(s, Inches(0.6), Inches(6.1), Inches(12.1), Inches(1.0), "Impacts a moyen terme", [
    "10 OP beneficiaires indirects ; 375 membres touches par le partage entre pairs et le coaching post-incubation.",
], taille=12)
notes(s, "Resultats 1 a 4 et impacts a moyen terme du mandat.")
pied(s, 5)

# ---------- 6. Approche en 4 phases ----------
s = slide_vide(); bandeau(s, "Notre approche en 4 phases", "Methodologie de mise en oeuvre")
phases = [("Phase 1", "Ciblage et mobilisation", "Affinage des criteres avec l'UGP, sensibilisation, analyse de profil, selection des 45 incubes (mois 1)."),
          ("Phase 2", "Conception des modules", "Modules adaptes aux chaines de valeurs du paysage, valides par la FAO (mois 1-2)."),
          ("Phase 3", "Bootcamps et coaching", "5 bootcamps de 3 jours puis coaching-mentoring personnalise (mois 2-10)."),
          ("Phase 4", "Marche, financement, reporting", "Mise en relation commerciale, acces au financement, capitalisation, rapport final (mois 10).")]
x = Inches(0.55)
for i, (ph, titre, txt) in enumerate(phases):
    c = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, Inches(1.7), Inches(2.95), Inches(4.6))
    c.fill.solid(); c.fill.fore_color.rgb = [VERT_F, VERT_M, VERT_C, SABLE][i]
    c.line.fill.background(); c.shadow.inherit = False
    tf = c.text_frame; tf.word_wrap = True
    tf.margin_left = Inches(0.15); tf.margin_top = Inches(0.15)
    pp = tf.paragraphs[0]; pp.text = ph; pp.font.size = Pt(18); pp.font.bold = True
    pp.font.color.rgb = BLANC if i < 3 else VERT_F
    pp2 = tf.add_paragraph(); pp2.text = titre; pp2.font.size = Pt(14); pp2.font.bold = True
    pp2.font.color.rgb = BLANC if i < 3 else VERT_F
    pp3 = tf.add_paragraph(); pp3.text = txt; pp3.font.size = Pt(12)
    pp3.font.color.rgb = BLANC if i < 3 else VERT_F
    x = Emu(x + Inches(3.1))
boite(s, Inches(0.55), Inches(6.5), Inches(12.2), Inches(0.7), "", [
    "Chaque activite est suivie par : utilite, modalites, ressources, resultat, moyen de verification.",
], taille=12)
notes(s, "Les quatre taches du mandat (1.1 a 1.3 et reporting) declinees pour le Lot 4.")
pied(s, 6)

# ---------- 7. Les 5 bootcamps ----------
s = slide_vide(); bandeau(s, "Cinq bootcamps de formation", "Tache 1.2 - 3 jours chacun, 5 jours avec deplacements")
bts = [("1. Gouvernance", "Fonctionnement de la cooperative, droits et devoirs, reglement interieur, decision collective"),
       ("2. Esprit entrepreneurial", "Creativite et innovation, confiance en soi, autonomie et resilience"),
       ("3. Plan d'affaires et gestion financiere", "Plan marketing et operationnel, comptabilite simplifiee, budget previsionnel, epargne"),
       ("4. Marketing et commercialisation", "Cartographie des marches, vente groupee, negociation, labellisation, plan marketing collectif"),
       ("5. Acces au financement", "IMF, banques, subventions, GVEC ; preparation des demandes, negociation, fonds propres")]
y = Inches(1.5)
for i, (t, d) in enumerate(bts):
    b = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.6), y, Inches(4.3), Inches(0.92))
    b.fill.solid(); b.fill.fore_color.rgb = VERT_F; b.line.fill.background(); b.shadow.inherit = False
    tf = b.text_frame; tf.word_wrap = True; tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    pp = tf.paragraphs[0]; pp.text = t; pp.font.size = Pt(13); pp.font.bold = True; pp.font.color.rgb = BLANC
    c = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(5.1), y, Inches(7.6), Inches(0.92))
    c.fill.solid(); c.fill.fore_color.rgb = BLANC; c.line.color.rgb = VERT_C; c.shadow.inherit = False
    tf = c.text_frame; tf.word_wrap = True; tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    pp = tf.paragraphs[0]; pp.text = d; pp.font.size = Pt(12); pp.font.color.rgb = ENCRE
    y = Emu(y + Inches(1.05))
boite(s, Inches(0.6), Inches(6.8), Inches(12.1), Inches(0.55), "", [
    "Methodes interactives : etudes de cas, apprentissage entre pairs, exercices pratiques, missions commerciales reelles.",
], taille=12)
notes(s, "Contenus non exhaustifs : la SAE peut proposer des modules additionnels selon son expertise (Annexe A du RFP).")
pied(s, 7)

# ---------- 8. Coaching et mentoring ----------
s = slide_vide(); bandeau(s, "Coaching et mentoring personnalise", "Tache 1.3")
boite(s, Inches(0.6), Inches(1.5), Inches(3.9), Inches(5.2), "Coaching final (2 jours)", [
    "Diagnostic final de chaque incubé.",
    "Coaching sur plan strategique a 1 an.",
    "Pitch final devant bailleurs locaux.",
    "Mise en reseau avec partenaires et acteurs agricoles.",
])
boite(s, Inches(4.7), Inches(1.5), Inches(3.9), Inches(5.2), "Suivi (8 jours)", [
    "Evaluation de l'adoption des acquis.",
    "Tenue a jour du journal de compte.",
    "Partage des roles dans l'organisation.",
    "Documents financiers a jour.",
])
boite(s, Inches(8.8), Inches(1.5), Inches(3.9), Inches(5.2), "Mentoring (10 jours)", [
    "2 jours sur site, 8 jours a distance.",
    "2 seances de 2 heures par mois.",
    "Success stories et master class.",
    "Communaute de pratique entre mentorés.",
])
boite(s, Inches(0.6), Inches(6.9), Inches(12.1), Inches(0.5), "", [
    "Apres le programme : mentoring poursuit sous facilitation de la SAE ; participation a des foires regionales et nationales.",
], taille=12)
notes(s, "La SAE documente les reussites et leurs impacts sur la restauration des paysages et des forets.")
pied(s, 8)

# ---------- 9. Equipe ----------
s = slide_vide(); bandeau(s, "Une equipe conforme aux exigences", "Composition minimale du RFP")
eq = [("1 Chef de mission (point focal)", "50 HJ", "Master agronomie/economie/management ; 3 ans d'accompagnement (secteur agricole, forestier, economie bleue) ; 3 ans en chaines de valeurs ; 2 etudes de CV ; experience PTF ; francais et anglais."),
      ("2 Formateurs (principal + accompagnateur)", "40 HJ", "Bac+3 agronomie/gestion/marketing ; 3 ans de formation en milieu rural ; plans d'affaires ; maitrise du dialecte local (Betsileo) ; experience IMF souhaitee."),
      ("1 Assistant administratif et logistique", "35 HJ", "Bac+3 administration ; organisation de formation en milieu rural ; bonnes capacites redactionnelles ; maitrise du dialecte local.")]
y = Inches(1.5)
for poste, hj, qual in eq:
    b = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.6), y, Inches(4.6), Inches(1.55))
    b.fill.solid(); b.fill.fore_color.rgb = VERT_M; b.line.fill.background(); b.shadow.inherit = False
    tf = b.text_frame; tf.word_wrap = True; tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    pp = tf.paragraphs[0]; pp.text = poste; pp.font.size = Pt(13); pp.font.bold = True; pp.font.color.rgb = BLANC
    pp2 = tf.add_paragraph(); pp2.text = hj; pp2.font.size = Pt(16); pp2.font.bold = True; pp2.font.color.rgb = SABLE
    c = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(5.4), y, Inches(7.3), Inches(1.55))
    c.fill.solid(); c.fill.fore_color.rgb = BLANC; c.line.color.rgb = VERT_C; c.shadow.inherit = False
    tf = c.text_frame; tf.word_wrap = True; tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.15)
    pp = tf.paragraphs[0]; pp.text = qual; pp.font.size = Pt(11.5); pp.font.color.rgb = ENCRE
    y = Emu(y + Inches(1.7))
boite(s, Inches(0.6), Inches(6.7), Inches(12.1), Inches(0.6), "", [
    "Tout changement de personnel cle soumis a l'approbation prealable du projet TEFIALA. CV et diplomes a fournir avant soumission.",
], taille=12)
notes(s, "Les personnes ne sont pas designees tant que leur disponibilite n'est pas confirmee.")
pied(s, 9)

# ---------- 10. Planning ----------
s = slide_vide(); bandeau(s, "Planning previsionnel sur 10 mois", "Chronogramme a affiner avec la FAO a la signature")
pl = [("Mois 1", "Cadrage et ciblage", "Criteres, sensibilisation, selection des 45 incubes ; rapport initial + 1er rapport d'etape"),
      ("Mois 1-2", "Conception", "Modules de formation adaptes aux chaines de valeurs du paysage, valides par la FAO"),
      ("Mois 2-7", "Bootcamps", "5 bootcamps dans les deux communes ; plans d'affaires ; 2e rapport d'etape (mois 7)"),
      ("Mois 7-10", "Coaching et mentoring", "Coaching final, suivi, mentoring, mise en reseau ; 2 OP mentorées"),
      ("Mois 10", "Cloture", "Commercialisation, financement, capitalisation ; rapport final et rapprochement financier")]
y = Inches(1.5)
for i, (m, ph, d) in enumerate(pl):
    b = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.6), y, Inches(1.9), Inches(0.95))
    b.fill.solid(); b.fill.fore_color.rgb = VERT_F; b.line.fill.background(); b.shadow.inherit = False
    tf = b.text_frame; tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    pp = tf.paragraphs[0]; pp.text = m; pp.alignment = PP_ALIGN.CENTER
    pp.font.size = Pt(14); pp.font.bold = True; pp.font.color.rgb = BLANC
    c = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(2.7), y, Inches(10.0), Inches(0.95))
    c.fill.solid(); c.fill.fore_color.rgb = BLANC; c.line.color.rgb = VERT_C; c.shadow.inherit = False
    tf = c.text_frame; tf.word_wrap = True; tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.15)
    pp = tf.paragraphs[0]
    r1 = pp.add_run(); r1.text = ph + " : "; r1.font.bold = True; r1.font.size = Pt(12.5); r1.font.color.rgb = VERT_F
    r2 = pp.add_run(); r2.text = d; r2.font.size = Pt(12.5); r2.font.color.rgb = ENCRE
    y = Emu(y + Inches(1.08))
boite(s, Inches(0.6), Inches(6.9), Inches(12.1), Inches(0.5), "", [
    "Calendrier aligne sur les saisons culturales et le financement disponible.",
], taille=12)
notes(s, "Les programmes des 4 lots se deroulent simultanement : cohorte prete d'ici fin aout 2026.")
pied(s, 10)

# ---------- 11. Livrables et paiements ----------
s = slide_vide(); bandeau(s, "Livrables et financement par tranches", "4 rapports conditionnent les paiements")
lv = [("Rapport initial", "Plan de travail, strategie de mobilisation, mecanismes de coordination", "Mois 1", "30%"),
      ("1er rapport d'etape", "Identification et mobilisation achevees, listes de participants", "Fin mois 1", "20%"),
      ("2e rapport d'etape", "Bootcamps realises, premiers resultats de planification commerciale", "Mois 7", "30%"),
      ("Rapport final", "Mise en oeuvre complete, mentorat, liens marche, reussites", "Mois 10", "20%")]
y = Inches(1.5)
for t, d, e, p_ in lv:
    b = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.6), y, Inches(3.4), Inches(1.0))
    b.fill.solid(); b.fill.fore_color.rgb = VERT_M; b.line.fill.background(); b.shadow.inherit = False
    tf = b.text_frame; tf.word_wrap = True; tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    pp = tf.paragraphs[0]; pp.text = t; pp.font.size = Pt(13); pp.font.bold = True; pp.font.color.rgb = BLANC
    pp2 = tf.add_paragraph(); pp2.text = e; pp2.font.size = Pt(11); pp2.font.color.rgb = SABLE
    c = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(4.2), y, Inches(7.0), Inches(1.0))
    c.fill.solid(); c.fill.fore_color.rgb = BLANC; c.line.color.rgb = VERT_C; c.shadow.inherit = False
    tf = c.text_frame; tf.word_wrap = True; tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.15)
    pp = tf.paragraphs[0]; pp.text = d; pp.font.size = Pt(12); pp.font.color.rgb = ENCRE
    k = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(11.4), y, Inches(1.3), Inches(1.0))
    k.fill.solid(); k.fill.fore_color.rgb = AMBRE; k.line.fill.background(); k.shadow.inherit = False
    tf = k.text_frame; tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    pp = tf.paragraphs[0]; pp.text = p_; pp.alignment = PP_ALIGN.CENTER
    pp.font.size = Pt(20); pp.font.bold = True; pp.font.color.rgb = BLANC
    y = Emu(y + Inches(1.15))
boite(s, Inches(0.6), Inches(6.3), Inches(12.1), Inches(1.0), "Pieces justificatives", [
    "Listes de participants, supports de formation, photos, documents financiers, registres de coaching ;",
    "fichier de suivi des modifications et recommandations apres chaque revue FAO.",
], taille=12)
notes(s, "Paiements soumis a la bonne execution des prestations et a la remise des livrables.")
pied(s, 11)

# ---------- 12. Gestion des risques ----------
s = slide_vide(); bandeau(s, "Gestion des risques", "Risques reels et mesures d'attenuation")
rk = [("Faible assiduite (saisons, distance)", "Calendrier aligne sur les saisons culturales ; sensibilisation prealable avec les OP"),
      ("Barriere linguistique", "Formateurs maitrisant le Betsileo ; supports adaptes ; apprentissage entre pairs"),
      ("Acces limite au financement", "Bootcamp dedie ; preparation des demandes ; mise en reseau IMF et bailleurs"),
      ("Retards de validation des rapports", "Point focal dedie ; fichier de suivi des modifications ; reunions de suivi avec l'UGP"),
      ("Dispersion geographique des OP", "Sessions regroupees par commune ; logistique anticipee ; 5 jours par session")]
y = Inches(1.5)
for r, m in rk:
    b = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.6), y, Inches(5.2), Inches(0.92))
    b.fill.solid(); b.fill.fore_color.rgb = RGBColor(0xF7, 0xF0, 0xE4); b.line.color.rgb = AMBRE; b.shadow.inherit = False
    tf = b.text_frame; tf.word_wrap = True; tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.15)
    pp = tf.paragraphs[0]; pp.text = r; pp.font.size = Pt(12.5); pp.font.bold = True; pp.font.color.rgb = ENCRE
    c = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(6.0), y, Inches(6.7), Inches(0.92))
    c.fill.solid(); c.fill.fore_color.rgb = BLANC; c.line.color.rgb = VERT_C; c.shadow.inherit = False
    tf = c.text_frame; tf.word_wrap = True; tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.15)
    pp = tf.paragraphs[0]; pp.text = m; pp.font.size = Pt(12); pp.font.color.rgb = ENCRE
    y = Emu(y + Inches(1.05))
notes(s, "Risques identifies a partir du contexte du lot : deux communes rurales, sessions en presentiel.")
pied(s, 12)

# ---------- 13. Pourquoi CARSO ----------
s = slide_vide(); bandeau(s, "Pourquoi CARSO", "Le soumissionnaire")
boite(s, Inches(0.6), Inches(1.5), Inches(6.0), Inches(5.2), "L'organisation", [
    "GIE installe a la CCI de Toliara (Tsimenatsy, Toliara 1).",
    "Ne du programme MIARY avec le projet PIC (Poles Integres de Croissance).",
    "Accompagnement entrepreneurial, renforcement de competences, appui strategique.",
    "Point focal dedie a la FAO et a l'UGP TEFIALA.",
    "Coordination a Fianarantsoa (DREDD, DRAE) et Antananarivo (FAO, MEDD, MINAE).",
])
boite(s, Inches(6.9), Inches(1.5), Inches(5.8), Inches(5.2), "Nos atouts pour le Lot 4", [
    "Approche de proximite avec les OP des deux communes.",
    "Maitrise du contexte local et du dialecte (Betsileo).",
    "Alignement strict sur les orientations TEFIALA et la RPF.",
    "Reporting rigoureux : 4 rapports, pieces justificatives, suivi des recommandations.",
    "Engagement : une cohorte d'entreprises vertes prete d'ici fin aout 2026.",
])
notes(s, "A completer avant soumission : preuve du statut a but non lucratif, experiences 5 ans, standards GERME et Thinkcoop, reseau de mentors, local et logistique.")
pied(s, 13)

# ---------- 14. Prochaines etapes ----------
s = slide_vide(fond=VERT_F)
band = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, Inches(2.6), W, Inches(2.4))
band.fill.solid(); band.fill.fore_color.rgb = VERT_M
band.line.fill.background(); band.shadow.inherit = False
tf = band.text_frame; tf.word_wrap = True; tf.vertical_anchor = MSO_ANCHOR.MIDDLE
tf.margin_left = Inches(0.8)
pp = tf.paragraphs[0]; pp.text = "Merci de votre attention"
pp.font.size = Pt(38); pp.font.bold = True; pp.font.color.rgb = BLANC
pp2 = tf.add_paragraph(); pp2.text = "Questions et echanges"
pp2.font.size = Pt(20); pp2.font.color.rgb = SABLE
t = s.shapes.add_textbox(Inches(0.8), Inches(5.4), Inches(11.5), Inches(1.4))
tf2 = t.text_frame
q = tf2.paragraphs[0]; q.text = "Contact : carso@carso.mg  |  +261 34 61 496 36  |  carso.mg"
q.font.size = Pt(14); q.font.bold = True; q.font.color.rgb = BLANC
q2 = tf2.add_paragraph(); q2.text = "Prochaines etapes : finalisation des pieces administratives, CV de l'equipe, offre financiere (Appendice B), soumission a MG-Procurement@fao.org"
q2.font.size = Pt(12); q2.font.color.rgb = SABLE
notes(s, "Rappel : date de cloture indiquee au RFP (2 avril 2026) anterieure a la date du jour, a confirmer avec la FAO.")

prs.save("presentation_projet_ranomainty_detaillee.pptx")
print("OK - 14 diapositives generees")