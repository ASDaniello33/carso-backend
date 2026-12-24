"""Tools de ``agent_assistant_formateur`` (clinrules 04, refactor outils).

Lieu unique du périmètre outils de l'assistant formateur. Matrice d'accès
(validée) :

- **Read/Write**—``Beneficiaire`` (création/modification sous HITL),
  ``Document`` rattaché à une mission (génération sous HITL) ;
- **Lecture seule**—``Equipe`` d'une mission (via affectations),
  ``Mission``, ``Lot`` d'une mission (via offre), l'**appel source** de la
  mission et ses documents (décision 18/11). Les **offres** ne sont pas du
  périmètre d'un formateur : elles restent réservées aux administrateurs et
  collaborateurs.

Aperçu d'import Excel—aucune écriture bénéficiaire—l'aperçu distingue
lignes valides, incomplètes et ignorées ; l'import définitif est un tool
séparé soumis à HITL.
"""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.toolkit import AgentTools, OperationSpec, serialiser_entite
from app.application.services import (
    AppelService,
    DocumentService,
    ImportBeneficiairesService,
    MissionService,
)
from app.core.errors import NotFoundError
from app.domain.organization import Organisation

AGENT_ID = "agent_assistant_formateur"
TASK_TYPE = "preparer_documents_mission"

NOMS_TOOLS: tuple[str, ...] = (
    # Base de connaissance : consulter une méthode, un cadre de référence,
    # une expertise déjà écrite — à la demande, jamais injectée d'office.
    "search_knowledge_base",
    "rechercher_lieu",
    "calculer_itineraire",
    "inspect_beneficiaires_xlsx",
    "preview_import_beneficiaires",
    "import_beneficiaires",
    "list_documents",
    # --- documents : lire, comprendre, écrire, vérifier ---------------------
    # « Tous les outils de manipulation de documents » (demande 04/10) : la
    # lecture (fiche, structure, plage, tableau XLSX, référence de style),
    # l'écriture (generer_document_professionnel quand aucun modèle ne
    # s'applique, generer_document_professionnel pour un document LIBRE, generer_document)
    # puis le contrôle (valider_document, render_document, corriger_document).
    # Les capacités ``document_read`` et ``document_propose`` du contrat couvrent
    # exactement ce périmètre. Un modèle de l'organisation se copie d'abord
    # (``copier_modele_document``, ancre mission/session comprise) : le moteur
    # refuse la génération libre dès qu'une copie ou un modèle s'applique.
    "lire_document",
    "get_document_structure",
    "read_document_range",
    "chercher_dans_document",
    "lire_element_document",
    # Une fiche ou une liste photographiée se lit dans l'image.
    "lire_image",
    # Vérification visuelle d'un artefact interactif : rendu Chromium hors ligne.
    "render_artefact",
    "corriger_artefact",
    # Renommage et suppression d'un document existant : contenu jamais
    # régénéré ; la suppression passe par une validation humaine.
        "renommer_document",
    "supprimer_document",
    "importer_tableau_xlsx",
    # Traitement documentaire en série dans SON espace de travail (INC-116) :
    # le tool est construit par ``tools_scripts_pour``.
    "run_python_script",
    "analyze_document_reference",
    "generer_document",
    "generer_document_professionnel",
    # Images (INC-135) : une figure réelle en base64, sinon un SVG rasterisé ;
    # affichées et téléchargeables par ``afficher_image``.
    "generer_affiche",
    "verifier_image_svg",
    # Chaîne « copier le modèle puis l'éditer » (INC-129) : un organisme impose
    # souvent sa fiche technique, sa liste de présence ou son rapport. La copie
    # s'ancre sur la mission ou la session ouverte.
    "lister_modeles_documents",
    "obtenir_structure",
    "copier_modele_document",
    "remplacer_element_model",
    "remplir_modele",
    "valider_document",
    "render_document",

    # Retour arrière d'un lot qui a abîmé la copie : le dernier état sain
    # redevient le document de travail, sans écraser l'historique.
    "revenir_version_document",
    "corriger_document",
    "modifier_section_document",
    "get_mission",
    # La session vers la mission (et son organisation) : sans elle, un
    # ``session_id`` ne menait à aucune organisation, donc à aucun modèle — la
    # recherche de gabarit tournait en boucle (constat 16/11).
    "get_session",
    "list_mission_sessions",
    "list_session_beneficiaires",
    "search_beneficiaires",
    # L'appel source d'une mission affectée et ses documents : le cahier des
    # charges que le formateur lit pour préparer sa session. L'offre, elle,
    # reste une lecture d'équipe interne (décision 18/11).
    "get_mission_appel",
    "get_mission_lots",
    "list_mission_equipe",
    "langsearch_web_search",
    # Lecture d'une page trouvée (``app.tools.web``) : un modèle de document ou
    # une référence externe se lit, borné, au lieu d'être reconstitué de mémoire.
    "read_urls",
    # Recherche de vidéos (``app.tools.recherche_video``) : même surface de
    # recherche externe que les autres agents (capacité ``web_search``).
    "rechercher_video",
)


