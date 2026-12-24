"""Vérifie en navigateur les indications d'action d'artefact.

Un Observateur de mutations (injecté avant l'application) note chaque apparition
de `[data-testid="artefact-indication"]` : action (`generation` / `correction`),
texte et horodatage. On joue ensuite deux messages réels sur `agent_rh` :
1. génération d'un petit artefact (`render_artefact`) ;
2. correction ciblée (`corriger_artefact`).
On vérifie que chaque indication est apparue puis a disparu une fois le bloc
affiché / corrigé, et on capture une image au moment où elle est visible.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

FRONT = "http://localhost:3000"
SORTIE = Path("var")

DEMANDE_GENERATION = (
    "Appelle render_artefact avec artefact_id=\"ind\", "
    "html=\"<main><h1>Titre initial</h1><p>Bonjour</p></main>\", "
    "css=\"main{padding:8px}\", jsFunctions=\"\", jsExpressions=[], largeur=360. "
    "Aucun autre outil. Réponds ensuite en une phrase."
)
DEMANDE_CORRECTION = (
    "Corrige l'artefact ind avec corriger_artefact : champ=\"html\", "
    "remplacement=\"Titre initial\", nouveau=\"Titre corrigé\". "
    "Aucun autre outil. Réponds ensuite en une phrase."
)

OBSERVATEUR = r"""
(() => {
  window.__indications = [];
  const noter = (el) => {
    if (!el || el.nodeType !== 1) return;
    const cibles = el.matches('[data-testid="artefact-indication"]')
      ? [el]
      : [...el.querySelectorAll('[data-testid="artefact-indication"]')];
    for (const cible of cibles) {
      const texte = (cible.textContent || '').trim();
      const action = cible.getAttribute('data-action') || '';
      const deja = window.__indications.find((i) => i.action === action && i.texte === texte && !i.disparue);
      if (!deja) {
        window.__indications.push({ action, texte, apparue: Date.now(), disparue: null });
      }
    }
  };
  const observer = new MutationObserver((mutations) => {
    for (const m of mutations) {
      for (const noeud of m.addedNodes) noter(noeud);
      for (const noeud of m.removedNodes) {
        if (noeud.nodeType !== 1) continue;
        const cibles = noeud.matches?.('[data-testid="artefact-indication"]')
          ? [noeud]
          : [...(noeud.querySelectorAll?.('[data-testid="artefact-indication"]') || [])];
        for (const cible of cibles) {
          const action = cible.getAttribute('data-action') || '';
          const texte = (cible.textContent || '').trim();
          const entree = window.__indications.find((i) => i.action === action && i.texte === texte && !i.disparue);
          if (entree) entree.disparue = Date.now();
        }
      }
    }
  });
  const demarrer = () => observer.observe(document.documentElement, { childList: true, subtree: true });
  if (document.documentElement) demarrer();
  else window.addEventListener('DOMContentLoaded', demarrer);
})();
"""


def attendre(page: Page, condition, timeout_s: float = 240, pas_ms: int = 300) -> bool:
    debut = time.monotonic()
    while time.monotonic() - debut < timeout_s:
        if condition():
            return True
        page.wait_for_timeout(pas_ms)
    return False


def fin_de_run(page: Page) -> None:
    attendre(
        page,
        lambda: page.evaluate(
            "() => !document.body.innerText.includes('Réflexion')"
            " && !document.querySelector('[data-testid=\"copilot-chat-stop\"]')"
        ),
        timeout_s=180,
    )
    page.wait_for_timeout(2500)


def main() -> int:
    rapport: dict = {}
    with sync_playwright() as p:
        navigateur = p.chromium.launch(headless=True, channel="chrome")
        contexte = navigateur.new_context(viewport={"width": 1440, "height": 1000})
        page = contexte.new_page()
        page.add_init_script(OBSERVATEUR)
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

        # --- Génération -----------------------------------------------------
        champ.fill(DEMANDE_GENERATION)
        champ.press("Enter")
        vu_generation = attendre(
            page,
            lambda: page.evaluate(
                "() => !!document.querySelector('[data-testid=\"artefact-indication\"][data-action=\"generation\"]')"
            ),
            timeout_s=180,
            pas_ms=100,
        )
        rapport["1_indication_generation_vue"] = vu_generation
        if vu_generation:
            rapport["1_texte_generation"] = page.evaluate(
                "() => (document.querySelector('[data-testid=\"artefact-indication\"][data-action=\"generation\"]')"
                "?.textContent || '').trim()"
            )
            page.screenshot(path=str(SORTIE / "indication_generation.png"))
        vu_bloc = attendre(
            page,
            lambda: page.evaluate(
                "() => [...document.querySelectorAll('[data-testid=\"artifact-chat\"] iframe')]"
                ".some(i => i.getBoundingClientRect().height > 40)"
            ),
            timeout_s=180,
            pas_ms=200,
        )
        rapport["1_bloc_affiche"] = vu_bloc
        fin_de_run(page)
        rapport["1_indication_encore_la"] = page.evaluate(
            "() => document.querySelectorAll('[data-testid=\"artefact-indication\"]').length"
        )

        # --- Correction -----------------------------------------------------
        champ = page.locator('[data-testid="copilot-chat-input"] textarea, textarea').first
        champ.fill(DEMANDE_CORRECTION)
        champ.press("Enter")
        vu_correction = attendre(
            page,
            lambda: page.evaluate(
                "() => !!document.querySelector('[data-testid=\"artefact-indication\"][data-action=\"correction\"]')"
            ),
            timeout_s=180,
            pas_ms=100,
        )
        rapport["2_indication_correction_vue"] = vu_correction
        if vu_correction:
            rapport["2_texte_correction"] = page.evaluate(
                "() => (document.querySelector('[data-testid=\"artefact-indication\"][data-action=\"correction\"]')"
                "?.textContent || '').trim()"
            )
            page.screenshot(path=str(SORTIE / "indication_correction.png"))
        fin_de_run(page)
        rapport["2_indication_encore_la"] = page.evaluate(
            "() => document.querySelectorAll('[data-testid=\"artefact-indication\"]').length"
        )
        rapport["journal_indications"] = page.evaluate("() => window.__indications || []")
        rapport["persiste"] = page.evaluate(
            """() => {
                try {
                    const tout = JSON.parse(sessionStorage.getItem('carso.chat.messages') || '{}');
                    const e = tout.agent_rh;
                    return e ? { nb: e.messages.length, roles: e.messages.map((m) => m.role) } : null;
                } catch (e) { return String(e); }
            }"""
        )

        SORTIE.mkdir(exist_ok=True)
        (SORTIE / "verifie_indication_artefact.json").write_text(
            json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(rapport, ensure_ascii=False, indent=2)[:5000])
        navigateur.close()
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
