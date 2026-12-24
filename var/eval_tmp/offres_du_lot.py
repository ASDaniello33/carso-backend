import sys
sys.path.insert(0, r"C:\Users\Asus\Documents\CARSO_AI\backend")
from sqlalchemy import text
from app.infrastructure.database import SessionLocal

with SessionLocal() as s:
    for r in s.execute(text("""
        select o.id, o.type, o.statut, o.titre, o.cree_le
        from offres o where o.lot_id = :lot order by o.cree_le
    """), {"lot": "df5c5116-4407-4c20-b006-846d671a2272"}):
        print(r)
    print("---")
    for r in s.execute(text("""
        select l.id, l.titre, a.id as appel_id, a.reference
        from lots l left join appels a on a.id = l.appel_id where l.id = :lot
    """), {"lot": "df5c5116-4407-4c20-b006-846d671a2272"}):
        print(r)
