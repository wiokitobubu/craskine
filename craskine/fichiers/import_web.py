"""Ouverture des projets de CRASKINE 1.1 (application web) : fichiers ``.craskine`` et ``.solve``.

CRASKINE 1.1 enregistrait ``{"v": 1, "M": modèle, "BG": fond, "mode": …, "gv": …}``
(les anciens ``.solve`` : le modèle seul). Le modèle y est décrit en
coordonnées globales, dans la position initiale :

- ``bodies`` : solides (``ground`` pour le bâti), masse ``m``, inertie ``J``,
  centre de gravité ``g``, formes ``shapes`` (``line``, ``rect``, ``poly``,
  ``circle``, ``arc``, ``point``) ;
- ``joints`` : liaisons ``rev`` (pivot), ``pri`` (glissière), ``fix``
  (encastrement), ``pg`` (contact ponctuel), ``cl`` (contact linéaire) entre
  les solides ``a`` et ``b``, au point ``p``, axe ``ang`` (°) ; moteur
  ``motor`` sur un pivot : décalage ``q`` (°), vitesse ``w`` (rad/s),
  accélération ``al`` (rad/s²) ;
- ``forces`` : force (``fx``, ``fy``) et couple ``c`` sur un solide, au point ``p``.

Chaque choix de conversion est consigné dans le rapport (une information par
élément concerné) : rien n'est modifié en silence.
"""

from __future__ import annotations

import base64
import binascii
import math
from typing import Any, Dict, List, Optional, Tuple

from ..modele import LoiMouvement, Mecanisme
from ..modele.fond import FondPlan, format_image
from ..modele.solide import ID_BATI, Inertie
from .diagnostics import ErreurLecture, Rapport

TYPES = {"rev": "pivot", "pri": "glissiere", "fix": "encastrement", "pg": "ponctuelle", "cl": "glissiere"}
ARC_SEGMENTS_PAR_TOUR = 48
DUREE_PAR_DEFAUT = 2.0


def est_projet_web(donnees: Any) -> bool:
    """Vrai pour un projet de CRASKINE 1.1 (modèle ``bodies`` / ``joints``, éventuellement sous ``M``)."""
    if not isinstance(donnees, dict):
        return False
    modele = donnees.get("M", donnees)
    return isinstance(modele, dict) and isinstance(modele.get("bodies"), list)


def _nombre(valeur: Any, defaut: float = 0.0) -> float:
    try:
        v = float(valeur)
    except (TypeError, ValueError):
        return defaut
    return v if math.isfinite(v) else defaut


def _point(valeur: Any) -> Optional[Tuple[float, float]]:
    if isinstance(valeur, (list, tuple)) and len(valeur) >= 2:
        x, y = _nombre(valeur[0], math.nan), _nombre(valeur[1], math.nan)
        if math.isfinite(x) and math.isfinite(y):
            return (x, y)
    return None


def _contour(forme: Dict[str, Any], rapport: Rapport, lieu: str) -> Tuple[List[Tuple[float, float]], bool, Optional[Tuple[Tuple[float, float], float]]]:
    """(sommets, fermé, cercle) d'une forme : polyligne en coordonnées globales, ou cercle (centre, rayon)."""
    t = forme.get("t")
    if t == "line":
        a, b = _point(forme.get("a")), _point(forme.get("b"))
        return ([a, b] if a and b else []), False, None
    if t == "rect":
        a, b = _point(forme.get("a")), _point(forme.get("b"))
        if not (a and b):
            return [], False, None
        return [a, (b[0], a[1]), b, (a[0], b[1])], True, None
    if t in ("poly", "pline"):
        sommets = [p for p in (_point(q) for q in forme.get("pts") or []) if p]
        return sommets, t == "poly", None
    if t == "point":
        p = _point(forme.get("p"))
        return ([p] if p else []), False, None
    if t == "circle":
        c, r = _point(forme.get("c")), _nombre(forme.get("r"))
        return [], False, ((c, r) if c and r > 0 else None)
    if t == "arc":
        c, r = _point(forme.get("c")), _nombre(forme.get("r"))
        a0, a1 = _nombre(forme.get("a0")), _nombre(forme.get("a1"))
        if not (c and r > 0):
            return [], False, None
        while a1 < a0:
            a1 += 2 * math.pi
        n = max(2, int(math.ceil((a1 - a0) / (2 * math.pi) * ARC_SEGMENTS_PAR_TOUR)))
        rapport.info("arc_en_polyligne", lieu, segments=n)
        return [(c[0] + r * math.cos(a0 + (a1 - a0) * i / n), c[1] + r * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)], False, None
    rapport.avertissement("forme_ignoree", lieu, forme=str(t)[:20])
    return [], False, None


