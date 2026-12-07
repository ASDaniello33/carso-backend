import base64, io
from pathlib import Path
from PIL import Image

orig = Image.open(io.BytesIO(base64.b64decode(Path("logo_b64.txt").read_text(encoding="utf-8").strip()))).convert("RGB")

# couleurs dominantes du logo (palette CARSO)
q = orig.resize((160, 160)).quantize(colors=6, method=Image.MEDIANCUT).convert("RGB")
compte = {}
for px in q.getdata():
    compte[px] = compte.get(px, 0) + 1
top = sorted(compte.items(), key=lambda kv: -kv[1])[:6]
print("couleurs dominantes:", [(f"#{r:02X}{g:02X}{b:02X}", n) for (r, g, b), n in top])

# version dediee a l'affiche
logo = orig.resize((420, 420), Image.LANCZOS)
logo.save("logo_affiche.jpg", "JPEG", quality=88, optimize=True)
b = Path("logo_affiche.jpg").read_bytes()
print("logo_affiche.jpg octets:", len(b))
print("---BASE64---")
print(base64.b64encode(b).decode("ascii"))
print("---FIN---")
