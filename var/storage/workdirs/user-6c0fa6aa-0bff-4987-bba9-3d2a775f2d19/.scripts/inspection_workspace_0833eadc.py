import base64, hashlib
from pathlib import Path

for nom in ["index.html", "logo_b64.txt", "logo_cover_b64.txt"]:
    p = Path(nom)
    print("==", nom, "existe:", p.exists(), "taille:", p.stat().st_size if p.exists() else None)

b64 = Path("logo_b64.txt").read_text(encoding="utf-8").strip()
print("longueur b64:", len(b64), "prefixe:", b64[:40])
data = base64.b64decode(b64)
print("octets decodes:", len(data), "magic:", data[:4], "sha1:", hashlib.sha1(data).hexdigest())

b64c = Path("logo_cover_b64.txt").read_text(encoding="utf-8").strip()
dc = base64.b64decode(b64c)
print("cover octets:", len(dc), "magic:", dc[:4])

html = Path("index.html").read_text(encoding="utf-8", errors="replace")
print("--- index.html (3000 premiers caracteres) ---")
print(html[:3000])
