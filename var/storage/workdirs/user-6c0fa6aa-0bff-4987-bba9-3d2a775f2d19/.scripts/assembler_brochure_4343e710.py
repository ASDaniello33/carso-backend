from fpdf import FPDF

pdf = FPDF(orientation="P", unit="mm", format="A4")
pdf.set_auto_page_break(False)
pages = ["p1.png","p2.png","p3.png","p4.png","p5.png","p6.png","p7.png"]
for p in pages:
    pdf.add_page()
    pdf.image(p, x=0, y=0, w=210, h=297)
pdf.output("Offre technique OFFRE-TECH-L4 Paysage Ranomainty - brochure trifold.pdf")
print("OK, pages:", len(pages))