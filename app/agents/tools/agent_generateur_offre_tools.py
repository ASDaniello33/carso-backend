"""Tools de ``agent_generateur_offre`` (clinrules 02, refactor outils).

Lieu unique du périmètre outils du générateur—**agent unique de la chaîne
de l'appel**—réception (appel à proposition ou manifestation d'intérêt),
analyse documentaire, extraction des lots, sélection, offres par type,
documents. L'ancien agent analyseur d'appel à proposition a été supprimé :
ses outils de lecture et d'extraction vivent désormais ici (aucun doublon,
``list_appel_a_proposition_documents`` étant fusionné dans ``list_appel_documents``).

Matrice d'accès (validée) :

- **Read/Write (écritures sous HITL)**—``Document``, ``Appel``,
  ``Lot``, ``Offre`` ;
- **Lecture seule**—les autres tables (organisations, missions…).

Écritures—toute mutation passe par un service applicatif qui exige une
décision humaine (zone *proposal*, ``Decision``) et le tool est déclaré dans
``AgentDefinition.approval_required`` (interrupt LangGraph).
"""

from __future__ import annotations

import base64
import json
from datetime import date
from pathlib import Path
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.consultation import (
    rechercher_appels,
    rechercher_documents,
    rechercher_equipes,
    rechercher_missions,
    rechercher_organisations,
)
from app.agents.extraction.schemas import ExtractionAppel
from app.agents.toolkit import AgentTools, OperationSpec, PageSearchInput
from app.agents.tools.agent_generaliste_tools import (
    AffectationSearchInput,
    BeneficiaireSearchInput,
    OffreSearchInput,
    SessionSearchInput,
    rechercher_affectations,
    rechercher_beneficiaires,
    rechercher_offres,
    rechercher_sessions,
)
from app.application.dto import AppelInput, LieuInput, LotUpdateInput
from app.application.services import (
    AppelService,
    DocumentService,
    LieuService,
    LotService,
    ModeleDocumentService,
    OffreService,
    OrganisationService,
)
from app.application.services.appel_service import normaliser_type_appel
from app.core.config import get_settings
from app.core.errors import NotFoundError, ValidationError
from app.domain.document import Document
from app.domain.enums import StatutAppel, TypeDocument
from app.domain.execution import Lieu
from app.domain.organization import Appel, Lot
from app.infrastructure.repositories import DocumentRepository

AGENT_ID = "agent_generateur_offre"
TASK_TYPE = "preparer_offre"

NOMS_TOOLS: tuple[str, ...] = (
    # Base de connaissance : consulter une méthode, un cadre de référence,
    # une expertise déjà écrite — à la demande, jamais injectée d'office.
    "search_knowledge_base",
    "enregistrer_appel",
    "situer_zone_lot",
    "rechercher_lieu",
    "calculer_itineraire",
    "rattacher_document_appel",
    "read_appel",
    "read_document_text",
    "submit_rfp_extraction",
    "get_lot",
    "get_organization",
    # Modèles et actifs de l'organisation cliente (INC-116) : modèle d'offre,
    # logo, instructions de rédaction, charte. Lecture seule, jamais inventés.
    "lister_modeles_organisation",
    "lire_modele_organisation",
    "create_offer_draft",
    "list_lots",
    "list_appel_documents",
    "propose_lot_update",
    "propose_appel_update",
    "search_organisations",
    "search_appels",
    "search_offres",
    "search_missions",
    "search_sessions",
    "search_beneficiaires",
    "search_equipes",
    "search_affectations",
    "search_documents",
    "lire_document",
    "generer_document",
    "generer_document_professionnel",
    # Images (INC-135) : logo ou figure réelle en base64, sinon dessin SVG
    # rasterisé — même dépôt en proposition, affichage par ``afficher_image``.
    "generer_affiche",
    "verifier_image_svg",
    "valider_document",
    "render_document",
    "corriger_document",
    "modifier_section_document",
    "analyze_document_reference",
    "importer_tableau_xlsx",
    # Consolidation de tableaux (budget d'offre, annexes) dans SON espace.
    "run_python_script",
    # Chaîne modèle (INC-129) : découvrir le modèle, lire ses éléments, copier
    # le fichier dans l'offre, puis éditer la copie (texte à style conservé ou
    # HTML stylisé avec images base64). Jamais de régénération.
    "lister_modeles_documents",
    "obtenir_structure",
    "copier_modele_document",
    "remplacer_element_model",
    "remplir_modele",

    # Un lot a abîmé la copie : revenir au dernier état sain, puis refaire.
    "revenir_version_document",
    "get_document_structure",
    "read_document_range",
    "chercher_dans_document",
    "lire_element_document",
    # Un appel scanné (photo, capture) se lit dans l'image.
    "lire_image",
    # Vérification visuelle d'un artefact interactif : rendu Chromium hors ligne.
    "render_artefact",
    "corriger_artefact",
    # Renommage et suppression d'un document existant : contenu jamais
    # régénéré ; la suppression passe par une validation humaine.
        "renommer_document",
    "supprimer_document",
    "langsearch_web_search",
    # Lecture d'une page trouvée : le texte réel d'un appel ou d'un cahier des
    # charges est lu dans la source, borné, jamais reconstitué de mémoire.
    "read_urls",
    # Recherche de vidéos (module ``app.tools.recherche_video``) : la surface de
    # recherche externe est la **même pour tous les agents** (capacité
    # ``web_search``). Un document ou une image se cherchent, eux, dans
    # ``langsearch_web_search`` avec l'opérateur ``filetype:``.
    "rechercher_video",
    "request_agent_task",
    "get_agent_task_result",
)