class DocumentIdInput(BaseModel):
    document_id: UUID


class PreviewImportInput(BaseModel):
    document_id: UUID
    sheet: str | None = None
    max_lignes: int = Field(default=50, ge=1, le=200)
    session_id: UUID | None = None


class ImportBeneficiairesInput(BaseModel):
    """Import définitif (HITL) : uniquement les lignes valides de l'aperçu.

    ``session_id`` est optionnel : sans lui, l'import enrichit seulement le
    référentiel des bénéficiaires. Avec lui, les personnes sont aussi inscrites
    à la session — c'est l'usage courant depuis la page Session.
    """

    document_id: UUID
    sheet: str | None = None
    max_lignes: int = Field(default=200, ge=1, le=500)
    session_id: UUID | None = None


#: Ancres documentaires que cet agent a le droit de lire, alignées sur
#: ``DocumentService._LISTERS``. La mission et sa session sont les deux faces du
#: même dossier (une pièce déposée sur l'une appartient à l'autre) ; l'**appel
#: source** de la mission porte le cahier des charges (décision 18/11). C'est
#: tout ce que la matrice d'accès valide pour l'assistant formateur : il ne lit
#: ni les pièces d'une organisation ni celles d'une offre.
_ANCRES_DOCUMENTS: dict[str, str] = {
    "mission": "mission_id",
    "session": "session_id",
    "appel": "appel_id",
}


class DocumentsAncreInput(BaseModel):
    """Documents rattachés à un objet métier, une ancre à la fois.

    ``ancre`` doit rester aligné sur ``_ANCRES_DOCUMENTS`` : le vocabulaire est
    fermé pour que le modèle ne puisse pas demander une ancre hors matrice.
    """

    ancre: Literal["mission", "session", "appel"]
    entity_id: UUID


class MissionIdInput(BaseModel):
    mission_id: UUID


class SessionIdInput(BaseModel):
    session_id: UUID


class BeneficiaireSearchInput(BaseModel):
    recherche: str | None = Field(default=None, max_length=255)
    limite: int = Field(default=20, ge=1, le=100)


_CHAMPS_MISSION = ("id", "reference", "titre", "statut", "lieu", "date_debut", "date_fin")
_CHAMPS_SESSION = ("id", "mission_id", "date_debut", "date_fin", "lieu", "theme", "statut")
_CHAMPS_BENEFICIAIRE = ("id", "nom", "prenom", "organisation_origine", "identifiant_externe")


def _inspect_xlsx(session: Session, payload: dict[str, Any]) -> dict[str, Any]:
    return ImportBeneficiairesService(session, actor_id=AGENT_ID).inspecter(
        UUID(str(payload["document_id"]))
    )


def _preview_import(session: Session, payload: dict[str, Any]) -> dict[str, Any]:
    """Aperçu uniquement : aucune écriture bénéficiaire.

    Délègue au service partagé — l'agent et la page Session appliquent donc
    exactement la même règle de classement des lignes.
    """
    entree = PreviewImportInput.model_validate(payload)
    apercu = ImportBeneficiairesService(session, actor_id=AGENT_ID).preparer(
        entree.document_id,
        sheet=entree.sheet,
        max_lignes=entree.max_lignes,
        session_id=entree.session_id,
    )
    return {
        **apercu.en_donnees(),
        "requires_approval": True,
        "message": "Aperçu seulement. Aucun bénéficiaire n'a été créé.",
    }


def _import_beneficiaires(session: Session, payload: dict[str, Any]) -> dict[str, Any]:
    """Import définitif des lignes **valides** (HITL) : nom + prénom requis.

    Délègue au même service que la route REST ; aucune déduplication
    silencieuse (règle clinrules 04) — les doublons sont signalés, pas fusionnés.
    """
    entree = ImportBeneficiairesInput.model_validate(payload)
    resultat = ImportBeneficiairesService(session, actor_id=AGENT_ID).importer(
        entree.document_id,
        session_id=entree.session_id,
        sheet=entree.sheet,
        max_lignes=entree.max_lignes,
    )
    return {
        **resultat.en_donnees(),
        "requires_approval": True,
        "message": (
            "Import exécuté sous votre approbation. Les doublons sont signalés, "
            "jamais fusionnés."
        ),
    }


