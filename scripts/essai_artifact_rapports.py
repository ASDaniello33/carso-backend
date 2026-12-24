"""Essai navigateur : mode artifact de l'agent statistique dans /rapports.

Scénario réel (Chrome headless, Playwright) :
1. connexion, mode de visualisation « artifact » posé dans ``localStorage`` ;
2. page ``/rapports``, panneau de l'agent statistique ouvert ;
3. demande d'une application interactive ;
4. attente de la fin du run (flux AG-UI SSE complet) ;
5. lecture du flux : seul ``render_artefact`` est appelé (aucun
   ``generateSandboxedUi``), résultat ``ok``, image transportée ;
6. l'onglet « Application » de ``/rapports`` s'ouvre et affiche l'iframe
   (``artifact-application``) avec le contenu attendu ; le chat ne montre
   qu'une carte de confirmation (``artifact-carte``), pas l'application ;
7. captures de la page, de la zone et de l'iframe, rapport JSON.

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
DEMANDE = (
    "En mode application interactive, construis un petit simulateur de "
    "rentabilité avec deux curseurs (prix de vente, quantité), le total "
    "calculé et une marge affichée. Utilise render_artefact pour la rendre "
    "et la vérifier, puis présente brièvement ce que tu vois."
)
SELECTEUR = '[data-testid="artifact-application"]'
CARTE = '[data-testid="artifact-carte"]'


def journaliser(message: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)


def etat_application(page: Page) -> dict[str, Any]:
    return page.evaluate(
        """() => {
            const cadre = document.querySelector('[data-testid="artifact-application"]');
            if (!cadre) return { present: false };
            const iframe = cadre.querySelector('iframe');
            const overlay = cadre.querySelector('div[style*="z-index: 10"]');
            const r = iframe ? iframe.getBoundingClientRect() : null;
            const onglets = [...document.querySelectorAll('[role="tab"]')].map((t) => ({
                texte: (t.textContent || '').trim(),
                actif: t.getAttribute('data-state') === 'active',
                desactive: t.getAttribute('data-disabled') !== null || t.disabled === true,
            }));
            const carte = document.querySelector('[data-testid="artifact-carte"]');
            return {
                present: true,
                iframe: !!iframe,
                overlay: !!overlay,
                w: r ? Math.round(r.width) : 0,
                h: r ? Math.round(r.height) : 0,
                onglets,
                carte: carte ? (carte.textContent || '').trim().slice(0, 200) : '',
                artefactChat: document.querySelectorAll('[data-testid="artifact-chat"]').length,
            };
        }"""
    )


def attendre_application(page: Page, timeout_s: float = 60) -> bool:
    debut = time.monotonic()
    precedent: tuple[int, int] | None = None
    stable = 0
    while time.monotonic() - debut < timeout_s:
        etat = etat_application(page)
        if etat.get("iframe") and not etat.get("overlay"):
            courant = (int(etat["w"]), int(etat["h"]))
            if courant == precedent and courant[1] > 120:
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
        appels.append(
            {
                "nom": nom,
                "identifiant": identifiant,
                "arguments": arguments,
                "resultat": resultats.get(identifiant, ""),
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
            if "/agui/agent_statistique" in reponse.url and reponse.request.method == "POST":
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

        page.evaluate("localStorage.setItem('carso.mode-visualisation', 'artifact')")
        page.goto(f"{FRONT}/rapports", wait_until="networkidle")
        page.wait_for_timeout(1_500)
        page.get_by_role("button", name="Ouvrir l'assistant").first.click()
        page.wait_for_timeout(1_500)
        champ = page.locator('[data-testid="copilot-chat-input"] textarea, textarea').first
        if champ.count() == 0:
            champ = page.get_by_placeholder("Discutez avec").first
        champ.fill(DEMANDE)
        champ.press("Enter")
        journaliser("demande envoyée à l'agent statistique, attente de la fin du run")

        debut = time.monotonic()
        while not flux and time.monotonic() - debut < 300:
            page.wait_for_timeout(1_000)
        rapport["duree_run_s"] = round(time.monotonic() - debut, 1)
        journaliser(f"flux SSE reçu après {rapport['duree_run_s']} s : {len(flux)}")
        page.wait_for_timeout(2_000)

        pret = attendre_application(page, timeout_s=45)
        journaliser(f"application affichée dans l'onglet Application={pret}")
        rapport["application_prete"] = pret
        rapport["etat"] = etat_application(page)

        texte_iframe = ""
        if pret:
            try:
                iframe = page.locator(f"{SELECTEUR} iframe").first
                element = iframe.element_handle(timeout=2_000)
                cadre = element.content_frame() if element else None
                if cadre is not None:
                    texte_iframe = cadre.locator("body").inner_text()[:800]
                    rapport["texte_iframe"] = texte_iframe
                    rapport["curseurs"] = cadre.locator('input[type="range"]').count()
                    rapport["debordement"] = cadre.evaluate(
                        "() => document.documentElement.scrollWidth"
                        " - document.documentElement.clientWidth"
                    )
                    cadre.locator("body").screenshot(
                        path=str(SORTIE / "artifact_rapports_iframe.png")
                    )
            except Exception as erreur:
                rapport["erreur_iframe"] = f"{type(erreur).__name__}: {erreur}"

        page.screenshot(path=str(SORTIE / "artifact_rapports_flux_unique.png"))
        if page.locator(SELECTEUR).count() > 0:
            page.locator(SELECTEUR).screenshot(path=str(SORTIE / "artifact_rapports_zone.png"))
        # Capture propre : panneau fermé, l'application entière est visible.
        fermer = page.get_by_role("button", name="Fermer l'assistant").first
        if fermer.count() > 0:
            # Le bouton est sous l'inspecteur CopilotKit : clic DOM direct.
            fermer.evaluate("(el) => el.click()")
            page.wait_for_timeout(800)
            page.screenshot(path=str(SORTIE / "artifact_rapports_application.png"))
            if page.locator(SELECTEUR).count() > 0:
                page.locator(SELECTEUR).screenshot(
                    path=str(SORTIE / "artifact_rapports_application_zone.png")
                )

        analyse = analyser_flux("\n".join(flux))
        appels = analyse["appels"]
        rendus = [a for a in appels if a["nom"] == "render_artefact"]
        generations = [a for a in appels if a["nom"] == "generateSandboxedUi"]
        rapport["ordre_outils"] = analyse["ordre"]
        rapport["appels_render"] = [
            {
                "arguments": {
                    cle: (v[:100] if isinstance(v, str) else v)
                    for cle, v in a["arguments"].items()
                },
                "resultat_debut": a["resultat"][:600],
            }
            for a in rendus
        ]

        html_complet = any(
            isinstance(a["arguments"].get("html"), str)
            and len(a["arguments"].get("html") or "") > 20
            for a in rendus
        )
        resultat_ok = any(
            re.match(r'\s*\{\s*"ok"\s*:\s*true\s*[,}]', a["resultat"]) for a in rendus
        )
        image_transportee = any(
            "image_url" in a["resultat"] and "data:image/png;base64," in a["resultat"]
            for a in rendus
        )
        largeurs = {
            a["arguments"].get("largeur")
            for a in rendus
            if isinstance(a["arguments"], dict)
        }
        etat = rapport["etat"]
        onglets = etat.get("onglets") or []
        onglet_application_actif = any(
            o.get("texte") == "Application" and o.get("actif") for o in onglets
        )
        texte_final = analyse["texte"]
        reponse_decrit = bool(re.search(r"curseur|prix|quantit|marge|total", texte_final, re.I))
        rapport["analyse"] = {
            "aucun_generateSandboxedUi": len(generations) == 0,
            "html_complet_dans_le_rendu": html_complet,
            "resultat_ok": resultat_ok,
            "image_transportee": image_transportee,
            "largeurs_demandees": sorted(str(x) for x in largeurs),
            "onglet_application_actif": onglet_application_actif,
            "application_dans_onglet": bool(pret and etat.get("present")),
            "carte_chat_seule": etat.get("artefactChat") == 0 and bool(etat.get("carte")),
            "iframe_large": int(etat.get("w") or 0) >= 500,
            "iframe_haute": int(etat.get("h") or 0) > 120,
            "contenu_iframe_present": len(texte_iframe.strip()) >= 20,
            "reponse_decrit_l_application": reponse_decrit,
        }
        rapport["erreurs_console"] = erreurs_console[-15:]
        rapport["ok"] = bool(
            pret
            and onglet_application_actif
            and rendus
            and len(generations) == 0
            and html_complet
            and resultat_ok
            and image_transportee
            and rapport["analyse"]["carte_chat_seule"]
            and rapport["analyse"]["iframe_large"]
            and rapport["analyse"]["iframe_haute"]
            and rapport["analyse"]["contenu_iframe_present"]
            and not erreurs_console
        )
        (SORTIE / "essai_artifact_rapports.json").write_text(
            json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(rapport, ensure_ascii=False, indent=2))
        navigateur.close()
        return 0 if rapport["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