# --- Schémas d'entrée ----------------------------------------------------------


class LotIdInput(BaseModel):
    lot_id: UUID


class SituerZoneInput(BaseModel):
    """Zone d'un lot à placer sur la carte (HITL).

    ``recherche`` permet de préciser (« Toliara, Madagascar ») quand la zone du
    document est trop vague ; à défaut, c'est la zone du lot qui est cherchée.
    Aucune coordonnée n'est fournie par le modèle : c'est le service qui la
    trouve, et elle est refusée si rien ne correspond.
    """

    lot_id: UUID
    recherche: str | None = Field(default=None, max_length=255)


class OrganisationIdInput(BaseModel):
    organisation_id: UUID


class ListeModelesInput(BaseModel):
    """Modèles déposés par une organisation (INC-116).

    ``actif=True`` rend le **modèle actif** d'un type (l'ancien outil
    ``get_document_template``, absorbé ici le 15/11) au lieu de la liste : un
    seul outil pour « quels modèles ? » et « quel modèle appliquer ? ».
    """

    organisation_id: UUID
    type_document: str | None = Field(
        default=None,
        max_length=50,
        description="Filtre facultatif : 'modele_offre_technique', 'logo', "
        "'instructions_redaction', 'charte_graphique'…",
    )
    actif: bool = Field(
        default=False,
        description=(
            "True : rend le modèle actif du ``type_document`` (offre par "
            "défaut) au lieu de la liste — 404 si aucun modèle n'est déposé."
        ),
    )


class ModeleIdInput(BaseModel):
    """Un modèle précis, tel que listé pour l'organisation."""

    modele_id: UUID


class OffreBrouillonInput(BaseModel):
    """Brouillon d'offre : ``type`` explicite (technique / financière / autre)."""

    lot_id: UUID
    type: str = Field(
        description="Type d'offre : 'offre_technique' | 'offre_financiere' | 'autre'."
    )
    reference: str = Field(min_length=1, max_length=100)
    titre: str = Field(min_length=1, max_length=255)
    modele_document_id: UUID | None = None


class PropositionLotInput(BaseModel):
    """Modification de lot : proposition (HITL) — aucun changement direct."""

    lot_id: UUID
    titre: str | None = Field(default=None, min_length=1, max_length=255)
    zone: str | None = Field(default=None, min_length=1, max_length=255)
    objectifs: str | None = Field(default=None, max_length=4000)


class AppelIdInput(BaseModel):
    """Identifiant d'un appel (lectures bornées)."""

    appel_id: UUID


class AppelUpdateInput(BaseModel):
    """Modification de l'appel : proposition (HITL) — statut via workflow API."""

    appel_id: UUID
    titre: str | None = Field(default=None, min_length=1, max_length=255)


class DocumentIdInput(BaseModel):
    """Document dont on veut le texte extrait (pièce jointe ou document de l'appel)."""

    document_id: UUID


class ExtractionProposeeInput(BaseModel):
    """Proposition d'extraction d'un appel, soumise à validation humaine (HITL).

    ``extraction`` est typée par le schéma de sortie (``ExtractionAppel``)
    et non ``Any`` : une chaîne JSON sérialisée est tolérée (les LLM sérialisent
    parfois malgré le schéma du tool) mais un type non objet est refusé à la
    frontière avec une erreur actionnable — jamais avalée en ``(racine)``.
    """

    appel_id: UUID
    extraction: ExtractionAppel = Field(
        description=(
            "Données extraites du document source, structurées "
            "(schéma ExtractionAppel : organisation, resume, lots[], extra). "
            "Aucune valeur absente du document n'est inventée."
        )
    )

    @field_validator("extraction", mode="wrap")
    @classmethod
    def _accepter_extraction_json(cls, valeur: Any, handler: Any) -> Any:
        """Parse une proposition sérialisée en chaîne JSON (tolérance LLM)."""
        if isinstance(valeur, str):
            try:
                valeur = json.loads(valeur)
            except json.JSONDecodeError as erreur:
                raise ValueError(
                    "extraction doit être un objet (ou une chaîne JSON valide), "
                    f"texte non décodable reçu : {erreur.msg[:80]}"
                ) from erreur
        return handler(valeur)


