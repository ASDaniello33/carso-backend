"""Bout en bout **réel** : un agent produit une affiche avec ``generer_affiche``.

Ce fichier est **opt-in** (``RUN_AGENT_TESTS=1``) : il appelle le modèle réellement
configuré (``AGENT_PROVIDER`` / ``AGENT_MODEL`` / ``AGENT_API_KEY``), donc il est
lent, non déterministe et hors de la suite par défaut. Les autres tests d'agents
rejouent un modèle scripté (``tests/agent_fixtures.py``), ce qui vérifie le
harnais mais **pas** qu'un vrai modèle sait se servir de l'outil.

Ce que ce test verrouille :

1. le graphe est le **vrai** agent (``build_agent_personnel`` : prompt, skills,
   allow-list et middlewares de production) ;
2. le modèle choisit réellement ``generer_affiche``, avec un ``width`` explicite ;
3. le tool s'exécute pour de vrai : un PNG est déposé en base (statut
   ``proposed``) et le fichier sur le stockage est une image valide aux
   dimensions demandées ;
4. une **vraie photo du stockage** entre dans l'affiche par référence
   (``data-image`` + ``images``) et se retrouve réellement dans les pixels du
   PNG déposé — pas seulement dans les arguments de l'appel ;
5. l'agent enchaîne sur ``afficher_image`` pour que l'utilisateur voie le
   résultat — un fichier déposé mais jamais affiché ne sert à rien.

Usage :

    RUN_AGENT_TESTS=1 ./.venv/Scripts/python.exe -m pytest tests/test_agent_live_affiche.py -q
"""

from __future__ import annotations

import io
import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from PIL import Image as PILImage
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.agents.agent_personnel import build_agent_personnel
from app.agents.contexte import (
    UserContext,
    poser_contexte_utilisateur,
    retablir_contexte_utilisateur,
)
from app.agents.harness import AgentRuntimeConfig
from app.agents.providers import build_chat_model, is_agent_configured
from app.application.dto import DocumentUploadInput
from app.application.perimetre import (
    poser_perimetre,
    pour_utilisateur,
    retablir_perimetre,
)
from app.application.services import DocumentService
from app.core.config import get_settings
from app.domain.document import Document
from app.domain.enums import RoleUtilisateur, StatutUtilisateur
from app.domain.identity import Utilisateur

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_AGENT_TESTS") != "1",
    reason="appel réel au modèle : lancer avec RUN_AGENT_TESTS=1",
)

#: Couleur de la photo déposée : une teinte qu'aucune palette de thème
#: n'emploie, donc une preuve visuelle que l'image a bien été embarquée.
COULEUR_PHOTO = (214, 0, 128)


def _consigne(document_id: UUID) -> str:
    """Consigne concrète : largeur imposée, photo désignée par référence.

    Le ``document_id`` est donné à l'agent comme le ferait un utilisateur qui
    joint un document ; l'outil doit le résoudre et l'embarquer, jamais
    attendre un base64.
    """
    return (
        "Crée une affiche avec l'outil `generer_affiche` (rendu HTML+CSS, pas un "
        "SVG seul). Paramètres : width=1080, et **omets height** pour une hauteur "
        "automatique. Contenu : un bandeau sombre, le titre « Atelier CARSO », le "
        "sous-titre « Toliara, novembre 2026 », une grille de trois chiffres "
        "(5 jours, 24 participants, 3 formateurs), et la photo de l'atelier déjà "
        f"déposée (document_id={document_id}, nom « photo-atelier.png ») : "
        "affiche-la en grand (au moins 320 px de large), sans filtre, sans "
        'transparence et sans calque par-dessus. Écris `<img data-image="photo">` '
        "à l'endroit voulu et passe "
        f"`images: [{{\"id\": \"photo\", \"document_id\": \"{document_id}\"}}]`. "
        "N'écris jamais de base64 ni d'URL : le serveur embarque l'image. Écris "
        "tout le CSS dans <style>, sans JavaScript. Dès que l'outil répond, "
        "appelle `afficher_image` avec son `document_id`, puis dis en une phrase "
        "ce qui a été produit. N'appelle aucun outil de recherche : la demande "
        "suffit."
    )


@pytest.fixture
def storage_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Racine documentaire temporaire : le vrai stockage disque, pas un mock."""
    racine = tmp_path / "carso"
    monkeypatch.setenv("STORAGE_ROOT", str(racine))
    get_settings.cache_clear()
    yield racine
    get_settings.cache_clear()


def _outils_appeles(messages: list[Any]) -> list[str]:
    return [
        appel.get("name", "")
        for message in messages
        for appel in (getattr(message, "tool_calls", None) or [])
    ]


def _deposer_photo(service: DocumentService) -> UUID:
    """Photo réelle du stockage, d'une couleur mesurable dans le PNG rendu."""
    tampon = io.BytesIO()
    PILImage.new("RGB", (320, 200), COULEUR_PHOTO).save(tampon, format="PNG")
    document = service.enregistrer_document(
        DocumentUploadInput(
            type_document="autre",
            nom="photo-atelier.png",
            stream=io.BytesIO(tampon.getvalue()),
            created_by="test-e2e",
        )
    )
    return UUID(str(document.id))


