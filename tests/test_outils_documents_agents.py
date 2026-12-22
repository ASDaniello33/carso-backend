"""Périmètre documentaire des agents (demande 04/10).

Deux demandes distinctes, un même point de contrôle : **les tools déclarés au
contrat doivent réellement être construits**. Un nom présent dans ``tools`` mais
absent du graphe ne sert à rien (c'est exactement ce qui manquait au statistique :
``lire_document`` était déclaré dans son module de tools mais filtré par l'allow-list
de son contrat — donc jamais câblé).

- **agent_assistant_formateur** : tous les outils de manipulation de documents,
  générateur professionnel ET document libre compris (**priorité de génération
  docx/pdf : ``generer_document_professionnel``**) ;
- **agent_statistique** : lecture documentaire (PDF/DOCX/XLSX, et une image
  via ``lire_image``) pour extraire des données à représenter en dashboard, plus
  un livrable de synthèse déposé en **proposition** — aucune écriture de donnée
  métier (la génération ne vaut jamais approbation).
"""

from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.agents.agent_statistique import DEFINITION as STAT_DEF
from app.agents.agent_statistique import build_statistique
from app.agents.assistant_formateur import DEFINITION as ASSISTANT_DEF
from app.agents.assistant_formateur import build_assistant
from app.agents.generaliste_readonly import READ_DOCUMENT_TOOL
from app.agents.outillage import tools_documents_pour
from app.domain.base import Base

#: Outils de **lecture** documentaire (aucun dépôt, aucune modification).
OUTILS_LECTURE = (
    "lire_document",
    "get_document_structure",
    "read_document_range",
    "chercher_dans_document",
    "lire_element_document",
    "lire_image",
    "importer_tableau_xlsx",
)

#: Outils de **production** documentaire, attendus chez l'assistant formateur.
OUTILS_PRODUCTION = (
    "generer_document",
    "generer_document_professionnel",
    "valider_document",
    "render_document",
    "corriger_document",
    "analyze_document_reference",
)


def _session_factory() -> tuple[sessionmaker, object]:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    return factory, engine


def test_assistant_formateur_expose_tous_les_outils_documents() -> None:
    factory, engine = _session_factory()
    session = factory()
    try:
        outils = build_assistant(session, session_factory=factory).deep_tools()
        noms = {tool.name for tool in outils}
    finally:
        session.close()
        engine.dispose()

    manquants = [nom for nom in (*OUTILS_LECTURE, *OUTILS_PRODUCTION) if nom not in noms]
    assert not manquants, f"tools documentaires absents du graphe : {manquants}"
    # Le professionnel est l'UNIQUE voie de génération libre (thème ou CSS
    # libre) : l'ancien outil HTML dédié n'est plus exposé.
    assert "generer_document_professionnel" in noms
    assert "generer_document_html" not in noms


def test_statistique_lit_les_documents_et_ne_produit_qu_un_livrable() -> None:
    factory, engine = _session_factory()
    session = factory()
    try:
        # Même câblage que le manager : le tool de lecture est construit depuis
        # le contrat de l'agent, puis injecté.
        lecture = next(
            (
                tool
                for tool in tools_documents_pour(STAT_DEF, factory)
                if tool.name == READ_DOCUMENT_TOOL
            ),
            None,
        )
        assert lecture is not None, "lire_document n'est pas construit pour le statistique"
        noms = {
            tool.name
            for tool in build_statistique(
                session, session_factory=factory, read_document_tool=lecture
            ).deep_tools()
        }
    finally:
        session.close()
        engine.dispose()

    assert set(OUTILS_LECTURE) <= noms
    # Deux voies de production, toutes deux déposées en ``proposed`` : le
    # générateur professionnel et la voie HTML libre (INC-113, commit du 07/11
    # qui a étendu le statistique aux rapports et tableaux de bord). Ce qui
    # reste interdit est nommé : validation, rendu serveur, correction d'un
    # ``document_spec``, analyse d'un modèle de référence.
    assert "generer_document_professionnel" in noms
    # INC-195 : le livrable produit se corrige par section (le reste est
    # conservé) — sans cet outil, une faute obligeait à tout régénérer.
    assert "modifier_section_document" in noms
    assert set(OUTILS_LECTURE) <= noms
    interdits = set(OUTILS_PRODUCTION) - {
        "generer_document_professionnel",
        "generer_document",
    }
    assert not (interdits & noms)
    assert "document_read" in STAT_DEF.capabilities
    assert "document_propose" in STAT_DEF.capabilities


def test_contrats_declarent_les_outils_documents() -> None:
    """Le contrat (allow-list) et le module de tools restent d'accord."""
    from app.agents.tools.agent_assistant_formateur_tools import (
        NOMS_TOOLS as NOMS_ASSISTANT,
    )

    assert set(OUTILS_LECTURE) <= set(ASSISTANT_DEF.tools)
    assert set(OUTILS_PRODUCTION) <= set(ASSISTANT_DEF.tools)
    assert set(ASSISTANT_DEF.tools) <= set(NOMS_ASSISTANT)
    assert set(OUTILS_LECTURE) <= set(STAT_DEF.tools)