class AppelCreateInput(BaseModel):
    """Enregistrement d'un appel reçu (HITL) — aucune valeur inventée.

    ``type`` est **obligatoire** : la nature de l'appel n'est jamais déduite
    d'un autre champ (règle confirmée CARSO).
    """

    organisation_id: UUID = Field(
        description="Organisation émettrice, déjà enregistrée (jamais créée ici)."
    )
    reference: str = Field(min_length=1, max_length=100)
    titre: str = Field(min_length=1, max_length=255)
    type: str = Field(
        description=(
            "Nature de l'appel, telle qu'écrite sur le document reçu "
            "(ex. 'appel_a_proposition', 'appel_a_manifestation_interet'). "
            "Vocabulaire ouvert : toute nature explicite est acceptée (50 "
            "caractères maximum)."
        )
    )
    description: str | None = Field(default=None, max_length=4000)
    date_reception: date | None = None
    date_limite: date | None = None
    document_source_id: UUID | None = Field(
        default=None,
        description=(
            "Document source de l'appel (pièce jointe du chat), rattaché à "
            "l'appel une fois celui-ci créé."
        ),
    )


class RattachementDocumentInput(BaseModel):
    """Rattachement d'un document déjà déposé à l'appel qu'il concerne (HITL)."""

    document_id: UUID
    appel_id: UUID


# --- Requêtes nommées (read) ---------------------------------------------------


def _get_lot(session: Session, payload: dict[str, Any]) -> dict[str, Any]:
    lot = LotService(session).obtenir(UUID(str(payload["lot_id"])))
    return {
        "id": str(lot.id),
        "numero": lot.numero,
        "titre": lot.titre,
        "appel_id": str(lot.appel_id),
        "zone": lot.zone,
        "objectifs": lot.objectifs,
    }


def _situer_zone_lot(session: Session, payload: dict[str, Any]) -> dict[str, Any]:
    """Place la zone d'un lot sur la carte : lieu réutilisé, sinon géocodé.

    La zone vient du **document** (« Zone : Atsimo-Andrefana ») ; sa position
    vient de la recherche d'adresses, jamais d'une coordonnée inventée par le
    modèle. Un lieu du même nom déjà connu est réutilisé, pour ne pas créer un
    doublon à chaque appel.
    """
    service_lots = LotService(session, actor_id=AGENT_ID)
    lot = service_lots.obtenir(UUID(str(payload["lot_id"])))
    requete = (payload.get("recherche") or lot.zone or "").strip()
    if not requete:
        raise ValidationError(
            "Aucune zone à situer : le lot n'a pas de zone, précisez une recherche.",
            details={"lot_id": str(lot.id)},
        )

    lieu = session.scalar(select(Lieu).where(func.lower(Lieu.nom) == requete.lower()))
    cree = False
    if lieu is None:
        from app.geo.photon import RechercheLieux

        reglages = get_settings()
        trouves = RechercheLieux(
            reglages.photon_base_url, timeout_s=reglages.photon_timeout_s
        ).chercher(requete, limite=1)
        if not trouves:
            raise ValidationError(
                f"Aucun lieu trouvé pour « {requete} » : précisez la ville ou le pays.",
                details={"lot_id": str(lot.id), "recherche": requete},
            )
        trouve = trouves[0]
        lieu = LieuService(session, actor_id=AGENT_ID).creer(
            LieuInput(
                nom=requete,
                adresse=trouve.adresse or trouve.libelle,
                ville=trouve.ville,
                pays=trouve.pays,
                zone=lot.zone,
                latitude=trouve.latitude,
                longitude=trouve.longitude,
            )
        )
        cree = True

    if lot.lieu_id != lieu.id:
        service_lots.modifier(lot.id, LotUpdateInput(lieu_id=lieu.id))

    return {
        "lot_id": str(lot.id),
        "numero": lot.numero,
        "lieu_id": str(lieu.id),
        "nom": lieu.nom,
        "latitude": lieu.latitude,
        "longitude": lieu.longitude,
        "cree": cree,
        "message": (
            f"Zone du lot {lot.numero} située sur la carte ({lieu.nom}). "
            "Les autres données du lot sont inchangées."
        ),
    }


def _get_organization(session: Session, payload: dict[str, Any]) -> dict[str, Any]:
    org = OrganisationService(session).obtenir(UUID(str(payload["organisation_id"])))
    return {"id": str(org.id), "nom": org.nom, "type": org.type}


