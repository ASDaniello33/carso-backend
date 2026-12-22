from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR

# Palette Forest Canopy
VERT_FONCE = RGBColor(0x2D, 0x4A, 0x2B)
VERT_MOYEN = RGBColor(0x4A, 0x6B, 0x48)
VERT_GRIS  = RGBColor(0x7D, 0x84, 0x71)
VERT_PALE  = RGBColor(0xA4, 0xAC, 0x86)
FOND       = RGBColor(0xFA, 0xF9, 0xF6)
ENCRE      = RGBColor(0x2B, 0x2B, 0x26)
BLANC      = RGBColor(0xFF, 0xFF, 0xFF)
AMBRE      = RGBColor(0xB0, 0x8A, 0x3E)

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
BLANK = prs.slide_layouts[6]
W, H = prs.slide_width, prs.slide_height

def fond(slide, couleur=FOND):
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = couleur

def boite(slide, x, y, w, h):
    tb = slide.shapes.add_textbox(x, y, w, h)
    tf = tb.text_frame
    tf.word_wrap = True
    return tf

def para(tf, texte, taille=18, gras=False, couleur=ENCRE, align=PP_ALIGN.LEFT,
         espace_avant=6, espace_apres=6, premier=False, italique=False):
    p = tf.paragraphs[0] if premier and not tf.paragraphs[0].runs else tf.add_paragraph()
    p.alignment = align
    p.space_before = Pt(espace_avant)
    p.space_after = Pt(espace_apres)
    r = p.add_run(); r.text = texte
    r.font.size = Pt(taille); r.font.bold = gras; r.font.italic = italique
    r.font.color.rgb = couleur; r.font.name = "Calibri"
    return p

def puce(tf, texte, taille=17, gras_prefixe=None, couleur=ENCRE):
    p = tf.add_paragraph()
    p.space_before = Pt(5); p.space_after = Pt(5)
    if gras_prefixe:
        r0 = p.add_run(); r0.text = gras_prefixe
        r0.font.bold = True; r0.font.size = Pt(taille); r0.font.color.rgb = VERT_FONCE
        r0.font.name = "Calibri"
    r = p.add_run(); r.text = texte
    r.font.size = Pt(taille); r.font.color.rgb = couleur; r.font.name = "Calibri"
    return p

def bandeau_titre(slide, titre, sous=None):
    bar = slide.shapes.add_shape(1, 0, 0, W, Inches(1.15))
    bar.fill.solid(); bar.fill.fore_color.rgb = VERT_FONCE; bar.line.fill.background()
    tf = bar.text_frame; tf.word_wrap = True
    tf.margin_left = Inches(0.5); tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]; r = p.add_run(); r.text = titre
    r.font.size = Pt(30); r.font.bold = True; r.font.color.rgb = BLANC; r.font.name = "Calibri"
    if sous:
        p2 = tf.add_paragraph(); r2 = p2.add_run(); r2.text = sous
        r2.font.size = Pt(14); r2.font.color.rgb = VERT_PALE; r2.font.name = "Calibri"

def kpi(slide, x, y, w, h, valeur, libelle):
    card = slide.shapes.add_shape(5, x, y, w, h)  # rounded
    card.fill.solid(); card.fill.fore_color.rgb = RGBColor(0xF1, 0xF3, 0xEC)
    card.line.color.rgb = VERT_GRIS; card.line.width = Pt(1)
    tf = card.text_frame; tf.word_wrap = True; tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
    r = p.add_run(); r.text = valeur
    r.font.size = Pt(40); r.font.bold = True; r.font.color.rgb = VERT_FONCE; r.font.name = "Calibri"
    p2 = tf.add_paragraph(); p2.alignment = PP_ALIGN.CENTER
    r2 = p2.add_run(); r2.text = libelle
    r2.font.size = Pt(13); r2.font.color.rgb = VERT_MOYEN; r2.font.name = "Calibri"

