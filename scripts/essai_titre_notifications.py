"""Essai navigateur : titre pendant la génération et notifications (INC-196).

Vérifie sur l'agent statistique (mode artifact) :
- la carte du chat affiche « Génération de l'application interactive… » tant
  que l'application n'est pas prête, puis « Application interactive générée » ;
- le libellé du cadre dans la page Rapports suit la même règle ;
- le toast « Application interactive générée par l'agent » n'apparaît qu'une
  fois, à la fin (pas un par delta du flux).

Prérequis : backend 8010 et frontend 3000 actifs, Playwright dans le venv.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

FRONT = "http://127.0.0.1:3000"
SORTIE = Path("var")
DEMANDE = (
    "En mode application interactive, construis un simulateur de rentabilite "
    "avec deux curseurs (prix de vente, quantite), le total calcule, une marge "
    "et un petit graphique en barres."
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

        page.evaluate("localStorage.setItem('carso.mode-visualisation', 'artifact')")
        page.goto(f"{FRONT}/rapports", wait_until="networkidle")
        journaliser("page rapports ouverte")

        bouton = page.get_by_role("button", name="Ouvrir l'assistant").first
        bouton.click()
        page.wait_for_timeout(1_500)
        champ = page.locator('[data-testid="copilot-chat-input"] textarea, textarea').first
        if champ.count() == 0:
            champ = page.get_by_placeholder("Discutez avec").first

        # Echantillonnage : titres (carte du chat + cadre Rapports) et toasts.
        page.evaluate(
            """() => {
                const stats = {
                    titresCarte: [],
                    titresCadre: [],
                    toastsMax: 0,
                    toastsTotal: 0,
                    vus: new WeakSet(),
                };
                window.__stats = stats;
                window.__sampler = setInterval(() => {
                    const carte = document.querySelector('[data-testid="artifact-carte"]');
                    if (carte) {
                        const titre = (carte.querySelector('p')?.textContent ?? '').trim();
                        if (titre && stats.titresCarte[stats.titresCarte.length - 1] !== titre) {
                            stats.titresCarte.push(titre);
                        }
                    }
                    const cadre = document.querySelector('[data-testid="artifact-application"]');
                    if (cadre) {
                        const titre = (cadre.querySelector('p')?.textContent ?? '').trim();
                        if (titre && stats.titresCadre[stats.titresCadre.length - 1] !== titre) {
                            stats.titresCadre.push(titre);
                        }
                    }
                    const toasts = [...document.querySelectorAll('[data-sonner-toast]')].filter(
                        (t) => t.textContent.includes("Application interactive générée par l'agent")
                    );
                    stats.toastsMax = Math.max(stats.toastsMax, toasts.length);
                    for (const t of toasts) {
                        if (!stats.vus.has(t)) {
                            stats.vus.add(t);
                            stats.toastsTotal += 1;
                        }
                    }
                }, 200);
            }"""
        )

        champ.fill(DEMANDE)
        champ.press("Enter")
        journaliser("demande envoyee, attente de la fin de generation")

        debut = time.monotonic()
        termine = False
        while time.monotonic() - debut < 300:
            etat = page.evaluate(
                """() => {
                    const stats = window.__stats;
                    return {
                        carte: stats.titresCarte[stats.titresCarte.length - 1] ?? null,
                        cadre: stats.titresCadre[stats.titresCadre.length - 1] ?? null,
                    };
                }"""
            )
            if etat["carte"] == "Application interactive générée" and etat["cadre"] == (
                "Application interactive générée par l'Agent Statistique."
            ):
                termine = True
                break
            page.wait_for_timeout(500)
        rapport["termine"] = termine
        rapport["duree_s"] = round(time.monotonic() - debut, 1)
        # Laisse le temps a un eventuel toast en trop d'apparaitre.
        page.wait_for_timeout(3_000)

        stats = page.evaluate(
            """() => ({
                titresCarte: window.__stats.titresCarte,
                titresCadre: window.__stats.titresCadre,
                toastsMax: window.__stats.toastsMax,
                toastsTotal: window.__stats.toastsTotal,
            })"""
        )
        rapport.update(stats)
        rapport["erreurs_console"] = erreurs_console[-15:]
        page.screenshot(path=str(SORTIE / "artifact_titre_notifications.png"))
        (SORTIE / "essai_titre_notifications.json").write_text(
            json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(rapport, ensure_ascii=False, indent=2))
        navigateur.close()
    return 0 if termine and stats["toastsTotal"] == 1 and stats["toastsMax"] == 1 else 1


if __name__ == "__main__":
    raise SystemExit(main())
