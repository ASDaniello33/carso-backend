from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from lxml import etree

# Palette "Ocean Depths" (skill design-anthropic, section 5)
ENCRE   = RGBColor(0x1a, 0x23, 0x32)
ACCENT  = RGBColor(0x2d, 0x8b, 0x8b)
SECOND  = RGBColor(0xa8, 0xda, 0xdc)
FOND    = RGBColor(0xf1, 0xfa, 0xee)
BLANC   = RGBColor(0xff, 0xff, 0xff)

prs = Presentation()
prs.slide_width  = Inches(13.333)
prs.slide_height = Inches(7.5)
BLANK = prs.slide_layouts[6]
W, H = prs.slide_width, prs.slide_height

def set_anim(slide, kind):
    xml = {
        'fade': '<p:transition xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" spd="med"><p:fade/></p:transition>',
        'push': '<p:transition xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" spd="med"><p:push dir="l"/></p:transition>',
        'wipe': '<p:transition xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" spd="med"><p:wipe dir="d"/></p:transition>',
    }[kind]
    slide.element.append(etree.fromstring(xml))

def bg(slide, color):
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = color

def box(slide, x, y, w, h, fill=None, line=None, shape=MSO_SHAPE.RECTANGLE):
    s = slide.shapes.add_shape(shape, x, y, w, h)
    if fill is None:
        s.fill.background()
    else:
        s.fill.solid(); s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line; s.line.width = Pt(1)
    s.shadow.inherit = False
    return s

def txt(slide, x, y, w, h, text, size, color=ENCRE, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, italic=False):
    tb = slide.shapes.add_textbox(x, y, w, h)
    tf = tb.text_frame; tf.word_wrap = True; tf.vertical_anchor = anchor
    lines = text.split("\n")
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        r = p.add_run(); r.text = line
        r.font.size = Pt(size); r.font.bold = bold; r.font.italic = italic
        r.font.color.rgb = color; r.font.name = "Calibri"
    return tb

def bullets(slide, x, y, w, h, items, size=18, color=ENCRE, gap=8):
    tb = slide.shapes.add_textbox(x, y, w, h)
    tf = tb.text_frame; tf.word_wrap = True
    for i, (head, body) in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(gap)
        r1 = p.add_run(); r1.text = head + " : "
        r1.font.size = Pt(size); r1.font.bold = True; r1.font.color.rgb = ACCENT; r1.font.name = "Calibri"
        r2 = p.add_run(); r2.text = body
        r2.font.size = Pt(size); r2.font.color.rgb = color; r2.font.name = "Calibri"
    return tb

def notes(slide, text):
    slide.notes_slide.notes_text_frame.text = text

def footer(slide, n):
    txt(slide, Inches(0.6), H - Inches(0.55), Inches(6), Inches(0.35),
        "CARSO - Centre d'Affaires de la Region Sud-Ouest", 10, SECOND)
    txt(slide, W - Inches(1.2), H - Inches(0.55), Inches(0.6), Inches(0.35),
        str(n), 10, SECOND, align=PP_ALIGN.RIGHT)

# ---------- 1 : couverture ----------
s = prs.slides.add_slide(BLANK); bg(s, ENCRE)
box(s, 0, 0, Inches(0.35), H, fill=ACCENT)
txt(s, Inches(1.1), Inches(1.5), Inches(10), Inches(0.5),
    "PRESENTATION INSTITUTIONNELLE", 16, SECOND, bold=True)
txt(s, Inches(1.1), Inches(2.1), Inches(11), Inches(1.6), "CARSO", 96, BLANC, bold=True)
txt(s, Inches(1.1), Inches(3.7), Inches(10.5), Inches(1.2),
    "Centre d'Affaires de la Region Sud-Ouest", 30, SECOND)
txt(s, Inches(1.1), Inches(4.5), Inches(10.5), Inches(0.8),
    "Accompagner les operateurs economiques de l'Atsimo-Andrefana", 20, BLANC)
txt(s, Inches(1.1), Inches(6.2), Inches(11), Inches(0.9),
    "GIE installe a la CCI de Toliara - Tsimenatsy, Toliara 1, Madagascar\ncarso@carso.mg  |  +261 34 61 496 36  |  carso.mg", 13, SECOND)
notes(s, "Diapositive d'ouverture : nommer le CARSO et son ancrage a la CCI de Toliara.")
set_anim(s, 'fade')

# ---------- 2 : qui sommes-nous ----------
s = prs.slides.add_slide(BLANK); bg(s, FOND)
box(s, 0, 0, W, Inches(1.3), fill=ENCRE)
txt(s, Inches(0.6), Inches(0.35), Inches(11), Inches(0.7), "Qui sommes-nous ?", 36, BLANC, bold=True)
bullets(s, Inches(0.8), Inches(1.9), Inches(11.7), Inches(4.6), [
    ("CARSO", "Centre d'Affaires de la Region Sud-Ouest, un groupement d'interet economique (GIE) base a la CCI de Toliara."),
    ("Origine", "ne du programme MIARY, avec le projet PIC (Poles Integres de Croissance)."),
    ("Zone d'intervention", "la region Atsimo-Andrefana, la plus vaste de Madagascar."),
    ("Publics", "entrepreneurs, PME/PMI, start-up, porteurs de projets et operateurs economiques."),
], size=20)
footer(s, 2); notes(s, "Ancrage local : CCI de Toliara, origine MIARY/PIC, vocation regionale.")
set_anim(s, 'push')

