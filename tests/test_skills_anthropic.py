"""Skills importés d'anthropics/skills et réduction des prompts par skills.

Audit des 19 skills de https://github.com/anthropics/skills/tree/main/skills
(décision complète dans ``docs/agents/SKILLS-ANTHROPIC.md``) :

- 7 skills sont importés et **adaptés** aux outils CARSO : ``docx``, ``pdf``,
  ``pptx``, ``xlsx``, ``frontend-design``, ``theme-factory``, ``canvas-design``.
  Chacun garde son ``SKILL.md`` et son ``LICENSE.txt`` (Apache-2.0) ; aucun ne
  cite d'outil absent de la sandbox (npm, LibreOffice, openpyxl, python-docx,
  React, Vite, Tailwind, shadcn, Playwright) comme moyen d'action ;
- les 12 autres sont **supprimés** : ils visent des produits Anthropic (Claude
  API, Slack, Claude Academy, MCP côté développeur) ou un environnement absent
  de la sandbox, ou contredisent une règle CARSO ;
- ``frontend-design`` et ``webapp-testing`` restent aussi adaptés dans le skill
  CARSO ``artefact-interactif``, et ``canvas-design``, ``theme-factory``,
  ``frontend-design`` dans ``design-anthropic``.

Ces tests verrouillent le résultat : les grosses méthodes vivent dans les skills
(chargés à la demande), les blocs de prompt gardent le contrat et renvoient au
skill, et les prompts système ont réellement diminué.
"""

from __future__ import annotations

import pytest

from app.agents.catalogue import AGENT_DEFINITIONS
from app.agents.harness import build_system_prompt
from app.agents.registre_skills import (
    SOURCE_SKILLS,
    description_skill,
    lister_skills,
    racine_skills,
)

RACINE = racine_skills()
PAR_ID = {definition.agent_id: definition for definition in AGENT_DEFINITIONS}

#: Les 7 skills Anthropic importés et adaptés, avec le skill CARSO qu'ils
#: **complètent** (aucun ne le remplace : le skill CARSO reste la référence
#: métier, le skill Anthropic apporte la méthode de format).
ADAPTES: dict[str, tuple[str, ...]] = {
    "docx": ("docx-officiels", "generation-document", "modele-organisation"),
    "pdf": ("pdf-officiels", "generation-document"),
    "pptx": ("generation-document",),
    "xlsx": ("xlsx-officiels", "generation-document", "scripts-python"),
    "frontend-design": ("artefact-interactif", "design-anthropic"),
    "theme-factory": ("design-anthropic",),
    "canvas-design": ("design-anthropic",),
}

#: Les 12 skills Anthropic retirés du paquet (aucun usage CARSO).
SUPPRIMES = (
    "academy-guide",
    "algorithmic-art",
    "brand-guidelines",
    "claude-api",
    "discernment-nudge",
    "doc-coauthoring",
    "internal-comms",
    "mcp-builder",
    "skill-creator",
    "slack-gif-creator",
    "web-artifacts-builder",
    "webapp-testing",
)

#: Outils ou bibliothèques absents de la sandbox : jamais présentés comme un
#: moyen d'action (les sections « ce qui n'existe pas ici » les nomment, la
#: vérification porte donc sur les formes d'emploi).
EMPLOIS_INTERDITS = (
    "npm install",
    "npm run",
    "npx ",
    "require('docx')",
    'require("docx")',
    "pptxgenjs",
    "soffice",
    "libreoffice",
    "load_workbook",
    "openpyxl.",
    "from docx import",
    "import docx",
    "docx.Document",
    "tailwind.config",
    "postcss",
    "vite.config",
    "playwright",
    "@shadcn",
    "shadcn/ui",
    "from 'react'",
    'from "react"',
    "import React",
    "pip install",
)


def _skill(nom: str) -> str:
    return (RACINE / nom / "SKILL.md").read_text(encoding="utf-8")


def _nom_frontmatter(nom: str) -> str:
    """Valeur de ``name:`` dans le frontmatter du skill (chaîne vide sinon)."""
    for ligne in _skill(nom).lstrip().splitlines()[1:]:
        if ligne.strip() == "---":
            break
        if ligne.startswith("name:"):
            return ligne.split(":", 1)[1].strip()
    return ""


# --- Les 7 skills adaptés -----------------------------------------------------


def test_les_sept_skills_adaptes_sont_livres() -> None:
    noms = set(lister_skills())
    for nom in ADAPTES:
        assert nom in noms, nom
        assert description_skill(RACINE / nom / "SKILL.md").strip(), nom


def test_chaque_skill_adapte_garde_sa_licence_apache() -> None:
    for nom in ADAPTES:
        licence = (RACINE / nom / "LICENSE.txt").read_text(encoding="utf-8")
        assert "Apache License" in licence, nom
        assert "Version 2.0" in licence, nom


def test_le_nom_du_skill_adapte_est_celui_du_dossier() -> None:
    for nom in ADAPTES:
        assert _nom_frontmatter(nom) == nom, nom


