"""Diagnostic : l'artefact affiché disparaît-il après fermeture du chat ou refresh ?

Étapes : créer un artefact par un run réel, puis compter les blocs `artifact-chat`
à chaque état et lire ce que contient la persistance sessionStorage
(`carso.chat.messages`) : rôles des messages, activité présente ou non.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

FRONT = "http://localhost:3000"
DEMANDE = (
    "Affiche une petite application avec render_artefact et artefact_id=\"diag\". "
    "Une carte avec le titre « Test diagnostic » et le paragraphe « Bonjour ». "
    "N'appelle pas generateSandboxedUi. Réponds ensuite en une phrase."
)


def etat(page: Page) -> dict:
    return page.evaluate(
        """() => {
            const blocs = document.querySelectorAll('[data-testid="artifact-chat"]').length;
            const persist = window.sessionStorage.getItem('carso.chat.messages') || '';
            let resume = null;
            try {
                const tout = JSON.parse(persist);
                resume = Object.fromEntries(Object.entries(tout).map(([agent, e]) => [
                    agent,
                    {
                        fil: e.fil,
                        nb: e.messages.length,
                        roles: e.messages.map((m) => m.role),
                        activites: e.messages.filter((m) => m.role === 'activity').map((m) => ({
                            id: m.id,
                            type: m.activityType,
                            cles: Object.keys(m.content || {}),
                            generating: m.content && m.content.generating,
                            htmlComplet: m.content && m.content.htmlComplete,
                        })),
                    },
                ]));
            } catch (e) { resume = String(e); }
            return { blocs, persiste: resume, url: location.pathname };
        }"""
    )


def attendre(page: Page, condition, timeout_s: float = 240) -> bool:
    debut = time.monotonic()
    while time.monotonic() - debut < timeout_s:
        if condition():
            return True
        page.wait_for_timeout(700)
    return False


def main() -> int:
    rapport = {}
    with sync_playwright() as p:
        navigateur = p.chromium.launch(headless=True, channel="chrome")
        contexte = navigateur.new_context(viewport={"width": 1440, "height": 1000})
        page = contexte.new_page()
        page.goto(f"{FRONT}/connexion", wait_until="networkidle")
        page.fill('input[type="email"]', "admin@carso.mg")
        page.fill('input[type="password"]', "CarsoAdmin2026!")
        page.click('button[type="submit"]')
        page.wait_for_timeout(1000)
        page.goto(f"{FRONT}/missions", wait_until="networkidle")

        # Connexion par sessionStorage (le formulaire n'arrive pas à naviguer
        # dans ce Chrome headless) : on lit le jeton via l'API.
        if "/dashboard" not in page.url:
            jeton = page.evaluate(
                """async () => {
                    const r = await fetch('http://localhost:8000/api/v1/auth/login', {
                        method: 'POST', headers: {'Content-Type': 'application/json'},
                        body: JSON.stringify({email: 'admin@carso.mg', mot_de_passe: 'CarsoAdmin2026!'})
                    });
                    const d = await r.json();
                    const m = await fetch('http://localhost:8000/api/v1/auth/me', {
                        headers: {Authorization: 'Bearer ' + d.access_token}
                    });
                    const utilisateur = await m.json();
                    sessionStorage.setItem('carso.auth.session', JSON.stringify({
                        access_token: d.access_token, utilisateur
                    }));
                    return !!d.access_token && !!utilisateur && !!utilisateur.id;
                }"""
            )
            rapport["jeton_par_api"] = jeton
            page.goto(f"{FRONT}/missions", wait_until="networkidle")
        rapport["url_apres_connexion"] = page.url

        bouton = page.get_by_role("button", name="Ouvrir l'assistant").first
        if bouton.count():
            bouton.click()
            page.wait_for_timeout(1500)
        champ = page.locator('[data-testid="copilot-chat-input"] textarea, textarea').first
        champ.fill(DEMANDE)
        champ.press("Enter")

        affiche = attendre(
            page,
            lambda: page.evaluate(
                "() => [...document.querySelectorAll('[data-testid=\"artifact-chat\"] iframe')].some(i => i.getBoundingClientRect().height > 40)"
            ),
            timeout_s=240,
        )
        # Attente de la FIN réelle du run (texte de clôture de l'agent).
        fini = attendre(
            page,
            lambda: page.evaluate(
                "() => !document.body.innerText.includes('Réflexion')"
                " && !document.querySelector('[data-testid=\"copilot-chat-stop\"]')"
            ),
            timeout_s=180,
        )
        page.wait_for_timeout(2500)
        rapport["1_run_fini"] = fini
        rapport["1_apres_run"] = etat(page)
        rapport["1_affiche"] = affiche
        page.screenshot(path="var/diag_disparition_1_apres_run.png")

        # Fermeture du panneau assistant puis réouverture
        fermer = page.get_by_role("button", name="Fermer l'assistant")
        if fermer.count():
            fermer.first.click(force=True)
            page.wait_for_timeout(1500)
            rapport["2_chat_ferme"] = etat(page)
            page.get_by_role("button", name="Ouvrir l'assistant").first.click(force=True)
            page.wait_for_timeout(2000)
            rapport["3_chat_reouvert"] = etat(page)
        else:
            rapport["2_fermer_introuvable"] = True
        Path("var").mkdir(exist_ok=True)
        Path("var/diag_disparition_artefact.json").write_text(
            json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(rapport, ensure_ascii=False, indent=2)[:6000])

        # Rechargement de la page
        page.reload(wait_until="networkidle")
        page.wait_for_timeout(2000)
        if page.get_by_role("button", name="Ouvrir l'assistant").count():
            page.get_by_role("button", name="Ouvrir l'assistant").first.click()
            page.wait_for_timeout(2500)
        rapport["4_apres_refresh"] = etat(page)

        Path("var").mkdir(exist_ok=True)
        Path("var/diag_disparition_artefact.json").write_text(
            json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(rapport, ensure_ascii=False, indent=2)[:6000])
        navigateur.close()
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
