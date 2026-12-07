from pathlib import Path
try:
    from PIL import Image
    for nom in ["logo_220.jpg", "logo_260.jpg", "logo_300.jpg", "logo_cover.jpg"]:
        p = Path(nom)
        if p.exists():
            im = Image.open(p)
            print(nom, im.size, im.mode, p.stat().st_size)
except Exception as e:
    print("erreur PIL:", e)