#: Au-delà, une image n'est pas renvoyée en data-URI (le prompt deviendrait
#: énorme) : l'agent est invité à la traiter autrement.
_TAILLE_MAX_IMAGE = 1_500_000


def _modele_vers_dict(modele: Any, document: Document | None) -> dict[str, Any]:
    """Métadonnées d'un modèle — jamais un chemin disque."""
    return {
        "id": str(modele.id),
        "nom": modele.nom,
        "type_document": modele.type_document,
        "version": modele.version,
        "statut": modele.statut,
        "document_id": str(modele.document_template_id),
        "fichier": document.nom if document is not None else None,
        "mime_type": document.mime_type if document is not None else None,
        "taille_octets": document.taille_octets if document is not None else None,
        "version_document": document.version if document is not None else None,
    }


def _lister_modeles_organisation(
    session: Session, payload: dict[str, Any]
) -> dict[str, Any]:
    """Tous les modèles d'une organisation, éventuellement filtrés par type.

    Aucun repli : une organisation sans modèle renvoie une liste vide et un
    message explicite — l'agent ne doit jamais présenter un gabarit inexistant.
    """
    organisation_id = UUID(str(payload["organisation_id"]))
    type_filtre = (payload.get("type_document") or "").strip() or None
    if payload.get("actif"):
        # Ex-``get_document_template`` : le modèle appliqué pour ce type. Le
        # service lève NotFoundError si aucun modèle n'est déposé — l'agent ne
        # présente donc jamais un gabarit inexistant.
        modele = ModeleDocumentService(session).resoudre_modele_actif(
            organisation_id,
            type_filtre or TypeDocument.OFFRE_FORMATION.value,
        )
        return {
            "organisation_id": str(organisation_id),
            "actif": True,
            "id": str(modele.id),
            "nom": modele.nom,
            "version": modele.version,
            "document_template_id": str(modele.document_template_id),
            "type_document": modele.type_document,
            "message": "Modèle actif de ce type : le copier avant de l'éditer.",
        }
    modeles = ModeleDocumentService(session).lister(organisation_id)
    if type_filtre is not None:
        modeles = [m for m in modeles if m.type_document == type_filtre]
    documents = DocumentRepository(session)
    elements = [
        _modele_vers_dict(modele, documents.get(modele.document_template_id))
        for modele in modeles
    ]
    return {
        "organisation_id": str(organisation_id),
        "nb_modeles": len(elements),
        "modeles": elements,
        "message": (
            "Aucun modèle déposé pour cette organisation"
            if not elements
            else "Modèles disponibles (la version la plus haute est la plus récente)."
        ),
    }


def _lire_modele_organisation(
    session: Session, payload: dict[str, Any]
) -> dict[str, Any]:
    """Contenu d'un modèle : texte extrait, ou data-URI pour une image.

    Un modèle d'offre ou des instructions se **lisent** ; un logo se restitue
    comme image utilisable dans ``contenu_html`` (``data_uri``), plafonné pour
    ne pas noyer le contexte. Le contenu vient du fichier déposé : rien n'est
    reformulé ni inventé ici.
    """
    modele = ModeleDocumentService(session).obtenir(UUID(str(payload["modele_id"])))
    document = DocumentRepository(session).get(modele.document_template_id)
    if document is None:
        raise NotFoundError(
            f"Fichier du modèle {modele.id} introuvable",
            details={"modele_id": str(modele.id)},
        )
    resultat = _modele_vers_dict(modele, document)
    mime = (document.mime_type or "").lower()
    if mime.startswith("image/"):
        taille = int(document.taille_octets or 0)
        if taille > _TAILLE_MAX_IMAGE:
            resultat["data_uri"] = None
            resultat["message"] = (
                "Image trop volumineuse pour être transmise "
                f"({taille} octets) : ne l'intègre pas au document."
            )
            return resultat
        nom, chemin = DocumentService(session, actor_id=AGENT_ID).telecharger(
            document.id
        )
        _ = nom
        octets = Path(chemin).read_bytes()
        resultat["data_uri"] = (
            f"data:{mime};base64,{base64.b64encode(octets).decode('ascii')}"
        )
        resultat["texte"] = None
        resultat["message"] = (
            "Logo transmis en data-URI : place-le dans un <img src=…> du contenu."
        )
        return resultat

    extraction = DocumentService(session, actor_id=AGENT_ID).extraire_texte(
        document.id, max_chars=12_000
    )
    resultat["texte"] = extraction.texte
    resultat["tronque"] = extraction.tronque
    resultat["data_uri"] = None
    resultat["message"] = (
        "Contenu lu depuis le fichier déposé par l'organisation : réutilise les "
        "exigences réelles, sans les inventer ni les compléter."
    )
    return resultat