# ---------- 3 : mission ----------
s = prs.slides.add_slide(BLANK); bg(s, FOND)
box(s, 0, 0, W, Inches(1.3), fill=ENCRE)
txt(s, Inches(0.6), Inches(0.35), Inches(11), Inches(0.7), "Notre mission", 36, BLANC, bold=True)
txt(s, Inches(0.8), Inches(1.7), Inches(11.7), Inches(0.7),
    "Transformer le potentiel local en moteur de developpement economique durable.", 20, ACCENT, bold=True)
cards = [
    ("Accompagnement", "du diagnostic au developpement de l'entreprise"),
    ("Competences", "formations et coaching des entrepreneurs"),
    ("Appui strategique", "montage de projets, business plans, acces aux marches"),
    ("Animation", "mise en relation des acteurs de la region"),
]
cw = Inches(2.85); gap = Inches(0.25); x0 = Inches(0.8)
for i, (t, d) in enumerate(cards):
    x = x0 + i * (cw + gap)
    box(s, x, Inches(2.8), cw, Inches(3.2), fill=BLANC, line=SECOND)
    box(s, x, Inches(2.8), cw, Inches(0.12), fill=ACCENT)
    txt(s, x + Inches(0.2), Inches(3.15), cw - Inches(0.4), Inches(0.9), t, 19, ENCRE, bold=True)
    txt(s, x + Inches(0.2), Inches(4.1), cw - Inches(0.4), Inches(1.7), d, 15, ENCRE)
footer(s, 3); notes(s, "Quatre piliers : accompagnement, competences, strategie, animation.")
set_anim(s, 'push')

# ---------- 4 : services ----------
s = prs.slides.add_slide(BLANK); bg(s, FOND)
box(s, 0, 0, W, Inches(1.3), fill=ENCRE)
txt(s, Inches(0.6), Inches(0.35), Inches(11), Inches(0.7), "Nos services", 36, BLANC, bold=True)
bullets(s, Inches(0.8), Inches(1.9), Inches(11.7), Inches(4.6), [
    ("Formation", "modules en entrepreneuriat et gestion, adaptes aux besoins locaux."),
    ("Coaching", "diagnostic de l'entreprise, recommandations, suivi individuel."),
    ("Conseil", "business plan, montage de projets, prospection de marches."),
    ("Mise en relation", "rencontres B2B, dialogue public-prive, partenariats."),
], size=20)
footer(s, 4); notes(s, "Detailer chaque service avec un exemple concret si l'auditoire le demande.")
set_anim(s, 'push')

# ---------- 5 : ancrage regional ----------
s = prs.slides.add_slide(BLANK); bg(s, ENCRE)
box(s, 0, 0, W, Inches(1.3), fill=ACCENT)
txt(s, Inches(0.6), Inches(0.35), Inches(11), Inches(0.7), "Notre ancrage regional", 36, BLANC, bold=True)
txt(s, Inches(0.8), Inches(2.0), Inches(11.7), Inches(1.0),
    "Une presence au coeur de l'Atsimo-Andrefana, region de plus de 1,7 million d'habitants (recensement 2018).",
    22, BLANC, bold=True)
bullets(s, Inches(0.8), Inches(3.3), Inches(11.7), Inches(3.0), [
    ("Bureau", "CCI de Toliara, Tsimenatsy, Toliara 1."),
    ("Connaissance", "fines de l'environnement entrepreneurial du Sud-Ouest."),
    ("Collaboration", "avec les institutions regionales et les partenaires techniques et financiers."),
], size=19, color=BLANC)
footer(s, 5); notes(s, "Chiffre de population : recensement 2018, source publique. A actualiser si besoin.")
set_anim(s, 'wipe')

# ---------- 6 : animation economique ----------
s = prs.slides.add_slide(BLANK); bg(s, FOND)
box(s, 0, 0, W, Inches(1.3), fill=ENCRE)
txt(s, Inches(0.6), Inches(0.35), Inches(12), Inches(0.7),
    "Un acteur reconnu de l'animation economique", 32, BLANC, bold=True)
txt(s, Inches(0.8), Inches(1.7), Inches(11.7), Inches(0.7),
    "Rencontre B2B \"Miaramiketriky Export\", Toliara, decembre 2025.", 20, ACCENT, bold=True)
