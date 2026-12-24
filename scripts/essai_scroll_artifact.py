"""Essai navigateur : défilement + plein écran de l'application générée (INC-196).

Prérequis : backend 8010 et frontend 3000 actifs, Playwright dans le venv.
Sortie : captures dans var/ et rapport JSON.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

FRONT = "http://127.0.0.1:3000"
SORTIE = Path("var")
DEMANDE = (
    "En mode application interactive, construis un simulateur de rentabilite "
    "riche : en haut un titre, un sous-titre et 4 indicateurs ; au milieu trois "
    "cartes de curseurs (prix, cout, quantite) avec leurs valeurs ; puis un "
    "tableau de 8 lignes de scenarios ; puis deux blocs de notes, une liste de "
    "recommandations et un pied de page. L'application doit etre haute (au moins "
    "1800 px de contenu) et defiler correctement."
)


def journaliser(message: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)


def main() -> int:
    rapport: dict = {}
    erreurs_console: list[str] = []
    with sync_playwright() as p:
        navigateur = p.chromium.launch(headless=True, channel="chrome")
        contexte = navigateur.new_context(viewport={"width": 1440, "height": 900})
        page = contexte.new_page()
        page.on("console", lambda m: erreurs_console.append(m.text) if m.type == "error" else None)

        page.goto(f"{FRONT}/connexion", wait_until="networkidle")
        page.fill('input[type="email"]', "admin@carso.mg")
        page.fill('input[type="password"]', "CarsoAdmin2026!")
        page.click('button[type="submit"]')
        page.wait_for_url("**/dashboard", timeout=30_000)
        journaliser("connexion OK")

        # Moteur « Application interactive » avant d'ouvrir la page Rapports.
        page.evaluate(
            "localStorage.setItem('carso.mode-visualisation', 'artifact')",
        )
        page.goto(f"{FRONT}/rapports", wait_until="networkidle")
        journaliser("page rapports ouverte")

        # Ouvrir le panneau de l'assistant.
        bouton = page.get_by_role("button", name="Ouvrir l'assistant").first
        bouton.click()
        page.wait_for_timeout(1_500)
        champ = page.locator('[data-testid="copilot-chat-input"] textarea, textarea').first
        if champ.count() == 0:
            champ = page.get_by_placeholder("Discutez avec").first
        champ.fill(DEMANDE)
        champ.press("Enter")
        journaliser("demande envoyee, attente de l'application")

        onglet = page.get_by_role("tab", name="Application")
        debut = time.monotonic()
        while time.monotonic() - debut < 300:
            if onglet.count() and onglet.first.is_enabled():
                break
            page.wait_for_timeout(2_000)
        else:
            rapport["erreur"] = "onglet Application jamais actif"
            (SORTIE / "essai_scroll_artifact.json").write_text(
                json.dumps({"rapport": rapport, "console": erreurs_console}, ensure_ascii=False, indent=2)
            )
            navigateur.close()
            return 1
        onglet.first.click()
        page.wait_for_timeout(8_000)
        journaliser("onglet Application clique")

        # Fermer le panneau de l'assistant : il recouvre la page et intercepte
        # les clics sur le bouton Plein ecran. L'inspecteur de CopilotKit
        # (cpk-web-inspector) est un overlay de developpement : retire du DOM.
        page.evaluate(
            """() => {
                document.querySelectorAll('cpk-web-inspector').forEach((e) => e.remove());
                const fermer = document.querySelector('button[aria-label="Fermer l\\'assistant"]');
                if (fermer) fermer.click();
            }"""
        )
        page.wait_for_timeout(1_500)
        journaliser("panneau assistant ferme")
        page.evaluate(
            "() => document.querySelectorAll('cpk-web-inspector').forEach((e) => e.remove())"
        )

        page.screenshot(path=str(SORTIE / "artifact_avant_scroll.png"), full_page=True)

        # Mesures : hauteur du cadre, hauteur du contenu dans l'iframe, defilement.
        mesures = page.evaluate(
            """() => {
                const cadre = document.querySelector('[data-testid="artifact-application"]');
                const zone = cadre ? cadre.querySelector('div[style*="clamp"], div.overflow-auto') : null;
                const iframe = cadre ? cadre.querySelector('iframe') : null;
                let contenu = null;
                try {
                    const d = iframe.contentDocument;
                    contenu = d ? { hauteur: d.documentElement.scrollHeight, bas: d.body ? d.body.getBoundingClientRect().bottom : null } : null;
                } catch (e) { contenu = { erreur: String(e) }; }
                return {
                    cadre: cadre ? cadre.getBoundingClientRect().height : null,
                    zone: zone ? { hauteur: zone.clientHeight, defilable: zone.scrollHeight, scrollTop: zone.scrollTop } : null,
                    iframe: iframe ? { h: iframe.getBoundingClientRect().height, w: iframe.getBoundingClientRect().width } : null,
                    contenu,
                };
            }"""
        )
        rapport["mesures_avant"] = mesures

        # Defilement jusqu'au bas de la zone.
        page.evaluate(
            """() => {
                const cadre = document.querySelector('[data-testid="artifact-application"]');
                const zone = cadre.querySelector('div[style*="clamp"], div.overflow-auto');
                zone.scrollTop = zone.scrollHeight;
            }"""
        )
        page.wait_for_timeout(1_000)
        rapport["mesures_apres_scroll"] = page.evaluate(
            """() => {
                const cadre = document.querySelector('[data-testid="artifact-application"]');
                const zone = cadre.querySelector('div[style*="clamp"], div.overflow-auto');
                return { scrollTop: zone.scrollTop, hauteur: zone.clientHeight, defilable: zone.scrollHeight };
            }"""
        )
        page.screenshot(path=str(SORTIE / "artifact_apres_scroll.png"), full_page=True)

        # Geste reel : molette au-dessus de l'iframe (apres remise en haut).
        page.evaluate(
            """() => {
                const cadre = document.querySelector('[data-testid="artifact-application"]');
                const zone = cadre.querySelector('div[style*="clamp"], div.overflow-auto');
                zone.scrollTop = 0;
            }"""
        )
        page.wait_for_timeout(500)
        iframe_boite = page.locator('[data-testid="artifact-application"] iframe').first.bounding_box()
        if iframe_boite:
            page.mouse.move(
                iframe_boite["x"] + iframe_boite["width"] / 2,
                iframe_boite["y"] + 200,
            )
            for _ in range(10):
                page.mouse.wheel(0, 400)
                page.wait_for_timeout(120)
        page.wait_for_timeout(800)
        rapport["molette"] = page.evaluate(
            """() => {
                const cadre = document.querySelector('[data-testid="artifact-application"]');
                const zone = cadre.querySelector('div[style*="clamp"], div.overflow-auto');
                const principal = document.querySelector('main');
                return { zone_scrollTop: zone.scrollTop, page_scrollTop: principal ? principal.scrollTop : null };
            }"""
        )
        page.screenshot(path=str(SORTIE / "artifact_molette.png"))

        # Plein ecran.
        bouton_plein = page.get_by_role("button", name="Plein écran")
        rapport["bouton_plein_ecran_present"] = bouton_plein.count() > 0
        if bouton_plein.count():
            # Clic direct dans la page (aucun overlay ne peut l'intercepter).
            page.evaluate(
                """() => {
                    const cadre = document.querySelector('[data-testid="artifact-application"]');
                    const bouton = cadre.querySelector('button');
                    if (bouton) bouton.click();
                }"""
            )
            page.wait_for_timeout(1_500)
            rapport["mesures_plein_ecran"] = page.evaluate(
                """() => {
                    const cadre = document.querySelector('[data-testid="artifact-application"]');
                    const rect = cadre.getBoundingClientRect();
                    const zone = cadre.querySelector('div.overflow-auto');
                    const iframe = cadre.querySelector('iframe');
                    return {
                        plein: getComputedStyle(cadre).position,
                        rect: { top: rect.top, left: rect.left, h: rect.height, w: rect.width },
                        zone: zone ? { h: zone.clientHeight, defilable: zone.scrollHeight } : null,
                        iframe_h: iframe ? iframe.getBoundingClientRect().height : null,
                        viewport: { h: innerHeight, w: innerWidth },
                    };
                }"""
            )
            page.screenshot(path=str(SORTIE / "artifact_plein_ecran.png"))
            page.keyboard.press("Escape")
            page.wait_for_timeout(800)
            rapport["sortie_echap"] = page.evaluate(
                "() => { const c = document.querySelector('[data-testid=\"artifact-application\"]'); return getComputedStyle(c).position; }"
            )
            page.screenshot(path=str(SORTIE / "artifact_apres_echap.png"))

        rapport["erreurs_console"] = erreurs_console[-15:]
        (SORTIE / "essai_scroll_artifact.json").write_text(
            json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(rapport, ensure_ascii=False, indent=2))
        navigateur.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