def tableau(slide, x, y, w, h, entete, lignes, largeurs=None, taille=13):
    t = slide.shapes.add_table(len(lignes)+1, len(entete), x, y, w, h).table
    if largeurs:
        total = sum(largeurs)
        for i, lw in enumerate(largeurs):
            t.columns[i].width = Emu(int(w * lw / total))
    for j, txt in enumerate(entete):
        c = t.cell(0, j); c.text = txt
        c.fill.solid(); c.fill.fore_color.rgb = VERT_FONCE
        for p in c.text_frame.paragraphs:
            for r in p.runs:
                r.font.bold = True; r.font.size = Pt(taille); r.font.color.rgb = BLANC
                r.font.name = "Calibri"
    for i, ligne in enumerate(lignes, start=1):
        for j, txt in enumerate(ligne):
            c = t.cell(i, j); c.text = str(txt)
            c.fill.solid()
            c.fill.fore_color.rgb = RGBColor(0xF1, 0xF3, 0xEC) if i % 2 == 0 else BLANC
            for p in c.text_frame.paragraphs:
                for r in p.runs:
                    r.font.size = Pt(taille); r.font.color.rgb = ENCRE; r.font.name = "Calibri"
    return t

def notes(slide, texte):
    slide.notes_slide.notes_text_frame.text = texte

def encadre(slide, x, y, w, h, titre, texte, couleur=VERT_GRIS):
    box = slide.shapes.add_shape(5, x, y, w, h)
    box.fill.solid(); box.fill.fore_color.rgb = RGBColor(0xF1, 0xF3, 0xEC)
    box.line.color.rgb = couleur; box.line.width = Pt(1.5)
    tf = box.text_frame; tf.word_wrap = True
    tf.margin_left = Inches(0.2); tf.margin_top = Inches(0.1)
    p = tf.paragraphs[0]; r = p.add_run(); r.text = titre
    r.font.bold = True; r.font.size = Pt(15); r.font.color.rgb = VERT_FONCE; r.font.name = "Calibri"
    p2 = tf.add_paragraph(); r2 = p2.add_run(); r2.text = texte
    r2.font.size = Pt(13); r2.font.color.rgb = ENCRE; r2.font.name = "Calibri"

# ---------- Diapo 1 : couverture ----------
s = prs.slides.add_slide(BLANK); fond(s, VERT_FONCE)
band = s.shapes.add_shape(1, 0, Inches(2.2), W, Inches(3.1))
band.fill.solid(); band.fill.fore_color.rgb = VERT_FONCE
band.fill.transparency = 0.25; band.line.fill.background()
tf = boite(s, Inches(0.8), Inches(2.4), W - Inches(1.6), Inches(2.8))
para(tf, "PRESENTATION DU PROJET", 16, True, VERT_PALE, premier=True, espace_apres=10)
para(tf, "Incubation des entreprises vertes du Paysage Ranomainty", 40, True, BLANC, espace_apres=12)
para(tf, "RFP 2026/ULA/097 - Projet TEFIALA GEF-7 (GCP/MAG/090/GFF)", 18, False, RGBColor(0xD8,0xDC,0xCD))
para(tf, "Lot 4 : District Lalangina, Communes d'Ampatsy Ampangabe et Alatsinainy Ialamarina, Region Haute Matsiatra", 16, False, RGBColor(0xD8,0xDC,0xCD))
tf2 = boite(s, Inches(0.8), Inches(6.3), W - Inches(1.6), Inches(0.9))
para(tf2, "CARSO - Centre d'Affaires de la Region Sud-Ouest  |  FAO Madagascar  |  18 decembre 2026", 14, False, VERT_PALE, premier=True)
notes(s, "Diapo d'ouverture. Presenter CARSO en une phrase, puis annoncer le plan : contexte, lot 4, approche, equipe, livrables.")

# ---------- Diapo 2 : le projet en une phrase ----------
s = prs.slides.add_slide(BLANK); fond(s)
bandeau_titre(s, "Le projet en une phrase")
tf = boite(s, Inches(0.7), Inches(1.5), W - Inches(1.4), Inches(1.6))
para(tf, "Un programme d'incubation de 10 mois qui transforme 45 membres d'organisations de producteurs en entrepreneurs verts, prêts à affronter le marché d'ici fin août 2026.", 22, False, ENCRE, premier=True)
kpi(s, Inches(0.7),  Inches(3.4), Inches(2.8), Inches(2.2), "10", "OP cibles")
kpi(s, Inches(3.8),  Inches(3.4), Inches(2.8), Inches(2.2), "45", "Incubés (50% femmes et jeunes)")
kpi(s, Inches(6.9),  Inches(3.4), Inches(2.8), Inches(2.2), "375", "Bénéficiaires indirects")
kpi(s, Inches(10.0), Inches(3.4), Inches(2.6), Inches(2.2), "5", "Bootcamps de 3 jours")
notes(s, "RFP 2026/ULA/097 de la FAO. Lot 4 : Paysage Ranomainty. 2 OP mises en relation avec des mentors.")