def _list_documents(session: Session, payload: dict[str, Any]) -> dict[str, Any]:
    """Documents d'une mission ou d'une session (lecture seule).

    L'ancre vivante d'un import est la **session** : le classeur de bénéficiaires
    se dépose depuis la page Session, et le prompt ne porte que ce ``session_id``.
    Sans cette lecture, l'agent n'avait aucun moyen de retrouver le classeur et
    recyclait l'identifiant de session comme ``document_id``. Les métadonnées
    suffisent à choisir le bon document (type ``liste_beneficiaires``) ; le
    contenu se lit ensuite avec ``lire_document``, sous permission.
    """
    entree = DocumentsAncreInput.model_validate(payload)
    documents = DocumentService(session, actor_id=AGENT_ID).lister_pour(
        _ANCRES_DOCUMENTS[entree.ancre], entree.entity_id
    )
    return {
        "documents": [
            {
                "document_id": str(doc.id),
                "nom": doc.nom,
                "type_document": doc.type_document,
                "version": doc.version,
                "statut": doc.statut,
            }
            for doc in documents
        ]
    }


def _get_mission(session: Session, payload: dict[str, Any]) -> dict[str, Any]:
    mission = MissionService(session).obtenir(UUID(str(payload["mission_id"])))
    return serialiser_entite(mission, *_CHAMPS_MISSION)


def _get_session(session: Session, payload: dict[str, Any]) -> dict[str, Any]:
    """Fiche session, **avec sa mission et l'organisation cliente** (lecture).

    Même périmètre que ``list_mission_sessions`` : lire une session et la
    mission à laquelle elle appartient. L'ajout comble un trou dans la chaîne
    d'identifiants — un ``session_id`` ne donnait accès ni au ``mission_id`` ni à
    l'organisation, alors que copier un modèle ou lister les modèles de
    l'organisation exige l'un ou l'autre. L'agent bouclait sans pouvoir agir.

    La règle d'appartenance est celle du moteur documentaire : session →
    mission → organisation (``moteur_documentaire_service._sujet``), jamais une
    autre.
    """
    from app.domain.execution import SessionFormation

    identifiant = SessionIdInput.model_validate(payload).session_id
    cible = session.get(SessionFormation, identifiant)
    if cible is None:
        raise NotFoundError(f"Session {identifiant} introuvable")

    mission = cible.mission
    organisation = (
        session.get(Organisation, mission.organisation_id) if mission is not None else None
    )
    return {
        **serialiser_entite(cible, *_CHAMPS_SESSION),
        "mission": (
            None
            if mission is None
            else {
                "id": str(mission.id),
                "reference": mission.reference,
                "titre": mission.titre,
                "statut": mission.statut,
            }
        ),
        "organisation": (
            None
            if organisation is None
            else {"id": str(organisation.id), "nom": organisation.nom}
        ),
    }


def _list_mission_sessions(session: Session, payload: dict[str, Any]) -> dict[str, Any]:
    from app.domain.execution import SessionFormation

    sessions = list(
        session.scalars(
            select(SessionFormation)
            .where(SessionFormation.mission_id == UUID(str(payload["mission_id"])))
            .order_by(SessionFormation.date_debut)
        )
    )
    return {"sessions": [serialiser_entite(s, *_CHAMPS_SESSION) for s in sessions]}


def _list_session_beneficiaires(session: Session, payload: dict[str, Any]) -> dict[str, Any]:
    """Bénéficiaires d'une session et leurs pointages **datés** (règle 24/09).

    La présence n'est plus une valeur unique par personne : une session de cinq
    jours se pointe cinq fois. L'outil rend donc la liste des pointages
    (``date``, ``presence``, heures), pas un statut — un agent qui voudrait
    résumer devrait choisir une date, et ce choix lui appartient.
    """
    from app.domain.execution import Beneficiaire, Participation, Presence

    session_id = UUID(str(payload["session_id"]))
    lignes = session.execute(
        select(Participation, Beneficiaire)
        .join(Beneficiaire, Participation.beneficiaire_id == Beneficiaire.id)
        .where(Participation.session_id == session_id)
    ).all()
    pointages = session.scalars(
        select(Presence)
        .join(Participation, Presence.participation_id == Participation.id)
        .where(Participation.session_id == session_id)
        .order_by(Presence.date)
    )
    par_participation: dict[Any, list[dict[str, Any]]] = {}
    for presence in pointages:
        par_participation.setdefault(presence.participation_id, []).append(
            {
                "date": presence.date.isoformat(),
                "presence": presence.presence,
                "heure_arrivee": (
                    presence.heure_arrivee.isoformat() if presence.heure_arrivee else None
                ),
                "heure_depart": (
                    presence.heure_depart.isoformat() if presence.heure_depart else None
                ),
            }
        )
    return {
        "beneficiaires": [
            {
                **serialiser_entite(b, *_CHAMPS_BENEFICIAIRE),
                "pointages": par_participation.get(p.id, []),
            }
            for p, b in lignes
        ]
    }