def _list_lots(session: Session, payload: dict[str, Any]) -> dict[str, Any]:
    """Lots d'un appel : permet de sélectionner sans lire tout l'appel."""
    appel_id = UUID(str(payload["appel_id"]))
    if session.get(Appel, appel_id) is None:
        raise ValidationError(f"Appel {appel_id} introuvable")
    lots = list(
        session.scalars(
            select(Lot)
            .where(Lot.appel_id == appel_id)
            .order_by(Lot.numero)
        )
    )
    return {
        "lots": [
            {
                "id": str(lot.id),
                "numero": lot.numero,
                "titre": lot.titre,
                "zone": lot.zone,
                "objectifs": lot.objectifs,
            }
            for lot in lots
        ]
    }


def _list_appel_documents(session: Session, payload: dict[str, Any]) -> dict[str, Any]:
    """Documents rattachés à un appel (métadonnées, jamais le chemin disque)."""
    appel_id = UUID(str(payload["appel_id"]))
    docs = list(
        session.scalars(
            select(Document)
            .where(Document.appel_id == appel_id)
            .order_by(Document.version.desc())
        )
    )
    return {
        "documents": [
            {
                "document_id": str(d.id),
                "nom": d.nom,
                "type_document": d.type_document,
                "mime_type": d.mime_type,
                "version": d.version,
                "statut": d.statut,
            }
            for d in docs
        ]
    }


def _statut(entite: Any) -> str:
    """Statut sous forme de chaîne (les colonnes sont stockées en ``String``)."""
    statut = entite.statut
    return statut.value if hasattr(statut, "value") else str(statut)


def _read_appel(session: Session, payload: dict[str, Any]) -> dict[str, Any]:
    """Métadonnées de l'appel (jamais le contenu du document, jamais un chemin disque)."""
    appel = AppelService(session, actor_id=AGENT_ID).obtenir(
        UUID(str(payload["appel_id"]))
    )
    return {
        "appel_id": str(appel.id),
        "reference": appel.reference,
        "titre": appel.titre,
        "type": appel.type,
        "statut": _statut(appel),
        "organisation_id": str(appel.organisation_id),
        "date_reception": appel.date_reception.isoformat() if appel.date_reception else None,
        "date_limite": appel.date_limite.isoformat() if appel.date_limite else None,
        "a_une_proposition": appel.donnees_extraites is not None,
        # Ce qui manque pour continuer : l'agent voit d'un coup d'œil qu'un
        # appel validé est resté sans lot et peut le dire, au lieu d'affirmer
        # qu'un lot existe ou de proposer une re-analyse impossible.
        **etat_lots(session, appel),
    }


def etat_lots(session: Session, appel: Appel) -> dict[str, Any]:
    """État des lots d'un appel : officiels, proposés, et statut figé ou non.

    Lecture seule. ``proposition_sans_lot`` est le signal que la validation a
    eu lieu sans rien officialiser — l'appel ne peut plus avancer par la voie
    normale.
    """
    officiels = list(
        session.scalars(
            select(Lot)
            .where(Lot.appel_id == appel.id)
            .order_by(Lot.numero)
        )
    )
    proposition = appel.donnees_extraites or {}
    proposes = proposition.get("lots")
    nb_proposes = len(proposes) if isinstance(proposes, list) else 0
    valide = appel.statut == StatutAppel.VALIDE.value
    return {
        "nb_lots_officiels": len(officiels),
        "numeros_lots_officiels": [lot.numero for lot in officiels],
        "nb_lots_proposes": nb_proposes,
        "statut_fige": valide,
        "proposition_sans_lot": valide and not officiels and nb_proposes == 0,
    }


def _read_document_text(session: Session, payload: dict[str, Any]) -> dict[str, Any]:
    """Texte extrait d'un document (PDF/DOCX/XLSX/texte) — lecture seule."""
    extrait = DocumentService(session, actor_id=AGENT_ID).extraire_texte(
        UUID(str(payload["document_id"]))
    )
    return {
        "document_id": str(extrait.document_id),
        "nom": extrait.nom,
        "extension": extrait.extension,
        "texte": extrait.texte,
        "nb_pages": extrait.nb_pages,
        "tronque": extrait.tronque,
    }


# --- Opérations d'écriture (HITL : approval_required) ---------------------------


def _create_offer_draft(session: Session, payload: dict[str, Any]) -> dict[str, Any]:
    """Brouillon d'offre depuis un lot officiel (HITL).

    Le service refuse uniquement un appel ``rejete``. Un lot saisi à la main
    sur un appel encore ``recu`` est déjà officiel : l'extraction n'est pas
    un prérequis.
    """
    entree = OffreBrouillonInput.model_validate(payload)
    offre = OffreService(session, actor_id=AGENT_ID).creer_brouillon(
        entree.lot_id,
        entree.reference,
        entree.titre,
        type=entree.type,
        modele_document_id=entree.modele_document_id,
    )
    return {
        "offre_id": str(offre.id),
        "type": offre.type,
        "statut": offre.statut,
        "requires_approval": True,
        "message": "Brouillon créé. Non officiel tant qu'il n'est pas publié.",
    }