# ---------- Diapo 3 : contexte TEFIALA ----------
s = prs.slides.add_slide(BLANK); fond(s)
bandeau_titre(s, "Le contexte : le Projet TEFIALA", "Projet TEFIALA GEF-7, code FAO GCP/MAG/090/GFF")
tf = boite(s, Inches(0.7), Inches(1.6), Inches(7.2), Inches(5.2))
puce(tf, "Mis en œuvre de 2023 à 2028 sur cinq ans.", gras_prefixe="Durée : ")
puce(tf, "Améliorer les services écosystémiques et l'intensification durable, selon l'approche paysage et bassin versant (Restauration des Paysages et des Forêts).", gras_prefixe="Objectif : ")
puce(tf, "Bas Mangoky (Atsimo Andrefana), Volanony-Matsiatra et Ranomainty (Haute Matsiatra).", gras_prefixe="Trois paysages : ")
puce(tf, "La FAO recherche des Structures d'Appui à l'Entrepreneuriat (SAE) pour incubation des entreprises vertes : 4 lots indépendants.", gras_prefixe="Mandat : ")
puce(tf, "Antananarivo (FAO, MEDD, MINAE) et chefs-lieux de région : Fianarantsoa (DREDD, DRAE).", gras_prefixe="Coordination : ")
encadre(s, Inches(8.3), Inches(1.8), Inches(4.3), Inches(2.6), "Le Lot 4 en bref",
        "Paysage Ranomainty, District Lalangina. 10 OP cibles, 45 incubés, 375 membres d'OP indirectement bénéficiaires. Durée maximale : 10 mois.")
encadre(s, Inches(8.3), Inches(4.7), Inches(4.3), Inches(2.0), "Calendrier clé",
        "Cohorte d'entreprises vertes prête à affronter le marché d'ici fin août 2026.", AMBRE)
notes(s, "Le soumissionnaire peut postuler à un ou deux lots, avec une offre technique et financière distincte par lot.")

# ---------- Diapo 4 : le Lot 4 ----------
s = prs.slides.add_slide(BLANK); fond(s)
bandeau_titre(s, "Le Lot 4 : Paysage Ranomainty", "District Lalangina, Région Haute Matsiatra")
tableau(s, Inches(0.7), Inches(1.7), Inches(7.6), Inches(2.4),
        ["Commune", "OP cibles", "Incubés", "Membres indirects"],
        [["Ampatsy Ampangabe", 5, 15, 125],
         ["Alatsinainy Ialamarina", 5, 15, 125],
         ["Total Lot 4", 10, 45, 375]],
        largeurs=[4, 2, 2, 3], taille=14)
tf = boite(s, Inches(0.7), Inches(4.5), Inches(7.6), Inches(2.2))
para(tf, "Chaînes de valeurs prioritaires du paysage :", 17, True, VERT_FONCE, premier=True)
for cv in ["Bois et énergie", "Légumineuses", "Produits halieutiques", "Fruits", "Culture de rente", "Élevage à cycle court"]:
    puce(tf, cv, 15)
encadre(s, Inches(8.7), Inches(1.7), Inches(3.9), Inches(4.9), "Cibles de résultat",
        "45 incubés formés dont au moins 50 % de femmes et de jeunes.\n\n2 OP mises en relation fonctionnelle avec des mentors et acteurs économiques.\n\nLiens opérationnels entre OP, mentors, centre d'incubation et acteurs de marché à la fin du programme.")
notes(s, "Chiffres repris du tableau de ventilation par lot du document de consultation.")

