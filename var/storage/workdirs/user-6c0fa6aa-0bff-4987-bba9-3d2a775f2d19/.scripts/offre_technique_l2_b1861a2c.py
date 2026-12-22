# -*- coding: utf-8 -*-
"""Offre technique Lot 2 - RFP/2026/ULA/097 (FAO, Projet TEFIALA) - CARSO."""
from docx import Document
from docx.shared import Pt, Mm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

ACCENT = RGBColor(0x1F, 0x4E, 0x79)   # bleu marine (thème corporate)
ENCRE  = RGBColor(0x1F, 0x29, 0x37)
GRIS   = RGBColor(0x6B, 0x72, 0x80)

doc = Document()
for s in doc.sections:
    s.page_width, s.page_height = Mm(210), Mm(297)
    s.top_margin, s.bottom_margin = Mm(20), Mm(18)
    s.left_margin, s.right_margin = Mm(20), Mm(18)

st = doc.styles['Normal']
st.font.name = 'Calibri'; st.font.size = Pt(11); st.font.color.rgb = ENCRE
st.paragraph_format.space_after = Pt(6); st.paragraph_format.line_spacing = 1.15

def shade(cell, hexcolor):
    tcPr = cell._tc.get_or_add_tcPr()
    sh = OxmlElement('w:shd'); sh.set(qn('w:val'),'clear'); sh.set(qn('w:fill'),hexcolor)
    tcPr.append(sh)

def h1(t):
    p = doc.add_paragraph(); p.paragraph_format.space_before = Pt(18); p.paragraph_format.space_after = Pt(6)
    r = p.add_run(t); r.bold = True; r.font.size = Pt(16); r.font.color.rgb = ACCENT
    return p

def h2(t):
    p = doc.add_paragraph(); p.paragraph_format.space_before = Pt(12); p.paragraph_format.space_after = Pt(4)
    r = p.add_run(t); r.bold = True; r.font.size = Pt(13); r.font.color.rgb = ACCENT
    return p

def para(t, bold=False, italic=False, size=11, color=None, align=None, after=6):
    p = doc.add_paragraph()
    if align: p.alignment = align
    p.paragraph_format.space_after = Pt(after)
    r = p.add_run(t); r.bold = bold; r.italic = italic; r.font.size = Pt(size)
    if color: r.font.color.rgb = color
    return p

def bullets(items):
    for it in items:
        p = doc.add_paragraph(style='List Bullet'); p.paragraph_format.space_after = Pt(3)
        p.add_run(it)

