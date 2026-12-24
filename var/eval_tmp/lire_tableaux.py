import sys, zipfile, re
from xml.etree import ElementTree as ET
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
chemin = sys.argv[1]
with zipfile.ZipFile(chemin) as z:
    xml = z.read("word/document.xml").decode("utf-8")
racine = ET.fromstring(xml)
for i, tbl in enumerate(racine.iter(W+"tbl"), 1):
    print(f"=== TABLEAU {i}")
    for j, tr in enumerate(tbl.findall(W+"tr"), 1):
        cellules = []
        for tc in tr.findall(W+"tc"):
            texte = "".join(t.text or "" for t in tc.iter(W+"t"))
            cellules.append(texte)
        est_entete = tr.find(f"{W}trPr/{W}tblHeader") is not None
        gris = [ (tc.find(f"{W}tcPr/{W}shd").get(W+"fill") if tc.find(f"{W}tcPr/{W}shd") is not None else "-") for tc in tr.findall(W+"tc")]
        print(f"  L{j}{' [tblHeader]' if est_entete else ''}: {cellules}  fonds={gris}")
