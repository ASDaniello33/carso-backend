import sys, zipfile
from xml.etree import ElementTree as ET
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
chemin = sys.argv[1]
with zipfile.ZipFile(chemin) as z:
    racine = ET.fromstring(z.read("word/document.xml").decode("utf-8"))
for i, tbl in enumerate(racine.iter(W+"tbl"), 1):
    premiere = tbl.find(W+"tr")
    if premiere is None or premiere.find(f"{W}trPr/{W}tblHeader") is None:
        continue
    print(f"=== TABLEAU {i} ligne d'en-tete")
    for tc in premiere.findall(W+"tc")[:2]:
        rpr = tc.find(f".//{W}r/{W}rPr")
        print("  xml cellule:", ET.tostring(tc, encoding="unicode")[:700])
