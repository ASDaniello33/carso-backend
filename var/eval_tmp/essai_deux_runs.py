"""Deux runs réels de l'agent générateur sur le dossier FID.

Run 1 : offre sans modèle d'organisation (génération libre).
Run 2 : offre dans le modèle DOCX de l'organisation FID.

Puis relève les fichiers produits dans le stockage, leur taille et leur texte.
"""

from __future__ import annotations

import json
import os
import sys
import time
import unicodedata
import urllib.error
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

BACKEND = Path(r"C:\Users\Asus\Documents\CARSO_AI\backend")
sys.path.insert(0, str(BACKEND))
os.chdir(BACKEND)

import scripts.run_agent_eval_offre_fid as base  # noqa: E402

LOT = "df5c5116-4407-4c20-b006-846d671a2272"
APPEL = "ba227e3f-0df4-4546-9ba6-fcf802c0e036"
ORG = "13382ac8-d3ef-4cb1-a1ed-9d6c5da306d0"

SANS_MODELE = f"""Produis l'offre technique du lot {LOT} de l'appel {APPEL}
(FID, AMI N°59/AMI/FID/FSR/SQC_CAB_FORM_IA), SANS utiliser de modèle
d'organisation.

N'appelle ni copier_modele_document, ni les outils de modèle : produit le
document avec generer_document_professionnel(format='docx'), en design libre.

Contenu exigé par les termes de référence, sans rien inventer :
- le public et les volumes : deux vagues, environ 24 participants pour la vague
  SI/PSE et environ 30 pour la vague Directeurs/Chefs de service/Responsables ;
- la durée : sept jours ouvrables au total, dont quatre (04) jours pour la
  vague 1 et trois (03) jours pour la vague 2 ;
- les six livrables attendus, dont la note méthodologique et la note de bonnes
  pratiques ;
- le programme par vague et le format présentiel, pratique et participatif.

Titre du document : « Offre technique — lot {LOT} ». Ancre : offre du lot.

À la fin, indique le nom du document produit et son identifiant.
"""


def _texte_docx(chemin: Path) -> list[str]:
    partie = "word/document.xml"
    with zipfile.ZipFile(chemin) as archive:
        if partie not in archive.namelist():
            return []
        racine = ET.fromstring(archive.read(partie))
    balise = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    lignes: list[str] = []
    for paragraphe in racine.iter(f"{balise}p"):
        contenu = "".join((t.text or "") for t in paragraphe.iter(f"{balise}t")).strip()
        if contenu:
            lignes.append(contenu)
    return lignes


def _run(token: str, consigne: str, etiquette: str) -> dict:
    thread_id = f"essai-{etiquette}-{int(time.time())}"
    debut = time.time()
    lot: list[dict] = []
    outils: list[str] = []
    textes: list[str] = []
    erreurs: list[str] = []
    try:
        evenements, _ = base._run_avec_reprise(
            token, consigne, thread_id=thread_id, run_id=f"{thread_id}-0"
        )
    except urllib.error.HTTPError as exc:
        return {"etiquette": etiquette, "http": exc.code, "erreurs": [str(exc)]}

    total = list(evenements)
    for tour in range(1, 13):
        interruptions = base._interrupts(evenements)
        if not interruptions:
            break
        resume = [
            {
                "interruptId": interruption["id"],
                "status": "resolved",
                "payload": {"decisions": base._decisions(interruption)},
            }
            for interruption in interruptions
        ]
        print(f"[{etiquette}] reprise {tour}", flush=True)
        try:
            evenements, _ = base._run_avec_reprise(
                token,
                None,
                thread_id=thread_id,
                run_id=f"{thread_id}-{tour}",
                resume=resume,
            )
        except urllib.error.HTTPError as exc:
            erreurs.append(f"HTTP {exc.code} sur reprise")
            break
        total.extend(evenements)

    for evenement in total:
        genre = evenement.get("type")
        if genre == "TOOL_CALL_START":
            outils.append(evenement.get("toolCallName", "?"))
        elif genre == "TOOL_CALL_RESULT":
            contenu = str(evenement.get("content") or "")
            if '"ok": false' in contenu:
                erreurs.append(contenu[:400])
        elif genre == "TEXT_MESSAGE_CONTENT":
            textes.append(evenement.get("delta", ""))
        elif genre == "RUN_ERROR" and evenement.get("message"):
            erreurs.append(str(evenement["message"])[:400])

    bilan = {
        "etiquette": etiquette,
        "thread": thread_id,
        "duree_s": round(time.time() - debut),
        "outils": outils,
        "erreurs": erreurs,
        "texte_final": "".join(textes)[-2500:],
        "interruptions_restantes": [i.get("id") for i in base._interrupts(evenements)],
    }
    dossier = BACKEND / "var/eval_runs" / thread_id
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / "trajectoire.json").write_text(
        json.dumps(
            {"evenements": base._compacts(total), "bilan": bilan},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"[{etiquette}] {bilan['duree_s']}s outils={outils}", flush=True)
    if erreurs:
        print(f"[{etiquette}] erreurs={erreurs}", flush=True)
    return bilan


def main() -> int:
    token = base._auth()
    depart = time.time()
    bilans = [
        _run(token, SANS_MODELE, "sans-modele"),
        _run(token, base.CONSIGNE, "avec-modele"),
    ]

    racine_stockage = BACKEND / "var/storage/carso"
    produits = []
    for chemin in racine_stockage.rglob("*"):
        if not chemin.is_file() or chemin.suffix.lower() != ".docx":
            continue
        if chemin.stat().st_mtime < depart - 5:
            continue
        info = {
            "chemin": str(chemin),
            "nom": chemin.name,
            "octets": chemin.stat().st_size,
            "modifie": time.strftime("%H:%M:%S", time.localtime(chemin.stat().st_mtime)),
            "lignes": _texte_docx(chemin),
        }
        produits.append(info)

    produits.sort(key=lambda p: p["modifie"])
    (BACKEND / "var/eval_tmp/deux_runs.json").write_text(
        json.dumps({"bilans": bilans, "produits": produits}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("\n===== DOCUMENTS PRODUITS =====", flush=True)
    for produit in produits:
        print(f"\n--- {produit['nom']} | {produit['octets']} octets | {produit['modifie']}")
        print(f"chemin : {produit['chemin']}")
        print(f"lignes : {len(produit['lignes'])}")
        for ligne in produit["lignes"]:
            print(ligne)
    return 0


if __name__ == "__main__":
    sys.exit(main())
