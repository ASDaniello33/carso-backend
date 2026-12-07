"""Doublure locale de l'API Composio v3.1 — vérification de bout en bout.

Pourquoi cette doublure : elle rejoue les trois réponses documentées
(configuration d'authentification, page de consentement, session MCP) sur
``127.0.0.1:8099``, sans consommer la clé de plateforme ni créer de compte
connecté réel, pour vérifier le parcours complet du code CARSO : clic → page
d'autorisation → connecteur à l'adresse MCP de l'application → état « Connecté ».

Elle **valide le corps comme l'API réelle** (schéma publié dans
``/api/v3.1/openapi.json``) : une session dont ``toolkits`` n'est pas
``{"enable": [...]}`` reçoit le 422 du fournisseur. Sans cette sévérité, une
doublure complaisante ferait passer un appel que Composio refuse — c'est
exactement ce qui a masqué un ``enabled`` au pluriel.

Ce n'est pas Composio : aucune vérification du fournisseur n'est faite ici.
"""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse

PORT = 8099
BASE = f"http://127.0.0.1:{PORT}"
#: Comptes connectés simulés : ``(user_id, toolkit)`` → statut.
COMPTES: set[tuple[str, str]] = set()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        print(f"[stub] {format % args}", flush=True)

    def _repondre(self, code: int, charge: dict) -> None:
        corps = json.dumps(charge).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)

    def _html(self, url: str) -> None:
        page = (
            "<!doctype html><meta charset=utf-8><title>Connexion simulée</title>"
            "<body style='font-family:system-ui;padding:3rem;background:#0f172a;"
            "color:#e2e8f0'><h1>Page de consentement (doublure)</h1>"
            f"<p>URL demandée : <code>{url}</code></p>"
            "<p>Cette page tient la place de la page hébergée par Composio : "
            "l'utilisateur s'y connecte à son compte, sans application OAuth à "
            "créer.</p></body>"
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.end_headers()
        self.wfile.write(page)

    def do_GET(self) -> None:  # noqa: N802
        url = urlparse(self.path)
        if url.path.startswith("/connect/"):
            self._html(self.path)
            return
        if url.path.endswith("/auth_configs"):
            self._repondre(200, {"items": [{"id": "ac_doublure", "is_composio_managed": True}]})
            return
        if url.path.endswith("/connected_accounts"):
            from urllib.parse import parse_qs

            demandes = parse_qs(url.query).get("user_ids", [])
            utilisateur = demandes[0].strip("{}") if demandes else ""
            self._repondre(
                200,
                {
                    "items": [
                        {"toolkit": {"slug": toolkit}, "status": "ACTIVE"}
                        for (uid, toolkit) in sorted(COMPTES)
                        if uid == utilisateur
                    ]
                },
            )
            return
        self._repondre(404, {"error": f"route inconnue {url.path}"})

    def do_POST(self) -> None:  # noqa: N802
        longueur = int(self.headers.get("Content-Length") or 0)
        corps = {}
        if longueur:
            try:
                corps = json.loads(self.rfile.read(longueur) or b"{}")
            except ValueError:
                corps = {}
        chemin = urlparse(self.path).path
        if chemin.endswith("/connected_accounts/link"):
            utilisateur = str(corps.get("user_id") or "")
            toolkit = str(corps.get("auth_config_id") or "application")
            self._repondre(
                201,
                {
                    "link_token": "lien_doublure",
                    # Le vrai service marque le compte actif après le
                    # consentement ; la doublure le fait immédiatement pour que
                    # le retour à l'écran montre « Connecté ».
                    "redirect_url": f"{BASE}/connect/{toolkit}",
                    "expires_at": "2099-01-01T00:00:00Z",
                    "connected_account_id": "ca_doublure",
                    "account_type": "PRIVATE",
                    "user_id": utilisateur,
                },
            )
            return
        if chemin.endswith("/tool_router/session"):
            toolkits = corps.get("toolkits")
            enable = toolkits.get("enable") if isinstance(toolkits, dict) else None
            if not isinstance(enable, list) or not enable:
                # Même refus que Composio : `enable` obligatoire, `additionalProperties`
                # fermé — un `enabled` ou un champ inventé ne passe pas.
                self._repondre(
                    422,
                    {
                        "error": {
                            "message": "Invalid request body",
                            "code": 422,
                            "slug": "invalid_request",
                            "status": 422,
                            "errors": ["body.toolkits.enable: Field required"],
                        }
                    },
                )
                return
            toolkit = str(enable[0])
            COMPTES.add((str(corps.get("user_id") or ""), toolkit))
            self._repondre(
                201,
                {
                    "session_id": f"trs_{toolkit}",
                    "mcp": {
                        "type": "http",
                        "url": f"{BASE}/mcp/{toolkit}",
                        "headers": {"x-api-key": "doublure"},
                    },
                    "tool_router_tools": [],
                },
            )
            return
        self._repondre(404, {"error": f"route inconnue {chemin}"})


if __name__ == "__main__":
    print(f"[stub] Composio (doublure) sur {BASE}", flush=True)
    HTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