def _propose_lot_update(session: Session, payload: dict[str, Any]) -> dict[str, Any]:
    """Applique une correction de lot après HITL (LangGraph interrupt avant run)."""

    entree = PropositionLotInput.model_validate(payload)
    lot = LotService(session, actor_id=AGENT_ID).modifier(
        entree.lot_id,
        LotUpdateInput(
            titre=entree.titre,
            zone=entree.zone,
            objectifs=entree.objectifs,
        ),
    )
    return {
        "lot_id": str(lot.id),
        "titre": lot.titre,
        "zone": lot.zone,
        "objectifs": lot.objectifs,
        "requires_approval": True,
        "message": "Lot mis à jour après votre approbation.",
    }


def _propose_appel_update(session: Session, payload: dict[str, Any]) -> dict[str, Any]:
    """Applique une correction de l'appel après HITL."""
    from app.application.services import AppelService

    entree = AppelUpdateInput.model_validate(payload)
    appel = AppelService(session, actor_id=AGENT_ID).modifier_titre(
        entree.appel_id,
        titre=entree.titre,
    )
    return {
        "appel_id": str(appel.id),
        "titre": appel.titre,
        "requires_approval": True,
        "message": "Appel mis à jour après votre approbation.",
    }


def _enregistrer_appel(session: Session, payload: dict[str, Any]) -> dict[str, Any]:
    """Enregistre l'appel reçu avec sa nature explicite — HITL.

    L'organisation doit déjà exister : l'agent ne crée jamais d'organisation ni
    de référence. Le document source, s'il est fourni, est rattaché dans la
    même transaction (dossier ``appel_proposition/{id}/``).
    """
    entree = AppelCreateInput.model_validate(payload)
    type_normalise = normaliser_type_appel(entree.type)

    appel = AppelService(session, actor_id=AGENT_ID).enregistrer(
        AppelInput(
            organisation_id=entree.organisation_id,
            reference=entree.reference,
            titre=entree.titre,
            description=entree.description,
            date_reception=entree.date_reception,
            date_limite=entree.date_limite,
            type=type_normalise,
        )
    )

    document_source: dict[str, Any] | None = None
    if entree.document_source_id is not None:
        document = DocumentService(session, actor_id=AGENT_ID).rattacher_document(
            entree.document_source_id, appel_id=appel.id
        )
        document_source = {
            "document_id": str(document.id),
            "nom": document.nom,
            "storage_path": document.storage_path,
        }

    return {
        "appel_id": str(appel.id),
        "reference": appel.reference,
        "titre": appel.titre,
        "type": appel.type,
        "statut": _statut(appel),
        "date_reception": (
            appel.date_reception.isoformat() if appel.date_reception else None
        ),
        "date_limite": appel.date_limite.isoformat() if appel.date_limite else None,
        "document_source": document_source,
        "requires_approval": True,
        "message": (
            "Appel enregistré au statut 'recu'. Aucune donnée n'est extraite ni "
            "officielle à ce stade : l'analyse vient ensuite."
        ),
    }


def _rattacher_document_appel(session: Session, payload: dict[str, Any]) -> dict[str, Any]:
    """Rattache un document déjà déposé à l'appel qu'il concerne (HITL)."""
    entree = RattachementDocumentInput.model_validate(payload)
    document = DocumentService(session, actor_id=AGENT_ID).rattacher_document(
        entree.document_id,
        appel_id=entree.appel_id,
    )
    return {
        "document_id": str(document.id),
        "nom": document.nom,
        "type_document": document.type_document,
        "storage_path": document.storage_path,
        "appel_id": str(entree.appel_id),
        "requires_approval": True,
        "message": "Document source rattaché à l'appel.",
    }