def table(headers, rows, widths=None, num_cols=()):
    t = doc.add_table(rows=1, cols=len(headers)); t.style = 'Table Grid'; t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, htxt in enumerate(headers):
        c = t.rows[0].cells[i]; c.text = ''
        r = c.paragraphs[0].add_run(htxt); r.bold = True; r.font.size = Pt(9.5); r.font.color.rgb = RGBColor(0xFF,0xFF,0xFF)
        shade(c, '1F4E79')
    for ri, row in enumerate(rows):
        cells = t.add_row().cells
        for ci, val in enumerate(row):
            cells[ci].text = ''
            r = cells[ci].paragraphs[0].add_run(str(val)); r.font.size = Pt(9.5)
            if ci in num_cols: cells[ci].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
            if ri % 2 == 1: shade(cells[ci], 'F2F6FC')
    if widths:
        for ci, w in enumerate(widths):
            for row in t.rows: row.cells[ci].width = Mm(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t

# ---------- COUVERTURE ----------
for _ in range(5): doc.add_paragraph()
para('CARSO - Centre d\'Affaires de la Région Sud-Ouest', bold=True, size=13, color=ACCENT, align=WD_ALIGN_PARAGRAPH.CENTER)
para('GIE installé à la CCI de Toliara - Tsimenatsy, Toliara 1, Madagascar', size=10, color=GRIS, align=WD_ALIGN_PARAGRAPH.CENTER, after=24)
para('OFFRE TECHNIQUE', bold=True, size=26, color=ACCENT, align=WD_ALIGN_PARAGRAPH.CENTER, after=8)
para('Incubation des entreprises vertes dans les chaînes de valeurs prioritaires', size=14, align=WD_ALIGN_PARAGRAPH.CENTER, after=4)
para('Lot 2 : Paysage Bas Mangoky (PBM) - District Morombe - Communes d\'Ambahikily et Antongo Vaovao', size=12, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, after=24)
para('Référence de l\'appel : RFP/2026/ULA/097 - Projet TEFIALA (GCP/MAG/090/GFF)', size=11, align=WD_ALIGN_PARAGRAPH.CENTER, after=2)
para('Émetteur : Organisation des Nations Unies pour l\'alimentation et l\'agriculture (FAO)', size=11, align=WD_ALIGN_PARAGRAPH.CENTER, after=2)
para('Soumissionnaire : CARSO (GIE)', size=11, align=WD_ALIGN_PARAGRAPH.CENTER, after=2)
para('Date : 17 décembre 2026', size=11, align=WD_ALIGN_PARAGRAPH.CENTER, after=2)
para('Contact : carso@carso.mg - +261 34 61 496 36 - carso.mg', size=10, color=GRIS, align=WD_ALIGN_PARAGRAPH.CENTER)
doc.add_page_break()

# ---------- LETTRE DE SOUMISSION ----------
h1('Lettre de soumission')
para('À l\'attention de la FAO - Représentation à Madagascar, aux Comores, à Maurice et aux Seychelles')
para('Objet : soumission à l\'appel à propositions RFP/2026/ULA/097 - Partenariat GCP/MAG/090/GFF : incubation des entreprises vertes - Lot 2.')
para('CARSO, groupement d\'intérêt économique installé à la CCI de Toliara (région Atsimo-Andrefana), a l\'honneur de soumettre sa proposition technique pour la mise en œuvre du programme d\'incubation des entreprises vertes du Lot 2, couvrant les communes d\'Ambahikily et d\'Antongo Vaovao, district de Morombe, région Atsimo-Andrefana.')
para('CARSO accepte expressément et par écrit les conditions applicables aux Protocoles d\'Accord de la FAO telles qu\'elles sont rédigées dans le modèle joint à l\'Annexe I du document d\'appel.')
para('**(à compléter : nom, qualité et signature du représentant légal de CARSO)**')

# ---------- 1. COMPRÉHENSION ----------
h1('1. Compréhension de la prestation')
para('Le Projet TEFIALA (GCP/MAG/090/GFF), mis en œuvre de 2023 à 2028 sur trois paysages des régions Haute Matsiatra et Atsimo-Andrefana, recherche des Structures d\'Appui à l\'Entrepreneuriat (SAE) pour déployer des programmes d\'incubation d\'entreprises vertes dans les chaînes de valeurs prioritaires. Pour le Lot 2, il s\'agit du Paysage Bas Mangoky (PBM), district de Morombe, communes d\'Ambahikily et d\'Antongo Vaovao.')
para('Le programme vise 16 organisations de producteurs (OP) cibles, 32 incubés et 400 membres d\'OP indirectement bénéficiaires, répartis à parts égales entre les deux communes (8 OP, 16 incubés et 200 membres indirects par commune). Les chaînes de valeurs concernées dans le Bas Mangoky sont : bois et énergie (charbon écologique, jeunes plants), riz (riz étuvé, riz blanc de qualité), légumineuses (grains secs triés et calibrés), fruits, produits halieutiques, tubercules et vannerie.')
para('La prestation doit contribuer à trois produits du projet : (1) le renforcement de la gouvernance et de la gestion organisationnelle des OP par le biais des incubés ; (2) le renforcement des capacités techniques des incubés, dont au moins 50 % de femmes et de jeunes, à travers des formations en culture entrepreneuriale, plans d\'affaires, commercialisation, accès au financement et adoption d\'innovations axées sur l\'approche Restauration des Paysages et des Forêts (RPF) ; (3) un mécanisme de suivi post-formation et de mise en relation (réseautage, mentoring, capitalisation).')
para('Le programme d\'incubation s\'étale sur 10 mois au maximum à compter de la signature du contrat, les lots se déroulant simultanément afin de disposer d\'une cohorte d\'entreprises vertes prêtes à affronter le marché d\'ici fin août 2026.')

# ---------- 2. OBJECTIFS ----------
h1('2. Objectifs et résultats attendus')
h2('2.1 Objectifs')
bullets([
 'Mettre en œuvre un programme d\'incubation d\'entreprises vertes dans les chaînes de valeurs prioritaires du Paysage Bas Mangoky (Lot 2).',
 'Renforcer les compétences techniques, organisationnelles, fonctionnelles et entrepreneuriales des OP et des incubés.',
 'Préparer les incubés à l\'accès au marché et au financement, dans une logique d\'utilisation durable des terres et des forêts (RPF).',
])
h2('2.2 Cibles du Lot 2 (issues du document d\'appel)')
table(['Indicateur', 'Cible Lot 2'], [
 ['OP cibles', '16 (8 par commune)'],
 ['Incubés cibles', '32 (16 par commune), dont au moins 50 % de femmes et jeunes'],
 ['Membres d\'OP indirectement bénéficiaires', '400 (200 par commune)'],
 ['Programmes d\'incubation déployés', '1'],
 ['OP participantes avec au moins 25 membres dont 50 % de femmes', '16'],
 ['Bénéficiaires indirects du programme d\'incubation', '400'],
], widths=[110, 60])
para('Cibles globales du projet auxquelles la prestation contribue : 62 associations renforcées en gouvernance, 154 incubés formés, 6 accords commerciaux signés d\'ici 2027, 300 000 USD de ventes de produits issus de ressources naturelles durables d\'ici 2027, 50 % d\'augmentation du revenu moyen des producteurs membres d\'ici 2027.', italic=True, size=10)

# ---------- 3. MÉTHODOLOGIE ----------
h1('3. Approche technique et méthodologie')
para('La méthodologie reprend les cinq tâches définies dans le document d\'appel et les adapte au contexte du Bas Mangoky : dispersion des fokontons, saisonnalité culturale, diversité des chaînes de valeurs (bois et énergie, riz, légumineuses, fruits, produits halieutiques, tubercules, vannerie) et nécessité d\'un ancrage communautaire fort à Ambahikily et Antongo Vaovao.')
h2('Tâche 1.1 : Ciblage, analyse de profil et mobilisation des incubés')
bullets([
 'Affiner les critères d\'éligibilité au programme d\'incubation avec l\'équipe technique de la FAO et l\'UGP TEFIALA.',
 'Mener les missions de sensibilisation et de mobilisation dans les deux communes, en partenariat avec les autorités locales et les OP.',
 'Conduire un processus de sélection structuré (analyse de profil, grille de notation) pour retenir les 32 incubés engagés dans les chaînes de valeurs cibles.',
])
h2('Tâche 1.2 : Conception et animation des bootcamps de formation')
para('Cinq bootcamps de 3 jours chacun (5 jours avec déplacements, 2 à 3 personnels de la SAE mobilisés par session), conformément au plan de travail de l\'Annexe A :')
table(['Bootcamp', 'Thématique', 'Durée'], [
 ['Bootcamp 1', 'Gouvernance : fonctionnement d\'une coopérative, droits et devoirs des membres, règlement intérieur, prise de décision collective', '3 jours'],
 ['Bootcamp 2', 'Esprit entrepreneurial : créativité, confiance en soi, autonomie et résilience', '3 jours'],
 ['Bootcamp 3', 'Plan d\'affaires et gestion financière : plan marketing, plan opérationnel, comptabilité simplifiée, budget prévisionnel, épargne', '3 jours'],
 ['Bootcamp 4', 'Marketing et commercialisation : analyse et cartographie des marchés, vente groupée, négociation, labellisation, plan marketing collectif', '3 jours'],
 ['Bootcamp 5', 'Accès au financement : IMF, banques, projets, subventions, GVEC ; préparation de la demande de financement, négociation avec les financeurs', '3 jours'],
], widths=[28, 105, 25])
para('Les contenus sont complétés par des modules additionnels adaptés aux expertises de CARSO, avec des méthodes interactives : études de cas, apprentissage entre pairs, exercices pratiques et missions commerciales réelles.')
h2('Tâche 1.3 : Mentorat et coaching personnalisé')
bullets([
 'Coaching final (2 jours) : diagnostic final, coaching sur plan stratégique à 1 an, pitch final devant bailleurs locaux, mise en réseau.',
 'Suivi (8 jours) : adoption des acquis, journal de compte, rôles dans l\'organisation, documents financiers à jour.',
 'Mentoring (10 jours, dont 2 sur site et 8 à distance à raison de 2 séances de 2 heures par mois) : success stories, master class, communauté de pratique.',
])
h2('Appui à la commercialisation et mise en réseau')
para('Appui des incubés à la participation à des événements de mise en réseau et commerciaux (foires régionales et nationales), et mise en relation avec les acheteurs et transformateurs des chaînes de valeurs ciblées.')
h2('Coordination avec la FAO et l\'UGP TEFIALA')
para('Désignation d\'un point focal dédié, interlocuteur principal de la FAO et de l\'UGP TEFIALA ; participation aux réunions de suivi, rapports d\'avancement périodiques et sessions de retour d\'expérience. Toute révision de stratégie ou de périmètre est soumise à l\'approbation écrite de la FAO avant application.')

# ---------- 4. PLANNING ----------
h1('4. Plan de travail et chronogramme prévisionnel')
para('Durée : 10 mois au maximum à compter de la signature du contrat. Le chronogramme définitif sera établi avec la FAO en tenant compte des saisons culturales.')
table(['Phase', 'Activités', 'Période indicative', 'Résultats attendus'], [
 ['1. Cadrage et mobilisation', 'Plan de travail détaillé, affinage des critères, sensibilisation, ciblage et sélection des 32 incubés', 'Mois 1', 'Rapport initial ; premier rapport d\'étape avec listes de participants'],
 ['2. Formation (bootcamps 1 à 5)', 'Conception des modules et animation des 5 bootcamps de 3 jours dans les deux communes', 'Mois 2 à 6', 'Bootcamps réalisés ; premiers plans d\'affaires'],
 ['3. Coaching et mentoring', 'Coaching final, suivi de l\'adoption des acquis, mentoring à distance, communauté de pratique', 'Mois 5 à 9', 'Plans stratégiques consolidés ; journal de suivi tenu'],
 ['4. Accès au marché', 'Mise en relation avec acheteurs et transformateurs, participation aux foires, appui à la contractualisation', 'Mois 6 à 10', 'Mises en relation effectives ; préparation à l\'investissement'],
 ['5. Capitalisation et clôture', 'Documentation des réussites, rapport final et rapprochement financier', 'Mois 10', 'Rapport final approuvé'],
], widths=[32, 62, 26, 50])

# ---------- 5. ÉQUIPE ----------
h1('5. Équipe proposée')
para('L\'équipe respecte la composition minimale exigée par l\'appel. Les personnes nommées et leurs CV seront joints au dossier de soumission. **(à confirmer : identité des personnes proposées et disponibilité sur la période d\'incubation)**')
table(['Poste', 'Attributions principales', 'Volume', 'Qualifications minimales exigées'], [
 ['Chef de mission (1)', 'Point focal FAO/UGP ; suivi global du programme, management de l\'équipe et des incubés ; réunions et missions de supervision ; transmission des rapports', '50 HJ', 'Master en agronomie, économie, management de projet ou équivalent ; 3 ans d\'expérience en accompagnement de porteurs de projet (secteur agricole, forestier, économie bleue) ; 3 ans en développement de chaînes de valeurs ; expérience PTF ; maîtrise du français, bon anglais'],
 ['Formateurs (2 : principal et accompagnateur)', 'Conduite des formations selon les exigences et standards du programme ; suivi et coaching des incubés', '40 HJ', 'Bac+3 en agronomie, gestion, marketing, entrepreneuriat ou équivalent ; 3 ans en formation et accompagnement d\'entreprises agricoles ou environnementales ; montage et analyse de plans d\'affaires ; maîtrise du dialecte local (Masikoro, Vezo)'],
 ['Assistant administratif et logistique (1)', 'Organisation de la logistique des séances de formation', '35 HJ', 'Bac+3 en administration ou équivalent ; expérience d\'organisation de formation en milieu rural ; maîtrise du dialecte local'],
], widths=[30, 48, 16, 76])
para('Tout changement de personnel clé sera préalablement approuvé par le projet TEFIALA, conformément aux clauses de l\'appel.')

# ---------- 6. MOYENS ----------
h1('6. Moyens et logistique')
bullets([
 'Ancrage régional : CARSO est installé à la CCI de Toliara, dans la région Atsimo-Andrefana, l\'une des deux régions d\'intervention du Projet TEFIALA exigées pour les SAE.',
 'Local et infrastructures pour l\'accueil des séances de partage avec les mentors et de réseautage.',
 'Moyens de déplacement vers Morombe, Ambahikily et Antongo Vaovao : **(à préciser : véhicule, motos, matériel informatique et tablettes de collecte disponibles)**.',
 'Réseau de formateurs et de mentors spécialisés dans les secteurs agricole, forestier et de l\'économie bleue : **(à confirmer : liste et CV des formateurs et mentors)**.',
])

# ---------- 7. LIVRABLES ----------
h1('7. Livrables attendus')
table(['Livrable', 'Description', 'Échéance', 'Moyen de validation'], [
 ['Rapport initial', 'Plan de travail détaillé, stratégie de mobilisation des parties prenantes, calendrier d\'adaptation du programme, mécanismes de coordination', 'Mois 1', 'Revue FAO'],
 ['Premier rapport d\'étape', 'Confirmation de l\'achèvement des activités d\'identification et de mobilisation, listes de participants', 'Fin mois 1', 'Revue FAO'],
 ['Deuxième rapport d\'étape', 'Preuves de la mise en œuvre des bootcamps, premiers résultats de la planification commerciale', 'Mois 7', 'Revue FAO'],
 ['Rapport final', 'Documentation complète : mentorat, préparation à l\'investissement, soutien post-formation, liens avec le marché, exemples de réussite', 'Mois 10', 'Revue FAO et rapprochement financier'],
], widths=[32, 70, 22, 46])
para('Chaque rapport est accompagné des pièces justificatives (listes de participants, supports de formation, photos, documents financiers, registres de coaching) et, après revue FAO, d\'un fichier de suivi des modifications et recommandations.')

# ---------- 8. SUIVI ----------
h1('8. Suivi, évaluation et qualité')
bullets([
 'Suivi des indicateurs prévisionnels définis avec la FAO : nombre de programmes d\'incubation mis en œuvre, OP participantes, bénéficiaires indirects, quantité de produits commercialisés, business plans élaborés.',
 'Reporting périodique au point focal FAO et à l\'UGP TEFIALA ; participation aux réunions d\'évaluation et aux sessions de retour d\'expérience.',
 'Mesures correctives : toute proposition de révision de la stratégie, du périmètre ou des objectifs de performance est soumise à l\'approbation écrite de la FAO avant application.',
 'Conformité aux normes FAO (administration, opérations, atteinte des résultats) lors des évaluations de conformité prévues pendant la prestation.',
])

# ---------- 9. RISQUES ----------
h1('9. Risques et mesures d\'atténuation')
table(['Risque', 'Impact', 'Mesure d\'atténuation'], [
 ['Dispersion géographique des OP et difficultés d\'accès aux communes (Morombe)', 'Retards de mobilisation et de sessions', 'Planification tenant compte des saisons et des accès ; sessions regroupées par commune ; logistique anticipée'],
 ['Saisonnalité culturale des chaînes de valeurs', 'Disponibilité réduite des incubés', 'Calendrier des bootcamps arrêté avec les OP et validé par la FAO'],
 ['Faible représentation des femmes et des jeunes', 'Non-atteinte de la cible de 50 %', 'Quotas de participation dans le ciblage ; créneaux et supports adaptés'],
 ['Changement de personnel clé', 'Perte de continuité', 'Préapprobation TEFIALA ; binômes de formateurs ; documentation des modules'],
 ['Retard de validation des rapports par la FAO', 'Décalage des tranches de paiement', 'Fichier de suivi des modifications et recommandations remis avec chaque rapport révisé'],
], widths=[48, 40, 82])

# ---------- 10. CONFORMITÉ ----------
h1('10. Matrice de conformité (synthèse)')
table(['Exigence de l\'appel', 'Réponse proposée', 'Statut'], [
 ['Acceptation écrite des conditions des Protocoles d\'Accord FAO (Annexe I)', 'Acceptation expresse dans la lettre de soumission', 'Conforme'],
 ['Entité légalement constituée à but non lucratif, preuve du statut juridique', 'CARSO, GIE ; pièces à joindre', 'À fournir'],
 ['SAE localisée dans les régions d\'intervention (Atsimo-Andrefana ou Haute Matsiatra)', 'CARSO basé à Toliara, région Atsimo-Andrefana', 'Conforme'],
 ['Réseau de formateurs, consultants en incubation et mentors (agricole, forestier, économie bleue)', 'Réseau à documenter', 'À fournir'],
 ['Expérience des programmes d\'incubation aux standards GERME et Thinkcoop', 'Références à joindre', 'À fournir'],
 ['Local avec logistique et infrastructures pour séances de mentors et réseautage', 'Local à la CCI de Toliara', 'Conforme'],
 ['Expériences réussies d\'incubation dans les régions d\'intervention', 'Références à joindre', 'À fournir'],
 ['Compte bancaire dans une banque reconnue à Madagascar', 'Coordonnées bancaires à joindre', 'À fournir'],
 ['Capacité financière jusqu\'au paiement final (20 %)', 'Justificatifs à joindre', 'À fournir'],
 ['Composition minimale de l\'équipe (chef de mission 50 HJ, 2 formateurs 40 HJ, assistant 35 HJ)', 'Équipe conforme, CV à joindre', 'À fournir'],
 ['Rapports financiers et narratifs de qualité dans les délais', 'Dispositif de reporting décrit (section 8)', 'Conforme'],
], widths=[70, 60, 30])

# ---------- 11. CONCLUSION ----------
h1('11. Conclusion')
para('CARSO propose de conduire le programme d\'incubation du Lot 2 en s\'appuyant sur son ancrage dans la région Atsimo-Andrefana, sa connaissance des opérateurs économiques locaux et une méthodologie strictement alignée sur les cinq tâches, les cibles et les livrables exigés par la FAO. L\'objectif est de livrer, en 10 mois au maximum, une cohorte de 32 incubés et 16 OP renforcées à Ambahikily et Antongo Vaovao, prêtes à affronter le marché d\'ici fin août 2026.')

# ---------- ANNEXES ----------
h1('Annexes (pièces de la Partie Technique)')
para('Pièces disponibles dans cette proposition : lettre de soumission signée, note de compréhension, méthodologie, plan de travail et chronogramme, répartition des responsabilités de l\'équipe.')
para('Pièces à fournir avant soumission : coordonnées complètes de l\'organisation et des personnes à contacter ; expériences des 5 dernières années ; CV à jour et diplômes des consultants ; attestations de travail ; documents attestant le statut à but non lucratif ; pièces de régularité légale et fiscale (Récépissé, STAT, NIF à jour) ; coordonnées bancaires.')
para('Rappel de soumission : envoi par courriel à MG-Procurement@fao.org et Menja.Razafindraibe@fao.org, au plus tard le 2 avril 2026 à 12:00 (heure de Madagascar), en objet : « RFP/2026/ULA/097 - Partenariat GCP/MAG/090/GFF : Incubation des entreprises vertes _LOT 2_Nom de l\'entité ». La proposition est envoyée en deux parties distinctes : Partie technique et Partie financière.')

doc.save('Offre technique OFFRE-TECH-L2.docx')
print('OK - document généré')
