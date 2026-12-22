"""Essai reel : generation puis correction d'une seule section par un agent.

1. demande a `agent_generaliste_readonly` de generer un document ;
2. releve l'identifiant du document produit et sa source HTML ;
3. demande a l'agent de corriger UNE seule section ;
4. compare les sections avant/apres : une seule doit changer.

Usage : python scripts/essai_correction_section_reelle.py
"""

from __future__ import annotations

import json
import re
import sys
import time
import urllib.request
import uuid

sys.path.insert(0, ".")

BASE = "http://127.0.0.1:8000"
AGENT = "agent_generaliste_readonly"

MESSAGE_GENERATION = (
    "Genere un document PDF court intitule « Note de service interne ». "
    "Structure en trois sections : Contexte, Decisions, Suite a donner. "
    "Contenu bref et factuel sur l'organisation d'une reunion interne. "
    "Utilise generer_document_professionnel."
)


def _appel(chemin: str, corps: dict | None, jeton: str | None = None, accept="text/event-stream"):
    entetes = {"Content-Type": "application/json", "Accept": accept}
    if jeton:
        entetes["Authorization"] = f"Bearer {jeton}"
    donnees = json.dumps(corps).encode() if corps is not None else None
    return urllib.request.urlopen(
        urllib.request.Request(f"{BASE}{chemin}", data=donnees, headers=entetes),
        timeout=900,
    )


def _connexion() -> str:
    with _appel(
        "/api/v1/auth/login",
        {"email": "admin@carso.mg", "mot_de_passe": "CarsoAdmin2026!"},
    ) as reponse:
        return json.load(reponse)["access_token"]


def _run(jeton: str, message: str) -> dict:
    charge = {
        "threadId": str(uuid.uuid4()),
        "runId": f"essai-section-{uuid.uuid4().hex[:8]}",
        "messages": [{"id": "m0", "role": "user", "content": message}],
        "tools": [],
        "context": [],
        "forwardedProps": {},
        "state": {},
        "resume": [],
    }
    outils: list[str] = []
    args: dict[str, dict] = {}
    textes: list[str] = []
    erreur = None
    courant = None
    buffers: dict[str, str] = {}
    debut = time.monotonic()
    with _appel(f"/api/v1/agui/{AGENT}", charge, jeton) as flux:
        for brut in flux:
            ligne = brut.decode("utf-8", "replace").strip()
            if not ligne.startswith("data:"):
                continue
            contenu = ligne[5:].strip()
            if not contenu or contenu == "[DONE]":
                continue
            evenement = json.loads(contenu)
            type_ = evenement.get("type")
            if type_ == "TEXT_MESSAGE_CONTENT":
                textes.append(evenement.get("delta", ""))
            elif type_ == "TOOL_CALL_START":
                courant = evenement.get("toolCallName", "?")
                outils.append(courant)
                buffers[evenement.get("toolCallId", courant)] = ""
            elif type_ == "TOOL_CALL_ARGS":
                buffers[evenement.get("toolCallId", courant or "")] = buffers.get(
                    evenement.get("toolCallId", courant or ""), ""
                ) + evenement.get("delta", "")
            elif type_ == "TOOL_CALL_END":
                identifiant = evenement.get("toolCallId", "")
                brut_args = buffers.get(identifiant, "")
                if brut_args:
                    try:
                        args[f"{courant}-{identifiant[:6]}"] = json.loads(brut_args)
                    except json.JSONDecodeError:
                        args[f"{courant}-{identifiant[:6]}"] = {"_brut": brut_args[:300]}
            elif type_ == "RUN_ERROR":
                erreur = evenement.get("message")
    return {
        "duree": round(time.monotonic() - debut, 1),
        "outils": outils,
        "arguments": args,
        "texte": "".join(textes),
        "erreur": erreur,
    }


