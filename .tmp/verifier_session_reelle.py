"""Vérification réelle : la session MCP d'une application est-elle acceptée ?

Ce script n'imprime jamais la clé de plateforme. Il appelle les mêmes méthodes
que le clic « + » du catalogue, avec la clé configurée sur le poste, et se
contente de dire si Composio accepte (201) ou refuse (statut + message).

Usage :
    ./.venv/Scripts/python.exe .tmp/verifier_session_reelle.py [toolkit]

Sans argument, il vérifie ``gmail``. Aucun consentement n'est joué : seule la
création de session (et, si besoin, la configuration d'authentification) est
appelée. Un lien de consentement serait créé par le clic de l'utilisateur, pas
par cette vérification.
"""

from __future__ import annotations

import sys

from app.infrastructure.composio_client import ComposioClient, ComposioError, cle_plateforme


def main() -> int:
    toolkit = sys.argv[1] if len(sys.argv) > 1 else "gmail"
    if cle_plateforme() is None:
        print("Aucune COMPOSIO_API_KEY configurée : rien à vérifier en réel.")
        return 2

    client = ComposioClient()
    print(f"base       : {client._base}")  # noqa: SLF001 — diagnostic local
    print(f"toolkit    : {toolkit}")

    try:
        auth_config = client.auth_config(toolkit)
        print(f"auth_config: {auth_config}")
    except ComposioError as erreur:
        print(f"auth_config REFUSÉE — statut {erreur.statut} : {erreur}")
        return 1

    utilisateur = "carso-verification-session"
    try:
        url, entetes = client.session(toolkit, utilisateur)
    except ComposioError as erreur:
        print(f"session REFUSÉE — statut {erreur.statut} : {erreur}")
        return 1

    print(f"session    : OK → {url}")
    print(f"en-têtes   : {sorted(entetes)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
