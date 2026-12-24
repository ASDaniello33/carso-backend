"""Essai navigateur : l'agent rend l'artefact UNE fois, puis l'interface l'affiche.

Scénario réel (Chrome headless, Playwright) :
1. connexion, Agent RH sur /missions, panneau ouvert ;
2. demande d'un petit artefact lisible, rendu par `render_artefact` ;
3. attente de la fin du run (flux AG-UI SSE complet) ;
4. lecture du flux : seul `render_artefact` est appelé (aucun
   `generateSandboxedUi`, aucune réécriture du code), le résultat est `ok` et
   porte l'image ;
5. l'artefact apparaît dans le chat (iframe) avec le texte attendu, sans autre
   appel d'affichage ;
6. captures de l'écran et de l'iframe, rapport JSON.

Prérequis : backend 8010 et frontend 3000 actifs, Playwright dans le venv.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

from playwright.sync_api import Page, sync_playwright

FRONT = "http://127.0.0.1:3000"
SORTIE = Path("var")
SELECTEUR = '[data-testid="artifact-chat"]'
DEMANDE = (
    "Construis une petite application interactive avec une carte intitulée "
    "« Suivi RH », un paragraphe qui contient le mot « Bonjour » et un bouton "
    "« Cliquer » qui remplace le paragraphe par « Cliqué ». Utilise un artefact "
    "interactif : appelle render_artefact pour la rendre et la vérifier, puis "
    "dis-moi ce que tu vois réellement : le titre et les couleurs. Ne prétends "
    "pas avoir vérifié si tu ne l'as pas fait."
)


def journaliser(message: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)


def etat_artefact(page: Page) -> dict[str, Any]:
    return page.evaluate(
        """() => {
            const wrappers = [...document.querySelectorAll('[data-testid="artifact-chat"]')];
            if (wrappers.length === 0) return { present: false, count: 0 };
            const wrap = wrappers[wrappers.length - 1];
            const iframe = wrap.querySelector('iframe');
            const overlay = wrap.querySelector('div[style*="z-index: 10"]');
            const r = iframe ? iframe.getBoundingClientRect() : null;
            return {
                present: true,
                count: wrappers.length,
                iframe: !!iframe,
                overlay: !!overlay,
                w: r ? Math.round(r.width) : 0,
                h: r ? Math.round(r.height) : 0,
            };
        }"""
    )


def attendre_artefact(page: Page, timeout_s: float = 60) -> bool:
    debut = time.monotonic()
    precedent: tuple[int, int] | None = None
    stable = 0
    while time.monotonic() - debut < timeout_s:
        etat = etat_artefact(page)
        if etat.get("iframe") and not etat.get("overlay"):
            courant = (int(etat["w"]), int(etat["h"]))
            if courant == precedent and courant[1] > 40:
                stable += 1
            else:
                stable = 0
            precedent = courant
            if stable >= 2:
                return True
        else:
            precedent = None
            stable = 0
        page.wait_for_timeout(1_000)
    return False


def evenements(texte: str) -> list[dict[str, Any]]:
    trouves: list[dict[str, Any]] = []
    for ligne in texte.splitlines():
        if not ligne.startswith("data: "):
            continue
        try:
            charge = json.loads(ligne[6:])
        except json.JSONDecodeError:
            continue
        if isinstance(charge, dict):
            trouves.append(charge)
    return trouves


def analyser_flux(texte: str) -> dict[str, Any]:
    noms: dict[str, str] = {}
    ordre: list[str] = []
    args_par_appel: dict[str, list[str]] = {}
    resultats: dict[str, str] = {}
    textes: list[str] = []
    for evenement in evenements(texte):
        type_evenement = evenement.get("type")
        if type_evenement == "TOOL_CALL_START":
            identifiant = str(evenement.get("toolCallId") or "")
            nom = str(evenement.get("toolCallName") or "")
            noms[identifiant] = nom
            ordre.append(nom)
        elif type_evenement == "TOOL_CALL_ARGS":
            identifiant = str(evenement.get("toolCallId") or "")
            delta = evenement.get("delta")
            if isinstance(delta, str):
                args_par_appel.setdefault(identifiant, []).append(delta)
        elif type_evenement == "TOOL_CALL_RESULT":
            identifiant = str(evenement.get("toolCallId") or "")
            contenu = evenement.get("content")
            resultats[identifiant] = contenu if isinstance(contenu, str) else json.dumps(contenu)
        elif type_evenement == "TEXT_MESSAGE_CONTENT":
            delta = evenement.get("delta")
            if isinstance(delta, str):
                textes.append(delta)

    appels: list[dict[str, Any]] = []
    for identifiant, nom in noms.items():
        brut = "".join(args_par_appel.get(identifiant, []))
        try:
            arguments = json.loads(brut) if brut.strip() else {}
        except json.JSONDecodeError:
            arguments = {"_brut_invalide": brut[:200]}
        sortie = resultats.get(identifiant, "")
        appels.append(
            {
                "nom": nom,
                "identifiant": identifiant,
                "arguments": arguments,
                "resultat": sortie,
            }
        )
    return {"appels": appels, "ordre": ordre, "texte": "".join(textes)}


def main() -> int:
    rapport: dict[str, Any] = {}
    erreurs_console: list[str] = []
    flux: list[str] = []
    with sync_playwright() as p:
        navigateur = p.chromium.launch(headless=True, channel="chrome")
        contexte = navigateur.new_context(viewport={"width": 1440, "height": 900})
        page = contexte.new_page()
        page.on(
            "console",
            lambda m: erreurs_console.append(m.text) if m.type == "error" else None,
        )

        def sur_reponse(reponse: Any) -> None:
            if "/agui/" in reponse.url and reponse.request.method == "POST":
                try:
                    flux.append(reponse.text())
                except Exception:
                    pass

        page.on("response", sur_reponse)

        page.goto(f"{FRONT}/connexion", wait_until="networkidle")
        page.fill('input[type="email"]', "admin@carso.mg")
        page.fill('input[type="password"]', "CarsoAdmin2026!")
        page.click('button[type="submit"]')
        page.wait_for_url("**/dashboard", timeout=30_000)
        journaliser("connexion OK")

        page.goto(f"{FRONT}/missions", wait_until="networkidle")
        page.get_by_role("button", name="Ouvrir l'assistant").first.click()
        page.wait_for_timeout(1_500)
        champ = page.locator('[data-testid="copilot-chat-input"] textarea, textarea').first
        champ.fill(DEMANDE)
        champ.press("Enter")
        journaliser("demande envoyée, attente de la fin du run")

        debut = time.monotonic()
        while not flux and time.monotonic() - debut < 300:
            page.wait_for_timeout(1_000)
        rapport["duree_run_s"] = round(time.monotonic() - debut, 1)
        journaliser(f"flux SSE reçu après {rapport['duree_run_s']} s : {len(flux)}")
        page.wait_for_timeout(3_000)

        pret = attendre_artefact(page, timeout_s=30)
        journaliser(f"artefact affiché={pret}")
        rapport["artefact_pret"] = pret
        rapport["etat_artefact"] = etat_artefact(page)

        messages_agent = page.locator('[data-testid="copilot-assistant-message"]')
        rapport["reponse_finale"] = (
            messages_agent.last.inner_text()[:2000] if messages_agent.count() else ""
        )
        rapport["messages_agent"] = messages_agent.count()

        page.locator(SELECTEUR).last.scroll_into_view_if_needed()
        page.wait_for_timeout(500)
        page.screenshot(path=str(SORTIE / "artifact_render_agent_ecran.png"))
        iframe = page.locator(f"{SELECTEUR} iframe").last
        if iframe.count():
            try:
                element = iframe.element_handle(timeout=2_000)
                cadre = element.content_frame() if element else None
                if cadre is not None:
                    rapport["texte_iframe"] = cadre.locator("body").inner_text()[:800]
                    cadre.locator("body").screenshot(
                        path=str(SORTIE / "artifact_render_agent_iframe.png")
                    )
            except Exception as erreur:
                rapport["erreur_iframe"] = type(erreur).__name__

        analyse = analyser_flux("\n".join(flux))
        appels = analyse["appels"]
        verifications = [a for a in appels if a["nom"] == "render_artefact"]
        generations = [a for a in appels if a["nom"] == "generateSandboxedUi"]
        rapport["ordre_outils"] = analyse["ordre"]
        rapport["appels_verification"] = [
            {
                "arguments": {
                    cle: (v[:120] if isinstance(v, str) else v)
                    for cle, v in a["arguments"].items()
                },
                "resultat_debut": a["resultat"][:1500],
            }
            for a in verifications
        ]

        html_complet = any(
            isinstance(appel["arguments"].get("html"), str)
            and len(appel["arguments"].get("html") or "") > 20
            for appel in verifications
        )
        resultat_ok = any(
            re.match(r'\s*\{\s*"ok"\s*:\s*true\s*,', appel["resultat"]) for appel in verifications
        )
        image_transportee = any(
            "image_url" in appel["resultat"] and "data:image/png;base64," in appel["resultat"]
            for appel in verifications
        )
        aucun_refus = not any(
            "désactivé" in appel["resultat"] or "champ requis" in appel["resultat"]
            for appel in appels
        )
        aucune_reecriture = len(generations) == 0 and len(verifications) <= 2
        texte_final = (rapport["reponse_finale"] or "") + "\n" + analyse["texte"]
        decrit = bool(re.search(r"suivi\s*rh|bonjour|cliqu", texte_final, flags=re.IGNORECASE))
        texte_iframe = rapport.get("texte_iframe") or ""
        affiche_attendu = "Suivi RH" in texte_iframe and "Bonjour" in texte_iframe
        rapport["analyse"] = {
            "aucun_generateSandboxedUi": len(generations) == 0,
            "aucune_reecriture_du_code": aucune_reecriture,
            "html_complet_dans_le_rendu": html_complet,
            "resultat_ok": resultat_ok,
            "image_transportee": image_transportee,
            "aucun_refus": aucun_refus,
            "artefact_affiche_dans_le_chat": affiche_attendu,
            "reponse_decrit_le_rendu": decrit,
        }
        rapport["erreurs_console"] = erreurs_console[-15:]
        rapport["ok"] = bool(
            pret
            and affiche_attendu
            and verifications
            and len(generations) == 0
            and aucune_reecriture
            and html_complet
            and resultat_ok
            and image_transportee
            and aucun_refus
            and decrit
            and not erreurs_console
        )
        (SORTIE / "essai_render_artefact_agent.json").write_text(
            json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(rapport, ensure_ascii=False, indent=2))
        navigateur.close()
        return 0 if rapport["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
