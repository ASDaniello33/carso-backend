"""Skill ``design-anthropic`` : direction artistique des livrables CARSO.

Le skill reprend les principes des skills Anthropic (canvas-design,
theme-factory, frontend-design) et doit être chargeable par tout agent qui
produit un livrable soigné (document, présentation, affiche). Ces tests
verrouillent son existence, son contenu et son câblage dans les contrats.
"""

from __future__ import annotations

import pytest

from app.agents.catalogue import AGENT_DEFINITIONS
from app.agents.registre_skills import (
    description_skill,
    lister_skills,
    racine_skills,
)

RACINE = racine_skills()
CHEMIN = RACINE / "design-anthropic" / "SKILL.md"


def _texte() -> str:
    return CHEMIN.read_text(encoding="utf-8")


def test_le_skill_est_livre_avec_une_description() -> None:
    assert "design-anthropic" in lister_skills()
    assert CHEMIN.is_file()
    description = description_skill(CHEMIN)
    assert description.strip()
    assert "affiche" in description.lower()
    assert "document" in description.lower()


def test_le_skill_couvre_les_livrables_et_les_outils() -> None:
    texte = _texte()
    for attendu in (
        "generer_affiche",
        "generer_document_professionnel",
        "pptx",
        "docx",
        "xlsx",
        "pdf",
        "data-image",
        "width",
        "viewBox",
        "corporate",
        "moderne",
        "nature",
    ):
        assert attendu in texte, attendu


def test_le_skill_reprend_les_dix_palettes_anthropic() -> None:
    texte = _texte()
    for nom in (
        "Ocean Depths",
        "Sunset Boulevard",
        "Forest Canopy",
        "Modern Minimalist",
        "Golden Hour",
        "Arctic Frost",
        "Desert Rose",
        "Tech Innovation",
        "Botanical Garden",
        "Midnight Galaxy",
    ):
        assert nom in texte, nom
    for couleur in ("#1a2332", "#2d8b8b", "#e76f51", "#f4a900", "#2b1e3e"):
        assert couleur in texte, couleur


def test_le_skill_garde_les_regles_carso() -> None:
    texte = _texte()
    assert "tiret cadratin" in texte
    assert "(à compléter)" in texte
    assert "Aucun JavaScript" in texte
    assert "base64" in texte
    assert "Apache" in texte


def test_le_skill_est_declare_par_les_agents_qui_produisent_des_visuels() -> None:
    agents = [d for d in AGENT_DEFINITIONS if "generer_affiche" in d.tools]
    assert agents
    for definition in agents:
        assert "design-anthropic" in definition.skills, definition.agent_id


def test_les_prompts_imposent_de_lire_le_skill_avant_de_produire() -> None:
    """L'agent doit LIRE le fichier avant de générer (constat de recette)."""
    from pathlib import Path

    prompts = Path(__file__).resolve().parents[1] / "app" / "agents" / "prompts"
    for nom in (
        "agent_statistique.md",
        "agent_generateur_offre.md",
        "agent_assistant_formateur.md",
        "agent_personnel.md",
        "agent_rh.md",
        "agent_generaliste_readonly.md",
    ):
        texte = (prompts / nom).read_text(encoding="utf-8")
        assert "/skills/design-anthropic/SKILL.md" in texte, nom
        assert "Design d'abord" in texte, nom


def test_chaque_agent_avec_generation_document_charge_aussi_le_design() -> None:
    avec_generation = [d for d in AGENT_DEFINITIONS if "generation-document" in d.skills]
    assert avec_generation
    for definition in avec_generation:
        assert "design-anthropic" in definition.skills, definition.agent_id


@pytest.mark.parametrize("agent_id", ["agent_statistique", "agent_personnel"])
def test_le_skill_est_lisible_par_le_backend_des_skills(agent_id: str) -> None:
    from app.agents.backend_skills import BackendSkills
    from app.agents.registre_skills import SOURCE_SKILLS

    definition = next(d for d in AGENT_DEFINITIONS if d.agent_id == agent_id)
    backend = BackendSkills(RACINE, definition.skills)

    lecture = backend.read(f"{SOURCE_SKILLS}design-anthropic/SKILL.md")
    assert lecture.error is None
    assert "design-anthropic" in (lecture.file_data or {}).get("content", "")
    licence = backend.read(f"{SOURCE_SKILLS}design-anthropic/LICENSE.txt")
    assert licence.error is None
    assert "Apache License" in (licence.file_data or {}).get("content", "")
