"""Essai navigateur : un formulaire d'artefact renvoie ses réponses à l'agent.

Scénario réel (Chrome headless, Playwright) :
1. connexion, Agent RH sur /missions, panneau ouvert ;
2. demande d'un artefact « formulaire » avec plusieurs contrôles et un bouton
   « Envoyer à l'agent » (pont sandbox `sendMessage`) ;
3. une fois l'application prête, saisie des champs dans l'iframe puis clic sur
   le bouton ;
4. vérification : le message utilisateur arrive dans le fil avec les valeurs
   saisies (un seul message), un nouveau run AG-UI part et l'agent répond,
   l'application affiche une confirmation.

Prérequis : backend 8010 et frontend 3000 actifs, Playwright dans le venv.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from playwright.sync_api import Frame, Page, sync_playwright

FRONT = "http://127.0.0.1:3000"
SORTIE = Path("var")
DEMANDE = (
    "Construis une application interactive sous forme de formulaire de demande "
    "de congé, avec exactement : un champ texte (id=\"nom\", libellé « Nom "
    "complet »), une liste déroulante (id=\"type\", libellé « Type de congé », "
    "options Annuel, Maladie, Exceptionnel), un champ date (id=\"debut\", "
    "libellé « Date de début »), un curseur (id=\"jours\", libellé « Nombre de "
    "jours », de 1 à 10) et une case à cocher (id=\"teletravail\", libellé "
    "« Télétravail souhaité »). Ajoute un bouton « Envoyer à l'agent » "
    "(id=\"envoyer\") qui rassemble les valeurs et appelle "
    "Websandbox.connection.remote.sendMessage({ text }) avec un résumé "
    "structuré, affiche une confirmation puis se réactive. Utilise un artefact "
    "interactif."
)


def journaliser(message: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)


def etat_wrapper(page: Page, selecteur: str) -> dict[str, Any]:
    return page.evaluate(
        """(sel) => {
            const wrap = document.querySelector(sel);
            if (!wrap) return { present: false };
            const iframe = wrap.querySelector('iframe');
            const overlay = wrap.querySelector('div[style*="z-index: 10"]');
            const r = iframe ? iframe.getBoundingClientRect() : null;
            return {
                present: true,
                iframe: !!iframe,
                overlay: !!overlay,
                w: r ? Math.round(r.width) : 0,
                h: r ? Math.round(r.height) : 0,
            };
        }""",
        selecteur,
    )


def attendre_artefact(page: Page, selecteur: str, timeout_s: float = 240) -> bool:
    debut = time.monotonic()
    precedent: tuple[int, int] | None = None
    stable = 0
    while time.monotonic() - debut < timeout_s:
        etat = etat_wrapper(page, selecteur)
        if etat.get("iframe") and not etat.get("overlay"):
            courant = (int(etat["w"]), int(etat["h"]))
            if courant == precedent and courant[1] > 40:
                stable += 1
            else:
                stable = 0
            precedent = courant
            if stable >= 2:
                return True
        else:
            precedent = None
            stable = 0
        page.wait_for_timeout(1_000)
    return False


def cadre(page: Page, selecteur: str) -> Frame | None:
    try:
        iframe = page.locator(f"{selecteur} iframe").first
        if iframe.count() == 0:
            return None
        element = iframe.element_handle(timeout=1_000)
        return element.content_frame() if element else None
    except Exception:
        return None


def remplir_formulaire(frame: Frame) -> dict[str, Any]:
    """Renseigne les contrôles du formulaire (id connus sinon repli par type)."""
    valeurs: dict[str, Any] = {}
    frame.evaluate(
        """() => {
            const nom = document.querySelector('#nom')
              || document.querySelector('input[type="text"], input:not([type])');
            if (nom) {
                nom.value = 'Rakoto Jean';
                nom.dispatchEvent(new Event('input', { bubbles: true }));
                nom.dispatchEvent(new Event('change', { bubbles: true }));
            }
            const type = document.querySelector('#type') || document.querySelector('select');
            if (type && type.options && type.options.length > 1) {
                const cible = [...type.options].find((o) => /maladie/i.test(o.textContent || ''))
                  || type.options[1];
                type.value = cible.value;
                type.dispatchEvent(new Event('change', { bubbles: true }));
            }
            const debut = document.querySelector('#debut')
              || document.querySelector('input[type="date"]');
            if (debut) {
                debut.value = '2026-12-24';
                debut.dispatchEvent(new Event('input', { bubbles: true }));
                debut.dispatchEvent(new Event('change', { bubbles: true }));
            }
            const jours = document.querySelector('#jours')
              || document.querySelector('input[type="range"]');
            if (jours) {
                jours.value = '5';
                jours.dispatchEvent(new Event('input', { bubbles: true }));
                jours.dispatchEvent(new Event('change', { bubbles: true }));
            }
            const teletravail = document.querySelector('#teletravail')
              || document.querySelector('input[type="checkbox"]');
            if (teletravail && !teletravail.checked) teletravail.click();
        }"""
    )
    valeurs["nom"] = frame.evaluate(
        "() => (document.querySelector('#nom') || document.querySelector('input[type=\"text\"], input:not([type])'))?.value ?? null"
    )
    valeurs["type"] = frame.evaluate(
        "() => (document.querySelector('#type') || document.querySelector('select'))?.value ?? null"
    )
    valeurs["debut"] = frame.evaluate(
        "() => (document.querySelector('#debut') || document.querySelector('input[type=\"date\"]'))?.value ?? null"
    )
    valeurs["jours"] = frame.evaluate(
        "() => (document.querySelector('#jours') || document.querySelector('input[type=\"range\"]'))?.value ?? null"
    )
    valeurs["teletravail"] = frame.evaluate(
        "() => (document.querySelector('#teletravail') || document.querySelector('input[type=\"checkbox\"]'))?.checked ?? null"
    )
    return valeurs


def cliquer_envoyer(frame: Frame) -> dict[str, Any]:
    bouton = frame.locator("#envoyer")
    if bouton.count() == 0:
        bouton = frame.get_by_role("button", name="Envoyer à l'agent")
    if bouton.count() == 0:
        bouton = frame.locator("button", has_text="Envoyer")
    if bouton.count() == 0:
        return {"trouve": False}
    texte_avant = bouton.first.inner_text()
    bouton.first.click()
    frame.page.wait_for_timeout(400)
    texte_apres = None
    desactive = None
    try:
        texte_apres = bouton.first.inner_text()
        desactive = bouton.first.is_disabled()
    except Exception:
        pass
    return {
        "trouve": True,
        "texte_avant": texte_avant,
        "texte_apres": texte_apres,
        "desactive": desactive,
    }


def main() -> int:
    rapport: dict[str, Any] = {}
    erreurs_console: list[str] = []
    requetes_agui: list[dict[str, Any]] = []
    with sync_playwright() as p:
        navigateur = p.chromium.launch(headless=True, channel="chrome")
        contexte = navigateur.new_context(viewport={"width": 1440, "height": 900})
        page = contexte.new_page()
        page.on(
            "console",
            lambda m: erreurs_console.append(m.text) if m.type == "error" else None,
        )

        def sur_requete(requete: Any) -> None:
            if requete.method == "POST" and "/agui/" in requete.url:
                requetes_agui.append({"url": requete.url, "debut": time.time()})

        page.on("request", sur_requete)

        page.goto(f"{FRONT}/connexion", wait_until="networkidle")
        page.fill('input[type="email"]', "admin@carso.mg")
        page.fill('input[type="password"]', "CarsoAdmin2026!")
        page.click('button[type="submit"]')
        page.wait_for_url("**/dashboard", timeout=30_000)
        journaliser("connexion OK")

        page.goto(f"{FRONT}/missions", wait_until="networkidle")
        page.get_by_role("button", name="Ouvrir l'assistant").first.click()
        page.wait_for_timeout(1_500)
        champ = page.locator('[data-testid="copilot-chat-input"] textarea, textarea').first
        champ.fill(DEMANDE)
        champ.press("Enter")
        journaliser("demande envoyée, attente de l'artefact formulaire")
        debut = time.monotonic()
        selecteur = '[data-testid="artifact-chat"]'
        pret = attendre_artefact(page, selecteur)
        duree = round(time.monotonic() - debut, 1)
        journaliser(f"artefact prêt={pret} ({duree} s)")
        if not pret:
            page.screenshot(path=str(SORTIE / "artifact_formulaire_echec.png"))
            rapport["pret"] = False
            rapport["erreurs_console"] = erreurs_console[-15:]
            (SORTIE / "essai_artifact_formulaire.json").write_text(
                json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            print(json.dumps(rapport, ensure_ascii=False, indent=2))
            navigateur.close()
            return 1

        # Laisser le run de génération se terminer complètement (texte de clôture).
        for _ in range(40):
            if page.locator('[data-testid="copilot-loading-cursor-local"]').count() == 0:
                break
            page.wait_for_timeout(500)
        page.locator(selecteur).scroll_into_view_if_needed()
        page.wait_for_timeout(800)
        frame = cadre(page, selecteur)
        if frame is None:
            rapport["pret"] = False
            rapport["erreur"] = "iframe introuvable"
            navigateur.close()
            return 1
        txt_avant = frame.locator("body").inner_text()
        rapport["formulaire_avant"] = txt_avant[:600]
        rapport["controles"] = frame.evaluate(
            """() => ({
                textes: document.querySelectorAll('input[type="text"], input:not([type])').length,
                listes: document.querySelectorAll('select').length,
                dates: document.querySelectorAll('input[type="date"]').length,
                curseurs: document.querySelectorAll('input[type="range"]').length,
                cases: document.querySelectorAll('input[type="checkbox"]').length,
                boutons: [...document.querySelectorAll('button')].map((b) => b.textContent.trim()),
            })"""
        )
        page.screenshot(path=str(SORTIE / "artifact_formulaire_avant.png"))
        frame.locator("body").screenshot(path=str(SORTIE / "artifact_formulaire_zone.png"))
        rapport["valeurs_saisies"] = remplir_formulaire(frame)
        journaliser(f"valeurs saisies : {json.dumps(rapport['valeurs_saisies'], ensure_ascii=False)}")

        messages_user_avant = page.locator('[data-testid="copilot-user-message"]').count()
        messages_agent_avant = page.locator('[data-testid="copilot-assistant-message"]').count()
        requetes_avant = len(requetes_agui)
        rapport["avant"] = {
            "messages_user": messages_user_avant,
            "messages_agent": messages_agent_avant,
            "requetes_agui": requetes_avant,
        }

        rapport["clic"] = cliquer_envoyer(frame)
        journaliser(f"clic : {json.dumps(rapport['clic'], ensure_ascii=False)}")
        if not rapport["clic"].get("trouve"):
            page.screenshot(path=str(SORTIE / "artifact_formulaire_echec.png"))
            rapport["erreurs_console"] = erreurs_console[-15:]
            (SORTIE / "essai_artifact_formulaire.json").write_text(
                json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            print(json.dumps(rapport, ensure_ascii=False, indent=2))
            navigateur.close()
            return 1

        # Message utilisateur dans le fil : valeurs saisies, un seul message.
        message_user = ""
        message_user_ok = False
        for _ in range(40):
            count = page.locator('[data-testid="copilot-user-message"]').count()
            if count > messages_user_avant:
                message_user = page.locator('[data-testid="copilot-user-message"]').last.inner_text()
                if "Rakoto Jean" in message_user:
                    message_user_ok = True
                    break
            page.wait_for_timeout(500)
        rapport["message_utilisateur"] = message_user[:1200]
        rapport["message_utilisateur_ok"] = message_user_ok
        rapport["messages_user_apres_envoi"] = page.locator(
            '[data-testid="copilot-user-message"]'
        ).count()
        journaliser(f"message utilisateur reçu={message_user_ok} : {message_user[:180]!r}")

        # Confirmation dans l'application (texte après clic, hors champs).
        page.wait_for_timeout(1_000)
        try:
            rapport["formulaire_apres"] = frame.locator("body").inner_text()[:800]
        except Exception:
            rapport["formulaire_apres"] = "(iframe remplacée)"
        confirmation = any(
            mot in (rapport.get("formulaire_apres") or "").lower()
            for mot in ("envoyé", "envoyée", "transmis", "merci")
        )
        rapport["confirmation"] = confirmation
        frame_apres = cadre(page, selecteur)
        if frame_apres is not None:
            try:
                frame_apres.locator("body").screenshot(
                    path=str(SORTIE / "artifact_formulaire_zone_apres.png")
                )
            except Exception:
                pass

        # Réponse de l'agent : nouveau run AG-UI et nouveau message assistant.
        reponse_ok = False
        reponse_texte = ""
        for _ in range(180):
            count_agent = page.locator('[data-testid="copilot-assistant-message"]').count()
            if count_agent > messages_agent_avant:
                texte = page.locator('[data-testid="copilot-assistant-message"]').last.inner_text()
                if len(texte.strip()) > 10:
                    reponse_ok = True
                    reponse_texte = texte
            if (
                reponse_ok
                and len(requetes_agui) > requetes_avant
                and page.locator('[data-testid="copilot-loading-cursor-local"]').count() == 0
            ):
                break
            page.wait_for_timeout(1_000)
        page.wait_for_timeout(1_500)
        rapport["reponse_agent_ok"] = reponse_ok
        rapport["reponse_agent"] = reponse_texte[:800]
        rapport["messages_agent_apres"] = page.locator(
            '[data-testid="copilot-assistant-message"]'
        ).count()
        rapport["requetes_agui_avant"] = requetes_avant
        rapport["requetes_agui_apres"] = len(requetes_agui)
        rapport["nouveaux_runs"] = [
            r for r in requetes_agui[requetes_avant:]
        ]
        rapport["duree_generation_s"] = duree
        rapport["erreurs_console"] = erreurs_console[-15:]

        page.screenshot(path=str(SORTIE / "artifact_formulaire_envoye.png"))
        rapport["ok"] = bool(
            message_user_ok
            and rapport["messages_user_apres_envoi"] == messages_user_avant + 1
            and reponse_ok
            and len(requetes_agui) > requetes_avant
            and not erreurs_console
        )
        (SORTIE / "essai_artifact_formulaire.json").write_text(
            json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(rapport, ensure_ascii=False, indent=2))
        navigateur.close()
        return 0 if rapport["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
