"""Validation navigateur : le bloc d'artefact survit à la perte de l'activité.

Scénario :
1. un run réel crée l'application (`render_artefact`, artefact_id="suivi_rh") ;
2. on vérifie qu'elle s'affiche (bloc + iframe) ;
3. on **supprime** le message d'activité de la copie `sessionStorage`
   (`carso.chat.messages`) — ce qui se passe quand le quota est dépassé ou
   qu'une copie ancienne est relue — puis on recharge la page ;
4. l'application doit réapparaître depuis l'historique (appel d'outil
   `render_artefact`), sans doublon.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

FRONT = "http://localhost:3000"
SORTIE = Path("var")
DEMANDE = (
    "Affiche une petite application avec render_artefact et artefact_id=\"suivi_rh\" : "
    "une carte avec le titre « Suivi RH » et le paragraphe « Bonjour ». "
    "N'appelle pas generateSandboxedUi. Réponds ensuite en une phrase."
)


def etat(page: Page) -> dict:
    return page.evaluate(
        """() => {
            const blocs = [...document.querySelectorAll('[data-testid="artifact-chat"]')];
            let texte = '';
            const iframe = blocs.length ? blocs[blocs.length - 1].querySelector('iframe') : null;
            if (iframe) {
                try { texte = iframe.contentDocument ? iframe.contentDocument.body.innerText : ''; } catch (e) {}
            }
            let persiste = null;
            try {
                const tout = JSON.parse(sessionStorage.getItem('carso.chat.messages') || '{}');
                persiste = Object.fromEntries(Object.entries(tout).map(([a, e]) => [
                    a, { nb: e.messages.length, roles: e.messages.map((m) => m.role) },
                ]));
            } catch (e) { persiste = String(e); }
            return {
                blocs: blocs.length,
                iframe_hauteur: iframe ? Math.round(iframe.getBoundingClientRect().height) : 0,
                texte,
                persiste,
            };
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
    rapport: dict = {}
    with sync_playwright() as p:
        navigateur = p.chromium.launch(headless=True, channel="chrome")
        contexte = navigateur.new_context(viewport={"width": 1440, "height": 1000})
        page = contexte.new_page()

        page.goto(f"{FRONT}/connexion", wait_until="networkidle")
        page.evaluate(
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
            }"""
        )
        page.goto(f"{FRONT}/missions", wait_until="networkidle")
        page.get_by_role("button", name="Ouvrir l'assistant").first.click(force=True)
        page.wait_for_timeout(1500)
        champ = page.locator('[data-testid="copilot-chat-input"] textarea, textarea').first
        champ.fill(DEMANDE)
        champ.press("Enter")

        affiche = attendre(
            page,
            lambda: page.evaluate(
                "() => [...document.querySelectorAll('[data-testid=\"artifact-chat\"] iframe')]"
                ".some(i => i.getBoundingClientRect().height > 40)"
            ),
            timeout_s=240,
        )
        rapport["1_run_affiche"] = affiche
        rapport["1_etat"] = etat(page)
        if affiche:
            rapport["1_texte"] = etat(page)["texte"]

        # Simulation de la perte : on retire les messages d'activité de la copie
        # locale, comme une écriture en échec (quota) ou une copie ancienne.
        page.evaluate(
            """() => {
                const cle = 'carso.chat.messages';
                const tout = JSON.parse(sessionStorage.getItem(cle) || '{}');
                for (const agent of Object.keys(tout)) {
                    tout[agent].messages = tout[agent].messages.filter((m) => m.role !== 'activity');
                }
                sessionStorage.setItem(cle, JSON.stringify(tout));
            }"""
        )
        rapport["2_apres_suppression"] = etat(page)
        page.reload(wait_until="networkidle")
        page.wait_for_timeout(1500)
        if page.get_by_role("button", name="Ouvrir l'assistant").count():
            page.get_by_role("button", name="Ouvrir l'assistant").first.click(force=True)
        revient = attendre(
            page,
            lambda: page.evaluate(
                "() => [...document.querySelectorAll('[data-testid=\"artifact-chat\"] iframe')]"
                ".some(i => i.getBoundingClientRect().height > 40)"
            ),
            timeout_s=30,
        )
        page.wait_for_timeout(1500)
        rapport["3_apres_reload"] = etat(page)
        rapport["3_revient"] = revient
        page.screenshot(path=str(SORTIE / "valide_reconstruction_apres_reload.png"))
        rapport["ok"] = bool(affiche and revient and rapport["3_apres_reload"]["blocs"] == 1)

        SORTIE.mkdir(exist_ok=True)
        (SORTIE / "valide_reconstruction_artefact.json").write_text(
            json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(rapport, ensure_ascii=False, indent=2)[:4000])
        navigateur.close()
        return 0 if rapport["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
