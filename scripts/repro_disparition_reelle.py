"""Reproduction réelle de la disparition du bloc d'artefact (sans toucher au stockage).

Objectif : vérifier la cause réelle par l'observation, sans retirer
artificiellement le message d'activité de `sessionStorage`.

Le script :
1. instrumente `window.fetch` avant le chargement de l'application pour lire
   les requêtes AG-UI (corps envoyé) et les réponses SSE (dont
   `MESSAGES_SNAPSHOT`) ;
2. joue un run réel sur `agent_rh` qui affiche un petit artefact ;
3. enchaîne les gestes naturels de l'utilisateur : fermeture/réouverture du
   panneau, changement de section puis retour, rechargement de la page ;
4. relève à chaque étape le nombre de blocs `artifact-chat`, le contenu de la
   copie persistée (lecture seule) et ce que le serveur a réellement envoyé.

Aucune écriture dans `sessionStorage` n'est faite sur les messages du chat :
seule la session d'authentification est posée par l'API de connexion, comme le
fait l'écran de connexion.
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
  const journal = { requetes: [], flux: [] };
  window.__agui_journal = journal;
  const vraiFetch = window.fetch.bind(window);
  window.fetch = async (entree, init) => {
    const url = typeof entree === 'string' ? entree : (entree && entree.url) || '';
    const methode = (init && init.method) || (entree && entree.method) || 'GET';
    let corpsTexte = init && typeof init.body === 'string' ? init.body : null;
    const estAgui = url.includes('/agui/') && methode.toUpperCase() === 'POST';
    const reponse = await vraiFetch(entree, init);
    if (estAgui) {
      let envoye = null;
      try {
        const c = JSON.parse(corpsTexte || '{}');
        envoye = {
          threadId: c.threadId,
          roles: (c.messages || []).map((m) => m.role),
          activitesEnvoyees: (c.messages || []).filter((m) => m.role === 'activity').length,
          outils: (c.messages || []).flatMap((m) => (m.toolCalls || []).map((t) => t.function && t.function.name)),
        };
      } catch (e) { envoye = { erreur: String(e) }; }
      journal.requetes.push({ url, envoye });
      const clone = reponse.clone();
      clone.text().then((texte) => {
        const evenements = [];
        for (const ligne of texte.split('\n')) {
          if (!ligne.startsWith('data:')) continue;
          const brut = ligne.slice(5).trim();
          if (!brut || brut === '[DONE]') continue;
          try { evenements.push(JSON.parse(brut)); } catch (e) {}
        }
        const resumes = [];
        for (const ev of evenements) {
          if (ev.type === 'MESSAGES_SNAPSHOT') {
            const messages = ev.messages || [];
            resumes.push({
              type: ev.type,
              nb: messages.length,
              roles: messages.map((m) => m.role),
              activites: messages.filter((m) => m.role === 'activity').length,
              outils: messages.flatMap((m) => (m.toolCalls || []).map((t) => t.function && t.function.name)),
              htmlAppel: messages
                .filter((m) => m.role === 'assistant')
                .flatMap((m) => (m.toolCalls || []))
                .filter((t) => t.function && t.function.name === 'render_artefact')
                .map((t) => {
                  try {
                    const a = JSON.parse(t.function.arguments || '{}');
                    return { artefact_id: a.artefact_id, aHtml: typeof a.html === 'string' && a.html.length > 0 };
                  } catch (e) { return { erreur: String(e) }; }
                }),
            });
          }
        }
        journal.flux.push({
          url,
          types: [...new Set(evenements.map((e) => e.type))],
          snapshots: resumes,
        });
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

        affiche = attendre(
            page,
            lambda: page.evaluate(
                "() => [...document.querySelectorAll('[data-testid=\"artifact-chat\"] iframe')]"
                ".some(i => i.getBoundingClientRect().height > 40)"
            ),
            timeout_s=240,
        )
        rapport["1_affiche"] = affiche
        rapport["1_etat"] = etat(page)

        # Fin réelle du run.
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
        page.screenshot(path=str(SORTIE / "repro_reelle_apres_run.png"))

        # Geste 1 : fermeture du panneau, puis réouverture.
        fermer = page.get_by_role("button", name="Fermer l'assistant")
        if fermer.count():
            fermer.first.click(force=True)
            page.wait_for_timeout(1800)
            rapport["3_chat_ferme"] = etat(page)
            page.get_by_role("button", name="Ouvrir l'assistant").first.click(force=True)
            page.wait_for_timeout(2200)
            rapport["4_chat_reouvert"] = etat(page)
        else:
            rapport["3_fermer_introuvable"] = True

        # Geste 2 : changement de section (Rapports) puis retour (Missions).
        page.goto(f"{FRONT}/rapports", wait_until="networkidle")
        page.wait_for_timeout(1500)
        rapport["5_section_rapports"] = etat(page)
        page.goto(f"{FRONT}/missions", wait_until="networkidle")
        page.wait_for_timeout(1500)
        if page.get_by_role("button", name="Ouvrir l'assistant").count():
            page.get_by_role("button", name="Ouvrir l'assistant").first.click(force=True)
        page.wait_for_timeout(2200)
        rapport["6_retour_missions"] = etat(page)

        # Geste 3 : rechargement de la page.
        page.reload(wait_until="networkidle")
        page.wait_for_timeout(1800)
        if page.get_by_role("button", name="Ouvrir l'assistant").count():
            page.get_by_role("button", name="Ouvrir l'assistant").first.click(force=True)
        revient = attendre(
            page,
            lambda: page.evaluate(
                "() => [...document.querySelectorAll('[data-testid=\"artifact-chat\"] iframe')]"
                ".some(i => i.getBoundingClientRect().height > 40)"
            ),
            timeout_s=20,
        )
        page.wait_for_timeout(1500)
        rapport["7_apres_reload"] = etat(page)
        rapport["7_revient"] = revient

        journal = page.evaluate("() => window.__agui_journal || null")
        rapport["journal"] = journal

        SORTIE.mkdir(exist_ok=True)
        (SORTIE / "repro_disparition_reelle.json").write_text(
            json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(rapport, ensure_ascii=False, indent=2)[:9000])
        navigateur.close()
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
