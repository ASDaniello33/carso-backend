"""Reproduction naturelle : perte de l'application de l'agent statistique (Rapports).

L'application générée par `agent_statistique` s'affiche dans l'onglet
« Application » de la page Rapports : elle est publiée par le rendu de
l'activité dans le chat (`ArtifactGenereProvider`, en mémoire).

Scénario, sans aucune retouche de `sessionStorage` :
1. run réel sur /rapports demandant `render_artefact` (artefact_id repro_rapports) ;
2. l'onglet « Application » des Rapports est actif et rend l'iframe ;
3. rechargement de la page /rapports (le panneau assistant est fermé par défaut
   après un rechargement) ;
4. on relève si l'onglet « Application » existe encore ;
5. on ouvre le panneau assistant et on relève à nouveau.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

FRONT = "http://localhost:3000"
SORTIE = Path("var")
DEMANDE = (
    "Appelle UNIQUEMENT render_artefact, sans aucun autre outil, avec "
    "artefact_id=\"repro_rapports\", largeur=1000, css=\"\", "
    "html=\"<main><h1>Rapports repro</h1><p>Bonjour</p></main>\", "
    "jsFunctions=\"\", jsExpressions=[]. Réponds ensuite en une phrase."
)


def etat(page: Page) -> dict:
    return page.evaluate(
        """() => {
            const onglets = [...document.querySelectorAll('[role="tab"]')];
            const ongletArtifact = onglets.find((o) => (o.textContent || '').trim() === 'Application');
            let iframes = document.querySelectorAll('iframe').length;
            let texteIframe = '';
            try {
                const cadre = document.querySelector('iframe');
                if (cadre && cadre.contentDocument) texteIframe = cadre.contentDocument.body.innerText;
            } catch (e) {}
            let persiste = null;
            try {
                const tout = JSON.parse(sessionStorage.getItem('carso.chat.messages') || '{}');
                persiste = Object.fromEntries(Object.entries(tout).map(([a, e]) => [
                    a, { nb: e.messages.length, roles: e.messages.map((m) => m.role),
                         activites: e.messages.filter((m) => m.role === 'activity').map((m) => m.id) }
                ]));
            } catch (e) { persiste = String(e); }
            return {
                url: location.pathname,
                onglets: onglets.map((o) => ({ nom: (o.textContent || '').trim(), desactive: o.disabled })),
                ongletApplicationActif: ongletArtifact ? !ongletArtifact.disabled : false,
                ongletSelectionne: (onglets.find((o) => o.getAttribute('aria-selected') === 'true') || {}).textContent,
                iframes,
                texteIframe,
                panneauOuvert: !!document.querySelector('[data-testid="copilot-chat"]'),
                persiste,
            };
        }"""
    )


def attendre(page: Page, condition, timeout_s: float = 240, pas_ms: int = 700) -> bool:
    debut = time.monotonic()
    while time.monotonic() - debut < timeout_s:
        if condition():
            return True
        page.wait_for_timeout(pas_ms)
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
        page.goto(f"{FRONT}/rapports", wait_until="networkidle")
        page.get_by_role("button", name="Ouvrir l'assistant").first.click(force=True)
        page.wait_for_timeout(1500)
        champ = page.locator('[data-testid="copilot-chat-input"] textarea, textarea').first
        champ.fill(DEMANDE)
        champ.press("Enter")

        # Attente de l'application publiée (onglet Application actif ou carte prête).
        pret = attendre(
            page,
            lambda: page.evaluate(
                "() => { const o = [...document.querySelectorAll('[role=\"tab\"]')]"
                ".find((x) => (x.textContent || '').trim() === 'Application');"
                " return !!o && !o.disabled; }"
            ),
            timeout_s=300,
            pas_ms=500,
        )
        rapport["1_onglet_application_pret"] = pret
        # Fin de run.
        attendre(
            page,
            lambda: page.evaluate(
                "() => !document.body.innerText.includes('Réflexion')"
                " && !document.querySelector('[data-testid=\"copilot-chat-stop\"]')"
            ),
            timeout_s=180,
        )
        page.wait_for_timeout(2500)
        rapport["2_apres_run"] = etat(page)
        page.screenshot(path=str(SORTIE / "repro_rapports_apres_run.png"))

        # Rechargement : le panneau assistant est fermé au montage.
        page.reload(wait_until="networkidle")
        page.wait_for_timeout(2500)
        rapport["3_apres_reload_panneau_ferme"] = etat(page)
        page.screenshot(path=str(SORTIE / "repro_rapports_apres_reload.png"))

        # Ouverture du panneau assistant : la reconstruction doit republier.
        if page.get_by_role("button", name="Ouvrir l'assistant").count():
            page.get_by_role("button", name="Ouvrir l'assistant").first.click(force=True)
        page.wait_for_timeout(3500)
        rapport["4_apres_ouverture_panneau"] = etat(page)
        page.screenshot(path=str(SORTIE / "repro_rapports_apres_ouverture.png"))

        SORTIE.mkdir(exist_ok=True)
        (SORTIE / "repro_disparition_rapports.json").write_text(
            json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(rapport, ensure_ascii=False, indent=2)[:6000])
        navigateur.close()
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
