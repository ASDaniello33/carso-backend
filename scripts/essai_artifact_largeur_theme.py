"""Essai navigateur : largeur, défilement et thème de l'artefact (INC-196).

Partie 1 — /missions (agent RH), panneau normal du chat :
- l'application tient dans la largeur du panneau, ou le document de l'iframe
  défile horizontalement (règle CARSO qui remplace l'overflow: hidden de la
  sandbox CopilotKit) ; un bloc forcé à 900 px prouve que le défilement
  horizontal atteint le bord droit ;
- le thème suit l'application : clair puis sombre (menu de l'application via
  Ctrl+K), variables --carso-* et fond de l'iframe recalculés, aucune grande
  surface claire résiduelle en sombre.
Partie 2 — /rapports (agent statistique, thème sombre au chargement) : l'onglet
Application suit aussi le thème sombre.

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
DEMANDE_CHAT = (
    "Construis dans le chat un simulateur interactif de budget de mission avec "
    "des curseurs (nombre de jours, cout journalier, deplacement), un tableau "
    "comparatif de trois scenarios et un graphique. Utilise un artefact interactif."
)
DEMANDE_RAPPORTS = (
    "En mode application interactive, construis un simulateur de rentabilite "
    "avec deux curseurs (prix de vente, quantite), le total calcule, une marge "
    "et un petit graphique en barres."
)
FOND_CLAIR = "oklch(0.985 0.003 240)"
FOND_SOMBRE = "oklch(0.16 0.025 255)"

MESURE_JS = """() => {
  const html = document.documentElement;
  const body = document.body;
  const cs = getComputedStyle(html);
  const cb = getComputedStyle(body);
  const cache = {};
  const estClair = (bg) => {
    if (cache[bg] !== undefined) return cache[bg];
    let rgb = null;
    const m = bg.match(/^rgba?\\((\\d+),\\s*(\\d+),\\s*(\\d+)(?:,\\s*([\\d.]+))?\\)$/);
    if (m) {
      rgb = [Number(m[1]), Number(m[2]), Number(m[3]), m[4] === undefined ? 1 : Number(m[4])];
    } else {
      try {
        const c = document.createElement('canvas');
        c.width = c.height = 1;
        const ctx = c.getContext('2d');
        ctx.fillStyle = '#000000';
        ctx.fillStyle = bg;
        ctx.fillRect(0, 0, 1, 1);
        const d = ctx.getImageData(0, 0, 1, 1).data;
        rgb = [d[0], d[1], d[2], d[3] / 255];
      } catch (e) {
        rgb = [0, 0, 0, 0];
      }
    }
    cache[bg] = rgb[3] > 0.5 && rgb[0] > 215 && rgb[1] > 215 && rgb[2] > 215;
    return cache[bg];
  };
  const surfacesClaires = [...body.querySelectorAll('*')].filter((el) => {
    const r = el.getBoundingClientRect();
    if (r.width < 40 || r.height < 20 || r.width * r.height < 4000) return false;
    return estClair(getComputedStyle(el).backgroundColor);
  }).length;
  const defilants = [...body.querySelectorAll('*')].filter((el) => {
    const cs = getComputedStyle(el);
    return el.scrollWidth > el.clientWidth + 2 && ['auto', 'scroll'].includes(cs.overflowX);
  }).map((el) => {
    const avant = el.scrollLeft;
    el.scrollLeft = 99999;
    const max = el.scrollLeft;
    el.scrollLeft = avant;
    return {
      classe: typeof el.className === 'string' ? el.className : '',
      w: Math.round(el.getBoundingClientRect().width),
      scrollWidth: el.scrollWidth,
      clientWidth: el.clientWidth,
      maxDefilement: Math.round(max),
      overflowX: getComputedStyle(el).overflowX,
    };
  });
  const tronques = [...body.querySelectorAll('*')].filter((el) => {
    const cs = getComputedStyle(el);
    return el.scrollWidth > el.clientWidth + 2 && ['hidden', 'clip'].includes(cs.overflowX);
  }).length;
  const styles = [...document.querySelectorAll('style')]
    .map((s) => s.textContent ?? '').join('\\n');
  const marque = styles.indexOf('/* CARSO');
  const cssAgent = marque >= 0 ? styles.slice(0, marque) : styles;
  return {
    attributTheme: html.getAttribute('data-carso-theme'),
    viewport: window.innerWidth,
    htmlClientWidth: html.clientWidth,
    htmlScrollWidth: html.scrollWidth,
    depassement: html.scrollWidth - html.clientWidth,
    overflowXHtml: cs.overflowX,
    overflowYHtml: cs.overflowY,
    fondBody: cb.backgroundColor,
    texteBody: cb.color,
    varFond: getComputedStyle(html).getPropertyValue('--carso-fond').trim(),
    varSurface: getComputedStyle(html).getPropertyValue('--carso-surface').trim(),
    surfacesClaires,
    defilants,
    tronques,
    conteneursTableau: body.querySelectorAll('.tableau-defilant').length,
    occurrencesVariablesAgent: (cssAgent.match(/var\\(--carso-/g) || []).length,
  };
}"""

CONTROLE_DEFILEMENT_JS = """() => {
  const html = document.documentElement;
  const d = document.createElement('div');
  d.style.cssText = 'width:900px;height:24px;background:var(--carso-bord);';
  document.body.appendChild(d);
  const scrollWidth = html.scrollWidth;
  const clientWidth = html.clientWidth;
  const overflowX = getComputedStyle(html).overflowX;
  html.scrollLeft = 99999;
  const defilement = html.scrollLeft;
  d.remove();
  html.scrollLeft = 0;
  return { scrollWidth, clientWidth, overflowX, defilement };
}"""


def journaliser(message: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)


def cadre(page: Page, selecteur: str) -> Frame | None:
    """Iframe courante d'une zone (None si absente ou détachée)."""
    try:
        iframe = page.locator(f"{selecteur} iframe").first
        if iframe.count() == 0:
            return None
        element = iframe.element_handle(timeout=1_000)
        return element.content_frame() if element else None
    except Exception:
        return None


def mesurer(page: Page, selecteur: str) -> dict[str, Any] | None:
    frame = cadre(page, selecteur)
    if frame is None:
        return None
    try:
        return frame.evaluate(MESURE_JS)
    except Exception:
        return None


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


def attendre_artefact(page: Page, selecteur: str, timeout_s: float = 180) -> bool:
    """Attend la fin de la génération : iframe montée, voile de chargement
    disparu, taille stable sur trois mesures."""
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


def attendre_theme(page: Page, selecteur: str, fond: str, timeout_s: float = 40) -> bool:
    """Attend que l'iframe reconstruite porte le thème demandé."""
    debut = time.monotonic()
    while time.monotonic() - debut < timeout_s:
        mesure = mesurer(page, selecteur)
        etat = etat_wrapper(page, selecteur)
        if (
            mesure
            and mesure.get("varFond") == fond
            and etat.get("iframe")
            and not etat.get("overlay")
        ):
            page.wait_for_timeout(1_500)
            return True
        page.wait_for_timeout(500)
    return False


def basculer_sombre(page: Page) -> str:
    """Bascule le thème par l'interface de l'application (palette Ctrl+K).

    Le panneau du chat recouvre le menu du header ; la palette passe au-dessus
    et appelle le même `setTheme` (préférence système claire → sombre).
    """
    page.keyboard.press("Control+K")
    page.wait_for_timeout(700)
    option = page.get_by_text("Basculer le thème clair / sombre", exact=False)
    if option.count() == 0:
        return "palette: option absente"
    try:
        option.first.click(timeout=5_000)
    except Exception:
        option.first.dispatch_event("click")
    page.wait_for_timeout(800)
    return "ok"


def main() -> int:
    rapport: dict[str, Any] = {}
    erreurs_console: list[str] = []
    ok = True
    with sync_playwright() as p:
        navigateur = p.chromium.launch(headless=True, channel="chrome")
        contexte = navigateur.new_context(
            viewport={"width": 1440, "height": 900}, color_scheme="light"
        )
        page = contexte.new_page()
        page.on(
            "console",
            lambda m: erreurs_console.append(m.text) if m.type == "error" else None,
        )

        page.goto(f"{FRONT}/connexion", wait_until="networkidle")
        page.fill('input[type="email"]', "admin@carso.mg")
        page.fill('input[type="password"]', "CarsoAdmin2026!")
        page.click('button[type="submit"]')
        page.wait_for_url("**/dashboard", timeout=30_000)
        journaliser("connexion OK")

        # --- Partie 1 : chat de l'agent RH (/missions) ---
        page.goto(f"{FRONT}/missions", wait_until="networkidle")
        page.get_by_role("button", name="Ouvrir l'assistant").first.click()
        page.wait_for_timeout(1_500)
        champ = page.locator('[data-testid="copilot-chat-input"] textarea, textarea').first
        if champ.count() == 0:
            champ = page.get_by_placeholder("Discutez avec").first
        champ.fill(DEMANDE_CHAT)
        champ.press("Enter")
        journaliser("demande chat envoyee, attente de l'artefact")
        debut = time.monotonic()
        selecteur_chat = '[data-testid="artifact-chat"]'
        pret = attendre_artefact(page, selecteur_chat)
        duree = round(time.monotonic() - debut, 1)
        journaliser(f"artefact pret={pret} ({duree} s)")
        if not pret:
            page.screenshot(path=str(SORTIE / "artifact_chat_echec.png"))
            rapport["chat"] = {"pret": False}
            rapport["erreurs_console"] = erreurs_console[-15:]
            (SORTIE / "essai_artifact_largeur_theme.json").write_text(
                json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            print(json.dumps(rapport, ensure_ascii=False, indent=2))
            navigateur.close()
            return 1

        page.locator(selecteur_chat).scroll_into_view_if_needed()
        page.wait_for_timeout(800)
        page.screenshot(path=str(SORTIE / "artifact_chat_clair.png"))
        page.locator(selecteur_chat).screenshot(
            path=str(SORTIE / "artifact_chat_clair_zone.png")
        )
        clair = mesurer(page, selecteur_chat) or {}
        etat = etat_wrapper(page, selecteur_chat)
        panneau = page.evaluate(
            """() => {
                const p = document.querySelector('.copilotkit-panneau');
                const r = p ? p.getBoundingClientRect() : null;
                return r
                    ? { largeur: Math.round(r.width), hauteur: Math.round(r.height) }
                    : null;
            }"""
        )
        journaliser(f"clair: {json.dumps(clair, ensure_ascii=False)}")

        # Contrôle du défilement horizontal (bloc forcé à 900 px) et pose
        # d'une sonde dans le JavaScript de la sandbox (doit survivre à la
        # bascule de thème : aucune reconstruction de l'iframe).
        frame = cadre(page, selecteur_chat)
        controle = frame.evaluate(CONTROLE_DEFILEMENT_JS) if frame else None
        if frame:
            try:
                frame.evaluate("() => { window.__sondeCarso = 42; }")
            except Exception:
                pass

        # Thème sombre par l'interface de l'application.
        bascule = basculer_sombre(page)
        sombre_ok = attendre_theme(page, selecteur_chat, FOND_SOMBRE)
        journaliser(f"bascule theme={bascule}, sombre applique={sombre_ok}")
        page.wait_for_timeout(1_000)
        if page.locator(selecteur_chat).count() > 0:
            page.locator(selecteur_chat).scroll_into_view_if_needed()
            page.wait_for_timeout(500)
            page.screenshot(path=str(SORTIE / "artifact_chat_sombre.png"))
            page.locator(selecteur_chat).screenshot(
                path=str(SORTIE / "artifact_chat_sombre_zone.png")
            )
        sombre = mesurer(page, selecteur_chat) or {}
        frame_sombre = cadre(page, selecteur_chat)
        sonde = None
        if frame_sombre:
            try:
                sonde = frame_sombre.evaluate("() => window.__sondeCarso ?? null")
            except Exception:
                sonde = None
        sandbox_conservee = sonde == 42
        journaliser(f"sombre: {json.dumps(sombre, ensure_ascii=False)}")
        journaliser(f"sonde JS conservee={sandbox_conservee} ({sonde!r})")

        defilements_ok = all(
            d.get("maxDefilement", 0) > 0 for d in clair.get("defilants", [])
        )
        largeur_ok = bool(
            clair
            and (clair["depassement"] <= 1 or clair["overflowXHtml"] == "auto")
            and clair.get("tronques", 0) == 0
            and defilements_ok
        )
        defilement_ok = bool(
            controle
            and controle["overflowX"] == "auto"
            and controle["defilement"] > 0
            and controle["scrollWidth"] > controle["clientWidth"]
        )
        theme_ok = bool(
            sombre_ok
            and clair.get("varFond") == FOND_CLAIR
            and sombre.get("varFond") == FOND_SOMBRE
            and sombre.get("fondBody") != clair.get("fondBody")
            and sombre.get("surfacesClaires") == 0
            and sandbox_conservee
        )
        rapport["chat"] = {
            "duree_s": duree,
            "panneau": panneau,
            "iframe": {"w": etat.get("w"), "h": etat.get("h")},
            "bascule_theme": bascule,
            "clair": clair,
            "controle_defilement": controle,
            "sombre": sombre,
            "sandbox_conservee": sandbox_conservee,
            "largeur_ok": largeur_ok,
            "defilements_internes_ok": defilements_ok,
            "defilement_controle_ok": defilement_ok,
            "theme_sombre_ok": theme_ok,
        }
        ok = ok and largeur_ok and defilement_ok and theme_ok

        # --- Partie 2 : onglet Application de /rapports en thème sombre ---
        page.evaluate(
            """() => {
                localStorage.setItem('theme', 'dark');
                localStorage.setItem('carso.mode-visualisation', 'artifact');
            }"""
        )
        page.goto(f"{FRONT}/rapports", wait_until="networkidle")
        est_sombre = page.evaluate("document.documentElement.classList.contains('dark')")
        journaliser(f"rapports: classe dark={est_sombre}")
        page.get_by_role("button", name="Ouvrir l'assistant").first.click()
        page.wait_for_timeout(1_500)
        champ = page.locator('[data-testid="copilot-chat-input"] textarea, textarea').first
        if champ.count() == 0:
            champ = page.get_by_placeholder("Discutez avec").first
        champ.fill(DEMANDE_RAPPORTS)
        champ.press("Enter")
        journaliser("demande rapports envoyee, attente de l'application")
        debut2 = time.monotonic()
        selecteur_rapports = '[data-testid="artifact-application"]'
        rapports_pret = False
        while time.monotonic() - debut2 < 300:
            titre = page.evaluate(
                """() => {
                    const carte = document.querySelector('[data-testid="artifact-carte"]');
                    return carte ? (carte.querySelector('p')?.textContent ?? '').trim() : '';
                }"""
            )
            if (
                titre == "Application interactive générée"
                and page.locator(selecteur_rapports).count() > 0
            ):
                rapports_pret = attendre_artefact(page, selecteur_rapports, timeout_s=30)
                break
            page.wait_for_timeout(1_000)
        duree2 = round(time.monotonic() - debut2, 1)
        journaliser(f"rapports: application prete={rapports_pret} ({duree2} s)")
        page.wait_for_timeout(1_500)
        rapports_mesure = mesurer(page, selecteur_rapports) or {}
        journaliser(f"rapports sombre: {json.dumps(rapports_mesure, ensure_ascii=False)}")
        page.screenshot(path=str(SORTIE / "artifact_rapports_sombre.png"))
        if page.locator(selecteur_rapports).count() > 0:
            page.locator(selecteur_rapports).screenshot(
                path=str(SORTIE / "artifact_rapports_sombre_zone.png")
            )
        theme_rapports_ok = bool(
            rapports_pret
            and est_sombre
            and rapports_mesure.get("varFond") == FOND_SOMBRE
            and rapports_mesure.get("fondBody") != clair.get("fondBody")
            and rapports_mesure.get("surfacesClaires") == 0
        )
        rapport["rapports"] = {
            "duree_s": duree2,
            "application_prete": rapports_pret,
            "classe_dark": est_sombre,
            "mesure": rapports_mesure,
            "theme_sombre_ok": theme_rapports_ok,
        }
        ok = ok and theme_rapports_ok

        rapport["erreurs_console"] = erreurs_console[-15:]
        (SORTIE / "essai_artifact_largeur_theme.json").write_text(
            json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(rapport, ensure_ascii=False, indent=2))
        navigateur.close()
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
