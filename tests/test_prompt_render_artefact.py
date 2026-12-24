"""Le prompt prescrit la vérification visuelle de l'artefact (render_artefact)."""

from __future__ import annotations

from app.agents.prompt import BLOC_ARTEFACT_INTERACTIF, STATISTIQUE_SYSTEM_PROMPT


def test_bloc_artefact_prescrit_render_artefact() -> None:
    bloc = BLOC_ARTEFACT_INTERACTIF
    assert "render_artefact" in bloc
    assert "largeur=360" in bloc
    assert "largeur=1000" in bloc
    assert "theme=\"sombre\"" in bloc
    assert "hors ligne" in bloc.lower()
    assert "ne dis jamais que l'artefact a été vérifié" in bloc


def test_prompt_statistique_prescrit_largeur_1000_et_les_deux_themes() -> None:
    prompt = STATISTIQUE_SYSTEM_PROMPT
    assert "render_artefact" in prompt
    assert "largeur=1000" in prompt
    assert 'theme="clair"' in prompt
    assert 'theme="sombre"' in prompt


def test_bloc_artefact_prescrit_un_seul_appel_et_un_seul_affichage() -> None:
    bloc = BLOC_ARTEFACT_INTERACTIF
    normalise = " ".join(bloc.split()).lower()
    assert "une seule fois" in normalise
    assert "generateSandboxedUi" in bloc
    assert "désactivé" in bloc
    # Révision du 23/12 : l'affichage ne dépend plus du diagnostic et chaque
    # artefact_id a son propre bloc.
    assert "affichage indépendant du diagnostic" in normalise
    assert "un bloc par `artefact_id`" in normalise
    assert "recopie" in normalise
