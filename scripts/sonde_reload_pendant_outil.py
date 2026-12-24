"""Sonde : que restaure la page rechargée pendant l'exécution de render_artefact ?

Lecture seule : un script injecté avant l'application note, à chaque démarrage
de document, le contenu de `sessionStorage['carso.chat.messages']` tel qu'il est
au chargement (rôles, id d'activité, noms d'outils des appels). Il note aussi ce
que le flux SSE serveur avait envoyé avant le rechargement. Le journal vit dans
`window.name` (survit au rechargement).
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

FRONT = "http://localhost:3000"
SORTIE = Path("var")
DEMANDE = (
    "Appelle render_artefact avec artefact_id=\"sonde\", "
    "html=\"<main><h1>Sonde</h1><p>Bonjour</p></main>\", "
    "css=\"main{padding:8px}\", jsFunctions=\"\", jsExpressions=[], largeur=360. "
    "Aucun autre outil. Réponds ensuite en une phrase."
)

INSTRUMENTATION = r"""
(() => {
  let journal = { demarrages: [], requetes: [], flux: [] };
  try {
    if (window.name && window.name.startsWith('{')) journal = JSON.parse(window.name);
  } catch (e) {}
  if (!journal.demarrages) journal.demarrages = [];
  const enregistrer = () => { try { window.name = JSON.stringify(journal); } catch (e) {} };
  window.__lireJournal = () => journal;

  // Lu AVANT toute exécution de l'application (script d'init).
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
          generating: m.content && m.content.generating,
          cssComplete: m.content && m.content.cssComplete,
          htmlComplete: m.content && m.content.htmlComplete,
          htmlTaille: m.content && Array.isArray(m.content.html) ? m.content.html.join('').length : null,
          cles: m.content ? Object.keys(m.content) : [],
        })),
        outils: e.messages.flatMap((m) => (m.toolCalls || []).map((t) => t.function && t.function.name)),
        argsRendu: e.messages
          .flatMap((m) => m.toolCalls || [])
          .filter((t) => t.function && t.function.name === 'render_artefact')
          .map((t) => {
            try {
              const a = JSON.parse((t.function && t.function.arguments) || '{}');
              return { artefact_id: a.artefact_id, html: typeof a.html === 'string' && a.html.length > 0 };
            } catch (e) { return { illisible: true }; }
          }),
      }])),
    });
  } catch (e) { journal.demarrages.push({ erreur: String(e) }); }
  enregistrer();

  const vraiFetch = window.fetch.bind(window);
  window.fetch = async (entree, init) => {
    const url = typeof entree === 'string' ? entree : (entree && entree.url) || '';
    const methode = (init && init.method) || 'GET';
    const estAgui = url.includes('/agui/') && methode.toUpperCase() === 'POST';
    const reponse = await vraiFetch(entree, init);
    if (estAgui) {
      journal.requetes.push({ url, quand: Date.now() });
      enregistrer();
      const clone = reponse.clone();
      clone.text().then((texte) => {
        const types = [];
        for (const ligne of texte.split('\n')) {
          if (!ligne.startsWith('data:')) continue;
          const brut = ligne.slice(5).trim();
          if (!brut || brut === '[DONE]') continue;
          try { types.push(JSON.parse(brut).type); } catch (e) {}
        }
        journal.flux.push({ url, types: [...new Set(types)] });
        enregistrer();
      }).catch(() => {});
    }
    return reponse;
  };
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

        apparu = attendre(
            page,
            lambda: page.evaluate(
                "() => document.querySelectorAll('[data-testid=\"artifact-chat\"]').length > 0"
            ),
            timeout_s=240,
            pas_ms=100,
        )
        rapport["bloc_apparu"] = apparu
        # Rechargement immédiat : l'outil render_artefact s'exécute encore.
        page.reload(wait_until="domcontentloaded")
        page.wait_for_timeout(1200)
        rapport["journal_juste_apres_reload"] = page.evaluate("() => window.__lireJournal()")

        # Ouverture du panneau : le bloc revient-il ? (reconstruction active)
        if page.get_by_role("button", name="Ouvrir l'assistant").count():
            page.get_by_role("button", name="Ouvrir l'assistant").first.click(force=True)
        revient = attendre(
            page,
            lambda: page.evaluate(
                "() => [...document.querySelectorAll('[data-testid=\"artifact-chat\"] iframe')]"
                ".some(i => i.getBoundingClientRect().height > 40)"
            ),
            timeout_s=30,
            pas_ms=200,
        )
        page.wait_for_timeout(1200)
        rapport["bloc_revient"] = revient
        rapport["roles_apres_reload"] = page.evaluate(
            """() => {
                try {
                    const tout = JSON.parse(sessionStorage.getItem('carso.chat.messages') || '{}');
                    const e = tout.agent_rh;
                    return e ? { roles: e.messages.map((m) => m.role),
                                 activites: e.messages.filter((m) => m.role === 'activity').map((m) => ({
                                   id: m.id, generating: m.content && m.content.generating,
                                   htmlComplete: m.content && m.content.htmlComplete,
                                   htmlTaille: m.content && Array.isArray(m.content.html) ? m.content.html.join('').length : null,
                                 })) } : null;
                } catch (e) { return String(e); }
            }"""
        )
        rapport["dom_bloc"] = page.evaluate(
            """() => {
                const blocs = [...document.querySelectorAll('[data-testid="artifact-chat"]')];
                const iframe = blocs.length ? blocs[blocs.length - 1].querySelector('iframe') : null;
                return { nb: blocs.length,
                         texte: blocs.length ? (blocs[blocs.length - 1].textContent || '').trim().slice(0, 120) : '',
                         iframe: iframe ? Math.round(iframe.getBoundingClientRect().height) : 0 };
            }"""
        )
        rapport["journal_final"] = page.evaluate("() => window.__lireJournal()")

        SORTIE.mkdir(exist_ok=True)
        (SORTIE / "sonde_reload_pendant_outil.json").write_text(
            json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(rapport, ensure_ascii=False, indent=2)[:6000])
        navigateur.close()
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