# ---------- Diapo 5 : résultats attendus ----------
s = prs.slides.add_slide(BLANK); fond(s)
bandeau_titre(s, "Les résultats attendus")
tf = boite(s, Inches(0.7), Inches(1.6), Inches(7.4), Inches(5.2))
puce(tf, "Un programme d'incubation conçu, harmonisé et mis en œuvre pour le Paysage Ranomainty.", gras_prefixe="R1 : ")
puce(tf, "45 membres d'OP incubés suivent un parcours structuré de renforcement de capacités entrepreneuriales.", gras_prefixe="R2 : ")
puce(tf, "2 OP incubées mises en relation fonctionnelle avec des mentors et acteurs économiques pertinents.", gras_prefixe="R3 : ")
puce(tf, "Liens fonctionnels entre OP, mentors, centres d'incubation et acteurs de marché établis et opérationnels.", gras_prefixe="R4 : ")
encadre(s, Inches(8.5), Inches(1.6), Inches(4.1), Inches(5.2), "Impacts à moyen terme",
        "10 OP bénéficient indirectement du programme.\n\n375 membres d'OP touchés par le partage entre pairs, le suivi-coaching post-incubation et la diffusion des bonnes pratiques.\n\nAmélioration progressive de la performance économique, de l'accès au marché et de la capacité à mobiliser des financements.")
notes(s, "Résultats repris du document de consultation sans modification.")

# ---------- Diapo 6 : approche en 4 phases ----------
s = prs.slides.add_slide(BLANK); fond(s)
bandeau_titre(s, "Notre approche en 4 phases", "10 mois, de la signature du contrat au rapport final")
phases = [
    ("Phase 1", "Ciblage et mobilisation", "Mois 1", "Affinage des critères d'éligibilité avec l'UGP, sensibilisation dans les deux communes, analyse de profil, sélection des 45 incubés."),
    ("Phase 2", "Conception des modules", "Mois 1-2", "Modules de formation adaptés aux chaînes de valeurs du paysage, validés par la FAO."),
    ("Phase 3", "Bootcamps et coaching", "Mois 2-10", "5 bootcamps de 3 jours (5 avec déplacements), coaching final, suivi et mentoring personnalisé."),
    ("Phase 4", "Marché, financement, reporting", "Mois 10", "Mise en relation commerciale, accès au financement, capitalisation, rapport final et rapprochement financier."),
]
x = Inches(0.6); w = Inches(3.0); gap = Inches(0.15)
couleurs = [VERT_FONCE, VERT_MOYEN, VERT_GRIS, VERT_PALE]
for i, (ph, titre, duree, desc) in enumerate(phases):
    card = s.shapes.add_shape(5, x, Inches(1.7), w, Inches(4.6))
    card.fill.solid(); card.fill.fore_color.rgb = RGBColor(0xF1,0xF3,0xEC)
    card.line.color.rgb = couleurs[i]; card.line.width = Pt(2)
    tf = card.text_frame; tf.word_wrap = True
    tf.margin_left = Inches(0.15); tf.margin_top = Inches(0.15)
    p = tf.paragraphs[0]; r = p.add_run(); r.text = ph
    r.font.bold = True; r.font.size = Pt(20); r.font.color.rgb = couleurs[i]; r.font.name = "Calibri"
    p2 = tf.add_paragraph(); r2 = p2.add_run(); r2.text = titre
    r2.font.bold = True; r2.font.size = Pt(16); r2.font.color.rgb = ENCRE; r2.font.name = "Calibri"
    p3 = tf.add_paragraph(); r3 = p3.add_run(); r3.text = duree
    r3.font.size = Pt(13); r3.font.italic = True; r3.font.color.rgb = VERT_MOYEN; r3.font.name = "Calibri"
    p4 = tf.add_paragraph(); r4 = p4.add_run(); r4.text = desc
    r4.font.size = Pt(12.5); r4.font.color.rgb = ENCRE; r4.font.name = "Calibri"
    x = x + w + gap
notes(s, "Chronogramme détaillé à établir avec la FAO à la signature, selon financement disponible, activités et saisons culturales.")

