import base64, io
from pathlib import Path
from PIL import Image, ImageChops, ImageStat

orig = Image.open(io.BytesIO(base64.b64decode(Path("logo_b64.txt").read_text(encoding="utf-8").strip()))).convert("RGB")
print("original:", orig.size)

for nom in ["logo_220.jpg", "logo_260.jpg", "logo_300.jpg", "logo_cover.jpg"]:
    im = Image.open(nom).convert("RGB")
    ref = orig.resize(im.size, Image.LANCZOS)
    diff = ImageChops.difference(ref, im)
    stat = ImageStat.Stat(diff)
    mad = sum(stat.mean) / 3
    print(nom, im.size, "MAD moyen vs original redimensionne:", round(mad, 2))
