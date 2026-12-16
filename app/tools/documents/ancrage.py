"""Ancrage et vocabulaire de dépôt d'un document produit.

Extrait de ``app.tools.documents.fabrique`` sans modification de contenu : ces
helpers traduisent une entrée déjà validée (ancre métier, type, format) en
valeurs de dépôt, et décident si un document existant porte le même
rattachement. Ils ne dépendent que des schémas, pas de la fabrique : c'est ce
qui permet au contexte des outils de les utiliser sans import circulaire.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from app.core.errors import ValidationError
from app.tools.documents.schemas import _ANCRES, _FORMATS

#: Alias fréquents du modèle → type ``TypeDocument`` valide. Les noms de
#: **profils** de livrable (offre_financiere, offre_technique...) ne sont pas
#: des types de dépôt : ils sont convertis, jamais rejetés — chaque conversion
#: évite un aller-retour d'erreur tool call.
_ALIAS_TYPE_DOCUMENT: dict[str, str] = {
    # Profils de livrable → type de dépôt réel.
    "offre_financiere": "offre",
    "offre_technique": "offre",
    "offre_autre": "offre",
    # Variantes de formulation.
    "offre_formation": "offre",  # historique lisible, dépôt → nouveau vocab.
    "appel": "appel_proposition",
    "appel_a_projet": "appel_proposition",
    "fiche_presence": "fiche_presence",
    "liste_des_beneficiaires": "liste_beneficiaires",
    "presence": "fiche_presence",
    "check_list": "checklist",
    "photo": "autre",
    "image": "autre",
    "note": "rapport",
    "note_de_synthese": "rapport",
    "facture": "budget",
}

def _memes_ancres(document: Any, ancres: dict[str, UUID]) -> bool:
    """Le document appartient-il au rattachement demandé ?

    Deux documents de même nom sur deux offres différentes sont deux documents
    distincts : versionner l'un depuis l'autre mélangerait deux dossiers.

    La comparaison porte sur les ancres **demandées**, jamais sur l'absence des
    autres : une pièce de session porte aussi la mission de cette session (ancre
    complémentaire posée par le service). Exiger qu'elle n'ait *que* la session
    faisait échouer toute révision d'une pièce de session — chaque correction
    déposait « … (2).pdf », « … (3).pdf »…, toutes en v1 (constat du 08/12).
    """
    demandees = {champ: valeur for champ, valeur in ancres.items() if valeur is not None}
    if not demandees:
        # Dépôt sans ancre : seule une fiche elle aussi sans ancre est révisable.
        return all(getattr(document, champ, None) is None for champ in _ANCRES.values())
    return all(
        getattr(document, champ, None) == valeur for champ, valeur in demandees.items()
    )


def _document_a_reviser(
    service: Any, nom: str, type_document: str, ancres: dict[str, UUID]
) -> Any:
    """Version la plus récente du livrable **portant ce rattachement**.

    Un nom de document n'est unique que par type : deux sessions peuvent porter
    chacune leur « questionnaire.pdf ». Chercher la version courante sur le seul
    nom pouvait donc tomber sur la pièce d'un autre objet et créer un doublon
    au lieu de la réviser. L'historique est rendu du plus récent au plus ancien
    par le service : le premier dont les ancres correspondent est la bonne.

    Returns:
        Le document à réviser, ou ``None`` si ce livrable n'existe pas encore.
    """
    for document in service.versions_par_nom(nom, type_document):
        if _memes_ancres(document, ancres):
            return document
    return None

def _kwargs_ancre(payload: dict[str, Any]) -> dict[str, UUID]:
    """Ancre réelle → FK. Ancre omise → {} ; ancre déclarée sans identifiant → erreur.

    Un nom d'ancre hors vocabulaire reste une erreur : ce n'est pas un oubli,
    c'est une valeur inventée.

    Une ancre **déclarée** sans ``entity_id`` exploitable ne se replie plus en
    silence : le document partait alors en ``non_classe``, sans rattachement, et
    n'apparaissait jamais sur la fiche de l'objet (constaté sur une offre
    financière générée, absente de la page de l'offre). L'erreur dit quoi faire
    — recopier l'UUID réel, ou omettre l'ancre pour un document hors objet.
    """
    brute = payload.get("ancre")
    if brute is None:
        return {}
    ancre = str(brute).strip().lower()
    if not ancre:
        return {}
    if ancre not in _ANCRES:
        raise ValidationError(
            f"Ancre inconnue : {brute} (attendues : {', '.join(sorted(_ANCRES))})"
        )
    identifiant = payload.get("entity_id")
    if identifiant is None or not str(identifiant).strip():
        raise ValidationError(
            f"Ancre « {ancre} » déclarée sans entity_id : le document partirait "
            "sans rattachement (non_classe) et n'apparaîtrait pas sur la fiche "
            "de l'objet.",
            details={
                "ancre": ancre,
                "action": (
                    "Recopier l'UUID réel de l'objet dans `entity_id` (jamais "
                    "l'inventer) ; pour un document sans objet métier, omettre "
                    "aussi `ancre`."
                ),
            },
        )
    try:
        return {_ANCRES[ancre]: UUID(str(identifiant).strip())}
    except ValueError:
        # UUID inventé / mal formé : l'écrire violerait la clé étrangère, et le
        # repli silencieux perdait le rattachement. L'erreur nomme la valeur.
        raise ValidationError(
            f"entity_id n'est pas un UUID valide : {identifiant!r} — le document "
            "ne peut pas être rattaché.",
            details={
                "ancre": ancre,
                "entity_id": str(identifiant),
                "action": (
                    "Recopier l'identifiant réel rendu par la lecture de l'objet ; "
                    "pour un document sans objet métier, omettre `ancre` et "
                    "`entity_id`."
                ),
            },
        )

def _format_depot(demande: Any) -> str:
    """Format de dépôt normalisé, ou erreur explicite listant les formats valides."""
    fmt = str(demande or "docx").strip().lower()
    if fmt not in _FORMATS:
        raise ValidationError(
            f"Format inconnu : {demande} (attendus : {', '.join(sorted(_FORMATS))})"
        )
    return fmt

def _type_depot(payload: dict[str, Any]) -> str:
    """Type de dépôt normalisé : alias converti, inconnu → erreur pédagogique.

    L'erreur liste les valeurs valides **et** la conversion des alias : le
    modèle corrige son appel au coup suivant sans deviner (les erreurs tool
    call viennent presque toujours d'un vocabulaire supposé, pas d'une
    intention fausse).
    """
    brute = str(payload.get("type_document") or "").strip().lower()
    if not brute:
        from app.domain.enums import TypeDocument

        return TypeDocument.NON_CLASSE.value
    converti = _ALIAS_TYPE_DOCUMENT.get(brute)
    if converti is not None:
        return converti
    from app.domain.enums import TypeDocument

    valides = sorted(type_.value for type_ in TypeDocument)
    if brute not in valides:
        raise ValidationError(
            f"Type de document inconnu : {payload.get('type_document')!r}",
            details={
                "types_valides": valides,
                "suggestion": (
                    "Pour une offre financière/technique, utiliser le type "
                    "'offre' — le profil de livrable se règle dans le contenu. "
                    "Les alias usuels (offre_financiere, note_de_synthese, "
                    "check_list...) sont convertis automatiquement."
                ),
            },
        )
    return brute
