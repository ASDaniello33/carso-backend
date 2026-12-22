"""Runtime d'outils partagé (instruction/05 §4 : ToolRegistry, tools typés).

Un tool est la frontière d'appel d'un agent vers un service applicatif
(AGENTS.md §2.5 : Agent → Tool → Service → Repository). Il ne porte aucune
règle métier : il valide son entrée, vérifie la permission, délègue.

``TypedTool`` est le contrat **propre au projet** (schéma Pydantic + handler +
permissions). ``to_langchain_tool`` le projette en tool LangChain consommable par
un deep agent : la validation Pydantic reste à la frontière, donc une sortie de
LLM n'est jamais exécutée sans validation (instruction/05 §11).
"""

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import cache
from typing import Any

from pydantic import BaseModel, ConfigDict
from pydantic import ValidationError as PydanticValidationError

from app.core.errors import CarsoError
from app.core.errors import ValidationError as BusinessValidationError

#: Actions qu'un outil peut demander au modèle après un échec. Vocabulaire
#: fermé : le prompt s'appuie dessus pour décider s'il corrige, change d'outil
#: ou arrête d'appeler.
ACTIONS_ERREUR = ("corriger_argument", "changer_outil", "ne_pas_reessayer")

#: Action par défaut d'un code d'erreur métier. Une erreur qui ne dépend pas
#: des arguments (panne, quota, permission) ne doit pas provoquer de relance.
_ACTION_PAR_CODE: dict[str, str] = {
    "business_validation_error": "corriger_argument",
    "not_found": "corriger_argument",
    "conflict": "corriger_argument",
    "document_generation_error": "corriger_argument",
    "permission_denied": "changer_outil",
    "read_only_violation": "changer_outil",
    "unauthenticated": "ne_pas_reessayer",
    "service_externe": "ne_pas_reessayer",
    "agent_timeout": "ne_pas_reessayer",
    "agent_loop": "ne_pas_reessayer",
    "invalid_agent_response": "ne_pas_reessayer",
    "internal_error": "ne_pas_reessayer",
}


def _sans_libelles(noeud: Any) -> Any:
    """Retire du schéma JSON les clés que le modèle n'utilise pas.

    Pydantic écrit ``title`` sur chaque champ (301 occurrences, ~6 500 car. pour
    ``generer_document``) alors que la clé du champ porte déjà son nom, et
    ``default`` sur chaque champ optionnel (219 occurrences) alors que la valeur
    par défaut est appliquée par la validation, pas par le modèle. Ces libellés
    ne changent ni l'acceptation ni le refus d'un payload : ils alourdissent
    seulement ce qui est renvoyé à **chaque** itération.
    """
    if isinstance(noeud, dict):
        return {
            cle: _sans_libelles(valeur)
            for cle, valeur in noeud.items()
            if cle not in ("title", "default")
        }
    if isinstance(noeud, list):
        return [_sans_libelles(element) for element in noeud]
    return noeud


def _schema_allege(cls: type[BaseModel], **options: Any) -> dict[str, Any]:
    """``model_json_schema`` du schéma strict, sans ``title`` ni ``default``."""
    brut = BaseModel.model_json_schema.__func__(cls, **options)
    return _sans_libelles(brut)


@cache
def schema_entree_outil(schema: type[BaseModel]) -> type[BaseModel]:
    """Schéma d'entrée strict pour le modèle, allégé des libellés inutiles.

    Pydantic ignore par défaut les champs non déclarés : un modèle qui écrit
    ``document_name`` au lieu de ``document_nom`` recevait « champ requis » et
    corrigeait à l'aveugle. Le refus explicite (« champ inconnu ») est rendu au
    modèle, qui corrige la bonne clé en un seul tour.

    Un schéma qui déclare **explicitement** ``extra="allow"`` garde son choix :
    les outils d'affichage frontend tolèrent des champs ajoutés par le client,
    et une règle globale ne doit pas le leur retirer.

    La classe dérivée expose aussi un ``model_json_schema`` allégé (voir
    ``_sans_libelles``) : LangChain sérialise le schéma par cette méthode, donc
    le gain vaut aussi pour ce qui part réellement chez le fournisseur. La
    validation, elle, reste celle de la même classe Pydantic : aucun champ
    accepté ou refusé ne change.

    Le résultat est mémorisé : même classe dérivée à chaque appel, donc pas de
    schéma différent d'un tour à l'autre.
    """
    config = dict(schema.model_config)
    if config.get("extra") not in ("forbid", "allow"):
        config["extra"] = "forbid"
    derive = type(
        schema.__name__,
        (schema,),
        {
            "model_config": ConfigDict(**config),
            "__doc__": schema.__doc__,
            "__module__": schema.__module__,
            "model_json_schema": classmethod(_schema_allege),
        },
    )
    return derive


