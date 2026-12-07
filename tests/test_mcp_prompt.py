"""Tests — le prompt dit quels connecteurs MCP sont **réellement** chargés (inc. 92).

Ce que ces tests protègent :

1. **aucun outil inventé** — le bloc ne cite que les outils reçus, et il est vide
   sans connecteur (pas de mode d'emploi impossible) ;
2. **le lien application ↔ outils** — le préfixe du connecteur (``gmail``) est
   nommé, sinon un modèle branché sur Gmail ne fait pas le lien entre
   l'application et ``gmail_COMPOSIO_SEARCH_TOOLS`` ;
3. **l'ordre d'appel publié** par la passerelle (chercher, schéma, exécuter,
   consentement en dernier recours) est rappelé — c'est lui qui évite le « je
   n'ai pas accès » constaté le 6 décembre 2026.
"""

from __future__ import annotations

from types import SimpleNamespace

from app.agents.agent_personnel import DEFINITION as PERSONNEL
from app.agents.harness import build_system_prompt
from app.agents.mcp import LIMITE_OUTILS_PROMPT, bloc_outils_mcp


def _outil(nom: str) -> SimpleNamespace:
    """Outil minimal : seul le nom est lu par le bloc de prompt."""
    return SimpleNamespace(name=nom)


def test_sans_outil_mcp_aucun_bloc() -> None:
    """Aucun connecteur chargé : rien à annoncer, donc aucun texte ajouté."""
    assert bloc_outils_mcp(()) == ""


def test_le_bloc_nomme_les_outils_reellement_charges() -> None:
    """Les noms cités sont ceux du graphe — et le refus « pas d'accès » est interdit."""
    bloc = bloc_outils_mcp(
        [
            _outil("gmail_COMPOSIO_SEARCH_TOOLS"),
            _outil("gmail_COMPOSIO_MULTI_EXECUTE_TOOL"),
        ]
    )

    assert "Connecteurs MCP chargés" in bloc
    assert "`gmail_COMPOSIO_SEARCH_TOOLS`" in bloc
    assert "`gmail_COMPOSIO_MULTI_EXECUTE_TOOL`" in bloc
    assert "je n'ai pas accès" in bloc
    # Le compte n'a rien à tester ni à enregistrer : le connecteur l'est déjà.
    assert "enregistrer" in bloc


def test_le_bloc_rappelle_l_ordre_composio_publie() -> None:
    """Chercher d'abord, charger le schéma, exécuter, consentement en dernier."""
    bloc = bloc_outils_mcp(
        [
            _outil("google_drive_COMPOSIO_SEARCH_TOOLS"),
            _outil("google_drive_COMPOSIO_MULTI_EXECUTE_TOOL"),
        ]
    )

    assert "COMPOSIO_SEARCH_TOOLS` d'abord" in bloc
    assert "COMPOSIO_GET_TOOL_SCHEMAS" in bloc
    assert "COMPOSIO_MULTI_EXECUTE_TOOL` pour exécuter" in bloc
    assert "COMPOSIO_MANAGE_CONNECTIONS` seulement" in bloc
    # Le préfixe est le nom que le collaborateur voit dans le catalogue.
    assert "`google_drive`" in bloc


def test_le_bloc_borne_la_liste_des_outils() -> None:
    """Un connecteur peut exposer quatre-vingts outils : le prompt reste borné."""
    bloc = bloc_outils_mcp(
        [_outil(f"serveur_outil_{rang}") for rang in range(LIMITE_OUTILS_PROMPT + 5)]
    )

    assert "(+5 autres)" in bloc
    assert "serveur_outil_0" in bloc


def test_le_prompt_de_l_agent_porte_le_bloc_quand_les_outils_sont_la() -> None:
    """Le harnais transmet les outils MCP au prompt, et seulement s'il y en a."""
    sans = build_system_prompt(PERSONNEL)
    avec = build_system_prompt(
        PERSONNEL, outils_mcp=[_outil("gmail_COMPOSIO_SEARCH_TOOLS")]
    )

    assert "Connecteurs MCP chargés" not in sans
    assert "Connecteurs MCP chargés" in avec
    assert "`gmail_COMPOSIO_SEARCH_TOOLS`" in avec