def _soumettre_extraction(session: Session, payload: dict[str, Any]) -> dict[str, Any]:
    """Soumet une proposition d'extraction (zone *proposal*, HITL).

    Sur un appel **déjà validé**, la soumission emprunte le chemin de
    réparation : l'appel revient en ``propose`` avec la nouvelle proposition,
    au lieu de lever un conflit de transition qui laissait l'utilisateur sans
    issue. Refusé si l'appel a déjà des offres (la proposition n'est alors
    plus modifiable).
    """
    entree = ExtractionProposeeInput.model_validate(payload)
    extraction = entree.extraction
    service = AppelService(session, actor_id=AGENT_ID)
    appel = service.obtenir(entree.appel_id)
    if appel.statut == StatutAppel.VALIDE.value:
        appel = service.enregistrer_proposition_corrigee(
            entree.appel_id,
            extraction.model_dump(mode="json"),
            proposed_by_agent=AGENT_ID,
        )
        message = (
            "Proposition remplacée sur un appel déjà validé : l'appel revient "
            "en attente de votre décision. Il n'a produit aucune offre, sa "
            "proposition reste donc modifiable."
        )
    else:
        appel = service.enregistrer_extraction(
            entree.appel_id,
            extraction.model_dump(mode="json"),
            proposed_by_agent=AGENT_ID,
        )
        message = (
            "Proposition enregistrée en zone de validation humaine. "
            "Elle n'est pas officielle : les lots officiels naissent de votre "
            "approbation."
        )
    return {
        "appel_id": str(appel.id),
        "statut": _statut(appel),
        "requires_approval": True,
        "nb_lots": len(extraction.lots),
        **etat_lots(session, appel),
        "message": message,
    }