def _search_beneficiaires(session: Session, payload: dict[str, Any]) -> dict[str, Any]:
    from app.domain.execution import Beneficiaire

    filtres = BeneficiaireSearchInput.model_validate(payload)
    stmt = select(Beneficiaire).order_by(Beneficiaire.nom, Beneficiaire.prenom)
    if filtres.recherche:
        motif = f"%{filtres.recherche.strip()}%"
        stmt = stmt.where(Beneficiaire.nom.ilike(motif) | Beneficiaire.prenom.ilike(motif))
    beneficiaires = list(session.scalars(stmt.limit(filtres.limite)))
    return {
        "beneficiaires": [
            serialiser_entite(b, *_CHAMPS_BENEFICIAIRE) for b in beneficiaires
        ]
    }


def _get_mission_appel(session: Session, payload: dict[str, Any]) -> dict[str, Any]:
    """L'**appel source** d'une mission affectée et ses documents (lecture seule).

    Chemin mission → lot (``missions.lot_id``, ou celui de son offre) → appel.
    Le formateur lit ainsi le cahier des charges sur lequel il intervient, et
    retrouve ses pièces sans les deviner. L'offre commerciale n'est pas rendue :
    elle reste réservée aux administrateurs et collaborateurs (18/11).

    Une mission sans appel (prestation directe) répond ``appel: null`` : rien
    n'est inventé.
    """
    from app.domain.organization import Lot

    mission = MissionService(session).obtenir(UUID(str(payload["mission_id"])))
    lot_id = mission.lot_id or (mission.offres[0].lot_id if mission.offres else None)
    lot = session.get(Lot, lot_id) if lot_id is not None else None
    if lot is None or lot.appel_id is None:
        return {
            "appel": None,
            "documents": [],
            "message": "Mission sans appel source (prestation directe).",
        }

    appel = AppelService(session).obtenir(lot.appel_id)
    documents = DocumentService(session, actor_id=AGENT_ID).lister_pour(
        "appel_id", appel.id
    )
    return {
        "appel": {
            **serialiser_entite(
                appel,
                "id",
                "organisation_id",
                "type",
                "reference",
                "titre",
                "statut",
                "date_reception",
                "date_limite",
            ),
            "description": appel.description,
        },
        "documents": [
            {
                "document_id": str(doc.id),
                "nom": doc.nom,
                "type_document": doc.type_document,
                "version": doc.version,
                "statut": doc.statut,
            }
            for doc in documents
        ],
    }


def _get_mission_lots(session: Session, payload: dict[str, Any]) -> dict[str, Any]:
    """Lot(s) de la mission via ses offres (lecture seule)."""
    from app.domain.organization import Lot

    mission = MissionService(session).obtenir(UUID(str(payload["mission_id"])))
    lot_ids = [offre.lot_id for offre in mission.offres]
    if not lot_ids:
        return {"lots": [], "message": "Mission sans offre : aucun lot rattaché."}
    lots = session.scalars(select(Lot).where(Lot.id.in_(lot_ids))).all()
    return {
        "lots": [
            {"id": str(lot.id), "numero": lot.numero, "titre": lot.titre, "zone": lot.zone}
            for lot in lots
        ]
    }


def _list_mission_equipe(session: Session, payload: dict[str, Any]) -> dict[str, Any]:
    """Équipe d'une mission (via affectations, lecture seule)."""
    from app.domain.execution import AffectationEquipe, Equipe

    lignes = session.execute(
        select(AffectationEquipe, Equipe)
        .join(Equipe, AffectationEquipe.equipe_id == Equipe.id)
        .where(AffectationEquipe.mission_id == UUID(str(payload["mission_id"])))
    ).all()
    return {
        "equipe": [
            {
                "affectation_id": str(a.id),
                "equipe_id": str(e.id),
                "nom": e.nom,
                "prenom": e.prenom,
                "role_dans_mission": a.role_dans_mission,
                "statut": a.statut,
            }
            for a, e in lignes
        ]
    }