def _ajouter_formes(m: Mecanisme, solide_id: str, formes: List[Any], rapport: Rapport, lieu: str) -> None:
    for i, forme in enumerate(formes):
        if not isinstance(forme, dict):
            continue
        sommets, ferme, cercle = _contour(forme, rapport, f"{lieu}.shapes[{i}]")
        if cercle is not None:
            (cx, cy), r = cercle
            m.creer_cercle(solide_id, cx, cy, r, rayon_capture=1e-9)
            continue
        precedent = None
        premier = None
        arc = forme.get("t") == "arc"
        for k, (x, y) in enumerate(sommets):
            existants = set(m.solide(solide_id).points)
            point = m._point_en(solide_id, x, y, 1e-9, None)
            if arc and 0 < k < len(sommets) - 1 and point.id not in existants and premier is not None:
                # sommet intermédiaire d'un arc : point de construction, sans pastille ni lettre
                point.auxiliaire = True
                point.nom = f"{premier.nom}·{k}"
            if precedent is not None and precedent.id != point.id:
                m.solide(solide_id).ajouter_segment(precedent.id, point.id)
            premier = premier or point
            precedent = point
        if ferme and premier is not None and precedent is not None and premier.id != precedent.id:
            m.solide(solide_id).ajouter_segment(precedent.id, premier.id)


def _fond(donnees: Any, rapport: Rapport) -> Optional[FondPlan]:
    """Photo de fond de CRASKINE 1.1 : ``{img: data-URL, w, x, y, o}`` (largeur, position, opacité)."""
    if not isinstance(donnees, dict) or not isinstance(donnees.get("img"), str):
        return None
    url = donnees["img"]
    if not url.startswith("data:") or "," not in url:
        rapport.avertissement("fond_ignore", "BG")
        return None
    try:
        octets = base64.b64decode(url.split(",", 1)[1], validate=True)
    except (binascii.Error, ValueError):
        rapport.avertissement("fond_ignore", "BG")
        return None
    nature = format_image(octets)
    if nature is None:
        rapport.avertissement("fond_ignore", "BG")
        return None
    largeur_px, hauteur_px = _taille_image(octets, nature)
    largeur = _nombre(donnees.get("w"), 0.3)
    hauteur = largeur * hauteur_px / max(largeur_px, 1)
    # CRASKINE place le coin supérieur gauche en (x, y) ; CRASKINE 2 repère le coin inférieur gauche
    x, y = _nombre(donnees.get("x")), _nombre(donnees.get("y"))
    return FondPlan(octets, nature, largeur_px, hauteur_px, x, y - hauteur, largeur if largeur > 0 else 0.3,
                    0.0, min(1.0, max(0.0, _nombre(donnees.get("o"), 0.5))), True, "")


def _taille_image(octets: bytes, nature: str) -> Tuple[int, int]:
    """Taille en pixels lue dans l'en-tête PNG ou JPEG (sans Qt : le lecteur n'en dépend pas)."""
    if nature == "png" and len(octets) >= 24:
        return int.from_bytes(octets[16:20], "big"), int.from_bytes(octets[20:24], "big")
    i = 2
    while nature == "jpeg" and i + 9 < len(octets):
        if octets[i] != 0xFF:
            i += 1
            continue
        marque = octets[i + 1]
        longueur = int.from_bytes(octets[i + 2:i + 4], "big")
        if marque in (0xC0, 0xC1, 0xC2):
            return int.from_bytes(octets[i + 7:i + 9], "big"), int.from_bytes(octets[i + 5:i + 7], "big")
        i += 2 + longueur
    return 1, 1


