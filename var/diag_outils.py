"""Diagnostic : arguments réels reçus par generateSandboxedUi et render_artefact."""

from __future__ import annotations

import json
import time

from playwright.sync_api import sync_playwright

DEMANDE = (
    "Construis une petite application interactive avec une seule carte : un "
    "titre « Test rendu », un paragraphe « Bonjour » et un bouton qui change le "
    "texte en « Cliqué ». Utilise un artefact interactif, puis appelle "
    "render_artefact avec les mêmes paramètres pour vérifier le rendu."
)

corps: list[str] = []


def main() -> None:
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True, channel="chrome")
        page = b.new_page(viewport={"width": 1440, "height": 900})

        def sur_reponse(reponse):
            if "/agui/" in reponse.url and reponse.request.method == "POST":
                try:
                    corps.append(reponse.text())
                except Exception as exc:
                    print("corps illisible", exc)

        page.on("response", sur_reponse)
        page.goto("http://127.0.0.1:3000/connexion", wait_until="networkidle")
        page.fill('input[type="email"]', "admin@carso.mg")
        page.fill('input[type="password"]', "CarsoAdmin2026!")
        page.click('button[type="submit"]')
        page.wait_for_url("**/dashboard", timeout=30_000)
        page.goto("http://127.0.0.1:3000/missions", wait_until="networkidle")
        page.get_by_role("button", name="Ouvrir l'assistant").first.click()
        page.wait_for_timeout(1_500)
        champ = page.locator('[data-testid="copilot-chat-input"] textarea, textarea').first
        champ.fill(DEMANDE)
        champ.press("Enter")
        for _ in range(300):
            if page.locator('[data-testid="copilot-loading-cursor-local"]').count() == 0:
                break
            page.wait_for_timeout(1_000)
        page.wait_for_timeout(2_000)
        page.screenshot(path="var/diag_outils.png")
        b.close()

    with open("var/diag_outils_sse.txt", "w", encoding="utf-8") as sortie:
        for bloc in corps:
            sortie.write(bloc)
            sortie.write("\n\n=== FIN BLOC ===\n\n")
    print("blocs", len(corps), "taille", sum(len(c) for c in corps))


if __name__ == "__main__":
    main()
