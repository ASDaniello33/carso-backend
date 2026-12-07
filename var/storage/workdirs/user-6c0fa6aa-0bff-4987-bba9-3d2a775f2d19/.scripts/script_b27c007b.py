# Analyse des projets listés sur les 2 sites web de CARSO
# Données extraites des lectures des deux sites (carso.ichtus-it.fr et carso.mg)

projets = [
    "Vente artisanat",
    "Production de fois gras, magret, cuisse et carcasse de canard",
    "Unité de fabrication de farine de manioc (Mitsinjo Betanimena)",
    "Unité de transformation de banane",
    "MORINGA DU SUD : transformation de feuilles de Moringa",
    "Unité de production d'huile de ricin",
    "Production et transformation de stevia",
    "Ferme de verger (Antanilehibe)",
    "Valorisation du romba - huile essentielle",
    "Unité d'extraction d'huile et jus de baobab",
    "Atelier de production d'huile de ricin (kinagna)",
    "Unité de transformation de manioc en poudre (nouille)",
    "Extension site mils, pois du cap, lentilles (Antanimieva)",
    "Transformation de tomate",
    "Aquaculture intégrée poisson-canard (Mampanarivo)",
    "Ferme piscicole (Bezaha)",
    "Transformation de fruits de baobab (poudre, huile, savon)",
    "Extension ferme vache laitière PRN (Miary)",
    "Extraction et transformation de fibre de bananier",
    "Transformation de dattes et plantation palmiers dattiers",
    "Production de savon barre à partir d'huile essentielle",
    "Unité de transformation de patate douce en chips",
    "Unité de production fourrage (Toliara)",
    "Elevage caprin pour saucisse chipolata",
    "Transformation de maïs, manioc, patates douces en farine",
    "Transformation de fruit de dattier (datte, vinaigre)",
    "Unité de transformation de banane (Ankililoaka)",
    "TELECOM : plantation de sisal et production de fibres",
    "Elevage de tilapia monosexe mâle",
    "Unité de transformation en charcuterie et farine de poisson",
    "Unité de transformation de manioc en poudre (nouille)",
    "Unité de transformation de fromage",
    "MORINGASY",
    "Eco-développeur à Océanne et pêche",
    "Elevage Porcine",
    "Unité de transformation de fromage du sud",
    "Unité de fumage et vente de poissons fumés (Tsiadamba)",
]

organisations = [
    "Organisation Paysanne", "Organisation rurale", "Association Eco Gascar",
    "Coopérative Avotra Boeny", "Organisation Paysanne TTM", "Coopérative TEHANJARY",
    "FIMMA", "Coopérative VONONA", "Association FIAROVANA",
    "Coopérative Tantsaha Fitaratra", "ASSOCIATION MAMIRATRA", "TANTSAHA MIKAROKA",
    "Bô Gasy Saveur", "BIO416", "TETIKASA FANAMBY", "MANANKERY",
    "Association TSIALAKO", "VOI TIA ALA MAINTSO", "SOA MPANDRARY",
    "Ravikazo tsy mihantrana",
]

# Catégorisation des projets
def categoriser(projet):
    p = projet.lower()
    if any(k in p for k in ["élevage", "canard", "vache", "caprin", "tilapia", "porcine", "piscicole", "aquaculture", "poisson", "foie gras"]):
        return "Élevage"
    if any(k in p for k in ["verger", "sisal", "palmiers", "mils", "fourrage", "plantation"]):
        return "Agriculture / plantations"
    if any(k in p for k in ["transformation", "farine", "huile", "savon", "jus", "chips", "fromage", "charcuterie", "vinaigre", "nouille", "essentielle", "fibre", "fumage", "moringa", "stevia", "baobab", "tomate", "dattes", "patate", "manioc", "banane", "artisanat"]):
        return "Transformation agroalimentaire"
    return "Autre"

from collections import Counter
cat = Counter(categoriser(p) for p in projets)

print("=== PROJETS ===")
print("Total projets:", len(projets))
for c, n in cat.most_common():
    print(f"  {c}: {n}")

print("\n=== ORGANISATIONS ===")
print("Total organisations:", len(organisations))

# Types d'organisations
def type_org(o):
    o = o.lower()
    if "coopérative" in o or "cooperative" in o: return "Coopérative"
    if "association" in o: return "Association"
    if "organisation" in o: return "Organisation"
    return "Autre"
org_types = Counter(type_org(o) for o in organisations)
print("Types d'organisations:")
for t, n in org_types.most_common():
    print(f"  {t}: {n}")

# Valeurs des sites
print("\n=== VALEURS (site 1: ichtus-it.fr) ===")
print("Rigueur, Innovation sociale, Satisfaction clientèles, Efficacité")
print("=== VALEURS (site 2: carso.mg) ===")
print("Innovation, Professionnalisme, Satisfaction Client")