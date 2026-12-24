"""Reproduction naturelle de la perte du bloc d'artefact + lecture du serveur.

Aucune retouche de `sessionStorage` sur les messages du chat : on observe ce que
l'application fait d'elle-même dans des gestes réels de l'utilisateur.

Scénarios (contexte navigateur neuf à chaque fois) :
A. run terminé, puis navigation SPA vers Rapports et retour, puis rechargement ;
B. rechargement **dès que le bloc apparaît** (pendant l'exécution de l'outil) ;
C. navigation SPA vers Rapports **dès que le bloc apparaît**, puis retour.

Pour chaque scénario, on note le nombre de blocs, l'état de la copie persistée
(lecture seule) et, via l'instrumentation de `fetch`, ce que le serveur a
réellement envoyé : requêtes (rôles des messages, activité envoyée ou non) et
`MESSAGES_SNAPSHOT` (présence de l'appel `render_artefact`, absence d'activité).
Le journal survit aux rechargements dans `window.name`.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

FRONT = "http://localhost:3000"
SORTIE = Path("var")
DEMANDE = (
    "Affiche une petite application avec render_artefact et artefact_id=\"repro\" : "
    "une carte avec le titre « Repro » et le paragraphe « Bonjour ». "
    "N'appelle pas generateSandboxedUi. Réponds ensuite en une phrase."
)

INSTRUMENTATION = r"""
(() => {
  if (window.__agui_installe) return;
  window.__agui_installe = true;
  let journal = { requetes: [], flux: [] };
  try {
    if (window.name && window.name.startsWith('{')) journal = JSON.parse(window.name);
  } catch (e) { journal = { requetes: [], flux: [] }; }
  const enregistrer = () => {
    try { window.name = JSON.stringify(journal); } catch (e) {}
  };
  window.__lireJournal = () => journal;
  const vraiFetch = window.fetch.bind(window);
  window.fetch = async (entree, init) => {
    const url = typeof entree === 'string' ? entree : (entree && entree.url) || '';
    const methode = (init && init.method) || (entree && entree.method) || 'GET';
    const corpsTexte = init && typeof init.body === 'string' ? init.body : null;
    const estAgui = url.includes('/agui/') && methode.toUpperCase() === 'POST';
    const reponse = await vraiFetch(entree, init);
    if (estAgui) {
      let envoye = null;
      try {
        const c = JSON.parse(corpsTexte || '{}');
        const messages = c.messages || [];
        envoye = {
          threadId: c.threadId,
          roles: messages.map((m) => m.role),
          activitesEnvoyees: messages.filter((m) => m.role === 'activity').length,
          outils: messages.flatMap((m) => (m.toolCalls || []).map((t) => t.function && t.function.name)),
          appelRenduComplet: messages
            .filter((m) => m.role === 'assistant')
            .flatMap((m) => m.toolCalls || [])
            .filter((t) => t.function && t.function.name === 'render_artefact')
            .map((t) => {
              try {
                const a = JSON.parse((t.function && t.function.arguments) || '{}');
                return { artefact_id: a.artefact_id, html: typeof a.html === 'string' && a.html.length > 0 };
              } catch (e) { return { illisible: true }; }
            }),
        };
      } catch (e) { envoye = { erreur: String(e) }; }
      journal.requetes.push({ url, envoye });
      enregistrer();
      const clone = reponse.clone();
      clone.text().then((texte) => {
        const evenements = [];
        for (const ligne of texte.split('\n')) {
          if (!ligne.startsWith('data:')) continue;
          const brut = ligne.slice(5).trim();
          if (!brut || brut === '[DONE]') continue;
          try { evenements.push(JSON.parse(brut)); } catch (e) {}
        }
        const snapshots = [];
        for (const ev of evenements) {
          if (ev.type !== 'MESSAGES_SNAPSHOT') continue;
          const messages = ev.messages || [];
          snapshots.push({
            nb: messages.length,
            roles: messages.map((m) => m.role),
            activites: messages.filter((m) => m.role === 'activity').length,
            outils: messages.flatMap((m) => (m.toolCalls || []).map((t) => t.function && t.function.name)),
            appelsRendus: messages
              .filter((m) => m.role === 'assistant')
              .flatMap((m) => m.toolCalls || [])
              .filter((t) => t.function && t.function.name === 'render_artefact')
              .map((t) => {
                try {
                  const a = JSON.parse((t.function && t.function.arguments) || '{}');
                  return { artefact_id: a.artefact_id, html: typeof a.html === 'string' && a.html.length > 0 };
                } catch (e) { return { illisible: true }; }
              }),
            resultats: messages.filter((m) => m.role === 'tool').length,
          });
        }
        journal.flux.push({
          url,
          types: [...new Set(evenements.map((e) => e.type))],
          snapshots,
        });
        enregistrer();
      }).catch(() => {});
    }
    return reponse;
  };
})();
"""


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
                const brut = sessionStorage.getItem('carso.chat.messages') || '{}';
                const tout = JSON.parse(brut);
                persiste = {
                    octets: brut.length,
                    agents: Object.fromEntries(Object.entries(tout).map(([a, e]) => [
                        a,
                        {
                            fil: e.fil,
                            nb: e.messages.length,
                            roles: e.messages.map((m) => m.role),
                            activites: e.messages.filter((m) => m.role === 'activity').map((m) => m.id),
                        },
                    ])),
                };
            } catch (e) { persiste = String(e); }
            return {
                blocs: blocs.length,
                iframe_hauteur: iframe ? Math.round(iframe.getBoundingClientRect().height) : 0,
                texte,
                persiste,
                url: location.pathname,
                chats: document.querySelectorAll('[data-testid="copilot-chat"]').length,
            };
        }"""
    )