def construire_tools_assistant_formateur(
    definition: Any,
    session_factory: Any,
    *,
    extra_tools: tuple[Any, ...] = (),
) -> tuple[Any, ...]:
    """Tools de l'assistant formateur : bénéficiaires + documents + lectures mission."""
    from app.agents.outillage import tools_documents_pour, tools_scripts_pour

    kit = AgentTools(definition, session_factory=session_factory)
    kit.enregistrer(OperationSpec(
        name="inspect_beneficiaires_xlsx",
        description="Structure d'un classeur bénéficiaires.",
        input_schema=DocumentIdInput,
        run=_inspect_xlsx,
    ))
    kit.enregistrer(OperationSpec(
        name="preview_import_beneficiaires",
        description="Aperçu d'import (aucune écriture).",
        input_schema=PreviewImportInput,
        run=_preview_import,
    ))
    kit.enregistrer(OperationSpec(
        name="import_beneficiaires",
        description=(
            "Import définitif des lignes valides (nom+prénom requis) sous "
            "approbation humaine. Doublons signalés, jamais fusionnés."
        ),
        input_schema=ImportBeneficiairesInput,
        mutation=True,
        run=_import_beneficiaires,
    ))
    kit.enregistrer(OperationSpec(
        name="list_documents",
        description=(
            "Documents rattachés à une mission, à sa session ou à son appel "
            "source, métadonnées seules : sert à retrouver l'identifiant d'un "
            "classeur déposé ou du cahier des charges, sans le deviner."
        ),
        input_schema=DocumentsAncreInput,
        run=_list_documents,
    ))
    kit.enregistrer(OperationSpec(
        name="get_mission",
        description="Fiche mission (dates, lieu, statut).",
        input_schema=MissionIdInput,
        run=_get_mission,
    ))
    kit.enregistrer(OperationSpec(
        name="get_session",
        description=(
            "Fiche session avec sa mission (id, référence) et l'organisation "
            "cliente (id, nom) : le chemin session → mission → organisation."
        ),
        input_schema=SessionIdInput,
        run=_get_session,
    ))
    kit.enregistrer(OperationSpec(
        name="list_mission_sessions",
        description="Sessions de la mission.",
        input_schema=MissionIdInput,
        run=_list_mission_sessions,
    ))
    kit.enregistrer(OperationSpec(
        name="list_session_beneficiaires",
        description="Bénéficiaires inscrits à une session (+ présence).",
        input_schema=SessionIdInput,
        run=_list_session_beneficiaires,
    ))
    kit.enregistrer(OperationSpec(
        name="search_beneficiaires",
        description="Bénéficiaires par nom/prénom (données minimisées).",
        input_schema=BeneficiaireSearchInput,
        run=_search_beneficiaires,
    ))
    kit.enregistrer(OperationSpec(
        name="get_mission_appel",
        description=(
            "Appel source de la mission (cahier des charges) et ses documents "
            "(lecture). À utiliser pour lire l'appel avant de préparer une "
            "session ; les offres ne sont pas accessibles au formateur."
        ),
        input_schema=MissionIdInput,
        run=_get_mission_appel,
    ))
    kit.enregistrer(OperationSpec(
        name="get_mission_lots",
        description="Lot(s) de la mission via son offre (lecture).",
        input_schema=MissionIdInput,
        run=_get_mission_lots,
    ))
    kit.enregistrer(OperationSpec(
        name="list_mission_equipe",
        description="Équipe affectée à la mission (lecture).",
        input_schema=MissionIdInput,
        run=_list_mission_equipe,
    ))

    from app.tools.recherche_video import attacher_recherche_video
    from app.tools.web import attacher_outils_web

    extras = (
        tuple(extra_tools)
        + tools_documents_pour(definition, session_factory)
        # Une seule source pour le script ancré : ``deep_tools`` ne doit pas
        # l'ajouter en plus, sinon le montage refuse un tool fourni deux fois
        # (422 « Tool fourni deux fois »), et la version sans session perdait
        # le mode ancré.
        + tools_scripts_pour(definition, session_factory=session_factory)
    )
    from app.agents.tools.agent_lieux_tools import construire_tools_lieux
    from app.agents.tools.connaissances import outils_connaissance_pour

    return attacher_recherche_video(
        definition,
        attacher_outils_web(
            definition,
            tuple(kit.construire())
            + extras
            + construire_tools_lieux(definition, session_factory)
            + outils_connaissance_pour(definition, session_factory),
        ),
    )


__all__ = [
    "AGENT_ID",
    "NOMS_TOOLS",
    "TASK_TYPE",
    "construire_tools_assistant_formateur",
]
