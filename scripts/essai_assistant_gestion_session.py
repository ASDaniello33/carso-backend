"""Essai réel de l'agent assistant formateur : gestion de session + modèle.

Déroulé, uniquement par l'interface web (aucun appel direct à l'API métier) :

1. connexion administrateur, puis ouverture de la page ``/sessions`` ;
2. clic sur la **première session existante** (lien ``/sessions/<uuid>``),
   ou ouverture directe de la session passée en argument
   (``python essai_assistant_gestion_session.py <session_id>``) — utile pour
   rejouer l'essai sur une session qui a déjà des participants et des
   présences pointées ;
3. ouverture du panneau assistant (agent que la section expose :
   ``agent_assistant_formateur``) ;
4. message 1 : gestion de la session ouverte (préparation, participants,
   présences, reste à faire) — doit faire lire ``gestion-session`` ;
5. message 2 : message libre de suivi sur les documents de la session —
   doit faire lire ``modele-organisation`` (chaîne du modèle client).

La fin d'un run se lit dans le journal du backend
(``var/essai-assistant-backend.log``), ligne
``run terminé : agent=agent_assistant_formateur`` : le bouton « Arrêter » du
chat disparaît entre deux appels d'outils et ne prouve pas la fin du tour.

La lecture effective des skills se prouve dans le même journal
(``lecture skill : /skills/<nom>/SKILL.md``). Les lignes retenues sont
recopiées dans le rapport : l'essai ne se limite pas à une impression.
"""

from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

FRONT = "http://localhost:3000"
SORTIE = Path("var")
JOURNAL_BACKEND = Path("var/essai-assistant-backend.log")
SELECTEUR_MESSAGE = '[data-testid="copilot-assistant-message"]'
AGENT = "agent_assistant_formateur"

DEMANDE_1 = (
    "Gère la session de formation que j'ai ouverte : fais le point sur sa "
    "préparation, les participants attendus, les présences et les activités, "
    "puis dis-moi ce qui reste à faire avant et pendant le déroulement. "
    "N'enregistre aucune donnée et ne génère aucun document."
)
DEMANDE_2 = (
    "Message de suivi, sans objet ouvert à créer : la formatrice me demande "
    "comment tu produirais la fiche de présence et la fiche technique de cette "
    "session si l'organisation impose son propre fichier. Explique la méthode "
    "que tu suivrais, étape par étape, et ce que tu ne ferais pas. "
    "Ne génère rien maintenant."
)

MOTIF_SKILL = re.compile(r"lecture skill\s*:\s*(\S+)")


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


def lignes_journal() -> list[str]:
    if not JOURNAL_BACKEND.exists():
        return []
    try:
        return JOURNAL_BACKEND.read_text(
            encoding="utf-8", errors="ignore"
        ).splitlines()
    except OSError:
        return []


def compter_runs() -> int:
    return sum(
        1
        for ligne in lignes_journal()
        if f"run terminé : agent={AGENT}" in ligne
    )


def lectures_skills(depuis: int = 0) -> list[str]:
    lignes = lignes_journal()[depuis:]
    return [m.group(1) for ligne in lignes for m in [MOTIF_SKILL.search(ligne)] if m]


def index_journal() -> int:
    return len(lignes_journal())


def texte_normalise(texte: str) -> str:
    return re.sub(r"\s+", " ", texte).strip()


def textes_assistant(page: Page) -> list[str]:
    return [texte_normalise(t) for t in page.locator(SELECTEUR_MESSAGE).all_inner_texts()]


def envoyer(page: Page, demande: str) -> None:
    champ = page.locator('[data-testid="copilot-chat-input"] textarea, textarea').first
    champ.fill(demande)
    champ.press("Enter")


def ouvrir_premiere_session(page: Page) -> str | None:
    """Ouvre la première session listée et rend l'identifiant de la fiche."""
    page.goto(f"{FRONT}/sessions", wait_until="networkidle")
    lien = page.locator('a[href*="/sessions/"]').first
    if not attendre(page, lambda: lien.count() > 0, timeout_s=60):
        return None
    href = lien.get_attribute("href") or ""
    identifiant = href.rstrip("/").rsplit("/", 1)[-1]
    lien.click()
    page.wait_for_url("**/sessions/**", timeout=60_000)
    page.wait_for_timeout(2_000)
    journaliser(f"session ouverte : {identifiant}")
    return identifiant or page.url.rstrip("/").rsplit("/", 1)[-1]


def ouvrir_session_directe(page: Page, session_id: str) -> str:
    """Ouvre la fiche d'une session désignée par son identifiant."""
    page.goto(f"{FRONT}/sessions/{session_id}", wait_until="networkidle")
    page.wait_for_timeout(2_000)
    journaliser(f"session ouverte : {session_id}")
    return session_id


