"""Essai navigateur réel : `render_artefact` puis `corriger_artefact` (même artefact_id).

Un seul tour d'agent, sur le frontend `http://127.0.0.1:3000` (proxy 8000 -> backend
de test 8010) :

1. l'agent crée une petite application (carte « Suivi RH », paragraphe « Bonjour »)
   avec `render_artefact` et `artefact_id="suivi_rh"` ;
2. dans le même tour, il corrige le titre en appelant `corriger_artefact`
   (même identifiant, `champ="html"`) ;
3. le script lit le flux AG-UI (événements d'activité), compte les blocs
   `artifact-chat` du fil et le position de l'application dans le message, et
   prend une capture avant puis après la correction.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from playwright.sync_api import Page, sync_playwright

FRONT = "http://127.0.0.1:3000"
SORTIE = Path("var")
SELECTEUR = '[data-testid="artifact-chat"]'
DEMANDE = (
    "Construis une petite application interactive et corrige-la toi-même dans le même tour. "
    "Étape 1 : appelle render_artefact avec artefact_id=\"suivi_rh\", une carte dont le titre est "
    "« Suivi RH » et un paragraphe contenant le mot « Bonjour ». "
    "Étape 2 : si le diagnostic ne signale aucune erreur, corrige immédiatement le titre avec "
    "corriger_artefact (artefact_id=\"suivi_rh\", champ=\"html\", remplacement=\"Suivi RH\", "
    "nouveau=\"Suivi RH validé\"). N'appelle pas generateSandboxedUi et ne recopie pas le code "
    "dans ta réponse. Termine par une phrase courte sur ce que le diagnostic a signalé."
)


def journaliser(message: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)


def evenements(texte: str) -> list[dict[str, Any]]:
    trouves: list[dict[str, Any]] = []
    for ligne in texte.splitlines():
        if not ligne.startswith("data: "):
            continue
        try:
            charge = json.loads(ligne[6:])
        except json.JSONDecodeError:
            continue
        if isinstance(charge, dict):
            trouves.append(charge)
    return trouves


def etat_fil(page: Page) -> dict[str, Any]:
    """Blocs d'application dans le fil, ordre dans le message, position du bloc."""
    return page.evaluate(
        """() => {
            const blocs = [...document.querySelectorAll('[data-testid="artifact-chat"]')];
            const info = blocs.map((bloc) => {
                const iframe = bloc.querySelector('iframe');
                const cadre = iframe ? iframe.getBoundingClientRect() : null;
                const message = bloc.closest('[data-testid="copilot-assistant-message"]')
                    || bloc.closest('.copilotKitAssistantMessage') || bloc.parentElement;
                const freres = message ? [...message.querySelectorAll('*')].filter(
                    (n) => n.children.length === 0 && n.textContent && n.textContent.trim().length > 3
                ) : [];
                const rangTexte = freres.filter((n) => n.compareDocumentPosition(bloc) & 4).length;
                return {
                    iframe: !!iframe,
                    largeur: cadre ? Math.round(cadre.width) : 0,
                    hauteur: cadre ? Math.round(cadre.height) : 0,
                    dans_un_message: !!message,
                    textes_avant_bloc: rangTexte,
                    textes_apres_bloc: Math.max(freres.length - rangTexte, 0),
                };
            });
            return { blocs: blocs.length, details: info };
        }"""
    )


def texte_iframe(page: Page) -> str:
    cadre = page.locator(f"{SELECTEUR} iframe").last
    if not cadre.count():
        return ""
    try:
        element = cadre.element_handle(timeout=2_000)
        contenu = element.content_frame() if element else None
        return contenu.locator("body").inner_text()[:600] if contenu else ""
    except Exception:
        return ""


def attendre(page: Page, test, timeout_s: float = 120, pas_ms: int = 500) -> bool:
    debut = time.monotonic()
    while time.monotonic() - debut < timeout_s:
        if test():
            return True
        page.wait_for_timeout(pas_ms)
    return False