def convertir(donnees: Dict[str, Any], tolerant: bool = False):
    """Projet CRASKINE 1.1 → ``ResultatLecture`` (mécanisme et rapport)."""
    from .lecture import ResultatLecture

    rapport = Rapport()
    rapport.info("projet_craskine_1")
    modele = donnees.get("M", donnees)
    m = Mecanisme(titre=str(modele.get("name") or "")[:200])
    corps = [b for b in modele.get("bodies") or [] if isinstance(b, dict)]
    if not corps:
        rapport.erreur("aucun_solide_web", "bodies")
        raise ErreurLecture("fichier_invalide", rapport, nombre=1)

    ids: Dict[Any, str] = {}
    bati_vu = False
    for i, b in enumerate(corps):
        lieu = f"bodies[{i}]"
        if b.get("ground"):
            ids[b.get("id")] = ID_BATI
            if bati_vu:
                rapport.info("bati_fusionne", lieu, nom=str(b.get("name", ""))[:60])
            bati_vu = True
            _ajouter_formes(m, ID_BATI, b.get("shapes") or [], rapport, lieu)
            continue
        nom = str(b.get("name") or "").strip()[:80] or None
        couleur = b.get("color") if isinstance(b.get("color"), str) and b["color"].startswith("#") else None
        solide = m.creer_solide(nom, couleur.upper() if couleur else None)
        ids[b.get("id")] = solide.id
        _ajouter_formes(m, solide.id, b.get("shapes") or [], rapport, lieu)
        g = _point(b.get("g")) or (0.0, 0.0)
        gx, gy = solide.pose.vers_local(*g)
        solide.inertie = Inertie(max(0.0, _nombre(b.get("m"))), gx, gy, max(0.0, _nombre(b.get("J"))))
    if not bati_vu:
        rapport.avertissement("bati_absent_web")

    for i, j in enumerate(modele.get("joints") or []):
        lieu = f"joints[{i}]"
        if not isinstance(j, dict):
            continue
        type_web = j.get("type")
        a, b, p = ids.get(j.get("a")), ids.get(j.get("b")), _point(j.get("p"))
        if type_web not in TYPES:
            rapport.avertissement("liaison_ignoree", lieu, type=str(type_web)[:20])
            continue
        if a is None or b is None or a == b or p is None:
            rapport.avertissement("liaison_ignoree", lieu, type=str(type_web))
            continue
        options: Dict[str, Any] = {}
        if type_web == "cl":
            options["modele_spatial"] = "appui_plan_y"
            rapport.info("contact_lineaire_en_glissiere", lieu)
        angle = math.radians(_nombre(j.get("ang")))
        nom = str(j.get("name") or "").strip()[:80] or None
        try:
            liaison = m.creer_liaison_en(TYPES[type_web], p[0], p[1], a, b, angle_axe_global=angle, nom=nom, rayon=1e-9, **options)
        except (ValueError, KeyError) as erreur:
            rapport.avertissement("liaison_ignoree", lieu, type=f"{type_web} ({erreur})"[:80])
            continue
        if j.get("motor") and type_web == "rev":
            vitesse, acceleration = _nombre(j.get("w")), _nombre(j.get("al"))
            depart = math.radians(_nombre(j.get("q")))
            if acceleration:
                loi = LoiMouvement("uniformement_accelere", {"acceleration": acceleration, "vitesse_initiale": vitesse, "position_initiale": depart})
            else:
                loi = LoiMouvement("vitesse_constante", {"vitesse": vitesse, "position_initiale": depart})
            m.creer_moteur(liaison.id, loi)

    for i, f in enumerate(modele.get("forces") or []):
        lieu = f"forces[{i}]"
        if not isinstance(f, dict):
            continue
        solide, p = ids.get(f.get("body")), _point(f.get("p"))
        if solide is None or solide == ID_BATI or p is None:
            rapport.avertissement("action_ignoree", lieu)
            continue
        fx, fy, c = _nombre(f.get("fx")), _nombre(f.get("fy")), _nombre(f.get("c"))
        if fx or fy:
            point = m._point_en(solide, p[0], p[1], 1e-9, None)
            m.creer_force(solide, point.id, fx, fy, nom=str(f.get("name") or "")[:80] or None)
        if c:
            m.creer_couple(solide, c)

    for i, d in enumerate(modele.get("dims") or []):
        # cotations de contrôle de CRASKINE 1.1 : deux points du plan, fixes
        a, b = (_point(d.get("a")), _point(d.get("b"))) if isinstance(d, dict) else (None, None)
        if a is None or b is None or math.hypot(b[0] - a[0], b[1] - a[1]) < 1e-12:
            rapport.avertissement("cotation_ignoree", f"dims[{i}]")
            continue
        m.creer_cotation((ID_BATI, a[0], a[1]), (ID_BATI, b[0], b[1]))

    m.etude.pesanteur = bool(donnees.get("gv", 1))
    if donnees.get("mode") == "stat":
        m.etude.inertie = False
        rapport.info("mode_statique_web")
    moteurs = [x for x in m.moteurs.values()]
    vitesse = max((abs(_nombre(x.loi.parametres.get("vitesse"))) for x in moteurs), default=0.0)
    m.etude.type = "cinematique" if moteurs else "statique"
    m.etude.duree = 2 * math.pi / vitesse if vitesse > 0 else DUREE_PAR_DEFAUT
    m.etude.pas = m.etude.duree / 360.0
    fond = _fond(donnees.get("BG"), rapport)
    if fond is not None:
        m.fond = fond
    if rapport.a_des_erreurs and not tolerant:
        raise ErreurLecture("fichier_invalide", rapport, nombre=len(rapport.erreurs))
    return ResultatLecture(m, rapport, 1)
