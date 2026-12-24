"""Outil ``render_artefact`` : l'agent contrôle son artefact sans image.

Ce que ces tests verrouillent :

1. le contrat d'entrée borne les tailles et refuse un HTML vide / un thème inconnu ;
2. l'exécution Chromium hors ligne mesure la page, bloque les ressources
   externes et remonte les erreurs JavaScript et le journal console ;
3. le résultat ne porte **aucune image** (texte seul) : un modèle qui n'accepte
   pas les images ne peut plus faire refuser la requête ;
4. les six agents UI qui génèrent un artefact reçoivent l'outil ; les autres non ;
5. la palette du rendu reste alignée sur ``artifact-style.ts`` ;
6. l'ancien outil frontend ``generateSandboxedUi`` est refusé côté serveur :
   ``render_artefact`` contrôle et affiche l'artefact, sans réécriture.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError as PydanticValidationError

from app.agents.catalogue import AGENT_DEFINITIONS
from app.agents.outillage import tools_artefact_pour, tools_documents_pour
from app.documents.artefact_visuel import PALETTES, DiagnosticArtefact
from app.documents.professionnel.pdf_renderer import navigateur_disponible
from app.tools.artefact import (
    RenderArtefactInput,
    build_render_artefact_tool,
    executer_render_artefact,
)
from app.tools.base import to_langchain_tool


def test_entree_refuse_html_vide_largeur_et_theme_invalides() -> None:
    with pytest.raises(PydanticValidationError):
        RenderArtefactInput.model_validate({"html": ""})
    with pytest.raises(PydanticValidationError):
        RenderArtefactInput.model_validate({"html": "<p>x</p>", "largeur": 100})
    with pytest.raises(PydanticValidationError):
        RenderArtefactInput.model_validate({"html": "<p>x</p>", "largeur": 1300})
    with pytest.raises(PydanticValidationError):
        RenderArtefactInput.model_validate({"html": "<p>x</p>", "theme": "auto"})


def test_entree_valeurs_par_defaut() -> None:
    entree = RenderArtefactInput.model_validate({"html": "<p>x</p>"})
    assert entree.largeur == 360
    assert entree.theme == "clair"
    assert entree.jsExpressions == []
    assert entree.jsFunctions is None


def _outils_agent(agent_id: str):
    definition = next(d for d in AGENT_DEFINITIONS if d.agent_id == agent_id)
    return tools_documents_pour(definition, lambda: None)  # type: ignore[arg-type]


def test_tous_les_agents_ui_recoivent_render_artefact() -> None:
    for definition in AGENT_DEFINITIONS:
        noms = {outil.name for outil in tools_documents_pour(definition, lambda: None)}  # type: ignore[arg-type]
        if definition.agent_id in {
            "agent_rh",
            "agent_statistique",
            "agent_assistant_formateur",
            "agent_generateur_offre",
            "agent_generaliste_readonly",
            "agent_personnel",
        }:
            assert "render_artefact" in noms, definition.agent_id
            assert "render_artefact" in definition.allowed_tools(), definition.agent_id
        else:  # pragma: no cover - aucun autre agent UI aujourd'hui
            assert "render_artefact" not in noms


def _requete(nom: str, state: object | None = None) -> object:
    from types import SimpleNamespace

    requete = SimpleNamespace(tool_call={"name": nom, "args": {}, "id": f"appel-{nom}"})
    if state is not None:
        requete.state = state
    return requete


def _etat_avec_lectures(*chemins: str) -> dict:
    """Fil minimal : appels ``read_file`` et leurs ``ToolMessage`` réussis."""
    from langchain_core.messages import AIMessage, ToolMessage

    appels = [
        {"name": "read_file", "args": {"file_path": chemin}, "id": f"lecture-{i}"}
        for i, chemin in enumerate(chemins)
    ]
    messages: list[object] = []
    if appels:
        messages.append(AIMessage(content="", tool_calls=appels))
        messages.extend(
            ToolMessage(content="skill", tool_call_id=appel["id"], name="read_file")
            for appel in appels
        )
    return {"messages": messages}


def test_generate_sandboxed_ui_refuse_avec_un_message_clair() -> None:
    """L'ancien outil d'affichage est désactivé : seul render_artefact agit."""
    from app.agents.frontend_tools_middleware import ArtefactVerificationMiddleware

    middleware = ArtefactVerificationMiddleware()
    appels: list[str] = []
    resultat = middleware.wrap_tool_call(
        _requete("generateSandboxedUi"), lambda _request: appels.append("execute")
    )
    assert not appels
    assert resultat.status == "error"
    assert "render_artefact" in resultat.content
    assert "désactivé" in resultat.content
    assert "deuxième fois" in resultat.content


def test_generation_refusee_aussi_en_async() -> None:
    import asyncio

    from app.agents.frontend_tools_middleware import ArtefactVerificationMiddleware

    middleware = ArtefactVerificationMiddleware()
    resultat = asyncio.run(
        middleware.awrap_tool_call(_requete("generateSandboxedUi"), lambda _r: None)
    )
    assert resultat.status == "error"


def test_render_artefact_autorise_apres_les_deux_skills() -> None:
    """Les deux skills lus : render_artefact porte le code complet, sans autre outil."""
    from app.agents.frontend_tools_middleware import ArtefactVerificationMiddleware

    middleware = ArtefactVerificationMiddleware()
    appels: list[str] = []

    def handler(_request):
        appels.append("rendu")
        return "image"

    etat = _etat_avec_lectures(
        "/skills/artefact-interactif/SKILL.md",
        "/skills/design-anthropic/SKILL.md",
    )
    resultat = middleware.wrap_tool_call(_requete("render_artefact", etat), handler)
    assert resultat == "image"
    assert appels == ["rendu"]


def test_render_artefact_refuse_sans_le_skill_de_design() -> None:
    """Constat du 24/12 : le skill de méthode seul ne suffit pas."""
    from app.agents.frontend_tools_middleware import ArtefactVerificationMiddleware

    middleware = ArtefactVerificationMiddleware()
    appels: list[str] = []
    etat = _etat_avec_lectures("/skills/artefact-interactif/SKILL.md")
    resultat = middleware.wrap_tool_call(
        _requete("render_artefact", etat), lambda _request: appels.append("rendu")
    )
    assert not appels
    assert resultat.status == "error"
    assert "/skills/design-anthropic/SKILL.md" in resultat.content
    assert "artefact-interactif ne remplace pas design-anthropic" in resultat.content


def test_render_artefact_refuse_sans_aucune_lecture_des_skills() -> None:
    from app.agents.frontend_tools_middleware import ArtefactVerificationMiddleware

    middleware = ArtefactVerificationMiddleware()
    appels: list[str] = []
    resultat = middleware.wrap_tool_call(
        _requete("render_artefact", {"messages": []}),
        lambda _request: appels.append("rendu"),
    )
    assert not appels
    assert resultat.status == "error"
    assert "/skills/artefact-interactif/SKILL.md" in resultat.content
    assert "/skills/design-anthropic/SKILL.md" in resultat.content


def test_agent_sans_artefact_ne_recoit_pas_l_outil() -> None:
    from app.agents.base import AgentDefinition
    from app.tools.permissions import PermissionPolicy

    definition = AgentDefinition(
        agent_id="agent_sans_artefact",
        display_name="Sans artefact",
        description="test",
        policy=PermissionPolicy(allowed_capabilities=frozenset({"c"})),
        tools=("render_artefact",),
    )
    assert tools_artefact_pour(definition) == ()


def test_palette_du_backend_aligne_artifact_style_ts() -> None:
    front = (
        Path(__file__).resolve().parents[2]
        / "frontend"
        / "src"
        / "lib"
        / "agents"
        / "artifact-style.ts"
    ).read_text(encoding="utf-8")
    for palette in PALETTES.values():
        for nom, valeur in palette.items():
            assert f'"{nom}": "{valeur}"' in front, nom


@pytest.fixture(scope="module")
def diagnostic():
    if not navigateur_disponible()[0]:
        pytest.skip("Aucun navigateur Chromium disponible pour ce test de rendu.")
    sortie = executer_render_artefact(
        {
            "theme": "sombre",
            "largeur": 360,
            "css": (
                ".carte { padding: 12px; display: grid; gap: 8px; "
                "background: var(--carso-surface); color: var(--carso-texte); }"
                ".large { width: 700px; }"
            ),
            "html": (
                '<main class="carte"><h1>Simulateur</h1>'
                '<label for="prix">Prix</label>'
                '<input id="prix" type="number" value="100">'
                '<p id="resultat">100</p><div class="large">Trop large</div>'
                '<img src="https://example.invalid/logo.png" alt="">'
                "</main>"
            ),
            "jsFunctions": (
                "function recalculer() {"
                " document.getElementById('resultat').textContent ="
                " (Number(document.getElementById('prix').value) * 1.2).toFixed(0);"
                " }"
            ),
            "jsExpressions": [
                "recalculer()",
                "console.error('calcul impossible')",
                "fonction_qui_n_existe_pas()",
            ],
        }
    )
    return sortie


def test_diagnostic_mesure_la_page_sans_image(diagnostic) -> None:
    assert diagnostic["ok"] is True
    assert diagnostic["theme"] == "sombre"
    assert diagnostic["largeur"] == 360
    assert diagnostic["hauteur_totale"] > 0
    assert "images" not in diagnostic
    assert "images_jointes" not in diagnostic


def test_diagnostic_bloque_le_reseau_et_signale_les_defauts(diagnostic) -> None:
    assert diagnostic["ressources_externes_bloquees"] >= 1
    assert diagnostic["debordement_horizontal"] is True
    assert diagnostic["erreurs_js"]
    assert any("externe" in a for a in diagnostic["avertissements"])
    assert any("Erreur(s) JavaScript" in a for a in diagnostic["avertissements"])
    assert any("Journal console" in a for a in diagnostic["avertissements"])


def test_resultat_texte_seul_sans_image() -> None:
    """Aucune image dans le résultat : la requête ne peut plus être refusée.

    Constat du 22/12 : une image jointe à ``render_artefact`` faisait refuser
    la requête entière par un fournisseur dont le modèle est texte (HTTP 400
    ``does not accept image input`` / ``unsupported_input_modality``) et le run
    restait bloqué. Le diagnostic est donc du texte, et l'affichage de
    l'application ne dépend plus de lui.
    """
    from app.core.config import Settings

    assert "agent_vision" not in Settings.model_fields

    sortie = executer_render_artefact({"html": "<p>Sans image</p>", "largeur": 360})
    assert sortie["ok"] is True
    assert "vision_activee" not in sortie
    assert "images_jointes" not in sortie
    assert "aucune image" in sortie["message"].lower()

    outil = build_render_artefact_tool()
    assert outil.multimodal is False
    contenu = to_langchain_tool(outil).invoke(
        {"html": "<p>Sans image</p>", "largeur": 360}
    )
    # Contenu texte seul (une chaîne JSON), jamais une liste de blocs d'image.
    assert isinstance(contenu, str)
    assert "image_url" not in contenu
    assert "base64" not in contenu
    assert json.loads(contenu)["ok"] is True


def test_correction_ciblee_remplace_un_bloc_du_code_retenu(monkeypatch) -> None:
    """`corriger_artefact` remplace un texte exact, sans régénérer le code.

    Le résultat porte le code complet corrigé : l'interface réécrit le bloc de
    cet `artefact_id` en place. Les autres blocs et les autres champs ne
    bougent pas.
    """
    from app.documents import registre_artefacts
    from app.tools.artefact import (
        executer_corriger_artefact,
        executer_render_artefact,
    )

    registre_artefacts.reinitialiser()
    monkeypatch.setattr(
        "app.documents.artefact_visuel.diagnostiquer_artefact",
        lambda **_kwargs: type(
            "R",
            (),
            {
                "largeur": 360,
                "theme": "clair",
                "hauteur_totale": 500,
                "largeur_contenu": 340,
                "debordement_horizontal": False,
                "ressources_bloquees": 0,
                "erreurs_js": (),
                "erreurs_console": (),
            },
        )(),
    )
    executer_render_artefact(
        {
            "artefact_id": "simulateur",
            "css": ".carte { color: red; }",
            "html": '<p id="total">100</p><p id="note">brouillon</p>',
        }
    )
    sortie = executer_corriger_artefact(
        {
            "artefact_id": "simulateur",
            "champ": "html",
            "remplacement": '<p id="note">brouillon</p>',
            "nouveau": '<p id="note">validé</p>',
        }
    )
    assert sortie["ok"] is True
    assert sortie["artefact_id"] == "simulateur"
    assert sortie["champ"] == "html"
    assert sortie["code"]["html"] == '<p id="total">100</p><p id="note">validé</p>'
    assert sortie["code"]["css"] == ".carte { color: red; }"
    assert registre_artefacts.code_de("simulateur").html == sortie["code"]["html"]


def test_correction_inconnue_ou_texte_absent_donne_un_message_clair(monkeypatch) -> None:
    from app.core.errors import GenerationError
    from app.documents import registre_artefacts
    from app.tools.artefact import executer_corriger_artefact

    registre_artefacts.reinitialiser()
    with pytest.raises(GenerationError) as inconnu:
        executer_corriger_artefact(
            {"artefact_id": "absent", "remplacement": "a", "nouveau": "b"}
        )
    assert "render_artefact" in str(inconnu.value)

    registre_artefacts.enregistrer(
        "carte",
        registre_artefacts.CodeArtefact(css="", html="<p>a</p>"),
    )
    with pytest.raises(GenerationError) as absent:
        executer_corriger_artefact(
            {"artefact_id": "carte", "remplacement": "<z>introuvable</z>", "nouveau": "x"}
        )
    assert "non trouvé" in str(absent.value)


def test_correction_et_rendu_produisent_deux_blocs_distincts(monkeypatch) -> None:
    """Deux applications du même run gardent deux identifiants distincts."""
    from app.documents import registre_artefacts
    from app.tools.artefact import executer_corriger_artefact

    registre_artefacts.reinitialiser()
    registre_artefacts.enregistrer(
        "a", registre_artefacts.CodeArtefact(html="<p>A</p>")
    )
    registre_artefacts.enregistrer(
        "b", registre_artefacts.CodeArtefact(html="<p>B</p>")
    )
    monkeypatch.setattr(
        "app.documents.artefact_visuel.diagnostiquer_artefact",
        lambda **_kwargs: type(
            "R",
            (),
            {
                "largeur": 360,
                "theme": "clair",
                "hauteur_totale": 100,
                "largeur_contenu": 100,
                "debordement_horizontal": False,
                "ressources_bloquees": 0,
                "erreurs_js": (),
                "erreurs_console": (),
            },
        )(),
    )
    executer_corriger_artefact(
        {"artefact_id": "a", "remplacement": "<p>A</p>", "nouveau": "<p>A2</p>"}
    )
    assert registre_artefacts.code_de("a").html == "<p>A2</p>"
    assert registre_artefacts.code_de("b").html == "<p>B</p>"


def test_les_agents_ui_recoivent_aussi_l_outil_de_correction() -> None:
    from app.agents.outillage import tools_artefact_pour

    definition = next(d for d in AGENT_DEFINITIONS if d.agent_id == "agent_rh")
    noms = {outil.name for outil in tools_artefact_pour(definition)}
    assert noms == {"render_artefact", "corriger_artefact"}


def test_diagnostic_sans_navigateur_remonte_une_erreur_lisible(monkeypatch) -> None:
    import app.documents.artefact_visuel as module

    def echouer(*_args, **_kwargs):
        raise RuntimeError("C:\\Users\\Asus\\chrome introuvable")

    monkeypatch.setattr(module, "rendre_avec_navigateur_partage", echouer)
    from app.core.errors import GenerationError

    with pytest.raises(GenerationError) as erreur:
        module.diagnostiquer_artefact(html="<p>x</p>")
    assert "C:\\Users" not in str(erreur.value)


def test_diagnostic_refuse_un_html_vide() -> None:
    from app.core.errors import GenerationError
    from app.documents.artefact_visuel import diagnostiquer_artefact

    with pytest.raises(GenerationError):
        diagnostiquer_artefact(html="   ")


def test_diagnostic_dataclass_champs_attendus() -> None:
    champs = set(DiagnosticArtefact.__dataclass_fields__)
    assert champs == {
        "largeur",
        "theme",
        "hauteur_totale",
        "largeur_contenu",
        "debordement_horizontal",
        "ressources_bloquees",
        "erreurs_js",
        "erreurs_console",
    }