@dataclass(frozen=True)
class TypedTool:
    """Tool typé : nom, description, schéma d'entrée Pydantic, handler.

    ``invoke`` valide le payload via le schéma avant d'appeler le handler —
    la sortie d'un LLM ne doit jamais être consommée sans validation
    (instruction/05 §11 : structured output).
    """

    name: str
    description: str
    handler: Callable[[dict[str, Any]], dict[str, Any]]
    input_schema: type[BaseModel] | None = None
    tags: tuple[str, ...] = field(default=())
    #: Résultat porteur d'images : le pont LangChain renvoie alors un message
    #: **multimodal** (blocs ``image_url``) au lieu d'un JSON. Réservé aux tools
    #: de vision — un contenu binaire glissé dans un JSON serait illisible pour
    #: le modèle.
    multimodal: bool = False

    def invoke(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Valide l'entrée puis exécute le handler.

        Les erreurs métier (``CarsoError``) sont renvoyées comme payload
        ``{ok: false, error: ...}`` pour les appels directs (tests, chemin
        déterministe). Le pont LangChain (``to_langchain_tool``) les convertit
        en ``ToolException`` + ``handle_tool_error`` (doc LangChain : seul
        ``ToolException`` devient un Tool Message ; le reste crash le graphe).
        """
        try:
            if self.input_schema is not None:
                validated = schema_entree_outil(self.input_schema).model_validate(payload)
                payload = validated.model_dump()
            # Garde anti-répétition (un run = un contexte) : un troisème appel
            # identique consécutif est refusé avec un message actionnable. Hors
            # conversation, aucune garde n'est posée. Placée **avant** le
            # handler : rien n'est exécuté deux fois pour rien.
            from app.tools.garde_repetition import verifier_appel

            verifier_appel(self.name, payload)
            resultat = self.handler(payload)
        except CarsoError as erreur:
            return formater_erreur_outil(erreur)
        except PydanticValidationError as erreur:
            return formater_erreur_schema(erreur)
        # Chaîne brute : sérialisation laissée au pont (to_langchain_tool la
        # renvoie telle quelle). Réservé aux stubs d'affichage qui émettent la
        # sentinelle protocole CopilotKit ; les tools métier renvoient un dict.
        if isinstance(resultat, str):
            return resultat
        if isinstance(resultat, dict) and "ok" not in resultat:
            return {"ok": True, **resultat}
        if isinstance(resultat, dict):
            return resultat
        return {"ok": True, "resultat": resultat}


class ToolRegistry:
    """Registre des tools déclarés (par agent ou global). Refuse les doublons."""

    def __init__(self) -> None:
        self._tools: dict[str, TypedTool] = {}

    def register(self, tool: TypedTool) -> TypedTool:
        if tool.name in self._tools:
            msg = f"Tool déjà enregistré: {tool.name!r}"
            raise BusinessValidationError(msg)
        self._tools[tool.name] = tool
        return tool

    def get(self, name: str) -> TypedTool:
        if name not in self._tools:
            msg = f"Tool inconnu: {name!r}"
            raise BusinessValidationError(msg)
        return self._tools[name]

    def names(self) -> list[str]:
        return sorted(self._tools)

    def __len__(self) -> int:
        return len(self._tools)


#: Traduction des codes d'erreur Pydantic en français, pour que l'agent sache
#: **ce qui** est refusé sans avoir à interpréter un message anglais brut.
_MESSAGES_SCHEMA: dict[str, str] = {
    "missing": "champ requis",
    "extra_forbidden": "champ inconnu (aucun champ non prévu n'est accepté)",
    "literal_error": "valeur non autorisée",
    "enum": "valeur non autorisée",
    "uuid_parsing": "identifiant UUID attendu (8-4-4-4-12)",
    "uuid_type": "identifiant UUID attendu",
    "string_type": "texte attendu",
    "string_too_short": "texte trop court",
    "string_too_long": "texte trop long",
    "int_type": "nombre entier attendu",
    "int_parsing": "nombre entier attendu",
    "float_type": "nombre attendu",
    "float_parsing": "nombre attendu",
    "bool_type": "booléen attendu",
    "bool_parsing": "booléen attendu",
    "list_type": "liste attendue",
    "dict_type": "objet attendu",
    "model_type": "objet attendu",
    "date_type": "date attendue (AAAA-MM-JJ)",
    "date_parsing": "date attendue (AAAA-MM-JJ)",
    "date_from_datetime_parsing": "date attendue (AAAA-MM-JJ)",
    "too_short": "trop peu d'éléments",
    "too_long": "trop d'éléments",
    "greater_than": "valeur trop petite",
    "less_than": "valeur trop grande",
    "greater_than_equal": "valeur trop petite",
    "less_than_equal": "valeur trop grande",
}


def _valeur_courte(valeur: Any, limite: int = 120) -> str | None:
    """Valeur reçue, décrite courtement (jamais le contenu complet d'un objet)."""
    if valeur is None:
        return None
    if isinstance(valeur, dict | list | tuple | set | frozenset):
        return f"{type(valeur).__name__} de {len(valeur)} élément(s)"
    texte = " ".join(str(valeur).split())
    return texte[:limite] + ("…" if len(texte) > limite else "")


def _valeurs_attendues(detail: dict[str, Any]) -> str | None:
    """Valeurs acceptées d'un champ à vocabulaire fermé (``Literal``/``enum``)."""
    ctx = detail.get("ctx") or {}
    brute = ctx.get("expected")
    if not isinstance(brute, str):
        return None
    return brute.replace("'", "").replace(" or ", ", ")


def _probleme_lisible(detail: dict[str, Any]) -> str:
    """Problème en français quand le code est connu, message Pydantic sinon."""
    type_ = str(detail.get("type", ""))
    if type_ == "value_error":
        cause = (detail.get("ctx") or {}).get("error")
        if cause is not None:
            return str(cause)
    texte = _MESSAGES_SCHEMA.get(type_, str(detail.get("msg", "entrée invalide")))
    # La **borne** fait partie du problème : « trop d'éléments » sans « 50 au
    # plus » oblige le modèle à deviner la limite qu'il vient de dépasser.
    ctx = detail.get("ctx") or {}
    for cle, gabarit in (("max_length", "({} au plus)"), ("min_length", "({} au moins)")):
        if cle in ctx:
            return f"{texte} {gabarit.format(ctx[cle])}"
    return texte


def _type_recu(valeur: Any) -> str | None:
    """Type Python reçu, pour dire « objet attendu, chaîne reçue » sans devine."""
    if isinstance(valeur, dict):
        return "objet"
    if isinstance(valeur, list):
        return "liste"
    if valeur is None:
        return None
    return type(valeur).__name__


def _erreurs_lisibles(erreur: PydanticValidationError) -> list[dict[str, Any]]:
    """Constats de schéma lisibles : champ, problème, valeurs attendues/reçues."""
    lisibles: list[dict[str, Any]] = []
    for detail in erreur.errors()[:15]:
        champ = ".".join(str(partie) for partie in detail.get("loc", ())) or "(racine)"
        entree: dict[str, Any] = {"champ": champ, "probleme": _probleme_lisible(detail)}
        attendues = _valeurs_attendues(detail)
        if attendues:
            entree["valeurs_attendues"] = attendues
        recu = _type_recu(detail.get("input"))
        if recu is not None:
            entree["type_recu"] = recu
        recue = _valeur_courte(detail.get("input"))
        if recue is not None:
            entree["valeur_recue"] = recue
        lisibles.append(entree)
    return lisibles


def formater_erreur_schema(erreur: PydanticValidationError) -> dict[str, Any]:
    """Payload d'erreur d'une entrée refusée par le schéma d'un tool.

    L'agent reçoit de quoi corriger **sans deviner** : le champ fautif, le
    problème en clair, les valeurs acceptées et la valeur reçue. Le tuple brut de
    Pydantic resterait illisible (et non actionnable) pour un modèle.
    """
    erreurs = _erreurs_lisibles(erreur)
    lignes: list[str] = []
    for item in erreurs[:5]:
        ligne = f"{item['champ']} : {item['probleme']}"
        if item.get("valeurs_attendues"):
            ligne += f" (valeurs acceptées : {item['valeurs_attendues']})"
        lignes.append(ligne)
    total = len(erreur.errors())
    message = "Entrée de tool invalide : " + " ; ".join(lignes)
    if total > len(erreurs):
        message += f" (+{total - len(erreurs)} autre(s) problème(s) de schéma)"
    # Les champs inconnus sont nommés : « champ inconnu » sans le nom oblige le
    # modèle à comparer tout le schéma à la main.
    inconnus = [
        item["champ"]
        for item in erreurs
        if "champ inconnu" in str(item.get("probleme", ""))
    ]
    details_erreur: dict[str, Any] = {"erreurs": erreurs, "action": "corriger_argument"}
    if inconnus:
        details_erreur["champs_inconnus"] = inconnus
    return formater_erreur_outil(
        BusinessValidationError(message, details=details_erreur)
    )


def action_erreur(erreur: CarsoError) -> str:
    """Action attendue du modèle après un échec d'outil.

    Un outil peut imposer son action via ``details["action"]`` (cas d'une limite
    d'environnement : réessayer ne peut pas réussir). Sinon le code d'erreur la
    détermine : argument invalide à corriger, mauvais outil à changer, panne à
    ne pas relancer.
    """
    demandee = erreur.details.get("action")
    if demandee in ACTIONS_ERREUR:
        return str(demandee)
    return _ACTION_PAR_CODE.get(getattr(erreur, "code", ""), "corriger_argument")


def formater_erreur_outil(erreur: CarsoError) -> dict[str, Any]:
    """Payload d'erreur métier (pas de traceback, pas de secret).

    Les ``details`` métier sont inclus : un agent doit savoir **ce qui** est
    refusé (champ invalide, valeurs possibles, format attendu) pour corriger sans
    deviner. Ils ne contiennent ni chemin physique, ni secret, ni trace.

    ``action`` évite la relance à l'aveugle : ``corriger_argument`` (même outil,
    arguments corrigés), ``changer_outil`` (l'outil n'est pas le bon) ou
    ``ne_pas_reessayer`` (l'échec ne dépend pas des arguments).

    ``outils_suivants`` n'est présent que si l'outil le déclare : jamais une
    suggestion inventée par la couche d'erreur.
    """
    charge: dict[str, Any] = {
        "ok": False,
        "error": {
            "code": getattr(erreur, "code", "internal_error"),
            "message": str(erreur),
            "action": action_erreur(erreur),
        },
    }
    if erreur.details:
        charge["error"]["details"] = erreur.details
    suivants = erreur.details.get("outils_suivants")
    if isinstance(suivants, list) and suivants:
        charge["error"]["outils_suivants"] = [str(nom) for nom in suivants]
    return charge


def _contenu_multimodal(resultat: dict[str, Any]) -> list[dict[str, Any]] | None:
    """Blocs de contenu d'un tool de vision : texte + images, ou ``None``.

    Le texte (fiche du document, message) reste un bloc ``text`` : le modèle lit
    **et** le contexte et l'image. Les images voyagent en data-URI, forme
    acceptée par les providers compatibles OpenAI et par Google GenAI. Un
    résultat sans image retombe sur le JSON habituel — jamais de message vide.
    """
    images = resultat.get("images")
    if not isinstance(images, list) or not images:
        return None
    resume = {cle: valeur for cle, valeur in resultat.items() if cle != "images"}
    blocs: list[dict[str, Any]] = [
        {"type": "text", "text": json.dumps(resume, ensure_ascii=False, default=str)}
    ]
    for image in images:
        if not isinstance(image, dict):
            continue
        donnees = image.get("base64")
        mime = str(image.get("mime") or "image/png")
        legende = str(image.get("legende") or "")
        if not donnees:
            continue
        if legende:
            blocs.append({"type": "text", "text": legende})
        blocs.append(
            {
                "type": "image_url",
                "image_url": {"url": f"data:{mime};base64,{donnees}"},
            }
        )
    return blocs if len(blocs) > 1 else None


def _resume_schema(schema: type[BaseModel], limite: int = 1200) -> dict[str, Any]:
    """Forme attendue d'un payload : champs de premier niveau, types, obligatoires.

    Le schéma complet est trop lourd pour un message d'erreur (``generer_document``
    pèse 39 k caractères). Ce qui manque au modèle quand il se trompe, c'est la
    **forme** de l'objet : quels champs existent, lesquels sont obligatoires, et
    qu'une liste de contenus est un tableau de listes, pas un objet racine.
    """
    champs: dict[str, str] = {}
    for nom, champ in schema.model_fields.items():
        annotation = getattr(champ.annotation, "__name__", None) or str(champ.annotation)
        annotation = (
            annotation.replace("list[", "liste de ")
            .replace("dict[", "objet de ")
            .replace("]", "")
        )
        if len(annotation) > 60:
            annotation = "objet"
        champs[nom] = annotation
    requis = sorted(
        nom for nom, champ in schema.model_fields.items() if champ.is_required()
    )
    texte = json.dumps({"champs": champs, "obligatoires": requis}, ensure_ascii=False)
    if len(texte) > limite:
        return {"champs": champs, "obligatoires": requis, "note": "schéma tronqué"}
    return json.loads(texte)


def _erreur_validation_arguments(schema: type[BaseModel]):
    """Rend une erreur de validation LangChain exploitable par le modèle.

    LangChain valide les arguments **avant** d'appeler le tool : quand le modèle
    se trompe de forme, il ne recevait qu'un « Tool input validation error » sans
    le champ fautif ni la forme attendue. Constaté en run réel : sept essais
    identiques d'affilée sur ``remplir_modele``, chacun refusé sans information.

    Le message rendu dit la forme attendue (champs, obligatoires) et le conseil
    de relire la description de l'outil — jamais une trace technique.
    """

    def _rendre(erreur: Any) -> str:
        message = (
            f"Arguments invalides pour {schema.__name__} : la forme attendue est "
            "un objet, pas une liste. Relis la description de l'outil pour les "
            "noms de champs."
        )
        details: dict[str, Any] = {"forme_attendue": _resume_schema(schema)}
        if isinstance(erreur, PydanticValidationError):
            lisible = _erreurs_lisibles(erreur)
            if lisible:
                details["erreurs"] = lisible
                # Le message doit dire la VRAIE cause. Constaté en run réel :
                # un champ trop long (``illustrations.4.items.0.texte``) a reçu
                # « la forme attendue est un objet, pas une liste » — le modèle
                # a réessayé trois fois à l'aveugle avant de trouver. La phrase
                # sur la liste ne vaut que si le payload n'est pas un objet.
                brut = erreur.errors()
                racine_non_objet = any(
                    not detail.get("loc")
                    and (
                        detail.get("type")
                        in {"model_attributes_type", "dict_type", "model_type"}
                        or isinstance(detail.get("input"), (list, tuple))
                    )
                    for detail in brut
                )
                if not racine_non_objet:
                    lignes: list[str] = []
                    for item in lisible[:3]:
                        ligne = f"{item['champ']} : {item['probleme']}"
                        if item.get("valeurs_attendues"):
                            ligne += f" (valeurs acceptées : {item['valeurs_attendues']})"
                        lignes.append(ligne)
                    message = (
                        f"Arguments invalides pour {schema.__name__} : "
                        + " ; ".join(lignes)
                    )
                    if len(brut) > 3:
                        message += f" (+{len(brut) - 3} autre(s) problème(s))"
                    message += ". Corrige ces valeurs d'après la description de l'outil."
        charge = {
            "ok": False,
            "error": {
                "code": "business_validation_error",
                "message": message,
                "action": "corriger_argument",
                "details": details,
            },
        }
        return json.dumps(charge, ensure_ascii=False, default=str)

    return _rendre


def to_langchain_tool(tool: TypedTool) -> Any:
    """Projette un ``TypedTool`` en tool LangChain (usage : deep agents).

    Le tool LangChain porte **exactement** le schéma Pydantic du ``TypedTool`` :
    LangChain valide les arguments du modèle avant d'appeler le handler, et la
    validation est refaite à la frontière par ``TypedTool.invoke`` (défense en
    profondeur). La sortie est sérialisée en JSON, jamais un objet Python
    arbitraire renvoyé au modèle.

    Args:
        tool: tool projet avec un schéma d'entrée Pydantic obligatoire.

    Returns:
        Un ``StructuredTool`` LangChain nommé ``tool.name``.

    Raises:
        ValidationError: tool sans schéma d'entrée — un tool exposé à un LLM
            doit être typé, sans exception.
    """
    if tool.input_schema is None or tool.input_schema is BaseModel:
        msg = (
            f"Le tool {tool.name!r} n'a pas de schéma d'entrée : un tool exposé à "
            "un modèle doit être typé (instruction/05 §11). "
            "Ne jamais passer pydantic.BaseModel lui-même : LangChain plante "
            "sur tool_call_schema (AttributeError: __pydantic_generic_metadata__)."
        )
        raise BusinessValidationError(msg)

    def _run(**kwargs: Any) -> str | list[dict[str, Any]]:
        # invoke() convertit déjà CarsoError → {ok: false} (Tool Message).
        # handle_tool_error ci-dessous ne rattrape QUE ToolException
        # (langchain_core.tools.base.BaseTool.run) — doc officielle : lever
        # ToolException est le seul moyen d'obtenir un ToolMessage
        # ``status="error"`` (au lieu d'un tool call « Terminé » qui a échoué).
        resultat = tool.invoke(kwargs)
        if isinstance(resultat, dict) and resultat.get("ok") is False:
            raise ToolException(json.dumps(resultat, ensure_ascii=False, default=str))
        if isinstance(resultat, str):
            return resultat
        if tool.multimodal:
            contenu = _contenu_multimodal(resultat)
            if contenu is not None:
                return contenu
        return json.dumps(resultat, ensure_ascii=False, default=str)

    from langchain_core.tools import StructuredTool, ToolException

    return StructuredTool.from_function(
        func=_run,
        name=tool.name,
        description=tool.description,
        args_schema=schema_entree_outil(tool.input_schema),
        # Erreur **métier** levée par le handler → ToolException ci-dessus.
        handle_tool_error=True,
        # Arguments invalides (`{}` émis par le modèle) : sans ce drapeau, la
        # validation LangChain lève HORS de `_run` et l'appel se termine sans
        # ``TOOL_CALL_RESULT`` — le modèle réessaie à l'aveugle et le fil garde
        # une carte « en préparation ». Ici, l'erreur devient un ToolMessage
        # ``status="error"`` porteur du schéma attendu.
        #
        # Le message est construit par nous, pas par LangChain : son texte par
        # défaut (« Tool input validation error ») ne dit ni le champ fautif ni
        # la forme attendue, ce qui a produit sept essais identiques en run réel.
        handle_validation_error=_erreur_validation_arguments(tool.input_schema),
    )
