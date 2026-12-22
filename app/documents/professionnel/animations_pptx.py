"""Transitions et animations PowerPoint natives (OOXML) pour les decks CARSO.

``python-pptx`` ne propose pas d'API pour les animations/transitions : ce module
écrit directement les nœuds PresentationML ``<p:transition>`` et ``<p:timing>``
(compatibles PowerPoint 2010+). Aucune dépendance nouvelle : ``lxml`` est déjà
fourni par ``python-pptx``.
"""

from __future__ import annotations

from lxml import etree

from app.core.errors import ValidationError

from .presentation import Diapositive

P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"

_ORDRE_SLIDE = ("cSld", "clrMapOvr", "transition", "timing", "extLst")


def _p(tag: str, attrib: dict[str, str] | None = None, children: list | None = None):
    element = etree.Element(f"{{{P_NS}}}{tag}")
    for cle, valeur in (attrib or {}).items():
        element.set(cle, str(valeur))
    for enfant in children or []:
        element.append(enfant)
    return element


def _nom_local(element) -> str:
    return etree.QName(element).localname


def _inserer_dans_slide(slide, noeud) -> None:
    """Insère au bon endroit dans ``p:sld`` : cSld, clrMapOvr, transition, timing, extLst."""
    racine = slide._element
    nom = _nom_local(noeud)
    for existant in racine.findall(f"{{{P_NS}}}{nom}"):
        racine.remove(existant)
    rang = _ORDRE_SLIDE.index(nom)
    for enfant in list(racine):
        local = _nom_local(enfant)
        if local in _ORDRE_SLIDE and _ORDRE_SLIDE.index(local) > rang:
            enfant.addprevious(noeud)
            return
    racine.append(noeud)


# --------------------------------------------------------------------------- transitions
_TRANSITIONS = {
    "fade": lambda: _p("fade"),
    "cut": lambda: _p("cut"),
    "push": lambda: _p("push", {"dir": "l"}),
    "wipe": lambda: _p("wipe", {"dir": "l"}),
    "cover": lambda: _p("cover", {"dir": "l"}),
    "split": lambda: _p("split", {"orient": "vert", "dir": "out"}),
    "zoom": lambda: _p("zoom", {"dir": "in"}),
    "dissolve": lambda: _p("dissolve"),
}
_VITESSES = ("slow", "med", "fast")


def appliquer_transition(slide, diapositive: Diapositive) -> None:
    """Pose ``<p:transition>`` sur la diapositive si l'agent en demande une."""
    genre = (diapositive.transition or "").strip().lower()
    if not genre or genre == "none":
        return
    if genre not in _TRANSITIONS:
        raise ValidationError(
            f"Transition PowerPoint inconnue : {genre!r}",
            details={"transitions_disponibles": sorted([*_TRANSITIONS, "none"])},
        )
    vitesse = (diapositive.transition_vitesse or "med").strip().lower()
    if vitesse not in _VITESSES:
        vitesse = "med"
    noeud = _p(
        "transition",
        {"spd": vitesse, "advClick": "1"},
        [_TRANSITIONS[genre]()],
    )
    _inserer_dans_slide(slide, noeud)


# --------------------------------------------------------------------------- animations
#: effect -> (presetID, presetSubtype) — nom affiché dans le volet Animations.
_EFFETS_ENTREE = {
    "appear": (1, 0),
    "fade": (10, 0),
    "wipe": (22, 8),
    "rise": (42, 0),
    "zoom": (53, 16),
}


class _Ids:
    def __init__(self) -> None:
        self.valeur = 0

    def suivant(self) -> int:
        self.valeur += 1
        return self.valeur


def _ctn(
    ids: _Ids,
    attrib: dict[str, str] | None = None,
    delay: str | None = None,
    children: list | None = None,
):
    noeud = _p("cTn", {"id": ids.suivant(), **(attrib or {})})
    if delay is not None:
        noeud.append(_p("stCondLst", children=[_p("cond", {"delay": delay})]))
    if children is not None:
        noeud.append(_p("childTnLst", children=children))
    return noeud


