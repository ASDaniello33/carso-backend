"""Essai navigateur : artefact interactif d'un agent autre que le statisticien.

Sur /missions (agent RH), demande un simulateur interactif : l'agent doit
appeler `generateSandboxedUi` (outil désormais ouvert à tous les agents UI) et
l'application doit s'afficher dans le chat via le renderer intégré de
CopilotKit — pas la carte de l'agent statistique.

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
    "Construis dans le chat un simulateur interactif de budget de mission avec "
    "des curseurs (nombre de jours, cout journalier, deplacement), le total "
    "calcule et un graphique. Utilise un artefact interactif."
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

        page.goto(f"{FRONT}/missions", wait_until="networkidle")
        journaliser("page missions ouverte")

        bouton = page.get_by_role("button", name="Ouvrir l'assistant").first
        bouton.click()
        page.wait_for_timeout(1_500)
        champ = page.locator('[data-testid="copilot-chat-input"] textarea, textarea').first
        if champ.count() == 0:
            champ = page.get_by_placeholder("Discutez avec").first
        champ.fill(DEMANDE)
        champ.press("Enter")
        journaliser("demande envoyee a l'agent RH, attente de l'artefact dans le chat")

        debut = time.monotonic()
        trouve = False
        while time.monotonic() - debut < 300:
            etat = page.evaluate(
                """() => {
                    const chat = document.querySelector('[data-testid="copilot-chat"]');
                    const iframes = chat ? chat.querySelectorAll('iframe').length : 0;
                    const carte = document
                        .querySelectorAll('[data-testid="artifact-carte"]').length;
                    return { iframes, carte };
                }"""
            )
            if etat["iframes"] > 0:
                trouve = True
                break
            page.wait_for_timeout(2_000)

        page.wait_for_timeout(3_000)
        rapport["artefact_dans_chat"] = trouve
        rapport["duree_s"] = round(time.monotonic() - debut, 1)
        rapport["details"] = page.evaluate(
            """() => {
                const chat = document.querySelector('[data-testid="copilot-chat"]');
                const iframes = chat ? [...chat.querySelectorAll('iframe')] : [];
                const rect = iframes[0] ? iframes[0].getBoundingClientRect() : null;
                return {
                    iframes_chat: iframes.length,
                    cartes_statistique: document
                        .querySelectorAll('[data-testid="artifact-carte"]').length,
                    iframe: rect
                        ? { h: Math.round(rect.height), w: Math.round(rect.width) }
                        : null,
                    onglet_application: document
                        .querySelectorAll('[role="tab"][data-state="active"]').length,
                };
            }"""
        )
        rapport["erreurs_console"] = erreurs_console[-15:]
        page.screenshot(path=str(SORTIE / "artifact_autre_agent.png"))
        (SORTIE / "essai_artifact_autre_agent.json").write_text(
            json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(rapport, ensure_ascii=False, indent=2))
        navigateur.close()
    return 0 if trouve and rapport["details"]["cartes_statistique"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
