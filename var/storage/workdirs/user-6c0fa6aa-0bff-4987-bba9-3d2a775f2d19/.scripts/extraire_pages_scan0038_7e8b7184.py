from pathlib import Path
from pypdf import PdfReader

base = Path('..')
pdfs = sorted(base.rglob('*.pdf'))
print("PDF trouves:", [str(p) for p in pdfs])

out = Path('sorties')
out.mkdir(exist_ok=True)

try:
    from PIL import Image
    HAS_PIL = True
except Exception:
    HAS_PIL = False
print("PIL disponible:", HAS_PIL)

produits = []
for p in pdfs:
    try:
        r = PdfReader(str(p))
        print(p.name, "pages:", len(r.pages))
        for i, page in enumerate(r.pages, 1):
            txt = (page.extract_text() or '').strip()
            print(f"  page {i}: texte={len(txt)} caracteres")
            n = 0
            try:
                imgs = list(page.images)
            except Exception as e:
                imgs = []
                print("    extraction images impossible:", repr(e))
            for img in imgs:
                n += 1
                dest = out / f"scan0038_p{i}_{n}.png"
                try:
                    if HAS_PIL:
                        from io import BytesIO
                        im = Image.open(BytesIO(img.data))
                        if im.mode not in ('RGB', 'L'):
                            im = im.convert('RGB')
                        im.save(dest, 'PNG')
                    else:
                        dest = out / f"scan0038_p{i}_{n}.bin"
                        dest.write_bytes(img.data)
                except Exception as e:
                    print("    image non convertie:", repr(e))
                    continue
                produits.append(dest)
                print(f"    image {n}: {len(img.data)} octets -> {dest.name} ({dest.stat().st_size} octets)")
    except Exception as e:
        print("ERREUR", p.name, repr(e))

print("FICHIERS:", [str(x) for x in produits])