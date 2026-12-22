from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

pages = [
    "brochure-trifold-page1-complete.png",
    "brochure-trifold-page2-complete.png",
    "brochure-trifold-page3-comprehension.png",
    "brochure-trifold-page4-methodologie.png",
    "brochure-trifold-page5-equipe-moyens.png",
    "brochure-trifold-page6-planning-livrables.png",
    "brochure-trifold-page7-risques-conclusion.png",
]

w, h = A4
c = canvas.Canvas("Offre technique OFFRE-TECH-L4 Paysage Ranomainty - brochure trifold.pdf", pagesize=A4)
for p in pages:
    c.drawImage(ImageReader(p), 0, 0, width=w, height=h)
    c.showPage()
c.save()
print("PDF cree, 7 pages")