# ---------- Diapo 7 : les 5 bootcamps ----------
s = prs.slides.add_slide(BLANK); fond(s)
bandeau_titre(s, "Cinq bootcamps de formation", "3 jours chacun, 5 jours avec les déplacements (Annexe A)")
tableau(s, Inches(0.7), Inches(1.7), Inches(11.9), Inches(3.6),
        ["Bootcamp", "Objectif", "Contenus principaux", "Durée"],
        [["1. Gouvernance", "Structure, gouvernance, participation", "Coopérative, droits et devoirs, règlement intérieur, décision collective", "3 j"],
         ["2. Esprit entrepreneurial", "Idées en opportunités viables", "Créativité, confiance en soi, autonomie, résilience", "3 j"],
         ["3. Plan d'affaires et gestion financière", "Plan d'affaires adapté GDT/GDF", "Marketing, plan opérationnel, comptabilité simplifiée, budget, épargne", "3 j"],
         ["4. Marketing et commercialisation", "Choix du marché, stratégies de vente", "Cartographie des marchés, vente groupée, négociation, labellisation", "3 j"],
         ["5. Accès au financement", "Convaincre les financeurs", "IMF, banques, subventions, GVEC, demande de financement, fonds propres", "3 j"]],
        largeurs=[3, 3, 5, 1], taille=12)
tf = boite(s, Inches(0.7), Inches(5.6), Inches(11.9), Inches(1.2))
para(tf, "Méthodes interactives privilégiées : études de cas, apprentissage entre pairs, exercices pratiques, missions commerciales réelles. Contenus additionnels possibles selon l'expertise de la SAE.", 15, False, ENCRE, premier=True)
notes(s, "2 à 3 personnels de la SAE mobilisés par session.")

# ---------- Diapo 8 : coaching et mentoring ----------
s = prs.slides.add_slide(BLANK); fond(s)
bandeau_titre(s, "Coaching et mentoring personnalisé", "Tâche 1.3 du mandat")
items = [
    ("Coaching final - 2 jours", "Diagnostic final, coaching sur plan stratégique à 1 an, pitch devant bailleurs locaux, mise en réseau avec partenaires et acteurs agricoles."),
    ("Suivi - 8 jours", "Évaluation de l'adoption des acquis : journal de compte, partage des rôles, documents financiers à jour."),
    ("Mentoring - 10 jours", "2 jours sur site et 8 jours à distance (2 séances de 2 h par mois) : success stories, master class, communauté de pratique."),
    ("Foires et réseautage", "Appui à la participation des incubés à des événements de mise en réseau et commerciaux (régionaux, nationaux)."),
]
y = Inches(1.7)
for titre, desc in items:
    encadre(s, Inches(0.7), y, Inches(11.9), Inches(1.15), titre, desc)
    y = y + Inches(1.3)
notes(s, "Après le programme, le mentoring se poursuit sous la facilitation de la SAE, qui documente les réussites et leurs impacts RPF.")

# ---------- Diapo 9 : équipe ----------
s = prs.slides.add_slide(BLANK); fond(s)
bandeau_titre(s, "Une équipe conforme aux exigences", "Composition minimale exigée par le RFP")
tableau(s, Inches(0.7), Inches(1.7), Inches(11.9), Inches(2.6),
        ["Poste", "Rôle clé", "HJ", "Qualifications minimales"],
        [["1 Chef de mission (point focal)", "Interlocuteur FAO/UGP, suivi du programme, reporting", "50", "Master; 3 ans accompagnement secteur vert; 3 ans chaînes de valeurs; 2 études CV; PTF internationaux; FR/EN"],
         ["2 Formateurs", "Conduite des formations, suivi et coaching", "40", "Bac+3; 3 ans formation secteur agricole/environnemental; plans d'affaires; dialecte Betsileo; IMF souhaitée"],
         ["1 Assistant administratif et logistique", "Logistique des séances en milieu rural", "35", "Bac+3 administration; organisation de formation rurale; dialecte local"]],
        largeurs=[3, 3, 1, 5], taille=12)
encadre(s, Inches(0.7), Inches(4.7), Inches(11.9), Inches(1.9), "Engagements",
        "Équipe disponible durant toute la période d'incubation. Tout changement de personnel clé soumis à l'approbation préalable du projet TEFIALA. CV, diplômes et attestations à joindre avant soumission.", AMBRE)
notes(s, "Les personnes ne sont pas désignées tant que leur disponibilité n'est pas confirmée.")