def journal(page: Page) -> dict:
    return page.evaluate("() => (window.__lireJournal ? window.__lireJournal() : null)")


def attendre(page: Page, condition, timeout_s: float = 240, pas_ms: int = 500) -> bool:
    debut = time.monotonic()
    while time.monotonic() - debut < timeout_s:
        if condition():
            return True
        page.wait_for_timeout(pas_ms)
    return False


def bloc_present(page: Page) -> bool:
    return bool(
        page.evaluate("() => document.querySelectorAll('[data-testid=\"artifact-chat\"]').length > 0")
    )


def iframe_haute(page: Page) -> bool:
    return bool(
        page.evaluate(
            "() => [...document.querySelectorAll('[data-testid=\"artifact-chat\"] iframe')]"
            ".some(i => i.getBoundingClientRect().height > 40)"
        )
    )


def preparer(p) -> tuple:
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
    return navigateur, contexte, page


def envoyer(page: Page) -> None:
    champ = page.locator('[data-testid="copilot-chat-input"] textarea, textarea').first
    champ.fill(DEMANDE)
    champ.press("Enter")


def rouvrir(page: Page) -> None:
    bouton = page.get_by_role("button", name="Ouvrir l'assistant")
    if bouton.count():
        bouton.first.click(force=True)


def scenario_a(p) -> dict:
    rapport: dict = {}
    navigateur, _contexte, page = preparer(p)
    envoyer(page)
    rapport["affiche"] = attendre(page, lambda: iframe_haute(page), timeout_s=240)
    attendre(
        page,
        lambda: page.evaluate(
            "() => !document.body.innerText.includes('Réflexion')"
            " && !document.querySelector('[data-testid=\"copilot-chat-stop\"]')"
        ),
        timeout_s=180,
    )
    page.wait_for_timeout(2500)
    rapport["1_apres_run"] = etat(page)

    page.locator('a[href="/rapports"]').first.click(force=True)
    page.wait_for_timeout(2500)
    rapport["2_rapports"] = etat(page)
    page.locator('a[href="/missions"]').first.click(force=True)
    page.wait_for_timeout(2500)
    rouvrir(page)
    page.wait_for_timeout(2500)
    rapport["3_retour"] = etat(page)

    page.reload(wait_until="networkidle")
    page.wait_for_timeout(1800)
    rouvrir(page)
    rapport["4_revient_apres_reload"] = attendre(page, lambda: iframe_haute(page), timeout_s=20)
    page.wait_for_timeout(1500)
    rapport["4_apres_reload"] = etat(page)
    rapport["journal"] = journal(page)
    navigateur.close()
    return rapport


def scenario_b(p) -> dict:
    rapport: dict = {}
    navigateur, _contexte, page = preparer(p)
    envoyer(page)
    apparu = attendre(page, lambda: bloc_present(page), timeout_s=240, pas_ms=200)
    rapport["bloc_apparu"] = apparu
    rapport["1_au_moment_du_reload"] = etat(page)
    page.reload(wait_until="networkidle")
    page.wait_for_timeout(1500)
    rouvrir(page)
    rapport["2_revient_apres_reload"] = attendre(page, lambda: iframe_haute(page), timeout_s=20)
    page.wait_for_timeout(1500)
    rapport["2_apres_reload"] = etat(page)
    # Attente de la fin éventuelle d'un run relancé ou d'une reprise.
    page.wait_for_timeout(4000)
    rapport["3_apres_attente"] = etat(page)
    rapport["journal"] = journal(page)
    navigateur.close()
    return rapport


def scenario_c(p) -> dict:
    rapport: dict = {}
    navigateur, _contexte, page = preparer(p)
    envoyer(page)
    apparu = attendre(page, lambda: bloc_present(page), timeout_s=240, pas_ms=200)
    rapport["bloc_apparu"] = apparu
    rapport["1_avant_navigation"] = etat(page)
    page.locator('a[href="/rapports"]').first.click(force=True)
    page.wait_for_timeout(6000)
    rapport["2_rapports"] = etat(page)
    page.locator('a[href="/missions"]').first.click(force=True)
    page.wait_for_timeout(2500)
    rouvrir(page)
    page.wait_for_timeout(3000)
    rapport["3_retour"] = etat(page)
    rapport["journal"] = journal(page)
    navigateur.close()
    return rapport


def main() -> int:
    rapport: dict = {}
    with sync_playwright() as p:
        rapport["A_run_termine_puis_gestes"] = scenario_a(p)
        print("A terminé", flush=True)
        rapport["B_reload_pendant_run"] = scenario_b(p)
        print("B terminé", flush=True)
        rapport["C_navigation_pendant_run"] = scenario_c(p)
        print("C terminé", flush=True)

    SORTIE.mkdir(exist_ok=True)
    (SORTIE / "repro_disparition_naturelle.json").write_text(
        json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(rapport, ensure_ascii=False, indent=2)[:12000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