def test_un_agent_reel_produit_une_affiche(
    api_session_factory: sessionmaker[Session],
    storage_root: Path,
) -> None:
    assert storage_root  # la racine est bien redirigée vers tmp_path
    reglages = get_settings()
    if not is_agent_configured(reglages):
        pytest.skip("aucun modèle configuré (AGENT_PROVIDER / AGENT_API_KEY)")

    with api_session_factory() as session:
        agent = build_agent_personnel(
            session, session_factory=api_session_factory
        )
        graphe = agent.build_agent(
            runtime=AgentRuntimeConfig(model=build_chat_model(reglages))
        )

    # Un compte réel : un document sans ancre est rangé dans SON dossier, et
    # sans propriétaire le service refuse le dépôt (règle ADR 0013). C'est la
    # voie de production : contexte + périmètre posés pour le run.
    with api_session_factory() as session:
        compte = Utilisateur(
            email="e2e-affiche@carso.mg",
            nom="E2E",
            prenom="Affiche",
            password_hash="x",
            role=RoleUtilisateur.ADMINISTRATEUR.value,
            statut=StatutUtilisateur.ACTIF.value,
        )
        session.add(compte)
        session.commit()
        perimetre = pour_utilisateur(session, compte)
        contexte_utilisateur = UserContext(
            utilisateur_id=str(compte.id),
            role=compte.role,
            est_interne=True,
            perimetre=perimetre,
        )

    # La photo est un vrai document du stockage, déposé sous le compte du run :
    # l'agent la désigne par son `document_id`, jamais par un base64.
    with api_session_factory() as session:
        service = DocumentService(
            session, actor_id=str(compte.id), perimetre=perimetre
        )
        photo = _deposer_photo(service)
        # L'agent travaille dans une AUTRE session : sans validation, la photo
        # reste invisible pour lui (et le test mesurerait le test, pas l'outil).
        session.commit()

    jeton_contexte = poser_contexte_utilisateur(contexte_utilisateur)
    jeton_perimetre = poser_perimetre(perimetre)
    try:
        resultat = graphe.invoke(
            {"messages": [{"role": "user", "content": _consigne(photo)}]},
            config={
                "configurable": {"thread_id": "e2e-affiche"},
                "recursion_limit": 24,
            },
            context=contexte_utilisateur,
        )
    finally:
        retablir_contexte_utilisateur(jeton_contexte)
        retablir_perimetre(jeton_perimetre)

    messages = resultat.get("messages") or []
    appeles = _outils_appeles(messages)
    assert "generer_affiche" in appeles, (
        "le modèle n'a pas appelé generer_affiche ; outils appelés : "
        f"{appeles}\nDernier message : {messages[-1].content if messages else ''}"
    )

    # L'outil a réellement déposé un document : on le relit par le service,
    # comme le ferait l'interface (jamais en devinant un identifiant).
    with api_session_factory() as session:
        documents = [
            document
            for document in session.scalars(select(Document)).all()
            if (document.mime_type or "").startswith("image/")
            and UUID(str(document.id)) != photo
        ]
    assert documents, (
        "generer_affiche a été appelé mais aucun document image n'a été déposé ; "
        f"sorties d'outils : {[getattr(m, 'content', '')[:200] for m in messages]}"
    )

    document = documents[-1]
    assert document.statut == "proposed"  # proposition, jamais officielle

    with api_session_factory() as session:
        service = DocumentService(session, actor_id="test-e2e")
        _nom, chemin = service.telecharger(UUID(str(document.id)))
    octets = Path(chemin).read_bytes()
    with PILImage.open(io.BytesIO(octets)) as image:
        assert image.format == "PNG"
        # Largeur imposée par la consigne : le paramètre traverse le modèle,
        # le schéma et le moteur sans être perdu.
        assert image.width == 1080, image.size
        assert image.height > 200, "hauteur automatique attendue (contenu)"
        donnees = image.convert("RGB").tobytes()

    # La photo du stockage doit être RÉELLEMENT dans l'image : un appel correct
    # qui laisserait un cadre vide est exactement le défaut à empêcher.
    proches = sum(
        1
        for i in range(0, len(donnees), 3)
        if all(abs(donnees[i + c] - COULEUR_PHOTO[c]) <= 12 for c in range(3))
    )
    assert proches > 8_000, (
        "la photo du stockage n'apparaît pas dans le PNG déposé : "
        f"{proches} pixels proches de {COULEUR_PHOTO} ; outils : {appeles}"
    )

    # L'agent montre son affiche : c'est la dernière étape du parcours.
    assert "afficher_image" in appeles, (
        "l'affiche est déposée mais l'agent n'a pas appelé afficher_image ; "
        f"outils appelés : {appeles}"
    )
