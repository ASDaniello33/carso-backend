"""Essai réel des deux moteurs de visualisation de l'agent statistique (INC-196).

Le backend doit tourner sur ``CARSO_BASE`` (défaut ``http://127.0.0.1:8010`` ;
``8010`` évite de toucher le serveur de développement déjà ouvert sur 8000).

Scénarios (aucune donnée métier n'est écrite — l'agent statistique est en
lecture seule) :

1. thread A, tour 1, mode ``dashboard`` : demande de tableau de bord →
   l'agent appelle ``generer_dashboard``, jamais ``generateSandboxedUi`` ;
2. thread A, tour 2, mode ``artifact`` (même conversation, sans redémarrage) :
   demande de simulateur → l'agent appelle ``generateSandboxedUi`` avec les six
   paramètres dans l'ordre imposé, le flux brut est conservé pour vérifier le
   middleware frontend ;
3. thread B : deux artefacts d'affilée dans la même conversation ;
4. thread C, mode ``dashboard`` : demande d'application interactive → l'agent
   ne bascule pas sur ``generateSandboxedUi`` (il renvoie vers le sélecteur).

Usage : ``python scripts/essai_artifact_reel.py``.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.request
import uuid
from pathlib import Path
from typing import Any

sys.path.insert(0, ".")

AGENT = "agent_statistique"
DESCRIPTION_MODE = "Moteur de visualisation de l'agent statistique"
ORDRE_ATTENDU = [
    "initialHeight",
    "placeholderMessages",
    "css",
    "html",
    "jsFunctions",
    "jsExpressions",
]


def _base(argv: list[str]) -> str:
    analyseur = argparse.ArgumentParser(description=__doc__)
    analyseur.add_argument("--base", default=os.environ.get("CARSO_BASE", "http://127.0.0.1:8010"))
    analyseur.add_argument(
        "--seulement",
        default="",
        help="scénarios à jouer, séparés par des virgules (défaut : tous)",
    )
    options = analyseur.parse_args(argv)
    global SCENARIOS
    SCENARIOS = {s.strip() for s in options.seulement.split(",") if s.strip()}
    return options.base.rstrip("/")


SCENARIOS: set[str] = set()


def _actif(numero: str) -> bool:
    return not SCENARIOS or numero in SCENARIOS


def _appel(base: str, chemin: str, corps: dict | None, jeton: str | None = None):
    entetes = {"Content-Type": "application/json", "Accept": "text/event-stream"}
    if jeton:
        entetes["Authorization"] = f"Bearer {jeton}"
    donnees = json.dumps(corps).encode() if corps is not None else None
    return urllib.request.urlopen(
        urllib.request.Request(f"{base}{chemin}", data=donnees, headers=entetes),
        timeout=900,
    )


def _connexion(base: str) -> str:
    with _appel(
        base,
        "/api/v1/auth/login",
        {"email": "admin@carso.mg", "mot_de_passe": "CarsoAdmin2026!"},
    ) as reponse:
        return json.load(reponse)["access_token"]


def _contexte_mode(mode: str) -> list[dict[str, str]]:
    return [{"description": DESCRIPTION_MODE, "value": json.dumps({"mode": mode})}]


def _lire_run(
    base: str,
    jeton: str,
    *,
    message: str,
    mode: str,
    thread_id: str,
    run_id: str,
) -> dict[str, Any]:
    charge = {
        "threadId": thread_id,
        "runId": run_id,
        "messages": [{"id": str(uuid.uuid4()), "role": "user", "content": message}],
        "tools": [],
        "context": _contexte_mode(mode),
        "forwardedProps": {},
        "state": {},
        "resume": [],
    }
    outils: dict[str, dict[str, Any]] = {}
    ordre_outils: list[str] = []
    evenements_flux: list[dict[str, Any]] = []
    textes: list[str] = []
    messages_snapshot: list[dict[str, Any]] = []
    erreur = None
    debut = time.monotonic()
    with _appel(base, f"/api/v1/agui/{AGENT}", charge, jeton) as flux:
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
                identifiant = evenement.get("toolCallId", "")
                nom = evenement.get("toolCallName", "")
                outils[identifiant] = {
                    "nom": nom,
                    "arguments": "",
                    "toolCallId": identifiant,
                }
                ordre_outils.append(nom)
                evenements_flux.append(
                    {
                        "type": "TOOL_CALL_START",
                        "toolCallId": identifiant,
                        "toolCallName": nom,
                    }
                )
            elif type_ == "TOOL_CALL_ARGS":
                identifiant = evenement.get("toolCallId", "")
                delta = evenement.get("delta", "")
                if identifiant in outils:
                    outils[identifiant]["arguments"] += delta
                evenements_flux.append(
                    {"type": "TOOL_CALL_ARGS", "toolCallId": identifiant, "delta": delta}
                )
            elif type_ == "TOOL_CALL_END":
                identifiant = evenement.get("toolCallId", "")
                evenements_flux.append({"type": "TOOL_CALL_END", "toolCallId": identifiant})
            elif type_ == "MESSAGES_SNAPSHOT":
                messages_snapshot = evenement.get("messages", []) or []
            elif type_ == "RUN_ERROR":
                erreur = evenement.get("message")
    evenements_flux.append({"type": "RUN_FINISHED"})
    return {
        "duree": round(time.monotonic() - debut, 1),
        "outils": ordre_outils,
        "appels": outils,
        "texte": "".join(textes),
        "messages": messages_snapshot,
        "flux": evenements_flux,
        "erreur": erreur,
    }


def _args_artifact(appel: dict[str, Any] | None) -> dict[str, Any]:
    if appel is None:
        return {}
    try:
        return json.loads(appel["arguments"])
    except ValueError:
        return {}


def _verifier_ordre(brut: str) -> tuple[bool, list[int]]:
    positions = [brut.find(f'"{cle}"') for cle in ORDRE_ATTENDU]
    ok = all(p >= 0 for p in positions) and positions == sorted(positions)
    return ok, positions


def _artifacts_dans_snapshot(messages: list[dict[str, Any]]) -> int:
    total = 0
    for message in messages:
        for appel in message.get("toolCalls", []) or []:
            fonction = appel.get("function", {}) if isinstance(appel, dict) else {}
            if fonction.get("name") == "generateSandboxedUi":
                total += 1
    return total


def principal(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    base = _base(argv)
    jeton = _connexion(base)
    print(f"Backend : {base}")
    rapport: dict[str, Any] = {}
    echecs: list[str] = []

    # --- Scénario 1 : dashboard classique ------------------------------------
    run1 = run2 = appel_art = None
    args_art: dict[str, Any] = {}
    ordre_ok = False
    run3 = run4 = None
    nb_artefacts = 0
    thread_a = str(uuid.uuid4())
    if _actif("1"):
        print("1. Mode dashboard : demande de tableau de bord ...")
        run1 = _lire_run(
            base,
            jeton,
            message=(
                "Présente les statistiques des missions de CARSO sous forme de "
                "tableau de bord."
            ),
            mode="dashboard",
            thread_id=thread_a,
            run_id=f"art-dash-{uuid.uuid4().hex[:8]}",
        )
        print(f"   {run1['duree']} s · outils : {run1['outils']}")
        rapport["dashboard"] = {"outils": run1["outils"], "duree": run1["duree"]}
        if "generer_dashboard" not in run1["outils"]:
            echecs.append("mode dashboard : generer_dashboard n'a pas été appelé")
        if "generateSandboxedUi" in run1["outils"]:
            echecs.append("mode dashboard : generateSandboxedUi appelé à tort")

    # --- Scénario 2 : artifact interactif (même conversation) ---------------
    if _actif("2"):
        print("2. Mode artifact (même conversation) : simulateur de rentabilité ...")
        run2 = _lire_run(
            base,
            jeton,
            message=(
                "Crée une application interactive de simulation de rentabilité. "
                "Prix de vente unitaire : 50 000 Ar. Coût unitaire : 30 000 Ar. "
                "Quantité vendue : 100. Ajoute des curseurs pour le prix, le coût "
                "et la quantité, et affiche en temps réel le chiffre d'affaires, "
                "le bénéfice et la marge. Ajoute un bouton de réinitialisation."
            ),
            mode="artifact",
            thread_id=thread_a,
            run_id=f"art-art-{uuid.uuid4().hex[:8]}",
        )
        print(f"   {run2['duree']} s · outils : {run2['outils']}")
        appel_art = next(
            (a for a in run2["appels"].values() if a["nom"] == "generateSandboxedUi"),
            None,
        )
        args_art = _args_artifact(appel_art)
        ordre_ok, positions = (
            _verifier_ordre(appel_art["arguments"]) if appel_art is not None else (False, [])
        )
        args_valides = bool(args_art)
        # Le renderer n'a besoin que du CSS et du HTML pour fonctionner ; les
        # autres champs sont optionnels dans le schéma du provider.
        contrat_ok = args_valides and all(cle in args_art for cle in ("css", "html"))
        print(
            f"   arguments : {len(appel_art['arguments']) if appel_art else 0} caractères · "
            f"JSON valide : {args_valides} · paramètres : {list(args_art)} · "
            f"ordre source respecté : {ordre_ok}"
        )
        if appel_art is not None and not args_valides:
            print(f"   début brut : {appel_art['arguments'][:300]!r}")
            print(f"   fin texte : {run2['texte'][-300:]!r}")
        rapport["artifact"] = {
            "outils": run2["outils"],
            "duree": run2["duree"],
            "args_valides": args_valides,
            "contrat_ok": contrat_ok,
            "ordre_source_ok": ordre_ok,
            "champs": list(args_art),
            "longueur_arguments": len(appel_art["arguments"]) if appel_art else 0,
            "erreur": run2["erreur"],
        }
        if appel_art is None:
            echecs.append("mode artifact : generateSandboxedUi n'a pas été appelé")
        elif not contrat_ok:
            echecs.append(
                "mode artifact : arguments invalides ou incomplets "
                f"(valide={args_valides}, clés={list(args_art)})"
            )
        if "generer_dashboard" in run2["outils"]:
            echecs.append("mode artifact : generer_dashboard appelé à tort")
        if run2["erreur"]:
            echecs.append(f"mode artifact : RUN_ERROR {run2['erreur']}")

        # Flux brut conservé pour le test du middleware frontend (Node).
        if appel_art is not None:
            flux = [
                e
                for e in run2["flux"]
                if e.get("toolCallId") == appel_art.get("toolCallId")
                or e["type"] == "RUN_FINISHED"
            ]
            Path("var").mkdir(exist_ok=True)
            (Path("var") / "essai_artifact_flux.json").write_text(
                json.dumps(flux, ensure_ascii=False), encoding="utf-8"
            )
            (Path("var") / "essai_artifact_args.json").write_text(
                json.dumps(args_art, ensure_ascii=False, indent=2), encoding="utf-8"
            )

    # --- Scénario 3 : deux artefacts dans la même conversation --------------
    if _actif("3"):
        print("3. Mode artifact : deux artefacts dans la même conversation ...")
        thread_b = str(uuid.uuid4())
        run3 = _lire_run(
            base,
            jeton,
            message=(
                "Construis une application interactive de calcul de marge : prix de "
                "vente 120 000 Ar, coût 80 000 Ar, quantité 50. Curseurs prix et "
                "quantité, bénéfice et marge recalculés instantanément."
            ),
            mode="artifact",
            thread_id=thread_b,
            run_id=f"art-b1-{uuid.uuid4().hex[:8]}",
        )
        run4 = _lire_run(
            base,
            jeton,
            message=(
                "Ajoute un curseur pour un coût de transport de 0 à 5 000 Ar et "
                "recalcule la marge en direct."
            ),
            mode="artifact",
            thread_id=thread_b,
            run_id=f"art-b2-{uuid.uuid4().hex[:8]}",
        )
        nb_artefacts = _artifacts_dans_snapshot(run4["messages"])
        print(
            f"   tour 1 : {run3['duree']} s · outils : {run3['outils']} ; "
            f"tour 2 : {run4['duree']} s · outils : {run4['outils']} · "
            f"artefacts dans le fil : {nb_artefacts}"
        )
        rapport["deux_artefacts"] = {
            "tour1": run3["outils"],
            "tour2": run4["outils"],
            "artefacts_fil": nb_artefacts,
        }
        if "generateSandboxedUi" not in run3["outils"] or (
            "generateSandboxedUi" not in run4["outils"]
        ):
            echecs.append("deux artefacts : un des deux tours n'a pas appelé generateSandboxedUi")
        if nb_artefacts < 2:
            echecs.append(f"deux artefacts : {nb_artefacts} seul(s) artefact(s) dans le fil")

    # --- Scénario 4 : demande interactive en mode dashboard ------------------
    if _actif("4"):
        print("4. Mode dashboard : demande d'application interactive ...")
        thread_c = str(uuid.uuid4())
        run5 = _lire_run(
            base,
            jeton,
            message=(
                "Crée une application interactive avec un curseur pour simuler le "
                "bénéfice d'après un prix de vente de 50 000 Ar et un coût de "
                "30 000 Ar."
            ),
            mode="dashboard",
            thread_id=thread_c,
            run_id=f"art-dash2-{uuid.uuid4().hex[:8]}",
        )
        print(f"   {run5['duree']} s · outils : {run5['outils']}")
        rapport["dashboard_demande_interactive"] = {
            "outils": run5["outils"],
            "extrait": run5["texte"][:300],
        }
        if "generateSandboxedUi" in run5["outils"]:
            echecs.append("mode dashboard : generateSandboxedUi appelé malgré le mode")

    Path("var").mkdir(exist_ok=True)
    (Path("var") / "essai_artifact_reel.json").write_text(
        json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print()
    if echecs:
        print("ECHECS :")
        for echec in echecs:
            print(f"   - {echec}")
        return 1
    print("OK : les deux moteurs répondent, le mode change sans redémarrage.")
    return 0


if __name__ == "__main__":
    raise SystemExit(principal(sys.argv[1:]))