def construire_tools_generateur_offre(
    definition: Any,
    session_factory: Any,
    *,
    extra_tools: tuple[Any, ...] = (),
) -> tuple[Any, ...]:
    """Tools du générateur : kit CRUD borné (écritures HITL) + documents + A2A.

    Les tools de collaboration (``request_agent_task`` /
    ``get_agent_task_result``) et documentaires (``remplir_modele``…) sont
    ajoutés par l'appelant via ``extra_tools`` — le harnais applique
    l'allow-list du contrat.
    """
    kit = AgentTools(definition, session_factory=session_factory)
    # --- Réception de l'appel (proposition ou manifestation d'intérêt) -----
    kit.enregistrer(OperationSpec(
        name="enregistrer_appel",
        description=(
            "Enregistre un appel reçu (appel à proposition ou appel à "
            "manifestation d'intérêt) pour une organisation déjà connue, et "
            "rattache son document source (HITL). Le type est explicite ; "
            "aucune organisation, référence ou date n'est inventée."
        ),
        input_schema=AppelCreateInput,
        mutation=True,
        run=_enregistrer_appel,
    ))
    kit.enregistrer(OperationSpec(
        name="rattacher_document_appel",
        description=(
            "Rattache un document déjà déposé (pièce jointe non classée) à "
            "l'appel qu'il concerne : le fichier rejoint "
            "``appel_proposition/{id}/`` (HITL)."
        ),
        input_schema=RattachementDocumentInput,
        mutation=True,
        run=_rattacher_document_appel,
    ))
    # --- Analyse documentaire et extraction (ex-outils de l'analyseur) -----
    kit.enregistrer(OperationSpec(
        name="read_appel",
        description=(
            "Lit les métadonnées d'un appel (référence, titre, "
            "type, statut, échéances, présence d'une proposition antérieure). "
            "Lecture seule."
        ),
        input_schema=AppelIdInput,
        run=_read_appel,
    ))
    kit.enregistrer(OperationSpec(
        name="read_document_text",
        description=(
            "Retourne le texte extrait d'un document (PDF/DOCX/XLSX/texte). "
            "Lecture seule : aucun contenu n'est modifié ni persisté."
        ),
        input_schema=DocumentIdInput,
        run=_read_document_text,
    ))
    kit.enregistrer(OperationSpec(
        name="submit_rfp_extraction",
        description=(
            "Soumet la proposition d'extraction structurée de l'appel "
            "(organisation, résumé, lots) pour validation humaine. "
            "N'officialise aucune donnée : les lots officiels naissent de "
            "l'approbation humaine."
        ),
        input_schema=ExtractionProposeeInput,
        mutation=True,
        run=_soumettre_extraction,
    ))
    kit.enregistrer(OperationSpec(
        name="get_lot",
        description="Lit un lot (numéro, titre, zone, objectifs).",
        input_schema=LotIdInput,
        run=_get_lot,
    ))
    kit.enregistrer(OperationSpec(
        name="situer_zone_lot",
        description=(
            "Crée (ou réutilise) le lieu de la zone d'un lot et le rattache, "
            "pour que la zone apparaisse sur la carte de l'appel. La position "
            "vient de la recherche d'adresses, jamais d'une coordonnée inventée "
            "(HITL)."
        ),
        input_schema=SituerZoneInput,
        mutation=True,
        run=_situer_zone_lot,
    ))
    kit.enregistrer(OperationSpec(
        name="get_organization",
        description="Lit une organisation cliente.",
        input_schema=OrganisationIdInput,
        run=_get_organization,
    ))
    kit.enregistrer(OperationSpec(
        name="lister_modeles_organisation",
        description=(
            "Modèles déposés par une organisation cliente (modèle d'offre, "
            "logo, instructions de rédaction, charte) — métadonnées, lecture seule."
        ),
        input_schema=ListeModelesInput,
        run=_lister_modeles_organisation,
    ))
    kit.enregistrer(OperationSpec(
        name="lire_modele_organisation",
        description=(
            "Lit le contenu d'un modèle d'organisation : texte extrait, ou "
            "data-URI pour une image (logo). Lecture seule."
        ),
        input_schema=ModeleIdInput,
        run=_lire_modele_organisation,
    ))
    kit.enregistrer(OperationSpec(
        name="list_lots",
        description="Liste les lots d'un appel (sélection utilisateur).",
        input_schema=AppelIdInput,
        run=_list_lots,
    ))
    kit.enregistrer(OperationSpec(
        name="list_appel_documents",
        description=(
            "Documents rattachés à un appel (métadonnées, jamais le chemin "
            "disque) — une seule implémentation pour l'agent générateur."
        ),
        input_schema=AppelIdInput,
        run=_list_appel_documents,
    ))
    kit.enregistrer(OperationSpec(
        name="create_offer_draft",
        description=(
            "Brouillon d'offre depuis un lot officiel (HITL). Un lot saisi "
            "manuellement suffit : l'appel n'a pas besoin d'être au statut "
            "valide. Un appel rejeté bloque la création."
        ),
        input_schema=OffreBrouillonInput,
        mutation=True,
        run=_create_offer_draft,
    ))
    kit.enregistrer(OperationSpec(
        name="propose_lot_update",
        description=(
            "Propose une correction de lot (titre, zone, objectifs) : aucune "
            "écriture directe, l'approbation humaine déclenche l'application."
        ),
        input_schema=PropositionLotInput,
        mutation=True,
        run=_propose_lot_update,
    ))
    kit.enregistrer(OperationSpec(
        name="propose_appel_update",
        description=(
            "Propose une correction de l'appel (titre) : aucune "
            "écriture directe, l'approbation humaine déclenche l'application."
        ),
        input_schema=AppelUpdateInput,
        mutation=True,
        run=_propose_appel_update,
    ))
    # Autres tables : lecture seule (matrice validée).
    kit.enregistrer(OperationSpec(
        name="search_organisations",
        description="Organisations clientes par nom (lecture seule).",
        input_schema=PageSearchInput,
        run=rechercher_organisations,
    ))
    kit.enregistrer(OperationSpec(
        name="search_appels",
        description="Appels à proposition (organisation, statut, texte) + lots.",
        input_schema=PageSearchInput,
        run=rechercher_appels,
    ))
    kit.enregistrer(OperationSpec(
        name="search_offres",
        description="Offres (statut, organisation) — lecture seule.",
        input_schema=OffreSearchInput,
        run=rechercher_offres,
    ))
    kit.enregistrer(OperationSpec(
        name="search_missions",
        description="Missions (statut, organisation, texte) — lecture seule.",
        input_schema=PageSearchInput,
        run=rechercher_missions,
    ))
    kit.enregistrer(OperationSpec(
        name="search_sessions",
        description="Sessions de formation — lecture seule.",
        input_schema=SessionSearchInput,
        run=rechercher_sessions,
    ))
    kit.enregistrer(OperationSpec(
        name="search_beneficiaires",
        description="Bénéficiaires par nom/prénom (données minimisées).",
        input_schema=BeneficiaireSearchInput,
        run=rechercher_beneficiaires,
    ))
    kit.enregistrer(OperationSpec(
        name="search_equipes",
        description="Vivier (nom, prénom, profil). Contenu des CV exclu.",
        input_schema=PageSearchInput,
        run=rechercher_equipes,
    ))
    kit.enregistrer(OperationSpec(
        name="search_affectations",
        description="Affectations d'une mission — lecture seule.",
        input_schema=AffectationSearchInput,
        run=rechercher_affectations,
    ))
    kit.enregistrer(OperationSpec(
        name="search_documents",
        description="Documents (une ancre métier, type). Métadonnées seules.",
        input_schema=PageSearchInput,
        run=rechercher_documents,
    ))

    from app.agents.tools.agent_lieux_tools import construire_tools_lieux
    from app.agents.tools.connaissances import outils_connaissance_pour
    from app.tools.recherche_video import attacher_recherche_video
    from app.tools.web import attacher_outils_web

    return attacher_recherche_video(
        definition,
        attacher_outils_web(
            definition,
            tuple(kit.construire())
            + extra_tools
            + construire_tools_lieux(definition, session_factory)
            + outils_connaissance_pour(definition, session_factory),
        ),
    )


__all__ = [
    "AGENT_ID",
    "NOMS_TOOLS",
    "TASK_TYPE",
    "construire_tools_generateur_offre",
    "OffreBrouillonInput",
    "SituerZoneInput",
]