def _cible(spid: int):
    return _p("tgtEl", children=[_p("spTgt", {"spid": spid})])


def _texte_noeud(tag: str, texte: str):
    noeud = _p(tag)
    noeud.text = texte
    return noeud


def _rendre_visible(ids: _Ids, spid: int):
    return _p(
        "set",
        children=[
            _p(
                "cBhvr",
                children=[
                    _ctn(ids, {"dur": "1", "fill": "hold"}, delay="0"),
                    _cible(spid),
                    _p("attrNameLst", children=[_texte_noeud("attrName", "style.visibility")]),
                ],
            ),
            _p("to", children=[_p("strVal", {"val": "visible"})]),
        ],
    )


def _effet_anim(ids: _Ids, spid: int, filtre: str, duree: int):
    return _p(
        "animEffect",
        {"transition": "in", "filter": filtre},
        [_p("cBhvr", children=[_ctn(ids, {"dur": str(duree)}), _cible(spid)])],
    )


def _animer_propriete(
    ids: _Ids, spid: int, prop: str, debut: str, fin: str, duree: int
):
    return _p(
        "anim",
        {"calcmode": "lin", "valueType": "num"},
        [
            _p(
                "cBhvr",
                {"additive": "base"},
                [
                    _ctn(ids, {"dur": str(duree), "fill": "hold"}),
                    _cible(spid),
                    _p("attrNameLst", children=[_texte_noeud("attrName", prop)]),
                ],
            ),
            _p(
                "tavLst",
                children=[
                    _p("tav", {"tm": "0"}, [_p("val", children=[_p("strVal", {"val": debut})])]),
                    _p(
                        "tav",
                        {"tm": "100000"},
                        [_p("val", children=[_p("strVal", {"val": fin})])],
                    ),
                ],
            ),
        ],
    )


def _comportements(ids: _Ids, spid: int, effet: str, duree: int) -> list:
    noeuds = [_rendre_visible(ids, spid)]
    if effet == "appear":
        return noeuds
    if effet == "wipe":
        noeuds.append(_effet_anim(ids, spid, "wipe(left)", duree))
    elif effet == "rise":
        noeuds.append(_animer_propriete(ids, spid, "ppt_y", "#ppt_y+.06", "#ppt_y", duree))
        noeuds.append(_effet_anim(ids, spid, "fade", duree))
    elif effet == "zoom":
        noeuds.append(
            _animer_propriete(ids, spid, "ppt_w", "#ppt_w*0.85", "#ppt_w", duree)
        )
        noeuds.append(
            _animer_propriete(ids, spid, "ppt_h", "#ppt_h*0.85", "#ppt_h", duree)
        )
        noeuds.append(_effet_anim(ids, spid, "fade", duree))
    else:
        noeuds.append(_effet_anim(ids, spid, "fade", duree))
    return noeuds


def _par_effet(
    ids: _Ids,
    spid: int,
    effet: str,
    duree: int,
    type_noeud: str,
    delai: int,
):
    preset_id, sous_type = _EFFETS_ENTREE[effet]
    interieur = _ctn(
        ids,
        {
            "presetID": str(preset_id),
            "presetClass": "entr",
            "presetSubtype": str(sous_type),
            "fill": "hold",
            "nodeType": type_noeud,
        },
        delay="0",
    )
    interieur.append(_p("childTnLst", children=_comportements(ids, spid, effet, duree)))
    return _p(
        "par",
        children=[
            _ctn(
                ids,
                {"fill": "hold"},
                delay=str(delai),
                children=[_p("par", children=[interieur])],
            )
        ],
    )


