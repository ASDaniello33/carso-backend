"""Sonde : rechargement déclenché au premier instant où le bloc apparaît dans le DOM.

Un observateur de mutations injecté avant l'application déclenche
`location.reload()` dès qu'un élément `[data-testid="artifact-chat"]` est inséré
(une seule fois, garde dans `window.name`). Au démarrage du document suivant,
on lit (lecture seule) le contenu restauré de `carso.chat.messages`, puis on
ouvre le panneau pour voir ce qui s'affiche.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

FRONT = "http://localhost:3000"
SORTIE = Path("var")
DEMANDE = (
    "Appelle render_artefact avec artefact_id=\"immediat\", "
    "html=\"<main><h1>Immediat</h1><p>Bonjour</p></main>\", "
    "css=\"main{padding:8px}\", jsFunctions=\"\", jsExpressions=[], largeur=360. "
    "Aucun autre outil. Réponds ensuite en une phrase."
)

INSTRUMENTATION = r"""
(() => {
  let journal = { demarrages: [], reloads: [] };
  try {
    if (window.name && window.name.startsWith('{')) journal = JSON.parse(window.name);
  } catch (e) {}
  if (!journal.demarrages) journal.demarrages = [];
  if (!journal.reloads) journal.reloads = [];
  const enregistrer = () => { try { window.name = JSON.stringify(journal); } catch (e) {} };
  window.__lireJournal = () => journal;

  try {
    const brut = sessionStorage.getItem('carso.chat.messages') || '{}';
    const tout = JSON.parse(brut);
    journal.demarrages.push({
      quand: Date.now(),
      url: location.pathname,
      octets: brut.length,
      agents: Object.fromEntries(Object.entries(tout).map(([a, e]) => [a, {
        nb: e.messages.length,
        roles: e.messages.map((m) => m.role),
        activites: e.messages.filter((m) => m.role === 'activity').map((m) => ({
          id: m.id,
          content: m.content || null,
        })),
        outils: e.messages.flatMap((m) => (m.toolCalls || []).map((t) => t.function && t.function.name)),
      }])),
    });
  } catch (e) { journal.demarrages.push({ erreur: String(e) }); }
  enregistrer();

  const dejaReloade = journal.reloads.length > 0;
  if (!dejaReloade) {
    const observer = new MutationObserver(() => {
      if (journal.reloads.length > 0) return;
      if (document.querySelector('[data-testid="artifact-chat"]')) {
        journal.reloads.push({ quand: Date.now() });
        enregistrer();
        observer.disconnect();
        location.reload();
      }
    });
    const demarrer = () => observer.observe(document.documentElement, { childList: true, subtree: true });
    if (document.documentElement) demarrer();
    else window.addEventListener('DOMContentLoaded', demarrer);
  }
})();
"""


def attendre(page: Page, condition, timeout_s: float = 240, pas_ms: int = 100) -> bool:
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
        page.add_init_script(INSTRUMENTATION)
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

        # Le rechargement est déclenché par la page elle-même au premier rendu
        # du bloc. On attend que la page soit revenue.
        time.sleep(3)
        attendre(
            page,
            lambda: page.evaluate("() => (window.__lireJournal?.().reloads || []).length > 0"),
            timeout_s=240,
            pas_ms=200,
        )
        page.wait_for_timeout(1200)
        rapport["journal_apres_reload"] = page.evaluate("() => window.__lireJournal()")

        # Ouverture du panneau assistant : que voit-on ?
        if page.get_by_role("button", name="Ouvrir l'assistant").count():
            page.get_by_role("button", name="Ouvrir l'assistant").first.click(force=True)
        page.wait_for_timeout(3500)
        rapport["dom_apres_ouverture"] = page.evaluate(
            """() => {
                const blocs = [...document.querySelectorAll('[data-testid="artifact-chat"]')];
                const iframe = blocs.length ? blocs[blocs.length - 1].querySelector('iframe') : null;
                const carte = blocs.length ? (blocs[blocs.length - 1].textContent || '').trim().slice(0, 120) : '';
                return { nb: blocs.length, carte,
                         iframe: iframe ? Math.round(iframe.getBoundingClientRect().height) : 0,
                         roles: (() => { try {
                           const tout = JSON.parse(sessionStorage.getItem('carso.chat.messages') || '{}');
                           const e = tout.agent_rh;
                           return e ? e.messages.map((m) => m.role) : null;
                         } catch (e) { return String(e); } })() };
            }"""
        )
        rapport["journal_final"] = page.evaluate("() => window.__lireJournal()")

        SORTIE.mkdir(exist_ok=True)
        (SORTIE / "sonde_reload_immediat.json").write_text(
            json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(rapport, ensure_ascii=False, indent=2)[:6000])
        navigateur.close()
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
