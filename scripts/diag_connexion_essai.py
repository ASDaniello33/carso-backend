"""Diagnostic court : la connexion du formulaire fonctionne-t-elle dans Chrome headless ?"""

from __future__ import annotations

import json
import time

from playwright.sync_api import sync_playwright

FRONT = "http://127.0.0.1:3000"


def main() -> int:
    with sync_playwright() as p:
        navigateur = p.chromium.launch(headless=True, channel="chrome")
        page = navigateur.new_page()
        messages: list[str] = []
        page.on("console", lambda m: messages.append(f"{m.type}: {m.text}"))
        page.on("requestfailed", lambda r: messages.append(f"ECHEC {r.url} {r.failure}"))
        reponses: list[str] = []
        page.on(
            "response",
            lambda r: reponses.append(f"{r.status} {r.request.method} {r.url}")
            if "/auth/" in r.url
            else None,
        )
        page.goto(f"{FRONT}/connexion", wait_until="networkidle")
        page.wait_for_selector('button[type="submit"]')
        page.fill('input[type="email"]', "admin@carso.mg")
        page.fill('input[type="password"]', "CarsoAdmin2026!")
        page.click('button[type="submit"]')
        debut = time.monotonic()
        while time.monotonic() - debut < 30:
            if "/dashboard" in page.url:
                break
            page.wait_for_timeout(500)
        page.wait_for_timeout(1000)
        print(json.dumps({
            "url": page.url,
            "reponses_auth": reponses,
            "console": messages[-15:],
            "debut_formulaire": page.locator("form").inner_text()[:400],
        }, ensure_ascii=False, indent=2))
        navigateur.close()
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