def _ids_shapes_a_animer(slide) -> list[int]:
    """Shapes visibles à animer, hors fonds plein cadre (image/rectangle)."""
    from .pptx_renderer import HAUTEUR_IN, LARGEUR_IN

    ids: list[int] = []
    aire_slide = LARGEUR_IN * HAUTEUR_IN
    for forme in slide.shapes:
        try:
            largeur = forme.width / 914400
            hauteur = forme.height / 914400
        except (TypeError, ValueError):
            continue
        if largeur >= LARGEUR_IN * 0.92 and hauteur >= HAUTEUR_IN * 0.92:
            continue
        if largeur * hauteur >= aire_slide * 0.85:
            continue
        ids.append(forme.shape_id)
    return ids


def appliquer_animations(slide, diapositive: Diapositive) -> None:
    """Pose ``<p:timing>`` : entrée des shapes de contenu selon la section."""
    effet = (diapositive.animation or "").strip().lower()
    if not effet or effet == "none":
        return
    if effet not in _EFFETS_ENTREE:
        raise ValidationError(
            f"Animation PowerPoint inconnue : {effet!r}",
            details={"animations_disponibles": sorted([*_EFFETS_ENTREE, "none"])},
        )
    declencheur = (diapositive.animation_declencheur or "auto").strip().lower()
    if declencheur not in ("auto", "click"):
        raise ValidationError(
            f"Déclencheur d'animation inconnu : {declencheur!r}",
            details={"declencheurs_disponibles": ["auto", "click"]},
        )
    ids_shapes = _ids_shapes_a_animer(slide)
    if not ids_shapes:
        return
    duree = diapositive.animation_duree_ms or 500
    delai = diapositive.animation_delai_ms or 0
    stagger = diapositive.animation_stagger_ms or 150

    ids = _Ids()
    racine = _p(
        "cTn",
        {
            "id": ids.suivant(),
            "dur": "indefinite",
            "restart": "never",
            "nodeType": "tmRoot",
        },
    )
    principale = _p(
        "cTn", {"id": ids.suivant(), "dur": "indefinite", "nodeType": "mainSeq"}
    )
    id_seq = principale.get("id")
    etapes = []
    if declencheur == "click":
        for index, spid in enumerate(ids_shapes):
            etape = _ctn(ids, {"fill": "hold"}, delay="indefinite")
            etape.append(
                _p(
                    "childTnLst",
                    children=[
                        _par_effet(
                            ids,
                            spid,
                            effet,
                            duree,
                            "clickEffect",
                            delai if index == 0 else 0,
                        )
                    ],
                )
            )
            etapes.append(_p("par", children=[etape]))
    else:
        etape = _p("cTn", {"id": ids.suivant(), "fill": "hold"})
        etape.append(
            _p(
                "stCondLst",
                children=[
                    _p("cond", {"delay": "indefinite"}),
                    _p("cond", {"evt": "onBegin", "delay": "0"}, [_p("tn", {"val": id_seq})]),
                ],
            )
        )
        etape.append(
            _p(
                "childTnLst",
                children=[
                    _par_effet(
                        ids,
                        spid,
                        effet,
                        duree,
                        "afterEffect",
                        delai + index * (duree + stagger),
                    )
                    for index, spid in enumerate(ids_shapes)
                ],
            )
        )
        etapes.append(_p("par", children=[etape]))

    principale.append(_p("childTnLst", children=etapes))

    def cible_slide():
        return _p("tgtEl", children=[_p("sldTgt")])

    sequence = _p(
        "seq",
        {"concurrent": "1", "nextAc": "seek"},
        [
            principale,
            _p(
                "prevCondLst",
                children=[
                    _p("cond", {"evt": "onPrev", "delay": "0"}, [cible_slide()])
                ],
            ),
            _p(
                "nextCondLst",
                children=[
                    _p("cond", {"evt": "onNext", "delay": "0"}, [cible_slide()])
                ],
            ),
        ],
    )
    racine.append(_p("childTnLst", children=[sequence]))
    timing = _p("timing", children=[_p("tnLst", children=[_p("par", children=[racine])])])
    _inserer_dans_slide(slide, timing)
