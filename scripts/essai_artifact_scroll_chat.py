"""Essai navigateur : un artefact haut se parcourt dans le chat.

Scénario réel (Chrome headless, Playwright) :
1. connexion, Agent RH sur /missions, panneau ouvert ;
2. demande d'un artefact volontairement haut (plusieurs sections empilées) ;
3. une fois l'application prête, mesure du cadre chat (`artifact-chat-scroll`) :
   hauteur bornée et contenu plus haut que la zone ;
4. molette de la souris au-dessus de l'iframe : la zone doit défiler
   (`scrollTop > 0`) sans que le haut du cadre quitte le panneau ;
5. captures avant/après et rapport JSON.

Prérequis : backend 8010 et frontend 3000 actifs, Playwright dans le venv.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from playwright.sync_api import Page, sync_playwright

FRONT = "http://127.0.0.1:3000"
SORTIE = Path("var")
SELECTEUR = '[data-testid="artifact-chat"]'
ZONE = '[data-testid="artifact-chat-scroll"]'
DEMANDE = (
    "Construis une application interactive de suivi RH, en une seule page : un "
    "en-tête, puis 8 cartes empilées (réception, analyse, entretien, décision, "
    "contrat, intégration, formation, bilan). Chaque carte contient un titre, "
    "deux paragraphes de texte et trois indicateurs. L'ensemble doit largement "
    "dépasser la hauteur du panneau (plus de 1200 px), sans largeur fixe. "
    "Utilise un artefact interactif."
)


def journaliser(message: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)


def etat_artefact(page: Page) -> dict[str, Any]:
    return page.evaluate(
        """() => {
            const wrap = document.querySelector('[data-testid="artifact-chat"]');
            const zone = document.querySelector('[data-testid="artifact-chat-scroll"]');
            if (!wrap || !zone) return { present: false };
            const iframe = wrap.querySelector('iframe');
            const overlay = wrap.querySelector('div[style*="z-index: 10"]');
            const rz = zone.getBoundingClientRect();
            const ri = iframe ? iframe.getBoundingClientRect() : null;
            return {
                present: true,
                iframe: !!iframe,
                overlay: !!overlay,
                zoneClientHeight: Math.round(zone.clientHeight),
                zoneScrollHeight: Math.round(zone.scrollHeight),
                zoneScrollTop: Math.round(zone.scrollTop),
                zoneHeight: Math.round(rz.height),
                zoneMaxHeight: getComputedStyle(zone).maxHeight,
                overflowY: getComputedStyle(zone).overflowY,
                iframeHeight: ri ? Math.round(ri.height) : 0,
                iframeWidth: ri ? Math.round(ri.width) : 0,
                iframeTop: ri ? Math.round(ri.top) : 0,
                zoneTop: Math.round(rz.top),
                zoneBottom: Math.round(rz.bottom),
            };
        }"""
    )


def attendre_artefact(page: Page, timeout_s: float = 240) -> bool:
    debut = time.monotonic()
    precedent: int | None = None
    stable = 0
    while time.monotonic() - debut < timeout_s:
        etat = etat_artefact(page)
        if etat.get("iframe") and not etat.get("overlay"):
            courant = int(etat.get("iframeHeight") or 0)
            if courant == precedent and courant > 600:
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


def main() -> int:
    rapport: dict[str, Any] = {}
    erreurs_console: list[str] = []
    with sync_playwright() as p:
        navigateur = p.chromium.launch(headless=True, channel="chrome")
        contexte = navigateur.new_context(viewport={"width": 1440, "height": 900})
        page = contexte.new_page()
        page.on(
            "console",
            lambda m: erreurs_console.append(m.text) if m.type == "error" else None,
        )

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
        journaliser("demande envoyée, attente de l'artefact haut")

        debut = time.monotonic()
        pret = attendre_artefact(page)
        rapport["duree_generation_s"] = round(time.monotonic() - debut, 1)
        rapport["pret"] = pret
        journaliser(f"artefact prêt={pret} ({rapport['duree_generation_s']} s)")

        for _ in range(60):
            if page.locator('[data-testid="copilot-loading-cursor-local"]').count() == 0:
                break
            page.wait_for_timeout(500)
        page.wait_for_timeout(800)

        if not pret:
            rapport["etat"] = etat_artefact(page)
            rapport["erreurs_console"] = erreurs_console[-15:]
            page.screenshot(path=str(SORTIE / "artifact_scroll_echec.png"))
            (SORTIE / "essai_artifact_scroll_chat.json").write_text(
                json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            print(json.dumps(rapport, ensure_ascii=False, indent=2))
            navigateur.close()
            return 1

        page.locator(SELECTEUR).first.scroll_into_view_if_needed()
        page.wait_for_timeout(500)
        page.evaluate(
            """() => {
                const zone = document.querySelector('[data-testid="artifact-chat-scroll"]');
                if (zone) zone.scrollTop = 0;
            }"""
        )
        avant = etat_artefact(page)
        rapport["avant"] = avant
        page.screenshot(path=str(SORTIE / "artifact_scroll_avant.png"))

        # Molette au-dessus de l'iframe : le document de l'iframe ne défile pas
        # verticalement (overflow-y hidden), la zone du cadre doit prendre le relais.
        iframe = page.locator(f"{SELECTEUR} iframe").first
        boite = iframe.bounding_box()
        if boite is None:
            rapport["erreur"] = "iframe sans boîte"
            navigateur.close()
            return 1
        # Un point réellement visible dans la fenêtre : le cadre est plus haut
        # que l'écran, son milieu peut tomber sous la zone visible.
        bas_vue = page.evaluate("() => window.innerHeight")
        cible_y = min(boite["y"] + boite["height"] / 2, bas_vue - 80)
        cible_y = max(boite["y"] + 24, cible_y)
        rapport["point_molette"] = {"x": round(boite["x"] + boite["width"] / 2), "y": round(cible_y)}
        page.mouse.move(boite["x"] + boite["width"] / 2, cible_y)
        page.mouse.wheel(0, 420)
        page.wait_for_timeout(700)
        apres = etat_artefact(page)
        rapport["apres"] = apres

        if apres.get("zoneScrollTop", 0) <= 0:
            # Repli : la molette n'a pas atteint la zone ; nouveau survol plus bas.
            page.mouse.move(boite["x"] + boite["width"] / 2, boite["y"] + 80)
            page.mouse.wheel(0, 420)
            page.wait_for_timeout(700)
            rapport["apres_repli"] = etat_artefact(page)
            apres = rapport["apres_repli"]

        page.wait_for_timeout(400)
        page.screenshot(path=str(SORTIE / "artifact_scroll_apres.png"))
        try:
            element = iframe.element_handle(timeout=2_000)
            cadre = element.content_frame() if element else None
            if cadre is not None:
                cadre.locator("body").screenshot(
                    path=str(SORTIE / "artifact_scroll_iframe.png")
                )
        except Exception:
            pass

        rapport["hauteur_bornee"] = avant.get("zoneClientHeight", 0) <= 640 + 1
        rapport["contenu_plus_haut"] = (
            avant.get("zoneScrollHeight", 0) > avant.get("zoneClientHeight", 0) + 20
        )
        rapport["molette_defile"] = apres.get("zoneScrollTop", 0) > 0
        rapport["cadre_reste_visible"] = apres.get("zoneTop", -1) >= 0
        rapport["zone_max_height"] = avant.get("zoneMaxHeight")
        rapport["erreurs_console"] = erreurs_console[-15:]
        rapport["ok"] = bool(
            rapport["hauteur_bornee"]
            and rapport["contenu_plus_haut"]
            and rapport["molette_defile"]
            and rapport["cadre_reste_visible"]
            and not erreurs_console
        )
        (SORTIE / "essai_artifact_scroll_chat.json").write_text(
            json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(rapport, ensure_ascii=False, indent=2))
        navigateur.close()
        return 0 if rapport["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