def main() -> int:
    rapport: dict[str, Any] = {}
    flux: list[str] = []
    erreurs_console: list[str] = []
    SORTIE.mkdir(exist_ok=True)

    with sync_playwright() as p:
        navigateur = p.chromium.launch(headless=True, channel="chrome")
        contexte = navigateur.new_context(viewport={"width": 1440, "height": 1000})
        page = contexte.new_page()
        page.on("console", lambda m: erreurs_console.append(m.text) if m.type == "error" else None)

        def sur_reponse(reponse: Any) -> None:
            if "/agui/" in reponse.url and reponse.request.method == "POST":
                try:
                    flux.append(reponse.text())
                except Exception:
                    pass

        page.on("response", sur_reponse)

        page.goto(f"{FRONT}/connexion", wait_until="networkidle")
        # Le formulaire est hydraté par React : on attend qu'il réagisse avant
        # de saisir, sinon la soumission ne part pas.
        page.wait_for_selector('button[type="submit"]:not([disabled])', timeout=30_000)
        page.wait_for_timeout(800)
        page.fill('input[type="email"]', "admin@carso.mg")
        page.fill('input[type="password"]', "CarsoAdmin2026!")
        page.click('button[type="submit"]')
        try:
            page.wait_for_url("**/dashboard", timeout=60_000)
        except Exception:
            page.screenshot(path=str(SORTIE / "essai_connexion_echec.png"))
            rapport["erreur_connexion"] = page.locator("body").inner_text()[:600]
            print(json.dumps(rapport, ensure_ascii=False, indent=2))
            navigateur.close()
            return 1
        journaliser("connexion OK")

        page.goto(f"{FRONT}/missions", wait_until="networkidle")
        page.get_by_role("button", name="Ouvrir l'assistant").first.click()
        page.wait_for_timeout(1_500)
        champ = page.locator('[data-testid="copilot-chat-input"] textarea, textarea').first
        champ.fill(DEMANDE)
        champ.press("Enter")
        journaliser("demande envoyée")

        # --- capture AVANT : premier bloc affiché, avant la correction --------
        affiche = attendre(
            page,
            lambda: page.locator(f"{SELECTEUR} iframe").count() > 0
            and "Bonjour" in texte_iframe(page)
            and "validé" not in texte_iframe(page),
            timeout_s=300,
        )
        page.wait_for_timeout(1_200)
        rapport["avant"] = etat_fil(page)
        rapport["avant"]["texte"] = texte_iframe(page)
        page.locator(SELECTEUR).last.scroll_into_view_if_needed()
        page.wait_for_timeout(400)
        page.screenshot(path=str(SORTIE / "essai_correction_avant.png"))
        journaliser(f"capture AVANT ({affiche}) : blocs={rapport['avant']['blocs']}")

        # --- capture APRÈS : la correction a remplacé le contenu -------------
        corrige = attendre(
            page,
            lambda: "Suivi RH validé" in texte_iframe(page),
            timeout_s=300,
        )
        # Attente de la fin réelle du run : le texte de clôture de l'agent
        # arrive APRÈS le bloc, ce qui prouve que l'application est au milieu
        # du message. Le run est fini quand le bouton d'arrêt a disparu.
        def run_termine() -> bool:
            return page.locator('[data-testid="copilot-chat-stop"]').count() == 0 and not page.evaluate(
                "() => /Réflexion/i.test(document.body.innerText)"
            )

        attendre(
            page,
            lambda: (etat_fil(page)["details"] or [{}])[0].get("textes_apres_bloc", 0) >= 1
            and run_termine(),
            timeout_s=240,
            pas_ms=1000,
        )
        page.wait_for_timeout(1_200)
        rapport["apres"] = etat_fil(page)
        rapport["apres"]["texte"] = texte_iframe(page)
        page.locator(SELECTEUR).last.scroll_into_view_if_needed()
        page.wait_for_timeout(400)
        page.screenshot(path=str(SORTIE / "essai_correction_apres.png"))
        journaliser(f"capture APRÈS ({corrige}) : blocs={rapport['apres']['blocs']}")

        # --- flux AG-UI : appels et activités ---------------------------------
        analyse = [evenements(texte) for texte in flux]
        tous = [evenement for lot in analyse for evenement in lot]
        appels = [
            {
                "nom": evenement.get("toolCallName"),
                "id": evenement.get("toolCallId"),
                "rang": index,
            }
            for index, evenement in enumerate(tous)
            if evenement.get("type") == "TOOL_CALL_START"
        ]
        snapshots = [
            {
                "messageId": evenement.get("messageId"),
                "replace": evenement.get("replace"),
                "rang": index,
            }
            for index, evenement in enumerate(tous)
            if evenement.get("type") == "ACTIVITY_SNAPSHOT"
        ]
        resultats = [
            {"id": evenement.get("toolCallId"), "contenu": str(evenement.get("content"))[:300]}
            for evenement in tous
            if evenement.get("type") == "TOOL_CALL_RESULT"
        ]
        rapport["appels_outils"] = appels
        rapport["activites"] = snapshots
        rapport["resultats"] = resultats
        rapport["ordre_evenements"] = [
            evenement.get("type") for evenement in tous if evenement.get("type") in {
                "TOOL_CALL_START", "TOOL_CALL_END", "TOOL_CALL_RESULT",
                "ACTIVITY_SNAPSHOT", "TEXT_MESSAGE_START", "RUN_FINISHED",
            }
        ]
        rapport["erreurs_console"] = erreurs_console[-10:]
        # Preuve indépendante du flux (le corps SSE n'est pas lisible par
        # Playwright) : le journal du backend montre les deux outils dans LE
        # MÊME run.
        journal = Path("var/test-8010.log")
        lignes = journal.read_text(encoding="utf-8", errors="ignore").splitlines()[-400:]
        render = [l for l in lignes if "outil=render_artefact" in l]
        correction = [l for l in lignes if "outil=corriger_artefact" in l]
        rapport["journal_render"] = render[-1] if render else ""
        rapport["journal_correction"] = correction[-1] if correction else ""
        meme_run = bool(
            render
            and correction
            and render[-1].split("thread=")[-1] == correction[-1].split("thread=")[-1]
        )
        rapport["meme_run"] = meme_run
        detail_apres = (rapport["apres"]["details"] or [{}])[0]
        rapport["ok"] = bool(
            affiche
            and corrige
            and rapport["avant"]["blocs"] == 1
            and rapport["apres"]["blocs"] == 1
            and detail_apres.get("textes_avant_bloc", 0) >= 1
            and detail_apres.get("textes_apres_bloc", 0) >= 1
            and meme_run
        )
        (SORTIE / "essai_correction_artefact.json").write_text(
            json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(rapport, ensure_ascii=False, indent=2))
        navigateur.close()
        return 0 if rapport["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