def _sections(document_id: str) -> list[str] | None:
    from app.core.config import get_settings
    from app.documents import sources
    from app.documents.sections import decouper

    racine = sources.racine_sources(get_settings().storage_root)
    lieu = racine / f"{document_id}.json"
    if not lieu.is_file():
        return None
    enregistrement = json.loads(lieu.read_text(encoding="utf-8"))
    return decouper(str(enregistrement.get("corps") or ""))


def principal() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    jeton = _connexion()
    print("1. Generation du document ...")
    generation = _run(jeton, MESSAGE_GENERATION)
    print(f"   {generation['duree']} s · outils : {generation['outils']}")
    if generation["erreur"]:
        print(f"   RUN_ERROR : {generation['erreur']}")
        return 2
    identifiant = None
    for nom, valeurs in generation["arguments"].items():
        if not nom.startswith("proposer_telechargement_document"):
            continue
        identifiant = valeurs.get("document_id") or identifiant
        if not identifiant:
            # Les arguments arrivent decoupes en plusieurs deltas : le JSON
            # complet n'est pas toujours relisible, l'identifiant l'est.
            trouve = re.search(r'"document_id"\s*:\s*"([0-9a-f-]{36})"', str(valeurs))
            identifiant = trouve.group(1) if trouve else None
    if not identifiant:
        print("   ECHEC : aucun document_id dans les arguments vus.")
        print(f"   arguments : {json.dumps(generation['arguments'], ensure_ascii=False)[:800]}")
        return 2
    print(f"   document_id = {identifiant}")

    avant = _sections(identifiant)
    if avant is None:
        print("   ECHEC : aucune source editable pour ce document.")
        return 2
    print(f"   {len(avant)} section(s) avant correction")

    print("2. Correction d'une seule section ...")
    correction = _run(
        jeton,
        "Dans le document que tu viens de generer "
        f"(document_id {identifiant}), corrige UNIQUEMENT la section "
        "« Decisions » : remplace-la par une seule phrase, "
        "« Les trois decisions sont validees a l'unanimite. » "
        "Utilise modifier_section_document (action lister, puis lire, puis "
        "remplacer). Ne regenere pas le document.",
    )
    print(f"   {correction['duree']} s · outils : {correction['outils']}")
    if correction["erreur"]:
        print(f"   RUN_ERROR : {correction['erreur']}")
    print("   arguments de correction :")
    for nom, valeurs in correction["arguments"].items():
        print(f"     {nom} : {json.dumps(valeurs, ensure_ascii=False)[:400]}")
    print(f"   texte final : {correction['texte'][-400:]}")

    # Une correction par section produit une NOUVELLE version, donc un nouvel
    # identifiant : c'est sa source qu'il faut relire, pas celle de la v1.
    nouvel_id = identifiant
    for nom, valeurs in correction["arguments"].items():
        if not nom.startswith("proposer_telechargement_document"):
            continue
        trouve = re.search(r'"document_id"\s*:\s*"([0-9a-f-]{36})"', str(valeurs))
        if trouve:
            nouvel_id = trouve.group(1)
    print(f"   document corrige = {nouvel_id}")
    apres = _sections(nouvel_id)
    if apres is None:
        print("   ECHEC : source introuvable apres correction.")
        return 2
    print(f"   {len(apres)} section(s) apres correction")

    print()
    print("3. Comparaison section par section :")
    if len(avant) != len(apres):
        print(f"   ATTENTION : nombre de sections modifie ({len(avant)} -> {len(apres)})")
    changees = []
    for index in range(max(len(avant), len(apres))):
        gauche = avant[index] if index < len(avant) else ""
        droite = apres[index] if index < len(apres) else ""
        identique = gauche == droite
        if not identique:
            changees.append(index + 1)
        print(f"   section {index + 1} : {'identique' if identique else 'MODIFIEE'}")
    print()
    print(f"   sections modifiees : {changees}")
    if len(changees) == 1:
        print("   OK : une seule section a change, le reste est identique.")
        return 0
    print("   ECHEC : plusieurs sections ont change.")
    return 1


if __name__ == "__main__":
    raise SystemExit(principal())