def test_les_skills_adaptes_ne_presentent_aucun_outil_absent() -> None:
    """Aucun skill adapté n'appelle npm, LibreOffice, openpyxl, React, etc."""
    for nom in ADAPTES:
        texte = _skill(nom).lower()
        for interdit in EMPLOIS_INTERDITS:
            assert interdit.lower() not in texte, (nom, interdit)


def test_les_skills_adaptes_renvoient_aux_outils_carso() -> None:
    attendus = {
        "docx": ("generer_document_professionnel", "read_document_range"),
        "pdf": ("read_document_range", "chercher_dans_document"),
        "pptx": ("generer_document_professionnel", "class=\"slide\""),
        "xlsx": ("data-formule", "importer_tableau_xlsx"),
        "frontend-design": ("--carso-accent", "render_artefact"),
        "theme-factory": ("--primary", "theme"),
        "canvas-design": ("generer_affiche", "afficher_image"),
    }
    for nom, extraits in attendus.items():
        texte = _skill(nom)
        for extrait in extraits:
            assert extrait in texte, (nom, extrait)


def test_pptx_dit_que_la_lecture_n_est_pas_supportee() -> None:
    """L'inspection réelle accepte .docx/.pdf/.xlsx, pas .pptx."""
    assert "Inspection non supportée pour .pptx" in _skill("pptx")