# ---------- Diapo 10 : livrables et paiements ----------
s = prs.slides.add_slide(BLANK); fond(s)
bandeau_titre(s, "Livrables et financement par tranches", "Quatre rapports clés conditionnent les paiements")
tableau(s, Inches(0.7), Inches(1.7), Inches(11.9), Inches(3.2),
        ["Livrable", "Contenu", "Échéance", "Paiement"],
        [["Rapport initial", "Plan de travail détaillé, stratégie de mobilisation, calendrier, coordination", "Mois 1", "30 %"],
         ["Premier rapport d'étape", "Identification et mobilisation achevées, listes de participants", "Fin mois 1", "20 %"],
         ["Deuxième rapport d'étape", "Preuves des bootcamps, premiers résultats de planification commerciale", "Mois 7", "30 %"],
         ["Rapport final", "Mise en œuvre complète, mentorat, préparation à l'investissement, liens marché", "Mois 10", "20 %"]],
        largeurs=[3, 5, 2, 2], taille=13)
tf = boite(s, Inches(0.7), Inches(5.3), Inches(11.9), Inches(1.4))
para(tf, "Chaque rapport est accompagné des pièces justificatives (listes de participants, supports, photos, documents financiers, registres de coaching) et, après revue FAO, d'un fichier de suivi des modifications et recommandations.", 14, False, ENCRE, premier=True)
notes(s, "Paiements soumis à la bonne exécution des prestations et à la remise des livrables.")

# ---------- Diapo 11 : risques ----------
s = prs.slides.add_slide(BLANK); fond(s)
bandeau_titre(s, "Gestion des risques")
tableau(s, Inches(0.7), Inches(1.7), Inches(11.9), Inches(4.4),
        ["Risque", "Impact", "Mesure d'atténuation"],
        [["Faible assiduité (saisons culturales, distance)", "Cibles de formation non atteintes", "Calendrier aligné sur les saisons, sensibilisation préalable, sessions planifiées avec les groupements"],
         ["Barrière linguistique et culturelle", "Compréhension limitée des modules", "Formateurs maîtrisant le Betsileo, supports adaptés, apprentissage entre pairs"],
         ["Accès limité au financement", "Plans d'affaires non mis en œuvre", "Bootcamp dédié, préparation des demandes, mise en réseau IMF et bailleurs"],
         ["Retards de validation des rapports", "Décalage des tranches de paiement", "Point focal dédié, fichier de suivi des modifications, réunions régulières avec l'UGP"],
         ["Dispersion géographique des OP", "Coûts et délais de déplacement", "Sessions regroupées par commune, logistique anticipée, 5 jours par session"]],
        largeurs=[4, 3, 5], taille=12)
notes(s, "Risques réels identifiés à la lecture du mandat et du contexte du lot.")

# ---------- Diapo 12 : pourquoi CARSO ----------
s = prs.slides.add_slide(BLANK); fond(s)
bandeau_titre(s, "Pourquoi CARSO")
tf = boite(s, Inches(0.7), Inches(1.6), Inches(7.4), Inches(5.2))
puce(tf, "GIE installé à la CCI de Toliara (Tsimenatsy, Toliara 1), né du programme MIARY avec le projet PIC (Pôles Intégrés de Croissance).", gras_prefixe="Ancrage : ")
puce(tf, "Accompagnement entrepreneurial, renforcement de compétences et appui stratégique aux opérateurs économiques.", gras_prefixe="Métier : ")
puce(tf, "Point focal dédié à la FAO et à l'UGP TEFIALA ; coordination à Fianarantsoa et Antananarivo.", gras_prefixe="Gouvernance : ")
puce(tf, "Proximité avec les OP, maîtrise du contexte local, alignement strict sur les orientations TEFIALA et la RPF.", gras_prefixe="Approche : ")
encadre(s, Inches(8.5), Inches(1.6), Inches(4.1), Inches(3.0), "Engagement",
        "Une cohorte d'entreprises vertes prêtes à affronter le marché d'ici fin août 2026.", VERT_FONCE)
encadre(s, Inches(8.5), Inches(4.9), Inches(4.1), Inches(1.9), "À compléter avant soumission",
        "Références et expériences vérifiables, statut à but non lucratif, standards GERME et Thinkcoop, réseau de mentors.", AMBRE)
notes(s, "Conclure sur la conformité au mandat et inviter à la lecture de l'offre technique détaillée.")

prs.save("Presentation_Projet_Incubation_Ranomainty_detaillee.pptx")
print("OK - 12 diapositives generees")