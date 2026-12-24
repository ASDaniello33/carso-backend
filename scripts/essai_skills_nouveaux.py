"""Essai réel : lecture des nouveaux skills et bouton d'un artefact interactif.

Déroulé dans le chat de l'agent RH (page ``/missions``) :

1. demande naturelle d'une application interactive avec un bouton qui change
   l'affichage (aucun nom d'outil dans la demande) ;
2. le script ouvre l'iframe de l'artefact, vérifie que le paragraphe est caché
   au départ, clique sur « Afficher… », vérifie qu'il apparaît, puis clique sur
   « Masquer… » et vérifie qu'il disparaît ;
3. demande de préparation de mission (formation SST, Antananarivo, 12 et
   13 janvier 2027) ; la réponse doit contenir le plan complet.

La fin d'un run est détectée dans le journal du backend
(``var/essai-skills-backend.log``, ligne ``run terminé : agent=agent_rh``) : le
bouton « Arrêter » du chat disparaît entre deux appels d'outils et ne prouve
pas la fin du tour. La lecture effective des skills se prouve dans le même
journal (``lecture skill : /skills/...``).
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

from playwright.sync_api import Frame, Page, sync_playwright

FRONT = "http://localhost:3000"
SORTIE = Path("var")
JOURNAL_BACKEND = Path("var/essai-skills-backend.log")
SELECTEUR_BLOC = '[data-testid="artifact-chat"]'
SELECTEUR_MESSAGE = '[data-testid="copilot-assistant-message"]'

DEMANDE_1 = (
    "Crée une application interactive pour le suivi des présences d'une session : "
    "une carte intitulée « Suivi des présences » avec un bouton "
    "« Afficher le récapitulatif » qui fait apparaître le paragraphe "
    "« 12 présents sur 12 » (caché au départ), et un bouton "
    "« Masquer le récapitulatif » qui le cache à nouveau. Chaque bouton doit "
    "changer réellement l'affichage. Réponds ensuite en une phrase."
)
DEMANDE_2 = (
    "Prépare une mission de formation : « Sauveteur Secouriste du Travail », "
    "à Antananarivo, les 12 et 13 janvier 2027, avec 12 participants et "
    "2 formateurs venant de Paris. Donne le plan de préparation complet, sans "
    "enregistrer de données."
)


def journaliser(message: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)


def attendre(page: Page, test, timeout_s: float, pas_ms: int = 900) -> bool:
    debut = time.monotonic()
    while time.monotonic() - debut < timeout_s:
        try:
            if test():
                return True
        except Exception:  # noqa: BLE001 - page en cours de rendu
            pass
        page.wait_for_timeout(pas_ms)
    return False


def envoyer(page: Page, demande: str) -> None:
    champ = page.locator('[data-testid="copilot-chat-input"] textarea, textarea').first
    champ.fill(demande)
    champ.press("Enter")


def runs_termines() -> int:
    """Nombre de runs agent_rh terminés dans le journal du backend."""
    if not JOURNAL_BACKEND.exists():
        return 0
    try:
        lignes = JOURNAL_BACKEND.read_text(
            encoding="utf-8", errors="ignore"
        ).splitlines()
    except OSError:
        return 0
    return sum(1 for l in lignes if "run terminé : agent=agent_rh" in l)


def texte_normalise(texte: str) -> str:
    return re.sub(r"\s+", " ", texte).strip()


def textes_assistant(page: Page) -> list[str]:
    return [texte_normalise(t) for t in page.locator(SELECTEUR_MESSAGE).all_inner_texts()]


def cadre_artefact(page: Page) -> Frame | None:
    """Frame de l'iframe d'artefact (sandbox : contentDocument est nul)."""
    iframe = page.locator(f"{SELECTEUR_BLOC} iframe")
    if iframe.count() == 0:
        return None
    handle = iframe.first.element_handle()
    return handle.content_frame() if handle is not None else None


def instantane(frame: Frame) -> dict:
    return frame.evaluate(
        """() => {
            const corps = document.body;
            const boutons = [...document.querySelectorAll('button')].map((b) => ({
                texte: (b.innerText || b.textContent || '').trim().replace(/\\s+/g, ' '),
                visible: !!(b.offsetWidth || b.offsetHeight || b.getClientRects().length),
                desactive: !!b.disabled,
            }));
            return {
                texte: corps ? corps.innerText : '',
                boutons,
                longueur_html: corps ? corps.innerHTML.length : 0,
            };
        }"""
    )


def cliquer_bouton(page: Page, frame: Frame, motif: str) -> str:
    """Clique le premier bouton visible dont le texte correspond au motif."""
    bouton = frame.get_by_role("button", name=re.compile(motif, re.I)).first
    bouton.click(timeout=8000)
    page.wait_for_timeout(600)
    return bouton.inner_text().strip()


def main() -> int:
    rapport: dict = {}
    erreurs_console: list[str] = []
    SORTIE.mkdir(exist_ok=True)

    with sync_playwright() as p:
        navigateur = p.chromium.launch(headless=True, channel="chrome")
        contexte = navigateur.new_context(viewport={"width": 1440, "height": 1000})
        page = contexte.new_page()
        page.on(
            "console",
            lambda m: erreurs_console.append(m.text) if m.type == "error" else None,
        )

        page.goto(f"{FRONT}/connexion", wait_until="networkidle")
        page.wait_for_selector('button[type="submit"]:not([disabled])', timeout=30_000)
        page.wait_for_timeout(800)
        page.fill('input[type="email"]', "admin@carso.mg")
        page.fill('input[type="password"]', "CarsoAdmin2026!")
        page.click('button[type="submit"]')
        page.wait_for_url("**/dashboard", timeout=90_000)
        journaliser("connexion OK")

        page.goto(f"{FRONT}/missions", wait_until="networkidle")
        bouton = page.get_by_role("button", name="Ouvrir l'assistant").first
        bouton.wait_for(timeout=60_000)
        bouton.click(force=True)
        page.wait_for_timeout(1_500)
        journaliser("panneau assistant ouvert (agent_rh sur /missions)")

        # --- 1. Application interactive avec bouton -----------------------
        runs_avant_1 = runs_termines()
        messages_avant_1 = len(textes_assistant(page))
        envoyer(page, DEMANDE_1)
        journaliser(f"message 1 envoyé (runs terminés avant : {runs_avant_1})")
        apparu = attendre(
            page,
            lambda: (frame := cadre_artefact(page)) is not None
            and bool(instantane(frame)["boutons"]),
            timeout_s=600,
        )
        journaliser(f"iframe/boutons détectés : {apparu}")
        fin_1 = attendre(page, lambda: runs_termines() > runs_avant_1, timeout_s=240)
        journaliser(f"run 1 terminé (journal) : {fin_1}")
        page.wait_for_timeout(2_000)

        etat_1: dict = {"artefact_apparu": apparu, "run_termine": fin_1}
        if apparu:
            frame = cadre_artefact(page)
            avant = instantane(frame)
            page.screenshot(path=str(SORTIE / "essai_skills_bouton_avant.png"))
            journaliser(f"avant clic : texte={texte_normalise(avant['texte'])!r}")

            texte_afficher = cliquer_bouton(page, frame, r"afficher")
            apres_clic = instantane(frame)
            page.screenshot(path=str(SORTIE / "essai_skills_bouton_apres.png"))
            journaliser(
                f"après « {texte_afficher} » : texte={texte_normalise(apres_clic['texte'])!r}"
            )

            texte_masquer = cliquer_bouton(page, frame, r"masquer")
            apres_masquer = instantane(frame)
            journaliser(
                f"après « {texte_masquer} » : texte={texte_normalise(apres_masquer['texte'])!r}"
            )

            avant_n = texte_normalise(avant["texte"])
            clic_n = texte_normalise(apres_clic["texte"])
            masquer_n = texte_normalise(apres_masquer["texte"])
            etat_1.update(
                {
                    "boutons": avant["boutons"],
                    "texte_avant": avant_n[:300],
                    "texte_apres_afficher": clic_n[:300],
                    "texte_apres_masquer": masquer_n[:300],
                    "cache_au_depart": "12 présents" not in avant_n,
                    "affiche_au_clic": "12 présents" in clic_n,
                    "masque_au_second_clic": "12 présents" not in masquer_n,
                    "changement_visible": clic_n != avant_n and masquer_n != clic_n,
                    "bouton_ok": (
                        "12 présents" not in avant_n
                        and "12 présents" in clic_n
                        and "12 présents" not in masquer_n
                        and clic_n != avant_n
                        and masquer_n != clic_n
                    ),
                }
            )
        nouveaux_1 = [
            t for t in textes_assistant(page)[messages_avant_1:] if t
        ]
        etat_1["reponse_agent"] = " ".join(nouveaux_1)[:800]
        rapport["1_artefact_bouton"] = etat_1

        # --- 2. Préparation de mission ------------------------------------
        runs_avant_2 = runs_termines()
        messages_avant_2 = len(textes_assistant(page))
        envoyer(page, DEMANDE_2)
        journaliser(f"message 2 envoyé (runs terminés avant : {runs_avant_2})")

        fin_2 = attendre(page, lambda: runs_termines() > runs_avant_2, timeout_s=900)
        journaliser(f"run 2 terminé (journal) : {fin_2}")
        page.wait_for_timeout(2_500)
        nouveaux_2 = [
            t for t in textes_assistant(page)[messages_avant_2:] if t
        ]
        reponse_2 = " ".join(nouveaux_2)
        page.screenshot(path=str(SORTIE / "essai_skills_preparation_mission.png"))
        journaliser(
            f"réponse mission : {len(nouveaux_2)} messages, {len(reponse_2)} caractères"
        )
        if fin_2 and len(reponse_2) < 1200:
            # Le rendu markdown peut arriver juste après le journal : laisser
            # au fil le temps d'afficher le dernier texte.
            page.wait_for_timeout(4_000)
            nouveaux_2 = [
                t for t in textes_assistant(page)[messages_avant_2:] if t
            ]
            reponse_2 = " ".join(nouveaux_2)
            page.screenshot(path=str(SORTIE / "essai_skills_preparation_mission.png"))

        mots_cles = [
            "objectif",
            "activit",
            "logistique",
            "budget",
            "risque",
            "checklist",
            "document",
        ]
        presentes = [mot for mot in mots_cles if mot in reponse_2.lower()]
        plus_long = max(nouveaux_2, key=len) if nouveaux_2 else ""
        rapport["2_preparation_mission"] = {
            "run_termine": fin_2,
            "nb_messages_nouveaux": len(nouveaux_2),
            "longueur_reponse": len(reponse_2),
            "longueur_plus_long_message": len(plus_long),
            "mots_cles_presents": presentes,
            "extrait_debut": reponse_2[:2000],
            "extrait_fin": reponse_2[-800:],
        }

        etat_1_ok = bool(etat_1.get("bouton_ok")) and bool(fin_1)
        mission_ok = bool(
            fin_2 and len(plus_long) > 1500 and len(presentes) >= 4
        )
        rapport["ok"] = bool(etat_1_ok and mission_ok)
        rapport["erreurs_console"] = erreurs_console[-10:]
        (SORTIE / "essai_skills_nouveaux.json").write_text(
            json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(rapport, ensure_ascii=False, indent=2)[:8000], flush=True)
        navigateur.close()
        return 0 if rapport["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