def main() -> int:
    rapport: dict = {}
    erreurs_console: list[str] = []
    SORTIE.mkdir(exist_ok=True)
    session_cible = sys.argv[1] if len(sys.argv) > 1 else None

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

        session_id = (
            ouvrir_session_directe(page, session_cible)
            if session_cible
            else ouvrir_premiere_session(page)
        )
        if session_id is None:
            rapport["ok"] = False
            rapport["erreur"] = "aucune session listée dans /sessions"
            (SORTIE / "essai_assistant_gestion_session.json").write_text(
                json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            print(json.dumps(rapport, ensure_ascii=False, indent=2), flush=True)
            navigateur.close()
            return 1

        page.screenshot(path=str(SORTIE / "essai_assistant_session_fiche.png"))
        bouton = page.get_by_role("button", name=re.compile(r"Ouvrir l'assistant", re.I)).first
        bouton.wait_for(timeout=60_000)
        bouton.click(force=True)
        page.wait_for_timeout(1_500)
        entete = ""
        try:
            entete = page.locator('[data-testid="copilot-chat"]').first.inner_text()
        except Exception:  # noqa: BLE001
            pass
        journaliser("panneau assistant ouvert")

        # --- 1. Gestion de la session ouverte ----------------------------
        runs_avant_1 = compter_runs()
        journal_avant_1 = index_journal()
        messages_avant_1 = len(textes_assistant(page))
        envoyer(page, DEMANDE_1)
        journaliser(f"message 1 envoyé (runs terminés avant : {runs_avant_1})")
        fin_1 = attendre(page, lambda: compter_runs() > runs_avant_1, timeout_s=900)
        journaliser(f"run 1 terminé (journal) : {fin_1}")
        page.wait_for_timeout(3_000)
        nouveaux_1 = [t for t in textes_assistant(page)[messages_avant_1:] if t]
        page.screenshot(path=str(SORTIE / "essai_assistant_reponse_1.png"))
        reponse_1 = "\n\n".join(nouveaux_1)
        rapport["1_gestion_session"] = {
            "session_id": session_id,
            "run_termine": fin_1,
            "nb_messages": len(nouveaux_1),
            "longueur": len(reponse_1),
            "skills_lus": lectures_skills(journal_avant_1),
            "reponse": reponse_1,
        }

        # --- 2. Message libre de suivi -----------------------------------
        runs_avant_2 = compter_runs()
        journal_avant_2 = index_journal()
        messages_avant_2 = len(textes_assistant(page))
        envoyer(page, DEMANDE_2)
        journaliser(f"message 2 envoyé (runs terminés avant : {runs_avant_2})")
        fin_2 = attendre(page, lambda: compter_runs() > runs_avant_2, timeout_s=900)
        journaliser(f"run 2 terminé (journal) : {fin_2}")
        page.wait_for_timeout(3_000)
        nouveaux_2 = [t for t in textes_assistant(page)[messages_avant_2:] if t]
        page.screenshot(path=str(SORTIE / "essai_assistant_reponse_2.png"))
        reponse_2 = "\n\n".join(nouveaux_2)
        rapport["2_message_libre"] = {
            "run_termine": fin_2,
            "nb_messages": len(nouveaux_2),
            "longueur": len(reponse_2),
            "skills_lus": lectures_skills(journal_avant_2),
            "reponse": reponse_2,
        }

        # --- Journal : preuve des lectures et des runs -------------------
        toutes_lignes = lignes_journal()
        rapport["journal"] = {
            "lignes_lecture_skill": [
                ligne
                for ligne in toutes_lignes
                if MOTIF_SKILL.search(ligne) or "lecture skill refusée" in ligne
            ],
            "lignes_run": [
                ligne
                for ligne in toutes_lignes
                if "run terminé" in ligne or "run interrompu" in ligne
            ],
        }
        rapport["entete_panneau"] = texte_normalise(entete)[:300]

        lu_1 = rapport["1_gestion_session"]["skills_lus"]
        lu_2 = rapport["2_message_libre"]["skills_lus"]
        gestion_lu = any("gestion-session" in s for s in lu_1 + lu_2)
        modele_lu = any("modele-organisation" in s for s in lu_1 + lu_2)
        # Sortie 1 : un taux est calculé, et les données ne sont pas dites
        # manquantes alors qu'elles existent.
        bas_1 = reponse_1.lower()
        rapport["controle_sortie_1"] = {
            "taux_ou_pourcentage": bool(
                re.search(r"\d+\s*%|\b\d+\s*sur\s*\d+\b|taux", bas_1)
            ),
            "dit_donnees_manquantes": any(
                phrase in bas_1
                for phrase in (
                    "aucun participant",
                    "liste des bénéficiaires de la session est vide",
                    "pas possible de calculer",
                    "impossible de calculer",
                    "aucune présence",
                )
            ),
        }
        rapport["ok"] = bool(
            fin_1
            and fin_2
            and gestion_lu
            and modele_lu
            and len(reponse_1) > 400
            and len(reponse_2) > 400
        )
        rapport["erreurs_console"] = erreurs_console[-10:]
        (SORTIE / "essai_assistant_gestion_session.json").write_text(
            json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(rapport, ensure_ascii=False, indent=2)[:12000], flush=True)
        navigateur.close()
        return 0 if rapport["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
