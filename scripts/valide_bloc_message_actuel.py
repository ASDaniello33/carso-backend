"""Validation navigateur : le bloc corrigé s'affiche dans le message actuel.

Deux messages utilisateur, donc deux runs :

1. message 1 : `render_artefact` (artefact_id="suivi_rh", carte « Suivi RH »
   avec le paragraphe « Bonjour ») ;
2. message 2 : corrige le titre (« Suivi RH validé ») avec `corriger_artefact`
   (même artefact_id).

On compte les blocs `artifact-chat` et on regarde **où** est le bloc : dans le
dernier message assistant (message actuel) ou plus haut dans le fil.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

FRONT = "http://localhost:3000"
SORTIE = Path("var")
SELECTEUR_BLOC = '[data-testid="artifact-chat"]'
SELECTEUR_MESSAGE = '[data-testid="copilot-assistant-message"]'
DEMANDE_1 = (
    "Affiche une petite application avec render_artefact et artefact_id=\"suivi_rh\" : "
    "une carte avec le titre « Suivi RH » et le paragraphe « Bonjour ». "
    "N'appelle pas generateSandboxedUi et ne recopie pas le code dans ta réponse. "
    "Réponds ensuite en une phrase."
)
DEMANDE_2 = (
    "Corrige le titre de l'application : appelle corriger_artefact avec "
    "artefact_id=\"suivi_rh\", champ=\"html\", remplacement=\"Suivi RH\", "
    "nouveau=\"Suivi RH validé\". Ne recrée pas l'application. "
    "Réponds ensuite en une phrase."
)


def journaliser(message: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)


def etat(page: Page) -> dict:
    """Nombre de blocs, message qui les porte, position du bloc dans le fil."""
    return page.evaluate(
        """() => {
            const messages = [...document.querySelectorAll('[data-testid="copilot-assistant-message"]')];
            const blocs = [...document.querySelectorAll('[data-testid="artifact-chat"]')];
            const dernier = messages.length ? messages[messages.length - 1] : null;
            const details = blocs.map((bloc) => {
                const porteur = messages.find((m) => m.contains(bloc)) || null;
                const iframe = bloc.querySelector('iframe');
                let texte = '';
                if (iframe) {
                    try { texte = iframe.contentDocument ? iframe.contentDocument.body.innerText : ''; } catch (e) {}
                }
                const cadre = bloc.getBoundingClientRect();
                return {
                    rang_message: porteur ? messages.indexOf(porteur) : -1,
                    nb_messages: messages.length,
                    dans_dernier_message: !!porteur && porteur === dernier,
                    texte: texte.slice(0, 200),
                    visible_ecran: cadre.top >= 0 && cadre.bottom <= window.innerHeight,
                };
            });
            return {
                blocs: blocs.length,
                messages: messages.length,
                details,
            };
        }"""
    )


def texte_iframes(page: Page) -> str:
    return page.evaluate(
        """() => [...document.querySelectorAll('[data-testid="artifact-chat"] iframe')]
            .map((i) => { try { return i.contentDocument ? i.contentDocument.body.innerText : ''; }
                          catch (e) { return ''; } })
            .join(' | ')"""
    )


def run_termine(page: Page) -> bool:
    return page.locator('[data-testid="copilot-chat-stop"]').count() == 0


def attendre(page: Page, test, timeout_s: float = 300, pas_ms: int = 700) -> bool:
    debut = time.monotonic()
    while time.monotonic() - debut < timeout_s:
        if test():
            return True
        page.wait_for_timeout(pas_ms)
    return False


def envoyer(page: Page, demande: str) -> None:
    champ = page.locator('[data-testid="copilot-chat-input"] textarea, textarea').first
    champ.fill(demande)
    champ.press("Enter")


def main() -> int:
    rapport: dict = {}
    erreurs_console: list[str] = []
    SORTIE.mkdir(exist_ok=True)

    with sync_playwright() as p:
        navigateur = p.chromium.launch(headless=True, channel="chrome")
        contexte = navigateur.new_context(viewport={"width": 1440, "height": 1000})
        page = contexte.new_page()
        page.on(
            "console",
            lambda m: erreurs_console.append(m.text) if m.type == "error" else None,
        )

# Connexion par le formulaire réel : injecter la session dans
        # `sessionStorage` laissait l'espace privé sur « Chargement de votre
        # espace... » (le contexte s'initialise au chargement du module).
        page.goto(f"{FRONT}/connexion", wait_until="networkidle")
        page.wait_for_selector('button[type="submit"]:not([disabled])', timeout=30_000)
        page.wait_for_timeout(800)
        page.fill('input[type="email"]', "admin@carso.mg")
        page.fill('input[type="password"]', "CarsoAdmin2026!")
        page.click('button[type="submit"]')
        page.wait_for_url("**/dashboard", timeout=90_000)
        journaliser("connexion OK")

        page.goto(f"{FRONT}/missions", wait_until="networkidle")
        bouton = page.get_by_role("button", name="Ouvrir l'assistant").first
        bouton.wait_for(timeout=60_000)
        bouton.click(force=True)
        page.wait_for_timeout(1_500)

        # --- message 1 : création du bloc ---------------------------------
        envoyer(page, DEMANDE_1)
        journaliser("message 1 envoyé (render_artefact)")
        affiche = attendre(
            page,
            lambda: page.locator(f"{SELECTEUR_BLOC} iframe").count() > 0
            and "Bonjour" in texte_iframes(page),
            timeout_s=420,
        )
        attendre(page, lambda: run_termine(page), timeout_s=180)
        page.wait_for_timeout(1_500)
        rapport["1_creation"] = etat(page)
        journaliser(f"après le run 1 : blocs={rapport['1_creation']['blocs']}")
        page.screenshot(path=str(SORTIE / "bloc_message_actuel_1.png"))

        # --- message 2 : correction dans un nouveau run -------------------
        envoyer(page, DEMANDE_2)
        journaliser("message 2 envoyé (corriger_artefact)")
        corrige = attendre(
            page,
            lambda: "validé" in texte_iframes(page),
            timeout_s=420,
        )
        attendre(page, lambda: run_termine(page), timeout_s=180)
        page.wait_for_timeout(2_000)
        rapport["2_correction"] = etat(page)
        page.screenshot(path=str(SORTIE / "bloc_message_actuel_2.png"))
        journaliser(f"après le run 2 : blocs={rapport['2_correction']['blocs']}")

        # Bloc hors écran ? On mesure la distance au haut du fil visible.
        rapport["2_position_pixels"] = page.evaluate(
            """() => {
                const bloc = document.querySelector('[data-testid="artifact-chat"]');
                if (!bloc) return null;
                const cadre = bloc.getBoundingClientRect();
                return { haut: Math.round(cadre.top), hauteur: Math.round(cadre.height),
                         fenetre: window.innerHeight };
            }"""
        )

        dernier = (rapport["2_correction"]["details"] or [{}])[-1]
        rapport["ok"] = bool(
            affiche
            and corrige
            and rapport["1_creation"]["blocs"] == 1
            and rapport["2_correction"]["blocs"] == 1
            and dernier.get("dans_dernier_message") is True
        )
        rapport["erreurs_console"] = erreurs_console[-10:]
        (SORTIE / "valide_bloc_message_actuel.json").write_text(
            json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(rapport, ensure_ascii=False, indent=2)[:5000])
        navigateur.close()
        return 0 if rapport["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