def test_theme_factory_porte_les_dix_palettes() -> None:
    texte = _skill("theme-factory")
    for palette in (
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
        assert palette in texte, palette
    # Les thèmes du moteur restent les trois seuls acceptés.
    assert "corporate" in texte and "moderne" in texte and "nature" in texte


# --- Les 12 skills retirés ----------------------------------------------------


def test_les_douze_skills_sans_usage_sont_retires() -> None:
    noms = set(lister_skills())
    for nom in SUPPRIMES:
        assert nom not in noms, nom
        assert not (RACINE / nom).exists(), nom


def test_les_douze_skills_ne_sont_declares_par_aucun_agent() -> None:
    declares = {skill for definition in AGENT_DEFINITIONS for skill in definition.skills}
    for nom in SUPPRIMES:
        assert nom not in declares, nom


def test_chaque_skill_declare_existe_vraiment() -> None:
    noms = set(lister_skills())
    for definition in AGENT_DEFINITIONS:
        for skill in definition.skills:
            assert skill in noms, (definition.agent_id, skill)


# --- Skills CARSO (inchangés) -------------------------------------------------


def test_les_nouveaux_skills_sont_livres_avec_une_description() -> None:
    noms = set(lister_skills())
    for nom in (
        "artefact-interactif",
        "modele-organisation",
        "preparation-mission",
        "gestion-session",
    ):
        assert nom in noms, nom
        assert description_skill(RACINE / nom / "SKILL.md").strip(), nom


def test_le_skill_artefact_interactif_adapte_les_skills_anthropic() -> None:
    texte = _skill("artefact-interactif")
    for attendu in (
        "render_artefact",
        "corriger_artefact",
        "--carso-fond",
        "overflow-x: auto",
        "sendMessage",
        "Envoyer à l'agent",
        "frontend-design",
        "webapp-testing",
        "Apache-2.0",
    ):
        assert attendu in texte, attendu
    # Constat de recette : un bouton qui ne change rien à l'écran est un défaut.
    assert "Chaque contrôle a un effet visible" in texte
    # Le skill de méthode exige explicitement la lecture de design-anthropic.
    assert "/skills/design-anthropic/SKILL.md" in texte
    assert "Deuxième lecture obligatoire" in texte
    # La licence Apache accompagne le texte adapté (redistribution).
    licence = (RACINE / "artefact-interactif" / "LICENSE.txt").read_text(
        encoding="utf-8"
    )
    assert "Apache License" in licence


def test_les_methodes_deplacees_sont_dans_les_skills() -> None:
    assert (
        "# INSTRUCTION — PRÉPARATION, PLANIFICATION ET ORGANISATION DES MISSIONS"
        in _skill("preparation-mission")
    )
    assert (
        "# INSTRUCTION — GESTION, EXÉCUTION ET SUIVI DES SESSIONS"
        in _skill("gestion-session")
    )
    assert "parties du paquet" in _skill("modele-organisation")
    assert "remplir_modele" in _skill("modele-organisation")


def test_les_prompts_ne_portent_plus_les_methodes_deplacees() -> None:
    rh = PAR_ID["agent_rh"].prompt
    assistant = PAR_ID["agent_assistant_formateur"].prompt
    assert "## 19. Instruction finale" not in rh
    assert "/skills/preparation-mission/SKILL.md" in rh
    assert "## 6. Suivi de l'exécution des activités" not in assistant
    assert "/skills/gestion-session/SKILL.md" in assistant


def test_les_blocs_de_prompt_renvoient_vers_le_skill() -> None:
    from app.agents import prompt as p

    assert "/skills/artefact-interactif/SKILL.md" in p.BLOC_ARTEFACT_INTERACTIF
    assert "/skills/design-anthropic/SKILL.md" in p.BLOC_ARTEFACT_INTERACTIF
    assert "Deux lectures obligatoires" in p.BLOC_ARTEFACT_INTERACTIF
    assert "refuse `render_artefact`" in p.BLOC_ARTEFACT_INTERACTIF
    assert "/skills/generation-document/SKILL.md" in p.BLOC_GENERATION_DOCUMENTS
    assert "/skills/modele-organisation/SKILL.md" in p.BLOC_MODELE_ORGANISATION
    assert "/skills/scripts-python/SKILL.md" in p.BLOC_ESPACE_TRAVAIL


def test_les_agents_declarent_le_skill_de_leur_outil() -> None:
    for definition in AGENT_DEFINITIONS:
        outils = definition.allowed_tools()
        if "render_artefact" in outils:
            assert "artefact-interactif" in definition.skills, definition.agent_id
        if "copier_modele_document" in outils:
            assert "modele-organisation" in definition.skills, definition.agent_id
    assert "preparation-mission" in PAR_ID["agent_rh"].skills
    assert "gestion-session" in PAR_ID["agent_assistant_formateur"].skills


def test_les_gros_prompts_sont_reduits_par_les_skills() -> None:
    """La réduction est mesurée (valeurs du 24/12/2026 avant découpage)."""
    assert len(PAR_ID["agent_rh"].prompt) < 12_000  # était 35 666
    assert len(PAR_ID["agent_assistant_formateur"].prompt) < 12_000  # était 18 422
    assert len(build_system_prompt(PAR_ID["agent_rh"])) < 40_000  # était 76 108
    assert (
        len(build_system_prompt(PAR_ID["agent_assistant_formateur"])) < 40_000
    )  # était 67 609
    assert len(build_system_prompt(PAR_ID["agent_generateur_offre"])) < 55_000


def test_les_skills_declares_sont_lisibles_par_le_backend_des_skills() -> None:
    """Lecture réelle : chaque skill qu'un agent déclare répond par son contenu.

    Le backend des skills n'expose **que** les skills déclarés au contrat de
    l'agent : on interroge donc chaque couple (agent, skill) réellement déclaré.
    """
    from app.agents.backend_skills import BackendSkills

    couples = [
        (definition.agent_id, nom)
        for definition in AGENT_DEFINITIONS
        for nom in definition.skills
    ]
    assert couples
    for agent_id, nom in couples:
        backend = BackendSkills(RACINE, PAR_ID[agent_id].skills)
        lecture = backend.read(f"{SOURCE_SKILLS}{nom}/SKILL.md")
        assert lecture.error is None, (agent_id, nom)
        assert (lecture.file_data or {}).get("content", "").strip(), (agent_id, nom)


def test_les_skills_adaptes_sont_lisibles_par_le_backend_des_skills() -> None:
    """Les 7 skills adaptés se lisent comme un skill déclaré quelconque."""
    from app.agents.backend_skills import BackendSkills
    from app.agents.registre_skills import resoudre_skills

    for nom in ADAPTES:
        backend = BackendSkills(RACINE, (nom,))
        lecture = backend.read(f"{SOURCE_SKILLS}{nom}/SKILL.md")
        assert lecture.error is None, nom
        assert (lecture.file_data or {}).get("content", "").strip(), nom
        resolus = resoudre_skills((nom,))
        assert len(resolus) == 1, nom


def test_les_agents_qui_generent_declarent_les_quatre_playbooks_de_format() -> None:
    """Constats du 24/12 : l'agent ne lisait que le skill de design.

    Chaque agent qui peut générer un livrable déclare donc les playbooks
    ``docx``, ``pdf``, ``xlsx`` et ``pptx``.
    """
    for definition in AGENT_DEFINITIONS:
        if "generer_document_professionnel" in definition.allowed_tools():
            for nom in ("docx", "pdf", "xlsx", "pptx"):
                assert nom in definition.skills, (definition.agent_id, nom)


def test_generer_document_refuse_sans_le_playbook_du_format() -> None:
    """Garde serveur : sans lecture du playbook du format, la génération est refusée."""
    from types import SimpleNamespace

    from langchain_core.messages import AIMessage, ToolMessage

    from app.agents.frontend_tools_middleware import SkillsFormatMiddleware

    middleware = SkillsFormatMiddleware(("docx", "pdf", "xlsx", "pptx"))
    requete = SimpleNamespace(
        tool_call={
            "name": "generer_document_professionnel",
            "args": {"format": "docx"},
            "id": "appel-1",
        },
        state={"messages": []},
    )
    resultat = middleware.wrap_tool_call(requete, lambda _r: "execute")
    assert resultat.status == "error"
    assert "docx/SKILL.md" in resultat.content

    appels = [
        {"name": "read_file", "args": {"file_path": "/skills/docx/SKILL.md"}, "id": "l1"}
    ]
    etat = {
        "messages": [
            AIMessage(content="", tool_calls=appels),
            ToolMessage(content="playbook", tool_call_id="l1", name="read_file"),
        ]
    }
    requete.state = etat
    assert middleware.wrap_tool_call(requete, lambda _r: "execute") == "execute"