box(s, Inches(0.8), Inches(2.6), Inches(3.4), Inches(2.6), fill=BLANC, line=SECOND)
txt(s, Inches(0.8), Inches(2.9), Inches(3.4), Inches(1.2), "150", 60, ACCENT, bold=True, align=PP_ALIGN.CENTER)
txt(s, Inches(0.8), Inches(4.2), Inches(3.4), Inches(0.8), "operateurs reunis", 16, ENCRE, align=PP_ALIGN.CENTER)
bullets(s, Inches(4.6), Inches(2.7), Inches(7.9), Inches(3.4), [
    ("Lieu", "Jardin de la Mer de Toliara, chaine de valeur de l'exportation."),
    ("Organisation", "CARSO avec le cabinet Esprit d'Entreprise (Ede)."),
    ("Objectif", "identifier les besoins et les offres, clarifier les procedures a l'exportation."),
    ("Partenaires", "ministere du Commerce et de l'Industrialisation, EDBM, Projet d'Amenagement des Corridors et de Facilitation du Commerce."),
], size=17)
txt(s, Inches(0.8), Inches(6.4), Inches(11.7), Inches(0.5),
    "Source : L'Express de Madagascar, 9 decembre 2025.", 11, ENCRE, italic=True)
footer(s, 6); notes(s, "Illustrer la capacite du CARSO a mobiliser les acteurs regionaux.")
set_anim(s, 'push')

# ---------- 7 : partenariat ----------
s = prs.slides.add_slide(BLANK); bg(s, FOND)
box(s, 0, 0, W, Inches(1.3), fill=ENCRE)
txt(s, Inches(0.6), Inches(0.35), Inches(11), Inches(0.7), "Notre contexte de partenariat", 36, BLANC, bold=True)
bullets(s, Inches(0.8), Inches(1.9), Inches(11.7), Inches(4.6), [
    ("Programme MIARY", "soutien aux entrepreneurs selectionnes sur une base competitive, agribusiness et tourisme."),
    ("Projet PIC", "Poles Integres de Croissance : croissance inclusive et durable de l'Atsimo-Andrefana."),
    ("Forum economique regional", "Toliara, juillet 2025 : integrer les PME locales dans les chaines de valeur, priorite confirmee."),
], size=20)
txt(s, Inches(0.8), Inches(6.4), Inches(11.7), Inches(0.5),
    "Sources : pic.mg (juillet 2025) et fidev.mg (programme MIARY).", 11, ENCRE, italic=True)
footer(s, 7); notes(s, "Sources : pic.mg et fidev.mg.")
set_anim(s, 'push')

# ---------- 8 : atouts ----------
s = prs.slides.add_slide(BLANK); bg(s, FOND)
box(s, 0, 0, W, Inches(1.3), fill=ENCRE)
txt(s, Inches(0.6), Inches(0.35), Inches(11), Inches(0.7), "Pourquoi travailler avec le CARSO ?", 36, BLANC, bold=True)
atouts = [
    ("Proximite", "un interlocuteur local qui connait les realites du terrain"),
    ("Expertise", "des formateurs-coach et des outils eprouves en entrepreneuriat"),
    ("Reseau", "institutions, partenaires financiers et operateurs de la region"),
    ("Impact", "un accompagnement oriente resultats : entreprises et emplois"),
]
cw = Inches(5.7); ch = Inches(2.2)
for i, (t, d) in enumerate(atouts):
    x = Inches(0.8) + (i % 2) * (cw + Inches(0.3))
    y = Inches(1.9) + (i // 2) * (ch + Inches(0.3))
    box(s, x, y, cw, ch, fill=BLANC, line=SECOND)
    box(s, x, y, Inches(0.12), ch, fill=ACCENT)
    txt(s, x + Inches(0.35), y + Inches(0.25), cw - Inches(0.6), Inches(0.6), t, 21, ACCENT, bold=True)
    txt(s, x + Inches(0.35), y + Inches(0.95), cw - Inches(0.6), Inches(1.1), d, 16, ENCRE)
footer(s, 8); notes(s, "Synthese des atouts : proximite, expertise, reseau, impact.")
set_anim(s, 'wipe')

# ---------- 9 : contact ----------
s = prs.slides.add_slide(BLANK); bg(s, ENCRE)
box(s, 0, 0, Inches(0.35), H, fill=ACCENT)
txt(s, Inches(1.1), Inches(1.3), Inches(10), Inches(0.9), "Nous contacter", 44, BLANC, bold=True)
bullets(s, Inches(1.1), Inches(2.6), Inches(10.5), Inches(2.8), [
    ("Adresse", "CCI de Toliara, Tsimenatsy, Toliara 1, Madagascar"),
    ("E-mail", "carso@carso.mg"),
    ("Telephone", "+261 34 61 496 36"),
    ("Site web", "carso.mg"),
], size=20, color=BLANC)
txt(s, Inches(1.1), Inches(5.9), Inches(11), Inches(0.8),
    "Ensemble, faisons de l'Atsimo-Andrefana un pole de croissance inclusive.", 22, SECOND, bold=True)
notes(s, "Cloture : inviter l'auditoire a prendre contact.")
set_anim(s, 'fade')

prs.save("presentation_carso.pptx")
print("OK - 9 diapositives, transitions incluses")