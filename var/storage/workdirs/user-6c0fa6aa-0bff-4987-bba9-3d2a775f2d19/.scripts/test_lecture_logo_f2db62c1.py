from pathlib import Path

p = Path(r"C:\Users\Asus\Documents\CARSO_AI\backend\var\storage\carso\workdir\6c0fa6aa-0bff-4987-bba9-3d2a775f2d19\58c97478-76ba-4eb0-bdcc-acf2bb36c766\WhatsApp Image 2026-11-13 at 11.21.46 (4).jpeg")
print("existe:", p.exists())
if p.exists():
    b = p.read_bytes()
    print("taille:", len(b))
    print("entete:", b[:4])
try:
    import PIL
    print("PIL:", PIL.__version__)
except Exception as e:
    print("PIL absent:", e)
