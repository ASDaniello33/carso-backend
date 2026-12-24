"""Essai réel : artefact interactif complexe et lecture des deux skills.

Demande naturelle (aucun nom d'outil) : un suivi des présences avec 4 cases à
cocher, un compteur, un menu de filtre (Tous / Présents / Absents) et un bouton
de réinitialisation. Le script vérifie dans l'iframe sandbox :

- l'état initial (0 présent sur 4, 4 noms, cases décochées) ;
- la case « Aina » : compteur à 1 et texte modifié ;
- le filtre « Présents » : seul Aina reste affiché ;
- le filtre « Absents » : Bako, Herizo, Mamy seulement ;
- le filtre « Tous » : les quatre noms ;
- une deuxième case « Bako » : compteur à 2 ;
- « Tout réinitialiser » : compteur à 0, cases décochées, liste complète.

Le journal backend ``var/essai-artefact-backend.log`` doit montrer la lecture
de ``/skills/artefact-interactif/SKILL.md`` ET de
``/skills/design-anthropic/SKILL.md`` avant le ``render_artefact`` réussi.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

from playwright.sync_api import Frame, Page, sync_playwright

FRONT = "http://localhost:3000"
SORTIE = Path("var")
JOURNAL = Path("var/essai-artefact-backend.log")
SELECTEUR_BLOC = '[data-testid="artifact-chat"]'
SELECTEUR_MESSAGE = '[data-testid="copilot-assistant-message"]'

DEMANDE = (
    "Crée une application interactive de suivi des présences pour une session de "
    "4 participants : Aina, Bako, Herizo et Mamy. Chaque participant a une case "
    "à cocher « Présent ». Un compteur affiche « 0 présent sur 4 » au départ et se "
    "met à jour quand on coche ou décoche une case. Un menu « Filtre » propose "
    "Tous, Présents et Absents : la liste n'affiche que les participants "
    "correspondants. Un bouton « Tout réinitialiser » décoche toutes les cases et "
    "remet le compteur et la liste dans leur état initial. Chaque contrôle doit "
    "changer réellement l'affichage. Réponds ensuite en une phrase."
)
PARTICIPANTS = ("Aina", "Bako", "Herizo", "Mamy")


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


def texte_normalise(texte: str) -> str:
    return re.sub(r"\s+", " ", texte).strip()


def textes_assistant(page: Page) -> list[str]:
    return [texte_normalise(t) for t in page.locator(SELECTEUR_MESSAGE).all_inner_texts()]


def runs_termines() -> int:
    if not JOURNAL.exists():
        return 0
    try:
        lignes = JOURNAL.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return 0
    return sum(1 for l in lignes if "run terminé : agent=agent_rh" in l)


def cadre_artefact(page: Page) -> Frame | None:
    iframe = page.locator(f"{SELECTEUR_BLOC} iframe")
    if iframe.count() == 0:
        return None
    handle = iframe.first.element_handle()
    return handle.content_frame() if handle is not None else None


def instantane(frame: Frame) -> dict:
    return frame.evaluate(
        """() => {
            const corps = document.body;
            const cases = [...document.querySelectorAll('input[type="checkbox"]')].map((c) => {
                const label = c.closest('label') || (c.id ? document.querySelector(`label[for="${CSS.escape(c.id)}"]`) : null);
                return {
                    coche: !!c.checked,
                    libelle: ((label ? label.textContent : '') + ' ' + (c.getAttribute('aria-label') || '')).trim().replace(/\\s+/g, ' '),
                };
            });
            const selects = [...document.querySelectorAll('select')].map((s) => ({
                valeur: s.value,
                choix: s.options[s.selectedIndex] ? (s.options[s.selectedIndex].textContent || '').trim() : '',
                options: [...s.options].map((o) => (o.textContent || '').trim()),
            }));
            const boutons = [...document.querySelectorAll('button')].map((b) => ({
                texte: (b.innerText || b.textContent || '').trim().replace(/\\s+/g, ' '),
                visible: !!(b.offsetWidth || b.offsetHeight || b.getClientRects().length),
            }));
            return {
                texte: corps ? corps.innerText : '',
                cases,
                selects,
                boutons,
            };
        }"""
    )


def cocher(frame: Frame, nom: str) -> bool:
    return bool(
        frame.evaluate(
            """(nom) => {
                const cible = nom.toLowerCase();
                const cases = [...document.querySelectorAll('input[type="checkbox"]')];
                for (const c of cases) {
                    const label = c.closest('label') || (c.id ? document.querySelector(`label[for="${CSS.escape(c.id)}"]`) : null);
                    const texte = ((label ? label.textContent : '') + ' ' + (c.getAttribute('aria-label') || '') + ' ' + (c.id || '') + ' ' + (c.name || '')).toLowerCase();
                    if (texte.includes(cible)) {
                        c.click();
                        return true;
                    }
                }
                return false;
            }""",
            nom,
        )
    )


def filtrer(frame: Frame, libelle: str) -> str:
    return frame.evaluate(
        """(libelle) => {
            const select = document.querySelector('select');
            if (!select) return '';
            const cible = [...select.options].find((o) => (o.textContent || '').trim().toLowerCase().includes(libelle.toLowerCase()));
            if (!cible) return '';
            select.value = cible.value;
            select.dispatchEvent(new Event('input', { bubbles: true }));
            select.dispatchEvent(new Event('change', { bubbles: true }));
            return (cible.textContent || '').trim();
        }""",
        libelle,
    )


def reinitialiser(frame: Frame) -> str:
    return frame.evaluate(
        """() => {
            const bouton = [...document.querySelectorAll('button')].find((b) => /r[ée]initialis|reset/i.test(b.innerText || b.textContent || ''));
            if (!bouton) return '';
            const texte = (bouton.innerText || '').trim();
            bouton.click();
            return texte;
        }"""
    )


def compteur_ok(texte: str, n: int) -> bool:
    return bool(re.search(rf"\b{n}\s*pr[ée]sents?\b", texte, re.I)) and bool(
        re.search(r"sur\s*4", texte, re.I)
    )


def noms_visibles(texte: str) -> dict[str, bool]:
    bas = texte.lower()
    return {nom: nom.lower() in bas for nom in PARTICIPANTS}


def preuve_skills() -> dict:
    if not JOURNAL.exists():
        return {"journal": str(JOURNAL), "erreur": "journal absent", "ok": False}
    lignes = JOURNAL.read_text(encoding="utf-8", errors="ignore").splitlines()
    renders = [
        i
        for i, l in enumerate(lignes)
        if "outil=render_artefact" in l and "agent=agent_rh" in l
    ]
    preuve: dict = {"renders": len(renders), "skills": {}}
    ok_lus = True
    for nom in ("artefact-interactif", "design-anthropic"):
        lectures = [
            i
            for i, l in enumerate(lignes)
            if f"lecture skill : /skills/{nom}/SKILL.md" in l
        ]
        avant = bool(lectures and any(r > lectures[0] for r in renders))
        preuve["skills"][nom] = {
            "occurrences": len(lectures),
            "avant_render": avant,
        }
        ok_lus = ok_lus and avant
    design = [
        i
        for i, l in enumerate(lignes)
        if "lecture skill : /skills/design-anthropic/SKILL.md" in l
    ]
    preuve["appel_render_avant_lecture_design"] = bool(
        renders and design and any(r < design[0] for r in renders)
    )
    preuve["ok"] = bool(renders and ok_lus)
    return preuve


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

        runs_avant = runs_termines()
        messages_avant = len(textes_assistant(page))
        envoyer(page, DEMANDE)
        journaliser(f"message envoyé (runs terminés avant : {runs_avant})")

        pret = attendre(
            page,
            lambda: (frame := cadre_artefact(page)) is not None
            and len(instantane(frame)["cases"]) >= 4
            and bool(instantane(frame)["selects"])
            and bool(instantane(frame)["boutons"]),
            timeout_s=600,
        )
        journaliser(f"iframe et contrôles détectés : {pret}")
        fin = attendre(page, lambda: runs_termines() > runs_avant, timeout_s=360)
        journaliser(f"run terminé (journal) : {fin}")
        page.wait_for_timeout(2_000)

        etat: dict = {"controles_detectes": pret, "run_termine": fin}
        if pret:
            frame = cadre_artefact(page)
            initial = instantane(frame)
            page.screenshot(path=str(SORTIE / "essai_complexe_initial.png"))
            texte_initial = texte_normalise(initial["texte"])
            journaliser(f"initial : {texte_initial!r}")

            # 1. Une case à cocher -> compteur et texte changent.
            clique_aina = cocher(frame, "Aina")
            page.wait_for_timeout(500)
            apres_aina = instantane(frame)
            page.screenshot(path=str(SORTIE / "essai_complexe_aina.png"))
            texte_aina = texte_normalise(apres_aina["texte"])
            journaliser(f"après Aina : {texte_aina!r}")

            # 2. Filtre Présents -> seul Aina reste visible.
            choix_presents = filtrer(frame, "Présents")
            page.wait_for_timeout(500)
            etat_presents = instantane(frame)
            page.screenshot(path=str(SORTIE / "essai_complexe_filtre_presents.png"))
            texte_presents = texte_normalise(etat_presents["texte"])
            journaliser(f"filtre {choix_presents!r} : {texte_presents!r}")

            # 3. Filtre Absents -> les trois autres seulement.
            choix_absents = filtrer(frame, "Absents")
            page.wait_for_timeout(500)
            etat_absents = instantane(frame)
            page.screenshot(path=str(SORTIE / "essai_complexe_filtre_absents.png"))
            texte_absents = texte_normalise(etat_absents["texte"])
            journaliser(f"filtre {choix_absents!r} : {texte_absents!r}")

            # 4. Filtre Tous -> les quatre noms.
            choix_tous = filtrer(frame, "Tous")
            page.wait_for_timeout(500)
            etat_tous = instantane(frame)
            texte_tous = texte_normalise(etat_tous["texte"])
            journaliser(f"filtre {choix_tous!r} : {texte_tous!r}")

            # 5. Deuxième case -> compteur à 2.
            clique_bako = cocher(frame, "Bako")
            page.wait_for_timeout(500)
            apres_bako = instantane(frame)
            texte_bako = texte_normalise(apres_bako["texte"])
            journaliser(f"après Bako : {texte_bako!r}")

            # 6. Réinitialisation -> état initial retrouvé.
            texte_bouton_reset = reinitialiser(frame)
            page.wait_for_timeout(700)
            apres_reset = instantane(frame)
            page.screenshot(path=str(SORTIE / "essai_complexe_reinitialise.png"))
            texte_reset = texte_normalise(apres_reset["texte"])
            journaliser(f"après « {texte_bouton_reset} » : {texte_reset!r}")

            noms_initial = noms_visibles(texte_initial)
            noms_presents = noms_visibles(texte_presents)
            noms_absents = noms_visibles(texte_absents)
            noms_tous = noms_visibles(texte_tous)
            noms_reset = noms_visibles(texte_reset)

            cases_initiales = [c["coche"] for c in initial["cases"]]
            cases_aina = [c["coche"] for c in apres_aina["cases"]]
            cases_bako = [c["coche"] for c in apres_bako["cases"]]
            cases_reset = [c["coche"] for c in apres_reset["cases"]]
            select_initial = initial["selects"][0] if initial["selects"] else None
            select_reset = apres_reset["selects"][0] if apres_reset["selects"] else None

            controles = {
                "initial_compteur_0": compteur_ok(texte_initial, 0),
                "initial_4_noms": all(noms_initial.values()),
                "initial_cases_decochees": len(cases_initiales) >= 4
                and not any(cases_initiales),
                "case_aina_cliquee": bool(clique_aina),
                "case_aina_compteur_1": compteur_ok(texte_aina, 1),
                "case_aina_texte_change": texte_aina != texte_initial,
                "case_aina_cochee": sum(1 for c in cases_aina if c) == 1,
                "filtre_presents_choisi": "présent" in choix_presents.lower(),
                "filtre_presents_aine_seul": noms_presents["Aina"]
                and not any(noms_presents[n] for n in PARTICIPANTS if n != "Aina"),
                "filtre_presents_compteur_1": compteur_ok(texte_presents, 1),
                "filtre_absents_choisi": "absent" in choix_absents.lower(),
                "filtre_absents_les_autres": not noms_absents["Aina"]
                and all(noms_absents[n] for n in PARTICIPANTS if n != "Aina"),
                "filtre_tous_choisi": "tous" in choix_tous.lower(),
                "filtre_tous_4_noms": all(noms_tous.values()),
                "filtres_textes_differents": len(
                    {texte_initial, texte_presents, texte_absents, texte_tous}
                )
                == 4,
                "case_bako_compteur_2": clique_bako and compteur_ok(texte_bako, 2),
                "case_bako_deux_cochees": sum(1 for c in cases_bako if c) == 2,
                "reset_bouton_clique": bool(texte_bouton_reset),
                "reset_compteur_0": compteur_ok(texte_reset, 0),
                "reset_cases_decochees": not any(cases_reset),
                "reset_4_noms": all(noms_reset.values()),
                "reset_texte_initial": texte_reset == texte_initial,
                "reset_filtre_initial": bool(
                    select_reset
                    and select_initial
                    and select_reset.get("choix") == select_initial.get("choix")
                ),
            }
            etat.update(
                {
                    "controles": controles,
                    "nb_cases": len(initial["cases"]),
                    "options_filtre": select_initial.get("options") if select_initial else [],
                    "textes": {
                        "initial": texte_initial[:400],
                        "apres_aina": texte_aina[:400],
                        "filtre_presents": texte_presents[:400],
                        "filtre_absents": texte_absents[:400],
                        "filtre_tous": texte_tous[:400],
                        "apres_bako": texte_bako[:400],
                        "apres_reset": texte_reset[:400],
                    },
                    "interactions_ok": all(controles.values()),
                }
            )
        nouveaux = [t for t in textes_assistant(page)[messages_avant:] if t]
        etat["reponse_agent"] = " ".join(nouveaux)[:800]
        rapport["artefact_complexe"] = etat

        preuve = preuve_skills()
        rapport["lecture_skills"] = preuve
        rapport["ok"] = bool(
            etat.get("interactions_ok")
            and fin
            and preuve.get("ok")
        )
        rapport["erreurs_console"] = erreurs_console[-10:]
        (SORTIE / "essai_artefact_complexe.json").write_text(
            json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(rapport, ensure_ascii=False, indent=2)[:8000], flush=True)
        navigateur.close()
        return 0 if rapport["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
