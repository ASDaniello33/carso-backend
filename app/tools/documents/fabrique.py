"""Fabrique des tools documentaires : agregateur des familles.

``build_document_tools`` ne contient plus aucun handler. Il construit le
``ContexteOutils`` partage, puis assemble la liste des ``TypedTool`` dont les
handlers vivent dans un module par famille :

- ``lecture`` : lire, inspecter, chercher, lire un element ou une image ;
- ``redaction`` : generer, corriger, valider, rendre ;
- ``cycle_vie`` : analyser une reference, importer un tableau, renommer, supprimer ;
- ``modeles`` : inventorier, copier et remplir les modeles d'organisation ;
- ``image`` : rendre une affiche (HTML+CSS+SVG) et controler un SVG ;
- ``brouillon`` : redaction progressive et finalisation.

Chaque handler recoit le contexte en premier argument ; la fabrique le lie par
``functools.partial``. Une famille ne peut importer que les familles dont elle
depend reellement (mesure : ``brouillon`` vers ``redaction``, seule arete).
"""

from __future__ import annotations

from functools import partial
from typing import Any

from app.tools.base import TypedTool
from app.tools.documents.brouillon import (
    _brouillon_demarrer as _brouillon_demarrer,
)
from app.tools.documents.brouillon import (
    _brouillon_finaliser as _brouillon_finaliser,
)
from app.tools.documents.brouillon import (
    _brouillon_section as _brouillon_section,
)
from app.tools.documents.brouillon import (
    _generer_professionnel_ou_brouillon as _generer_professionnel_ou_brouillon,
)
from app.tools.documents.contexte import ContexteOutils
from app.tools.documents.cycle_vie import (
    _importer_tableau as _importer_tableau,
)
from app.tools.documents.cycle_vie import (
    _reference as _reference,
)
from app.tools.documents.cycle_vie import (
    _renommer as _renommer,
)
from app.tools.documents.cycle_vie import (
    _supprimer as _supprimer,
)
from app.tools.documents.image import (
    _bloquants as _bloquants,
)
from app.tools.documents.image import (
    _diagnostics_svg as _diagnostics_svg,
)
from app.tools.documents.image import (
    _generer_affiche as _generer_affiche,
)
from app.tools.documents.image import (
    _nom_image as _nom_image,
)
from app.tools.documents.image import (
    _sortie_image as _sortie_image,
)
from app.tools.documents.image import (
    _verifier_image_svg as _verifier_image_svg,
)
from app.tools.documents.lecture import (
    _chercher as _chercher,
)
from app.tools.documents.lecture import (
    _inspecter as _inspecter,
)
from app.tools.documents.lecture import (
    _lire as _lire,
)
from app.tools.documents.lecture import (
    _lire_element as _lire_element,
)
from app.tools.documents.lecture import (
    _lire_image as _lire_image,
)
from app.tools.documents.lecture import (
    _lire_plage as _lire_plage,
)
from app.tools.documents.modeles import (
    _copier_modele as _copier_modele,
)
from app.tools.documents.modeles import (
    _lister_modeles as _lister_modeles,
)
from app.tools.documents.modeles import (
    _obtenir_structure as _obtenir_structure,
)
from app.tools.documents.modeles import (
    _remplacer_element as _remplacer_element,
)
from app.tools.documents.modeles import (
    _remplir_modele as _remplir_modele,
)
from app.tools.documents.modeles import (
    _revenir_version as _revenir_version,
)
from app.tools.documents.redaction import (
    _corriger as _corriger,
)
from app.tools.documents.redaction import (
    _enregistrer_source as _enregistrer_source,
)
from app.tools.documents.redaction import (
    _generer as _generer,
)
from app.tools.documents.redaction import (
    _generer_professionnel as _generer_professionnel,
)
from app.tools.documents.redaction import (
    _generer_structurer as _generer_structurer,
)
from app.tools.documents.redaction import (
    _modifier_section as _modifier_section,
)
from app.tools.documents.redaction import (
    _refuser_generation_si_modele as _refuser_generation_si_modele,
)
from app.tools.documents.redaction import (
    _rendre as _rendre,
)
from app.tools.documents.redaction import (
    _rendre_et_deposer_professionnel as _rendre_et_deposer_professionnel,
)
from app.tools.documents.redaction import (
    _verifier as _verifier,
)
from app.tools.documents.redaction import (
    _versionner as _versionner,
)
from app.tools.documents.schemas import (
    ChercherDocumentInput,
    CopierModeleDocumentInput,
    CorrigerDocumentInput,
    GenererAfficheInput,
    GenererDocumentInput,
    GenererDocumentProfessionnelInput,
    ImporterTableauInput,
    InspecterDocumentInput,
    LireDocumentInput,
    LireElementInput,
    LireImageInput,
    LirePlageInput,
    ListerModelesDocumentsInput,
    ModifierSectionDocumentInput,
    ObtenirStructureInput,
    ReferenceDocumentInput,
    RemplacerElementModeleInput,
    RemplirModeleInput,
    RenderDocumentInput,
    RenommerDocumentInput,
    RevenirVersionDocumentInput,
    SupprimerDocumentInput,
    ValiderDocumentInput,
    VerifierImageSvgInput,
)
from app.tools.permissions import AgentIdentity, PermissionPolicy


def build_document_tools(
    *,
    identite: AgentIdentity,
    policy: PermissionPolicy,
    service_factory: Any,
    dossier_brouillons: Any = None,
    dossier_sources: Any = None,
) -> list[Any]:
    """Construit les tools documentaires pour UN agent.

    Args:
        identite: identité de l'agent appelant (traçabilité).
        policy: permissions de l'agent. Capacités exigées : ``document_read``
            pour la lecture, ``document_propose`` pour la génération (dépôt en
            ``proposed``). Un agent sans l'une d'elles ne reçoit pas le tool —
            et un appel direct reste refusé par ``ctx.policy.require``.
        service_factory: callable ``f() -> DocumentService`` fourni par le
            composant appelant (l'agent n'ouvre pas de session lui-même).

    Returns:
        Liste de ``TypedTool`` : ``generer_document`` et ``lire_document``.
    """

    ctx = ContexteOutils(
        identite=identite,
        policy=policy,
        service_factory=service_factory,
        dossier_brouillons=dossier_brouillons,
        dossier_sources=dossier_sources,
    )

    return [
        TypedTool(
            name="generer_document",
            description=(
                "Génère un livrable DOCX, PDF ou XLSX, déposé comme PROPOSITION "
                "(validation humaine). STRUCTURE IMPOSÉE ou document simple : "
                "``document_spec`` (metadata, mise_en_page, sources, blocs) quand "
                "le plan et les provenances sont imposés ; sinon "
                "``titre``/``paragraphes``/``tableau``. Les documents LIBRES en "
                "HTML/CSS passent par generer_document_professionnel. "
                "Lire ``format``, ``modele``, ``pages`` et ``avertissements`` "
                "avant de présenter. Ancre réelle = classement sous l'objet ; "
                "sinon non classé, ne jamais inventer d'UUID. Après succès : "
                "render_document, puis proposer_telechargement_document."
            ),
            handler=partial(_generer, ctx),
            input_schema=GenererDocumentInput,
            tags=("documents", "generation"),
        ),
        TypedTool(
            name="modifier_section_document",
            description=(
                "Corrige UNE section d'un document rendu par "
                "generer_document_professionnel, sans le réécrire entier "
                "(nouvelle version du même document). action='lister' d'abord "
                "(index et titres), puis 'lire' pour obtenir le HTML exact de "
                "la section à corriger, puis 'remplacer' / 'ajouter' / "
                "'supprimer'. Jamais de régénération du document pour une "
                "faute ponctuelle."
            ),
            handler=partial(_modifier_section, ctx),
            input_schema=ModifierSectionDocumentInput,
            tags=("documents", "écriture"),
        ),
        TypedTool(
            name="generer_document_professionnel",
            description=(
                "Génère un livrable DOCX, PDF, PPTX ou XLSX SANS modèle avec un "
                "DESIGN LIBRE : le thème CARSO (cover, toc, lead, table.kpi, "
                "table.data, callout, table.layout, badge, page-break, signature, "
                "en-tête, pied, sommaire aux numéros CALCULÉS) est une base que tu "
                "redessines avec ton propre CSS — <style> dans contenu_html, "
                "attributs style= et paramètre css_supplementaire (prioritaire) : "
                "alignements, tailles pt, H1/H2, couleurs, polices (Poppins, "
                "Times New Roman…), marges/paddings, bordures, fonds, "
                "background-image, @page. Variables :root (--primary, --accent, "
                "--soft, --callout, --fond, --texte, --police-titres, "
                "--police-texte) changent l'ambiance de TOUS les formats. "
                "Deux documents ne doivent pas se ressembler : varie palette, "
                "typographie, couverture, mise en page (table.layout, colonnes), "
                "encadrés, images de fond. "
                "MODÈLE EN IMAGE : modele_image_id='<document_id d'une image>' "
                "copie la palette et le design de l'image modèle (analyser avec "
                "analyze_document_reference) ; ton CSS reste prioritaire. "
                "Déposé comme PROPOSITION. RÉSERVÉ aux documents qu'aucun modèle "
                "documentaire n'existe (sinon REFUS : copier_modele_document). "
                "PPTX : <section class='cover'> puis une <section class='slide'> "
                "par diapositive (h1, p.lead, listes, cartes KPI "
                "div.kpi-ligne > div.kpi avec .valeur/.libelle, table.kpi, "
                "table.data, figure, boîtes titrées div.boite (h2 + p), "
                "div.callout, aside.notes) : les blocs s'empilent dans l'ordre ; "
                "chaque section accepte style='background-color:…; color:…; "
                "background-image:url(…); font-family:…' et les attributs "
                "data-transition='fade|push|wipe|cover|split|zoom|dissolve|cut' "
                "data-transition-speed='slow|med|fast' "
                "data-animation='fade|wipe|rise|zoom|appear' "
                "data-animation-trigger='auto|click' data-animation-duration='500' "
                "data-animation-delay='0' data-animation-stagger='150' (ms) ; "
                "un débordement est refusé plutôt que rogné. "
                "XLSX : chaque table.data devient une feuille stylée (en-tête "
                "figé, filtre). Toute valeur CALCULÉE porte data-formule "
                "(=SUM(...)) : Excel calcule. Mise en forme : data-format, "
                "data-align, data-gras, data-fond (rôle ou #hex), data-couleur "
                "(rôle ou #hex), data-taille, data-police, data-italique, "
                "data-souligne, data-bordure, colspan/rowspan, style= et règles "
                "<style> des cellules ; ligne class='total' ou 'alerte'. Les "
                "images (<figure data-image='id'>, URL, data-image-html) vont "
                "dans une feuille « Illustrations » ou à la cellule visée "
                "(data-feuille, data-cellule). Exige au moins un tableau. "
                "GRAPHIQUES : ancre <figure data-graphique='id'></figure> + "
                "paramètre ``graphiques`` (objet Excel natif en XLSX). SCHÉMAS : "
                "<svg> inline nettoyé. IMAGES : <img src='https://…'> téléchargée "
                "et embarquée ; ancre <figure data-image='id'></figure> (ou "
                "<img src='image:id'> / background-image: url(image:id)) + "
                "paramètre ``images`` (document_id ou chemin logique du stockage) ; "
                "HTML EN IMAGE : <figure data-image-html data-width='800'>…"
                "</figure> rendu en PNG ; DÉCOR DE FOND : <div "
                "data-bg-image-html data-width='1200' data-height='1600'>…HTML+CSS…"
                "</div> (alias bg-image-html) dans une section cover/slide, rendu "
                "en PNG et posé en background-image ; ILLUSTRATIONS : ancre "
                "<figure data-illustration='id'></figure> + paramètre "
                "``illustrations`` ; fichiers disque refusés. "
                "Ce tool est l'UNIQUE voie de document libre (HTML+CSS) ; pour une "
                "structure imposée : generer_document(document_spec). "
                "Lire ``pages``, ``design_modele`` et ``avertissements`` avant de "
                "présenter. Même règle d'ancre que generer_document. Après succès : "
                "render_document puis proposer_telechargement_document."
            ),
            handler=partial(_generer_professionnel_ou_brouillon, ctx),
            input_schema=GenererDocumentProfessionnelInput,
            tags=("documents", "generation", "professionnel"),
        ),
        TypedTool(
            name="analyze_document_reference",
            description=(
                "Analyse un document de référence (DOCX, PDF, XLSX) OU une image "
                "modèle (PNG, JPEG, WebP) et renvoie deux choses distinctes : sa "
                "structure (``content_structure`` : plan, sections, niveaux ; pour "
                "une image : dimensions, orientation, bandeau) et son identité "
                "visuelle (``style_spec`` : format, marges, typographie, couleurs, "
                "tableaux, en-tête/pied ; pour une image : palette, "
                "``css_suggere`` et ``design_image``). À appeler AVANT de générer "
                "lorsqu'un document ou une image modèle définit le style attendu : "
                "réutiliser le style n'est pas recopier le contenu (le texte de "
                "l'en-tête d'un client n'est jamais repris). Pour une image, "
                "passer ensuite son document_id dans modele_image_id de "
                "generer_document_professionnel. Lecture seule."
            ),
            handler=partial(_reference, ctx),
            input_schema=ReferenceDocumentInput,
            tags=("documents", "analyse"),
        ),
        TypedTool(
            name="valider_document",
            description=(
                "Vérifie un document structuré avant de le générer (ou après "
                "correction) : sections attendues du profil, contenu réellement "
                "suffisant, cohérence d'un total budgétaire avec la somme de ses "
                "lignes, métadonnées obligatoires, niveaux de titre, largeurs de "
                "tableau, pagination. "
                "Renvoie ``ok``, l'état par portée (structure/contenu/style) et "
                "la liste des constats avec leur code. "
                "À utiliser quand un document ne doit pas être présenté avant "
                "d'être complet : un livrable court et vide est un échec, pas un "
                "brouillon."
            ),
            handler=partial(_verifier, ctx),
            input_schema=ValiderDocumentInput,
            tags=("documents", "validation"),
        ),
        TypedTool(
            name="render_document",
            description=(
                "Rend les pages d'un document PDF en images, pour VOIR le rendu "
                "réel au lieu de le supposer. "
                "À appeler après une génération : les pages rendues sont "
                "consultables dans l'interface du document. "
                "Limite connue : seuls les PDF sont rendus (aucune conversion "
                "bureautique sur ce serveur) — pour un livrable, générer "
                "``format='pdf'`` (ou réutiliser la version PDF produite avec "
                "le DOCX) puis appeler ce tool."
            ),
            handler=partial(_rendre, ctx),
            input_schema=RenderDocumentInput,
            tags=("documents", "inspection"),
        ),
        TypedTool(
            name="corriger_document",
            description=(
                "Corrige un document structuré de façon CIBLÉE (cellule, bloc, "
                "propriétés de tableau, style, métadonnées) sans le régénérer. À "
                "préférer dès qu'une relecture remonte des corrections précises : "
                "tout ce qui était bon est conservé. Avec ``document_id``, le "
                "résultat devient la VERSION SUIVANTE ; sinon une proposition. "
                "Retourne ``document_spec`` corrigé, ``operations_appliquees``, "
                "``validation`` et ``warnings``. Ensuite : render_document → "
                "proposer_telechargement_document → rafraichir_application."
            ),
            handler=partial(_corriger, ctx),
            input_schema=CorrigerDocumentInput,
            tags=("documents", "correction"),
        ),
        TypedTool(
            name="importer_tableau_xlsx",
            description=(
                "Importe un tableau d'un classeur XLSX et rend le bloc ``tableau`` "
                "prêt à insérer dans ``document_spec.blocs``. "
                "À utiliser AVANT de décrire un tableau à la main quand une annexe "
                "ou une matrice existe déjà dans un classeur : fusions de cellules, "
                "trames, largeurs et en-tête sont reprises telles quelles. "
                "Le retour contient ``tableau`` (à placer tel quel), ``resume`` "
                "(lignes/colonnes) et les erreurs explicites (feuille inconnue, "
                "plage vide, tableau trop large). "
                "Lecture seule : aucun document n'est créé."
            ),
            handler=partial(_importer_tableau, ctx),
            input_schema=ImporterTableauInput,
            tags=("documents", "tableau", "analyse"),
        ),
        TypedTool(
            name="lire_document",
            description=(
                "Lit un document : métadonnées (nom, type, version, taille) ET "
                "son contenu lisible, BORNÉ. DOCX/PDF : aperçu du début du texte "
                "(tableaux compris pour un DOCX). XLSX : feuilles et en-têtes. "
                "CSV : lecture PAR COLONNES — ``colonnes``, ``apercu_lignes`` "
                "(lignes en dictionnaires {colonne: valeur}), ``separateur`` et "
                "``encodage`` retenus, ``nb_lignes``/``nb_donnees``, et "
                "``problemes`` (ligne de largeur inégale = séparateur mal "
                "détecté). Le repère d'une ligne CSV est son numéro de ligne "
                "DANS LE FICHIER, en-tête = ligne 1. Le CSV est parcouru en "
                "flux : un export volumineux s'aperçoit sans être chargé en "
                "mémoire (seul l'aperçu demandé est conservé). "
                "Ne pas s'en servir pour trouver une valeur : "
                "chercher_dans_document (``colonne`` pour restreindre) puis "
                "lire_element_document avec hit['relire'] ; read_document_range "
                "pour une plage de lignes. ``separateur``/``encodage``/"
                "``max_lignes`` n'agissent que sur un CSV et sont REFUSÉS sur un "
                "autre format. Lecture seule. Le retour porte "
                "``chemin_absolu`` : le chemin COMPLET du fichier sur "
                "l'hôte (à réutiliser tel quel dans un script ou une "
                "commande, sans le reconstruire)."
            ),
            handler=partial(_lire, ctx),
            input_schema=LireDocumentInput,
            tags=("documents", "lecture"),
        ),
        TypedTool(
            name="lire_image",
            description=(
                "Ouvre une image déposée (PNG, JPEG, GIF, WebP) et la fait "
                "**voir** au modèle : capture d'écran, photo d'un document, "
                "schéma, plan, scan. À utiliser dès qu'un document à lire est "
                "une image — ``lire_document`` ne rend qu'un texte, et une "
                "image n'en a pas. "
                "Le retour porte la fiche (nom, dimensions), l'image "
                "elle-même et sa valeur ``base64`` ; décris ce que tu observes "
                "et cite ce que tu lis vraiment (ne devine jamais un chiffre "
                "flou : dis qu'il l'est). Si le modèle n'accepte pas les "
                "images, elles sont retirées automatiquement avant l'envoi : "
                "tu reçois un texte qui le dit, et tu ne décris pas une image "
                "que tu ne vois pas. "
                "Lecture seule. Le retour porte ``chemin_absolu`` : le "
                "chemin COMPLET du fichier sur l'hôte (à réutiliser tel "
                "quel, sans le reconstruire)."
            ),
            handler=partial(_lire_image, ctx),
            input_schema=LireImageInput,
            tags=("documents", "lecture", "vision"),
            multimodal=True,
        ),
        TypedTool(
            name="get_document_structure",
            description=(
                "Inspecte la structure d'un document (styles DOCX, pages PDF, "
                "feuilles XLSX) ET son unité de lecture : ``nb_pages`` (exact "
                "pour un PDF ; ``null`` pour un DOCX/XLSX, qui n'ont pas de "
                "pages physiques) + ``unite_pagination`` (pages | elements | "
                "lignes). Pour un DOCX : ``nb_elements``, ``nb_paragraphes``, "
                "``nb_tableaux`` et ``hierarchie`` dont CHAQUE entrée porte son "
                "``element`` — l'index à lire. Pour un CSV : ``colonnes`` avec "
                "un exemple réel par colonne, ``nb_lignes``, ``nb_donnees``, "
                "``separateur`` et ``problemes`` (un échantillon borné, jamais "
                "le fichier entier). Lecture seule."
            ),
            handler=partial(_inspecter, ctx),
            input_schema=InspecterDocumentInput,
            tags=("documents", "lecture"),
        ),
        TypedTool(
            name="read_document_range",
            description=(
                "Lit une ou plusieurs plages de document : ``from_page``/"
                "``to_page`` (1-indexés, bornes inclusives ; alias "
                "``from_index``/``to_index``) pour une plage, ou ``plages`` "
                "pour PLUSIEURS en UN appel : plages: [{from_page: 10, "
                "to_page: 12}, {from_page: 40, to_page: 42}] → ``plages`` au "
                "retour (une entrée par plage, dans l'ordre ; une entrée en "
                "échec porte 'erreur' sans faire perdre les autres lectures). "
                "Unité = celle annoncée par get_document_structure : pages "
                "PDF, ÉLÉMENTS DOCX (paragraphes ET tableaux), lignes "
                "XLSX/CSV (pour un CSV, la ligne 1 est l'en-tête du fichier). "
                "Sans ``to_page``, un CSV s'arrête à 200 lignes et ``tronque`` "
                "le dit : demander la suite explicitement. "
                "Le retour porte ``unite``, ``debut``/``fin``/``total``, "
                "``elements`` (type + texte de chaque bloc) et ``texte``. Lire "
                "des plages ciblées, jamais le document entier : "
                "chercher_dans_document d'abord. Lecture seule."
            ),
            handler=partial(_lire_plage, ctx),
            input_schema=LirePlageInput,
            tags=("documents", "lecture"),
        ),
        TypedTool(
            name="chercher_dans_document",
            description=(
                "Recherche ciblée dans un document (docx, pdf, xlsx, csv) : renvoie "
                "les éléments qui contiennent le mot-clé — "
                "``[{page, content, type_bloc, relire, ...}]``, plus "
                "``nb_resultats``/``tronque``. ``mot_cle`` accepte une LISTE : "
                "``mot_cle: ['budget', 'lot 3']`` fouille plusieurs mots-clés en "
                "UN appel et rend ``recherches`` (une entrée par mot-clé, même "
                "contrat qu'un appel unitaire) — un seul aller-retour au lieu "
                "d'un par mot-clé. À appeler AVANT toute autre lecture : c'est "
                "le remplaçant du grep/shell et des lectures en boucle. 'page' "
                "est le repère de lecture du format (élément DOCX — paragraphe "
                "ou tableau —, page PDF, ligne XLSX/CSV) et chaque hit porte "
                "``relire`` : les arguments EXACTS de lire_element_document "
                "pour le relire à l'identique. "
                "CSV : chaque hit porte ``valeurs`` (la ligne entière en "
                "dictionnaire) et ``colonnes_correspondantes`` ; ``colonne`` "
                "(nom d'en-tête ou numéro) restreint la fouille et une colonne "
                "inconnue est refusée avec la liste réelle. "
                "En-têtes et pieds d'un DOCX sont cherchés aussi. Bornes : 50 "
                "résultats par défaut (200 au plus) PAR mot-clé, 8 mots-clés au "
                "plus par appel, contexte tronqué autour de chaque hit — "
                "affiner le mot-clé si 'tronque' est true, jamais relire le "
                "document en entier. Lecture seule."
            ),
            handler=partial(_chercher, ctx),
            input_schema=ChercherDocumentInput,
            tags=("documents", "lecture", "recherche"),
        ),
        TypedTool(
            name="lire_element_document",
            description=(
                "Lit un ou plusieurs éléments d'un document (docx, pdf, xlsx, csv), "
                "avec le repère rendu par chercher_dans_document "
                "(``hit['relire']``) : 'element' (flux DOCX, page PDF, ligne "
                "XLSX/CSV), 'tableau' (rang du tableau, pas la position du flux), "
                "'paragraphe', 'entete'/'pied' (DOCX), 'feuille' (XLSX). "
                "CSV : seul 'ligne' (ou son alias 'element') existe ; la ligne "
                "rendue est un dictionnaire {colonne: valeur} et ``est_entete`` "
                "signale la ligne 1 (les noms de colonnes, pas une donnée). "
                "DEUX formes groupées, jamais un appel par élément : "
                "`cibles: [{\"index\": 16, \"type_element\": \"tableau\", "
                "\"sous_index\": 3}, {\"index\": 12, \"type_element\": "
                "\"paragraphe\"}]` pour des éléments hétérogènes (chacun son "
                "type, son index, sa ligne) ; `index: [100, 120]` quand le "
                "type est commun. Les deux rendent `elements` (une entrée par "
                "cible ; une entrée en échec porte 'erreur' sans faire perdre "
                "les autres). TABLEAUX : un appel lit `max_lignes` lignes "
                "(40 par défaut, 200 au plus) ; si `tronque` est vrai, relire "
                "la suite avec `ligne_debut` = `relire_suite.ligne_debut` — "
                "JAMAIS un appel par ligne (sous_index sert à cibler UNE ligne "
                "précise, pas à parcourir le tableau). Retour borné qui dit sa "
                "troncature. Lecture seule."
            ),
            handler=partial(_lire_element, ctx),
            input_schema=LireElementInput,
            tags=("documents", "lecture"),
        ),
        TypedTool(
            name="copier_modele_document",
            description=(
                "Copie le modèle DOCX de l'organisation **tel quel** dans un objet "
                "métier (`ancre` = offre, mission ou session + `entity_id`) : "
                "c'est le document qui sera édité ensuite. "
                "Renvoie `document_id`, la version et la liste des éléments "
                "(identifiants `block_001`…, texte, style). Les styles, la "
                "numérotation, les en-têtes, les pieds, le logo et les textes "
                "fixes du client sont donc conservés par construction. À appeler "
                "quand `lister_modeles_documents` trouve un modèle ; s'il n'y en "
                "a aucun, utiliser `generer_document_professionnel` (ne jamais "
                "inventer de gabarit). Relancer l'outil sur le même objet renvoie "
                "la copie en cours, sans empiler de doublon."
            ),
            handler=partial(_copier_modele, ctx),
            input_schema=CopierModeleDocumentInput,
            tags=("documents", "generation", "modele"),
        ),
        TypedTool(
            name="renommer_document",
            description=(
                "Renomme un document existant **sans le régénérer** : seuls le nom "
                "et la fiche changent — contenu, version et rattachements sont "
                "préservés. Le nom porte son extension ('.docx', '.pdf'…), exigée "
                "par le stockage. **Ne renomme JAMAIS la copie de travail d'un "
                "modèle** (`copier_modele_document`) : l'édition retrouve cette "
                "copie par son nom déterministe `modele-<référence>.docx`, et la "
                "renommer la rend introuvable (`remplir_modele`, "
                "`obtenir_structure` et `remplacer_element_model` "
                "échouent alors). Pour changer le nom du **livrable final**, "
                "copier le fichier sous un autre nom une fois le contenu terminé. "
                "Refusé sur un document à plusieurs versions (le nom est la clé de "
                "l'historique) : le message indique alors la sortie."
            ),
            handler=partial(_renommer, ctx),
            input_schema=RenommerDocumentInput,
            tags=("documents", "generation"),
        ),
        TypedTool(
            name="supprimer_document",
            description=(
                "Demande la suppression d'un document : mise à la **corbeille** "
                "(fichier retiré, fiche conservée, restauration possible). "
                "**Validation humaine obligatoire** : l'appel est suspendu et "
                "l'utilisateur approuve ou refuse ; sans accord, le document reste "
                "intact. `motif` est conservé dans l'audit et la corbeille. Ne "
                "jamais supprimer de sa propre initiative : proposer, l'utilisateur "
                "décide."
            ),
            handler=partial(_supprimer, ctx),
            input_schema=SupprimerDocumentInput,
            tags=("documents", "suppression"),
        ),
        TypedTool(
            name="obtenir_structure",
            description=(
                "Relit les ÉLÉMENTS éditables d'un MODÈLE ou d'une COPIE DE MODÈLE "
                "(un seul outil, la cible se déduit des champs) : identifiants "
                "(`element_id`, ou `block_001`…), texte actuel, style, niveau de "
                "titre, images, tableaux, zones (en-tête, pied, format) ; pour une "
                "copie, l'`historique` des versions (numéro, nature du geste, "
                "courante). Cible « modèle » : `organisation_id` + `modele_id` (ou "
                "`type_document` pour le modèle actif) ; cible « copie » : `ancre` "
                "+ `entity_id`. Analyse le fichier du modèle s'il ne l'est pas "
                "encore (lecture déterministe, aucun contenu inventé). Lecture "
                "seule, à appeler AVANT d'éditer, APRÈS un lot d'éditions (les "
                "identifiants sont recalculés à chaque modification) et avant de "
                "restaurer une version avec `revenir_version_document`."
            ),
            handler=partial(_obtenir_structure, ctx),
            input_schema=ObtenirStructureInput,
            tags=("documents", "modele", "lecture"),
        ),
        TypedTool(
            name="remplacer_element_model",
            description=(
                "Remplace le TEXTE d'éléments existants de la copie, **sans "
                "changer leur mise en forme** : style de paragraphe, police, "
                "alignement, retrait et interligne du modèle sont conservés. "
                "Un élément (`element_id` + `nouveau_element`) OU plusieurs en un "
                "seul appel (`elements` + `nouveaux_elements`, deux listes de "
                "même longueur) : le lot ne produit qu'UNE version, inutile "
                "d'appeler l'outil une fois par ligne. Chaque contenu est une "
                "chaîne ou une liste de segments {texte, gras, italique, "
                "souligne, couleur, taille_pt}. Un tableau ou un paragraphe "
                "portant une image est refusé (utiliser `remplir_modele`) : "
                "aucune image n'est supprimée en silence."
            ),
            handler=partial(_remplacer_element, ctx),
            input_schema=RemplacerElementModeleInput,
            tags=("documents", "generation", "modele"),
        ),
        TypedTool(
            name="remplir_modele",
            description=(
                "Remplit un ou plusieurs éléments de la copie avec du **HTML "
                "stylisé** : titres, paragraphes, listes <ul>/<ol>, tableaux, "
                "images en data URI base64 et <svg> (rasterisé). Les éléments "
                "visés sont remplacés (ou complétés avec `position: avant|apres`), "
                "le reste du modèle est intact. Une seule version est créée pour "
                "tout l'appel : fournir les identifiants lus ensemble. À utiliser "
                "pour rédiger les sections ; `remplacer_element_model` reste la "
                "voie courte pour un titre ou une ligne."
            ),
            handler=partial(_remplir_modele, ctx),
            input_schema=RemplirModeleInput,
            tags=("documents", "generation", "modele"),
        ),
        TypedTool(
            name="revenir_version_document",
            description=(
                "Restaure une version de l'historique d'une copie de modèle : son "
                "contenu redevient le document de travail, déposé comme NOUVELLE "
                "version (rien n'est supprimé ni écrasé, l'historique reste "
                "complet). `version` omise ⇒ annule la dernière édition ; "
                "`version` fournie ⇒ revient à cette version précise, lue dans "
                "`historique` de `obtenir_structure`. À utiliser quand "
                "un lot (`remplir_modele` / `remplacer_element_model`) a abîmé le "
                "document : revenir à l'état sain voulu, relire la structure, "
                "puis refaire le lot. Une version inconnue est refusée avec la "
                "liste des versions disponibles."
            ),
            handler=partial(_revenir_version, ctx),
            input_schema=RevenirVersionDocumentInput,
            tags=("documents", "generation", "modele"),
        ),
        TypedTool(
            name="lister_modeles_documents",
            description=(
                "Liste les modèles DOCX d'une organisation (registre, toutes "
                "versions) : nom, type, version, statuts. À appeler en PREMIER "
                "quand l'utilisateur parle d'un « modèle », d'un « gabarit » ou "
                "d'un document imposé par un client. Liste vide ⇒ aucun modèle : "
                "produire le document avec `generer_document_professionnel`, "
                "jamais avec un gabarit inventé. Lecture seule."
            ),
            handler=partial(_lister_modeles, ctx),
            input_schema=ListerModelesDocumentsInput,
            tags=("documents", "modele", "lecture"),
        ),
        TypedTool(
            name="generer_affiche",
            description=(
                "Génère une AFFICHE en PNG depuis du HTML + CSS + SVG : écris une "
                "vraie page (styles en <style>, flexbox/grid, dégradés, ombres, "
                "SVG inline, images réelles en data URI) et le moteur la rend "
                "fidèlement, sans navigateur ni JavaScript. C'est l'outil des "
                "visuels soignés : affiche, bannière, couverture, infographie, "
                "mise en page complexe. `width` est OBLIGATOIRE (largeur en "
                "pixels) ; OMETTRE `height` pour que la hauteur suive le contenu "
                "(sinon le cadre rogne) ; `scale` pour un export haute densité "
                "(2.0 = dimensions doublées). Aucune ressource distante n'est "
                "chargée. IMAGE RÉELLE : ancrer `<img data-image=\"id\">` (ou "
                "`<figure data-image=\"id\"></figure>`) dans le html et déclarer "
                "la même entrée dans `images` avec son `document_id` (renvoyé "
                "par lire_image) ou son chemin logique — le "
                "serveur résout l'image, la réduit si besoin et l'embarque ; ne "
                "jamais recopier de base64 (lire_image le transmet comme "
                "image, pas comme texte) ni de chemin absolu, et aucune URL "
                "http(s) n'est chargée (src/href distants retirés et "
                "signalés). Le PNG est déposé en "
                "PROPOSITION avec `document_id`, dimensions et "
                "`avertissements` (script retiré, ressource neutralisée, poids). "
                "Appeler ensuite `afficher_image` pour la montrer. "
                "N'invente aucun texte ni chiffre : ce qui figure sur l'affiche "
                "vient de la demande ou des données consultées."
            ),
            handler=partial(_generer_affiche, ctx),
            input_schema=GenererAfficheInput,
            tags=("documents", "generation", "image", "affiche"),
        ),
        TypedTool(
            name="verifier_image_svg",
            description=(
                "CONTRÔLE un SVG avant de le livrer : rasterise en mémoire et "
                "renvoie les défauts mesurables — `texte_hors_cadre`, "
                "`texte_trop_petit`, `contraste_insuffisant`, `image_vide`, "
                "`palette_trop_riche`, `fond_transparent` — avec un niveau "
                "(`bloquant` / `avertissement` / `conseil`) et un correctif. "
                "RIEN n'est déposé : c'est la boucle de correction d'un SVG écrit "
                "à la main, avant de l'intégrer dans une affiche "
                "(`generer_affiche`). Un "
                "`pret_a_deposer: false` interdit d'afficher l'image en l'état."
            ),
            handler=partial(_verifier_image_svg, ctx),
            input_schema=VerifierImageSvgInput,
            tags=("documents", "generation", "image", "controle"),
        ),
    ]
