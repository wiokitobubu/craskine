"""Assistant de correction : diagnostic de cohérence mécanique et corrections vérifiées.

Repris de CRASKINE 1.1. L'assistant examine le mécanisme et, pour chaque
problème, propose des corrections. **Chaque correction est essayée sur une
copie et vérifiée par une nouvelle analyse avant d'être proposée** : on ne
propose que ce qui améliore réellement la situation.

Constats :

- solides qui ne sont reliés au bâti ni directement ni par d'autres solides ;
- mobilités sans moteur (mécanisme libre, ou en partie) ;
- moteurs en trop (pilotages redondants ou contradictoires) ;
- liaisons surabondantes (hyperstatisme), à retirer ou à remplacer par une
  liaison plus libre ;
- configuration non assemblée (liaisons non refermées) ;
- départ dans une configuration singulière ;
- plage d'angle du moteur au-delà de laquelle le mécanisme se bloque.

Aucune dépendance à l'interface : les textes sont des codes traduits par
l'interface, comme pour les autres messages du calcul.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np

from ..modele import LoiMouvement, Mecanisme
from ..modele.solide import ID_BATI
from .configuration import coordonnee_liaison, refermer, regler_liaison, residu_de_fermeture
from .topologie import analyser_topologie

TOLERANCE_FERMETURE = 1e-9
MAX_CORRECTIONS = 3


@dataclass
class Correction:
    code: str
    """Clé du texte de la correction (``assistant.correction.<code>``)."""
    parametres: Dict[str, object]
    appliquer: Callable[[Mecanisme], None]
    """Modifie le mécanisme donné (toujours une copie, ou le modèle sous annulation)."""


@dataclass
class Constat:
    gravite: str
    """``erreur``, ``attention`` ou ``info``."""
    code: str
    parametres: Dict[str, object] = field(default_factory=dict)
    objets: List[Tuple[str, str]] = field(default_factory=list)
    """(genre, identifiant) des éléments en cause, pour les désigner sur le schéma."""
    corrections: List[Correction] = field(default_factory=list)


def _bilan(m: Mecanisme):
    try:
        return analyser_topologie(m)
    except Exception:  # noqa: BLE001 - un modèle incohérent ne doit pas faire échouer le diagnostic
        return None


def _essayer(m: Mecanisme, appliquer: Callable[[Mecanisme], None]):
    """(copie corrigée, bilan) si la correction s'applique sans erreur, sinon ``None``."""
    copie = m.copie()
    try:
        appliquer(copie)
    except (ValueError, KeyError):
        return None
    if copie.erreurs():
        return None
    bilan = _bilan(copie)
    return (copie, bilan) if bilan is not None else None


def _hyperstatiques(bilan) -> List[str]:
    """Identifiants des liaisons qui participent à l'hyperstatisme (selon l'analyse topologique)."""
    try:
        return [getattr(d, "liaison", d) for d in bilan.liaisons_hyperstatiques()]
    except (AttributeError, TypeError):
        return []


def _relies_au_bati(m: Mecanisme) -> set:
    voisins: Dict[str, set] = {}
    for liaison in m.liaisons.values():
        voisins.setdefault(liaison.solide_a, set()).add(liaison.solide_b)
        voisins.setdefault(liaison.solide_b, set()).add(liaison.solide_a)
    vus, file = {ID_BATI}, [ID_BATI]
    while file:
        s = file.pop()
        for v in voisins.get(s, ()):
            if v not in vus:
                vus.add(v)
                file.append(v)
    return vus


def _loi_par_defaut(liaison) -> LoiMouvement:
    if liaison.type == "glissiere":
        return LoiMouvement("vitesse_constante", {"vitesse": 0.05})
    return LoiMouvement("vitesse_constante", {"vitesse": 2 * math.pi})


def diagnostiquer(m: Mecanisme) -> List[Constat]:
    constats: List[Constat] = []
    for probleme in m.erreurs():
        constats.append(Constat("erreur", "modele_invalide", {"probleme": probleme.code, "objet": probleme.objet}))
    if constats:
        return constats  # un modèle invalide se corrige d'abord dans ses propriétés
    mobiles = m.solides_mobiles()
    if not mobiles:
        return [Constat("info", "vide")]

    # -- solides non reliés au bâti ------------------------------------------------
    relies = _relies_au_bati(m)
    for solide in mobiles:
        if solide.id in relies:
            continue
        corrections: List[Correction] = []
        points = [solide.pose.vers_global(p.x, p.y) for p in solide.points.values()]
        meilleur: Optional[Tuple[float, str, Tuple[float, float]]] = None
        for autre in m.solides.values():
            if autre.id not in relies:
                continue
            for q in autre.points.values():
                g = autre.pose.vers_global(q.x, q.y)
                for p in points:
                    d = math.dist(p, g)
                    if meilleur is None or d < meilleur[0]:
                        meilleur = (d, autre.id, g)
        if meilleur is not None and meilleur[0] <= 0.02 * max(m.longueur_caracteristique(), 1e-3):
            _, autre_id, (gx, gy) = meilleur
            corrections.append(Correction("relier_pivot", {"solide": solide.nom, "autre": m.solides[autre_id].nom},
                                          lambda c, s=solide.id, a=autre_id, x=gx, y=gy: c.creer_liaison_en("pivot", x, y, a, s, rayon=0.02 * max(c.longueur_caracteristique(), 1e-3))))
        if points:
            proche = min(points, key=lambda p: math.hypot(*p))
            corrections.append(Correction("relier_bati", {"solide": solide.nom},
                                          lambda c, s=solide.id, p=proche: c.creer_liaison_en("pivot", p[0], p[1], ID_BATI, s)))
        verifiees = [cor for cor in corrections if (r := _essayer(m, cor.appliquer)) is not None and len(_relies_au_bati(r[0])) > len(relies)]
        constats.append(Constat("erreur", "non_relie", {"solide": solide.nom}, [("solide", solide.id)], verifiees[:MAX_CORRECTIONS]))
    if any(c.code == "non_relie" for c in constats):
        return constats

    bilan = _bilan(m)
    if bilan is None:
        return constats + [Constat("erreur", "analyse_impossible")]

    # -- mobilités et moteurs -------------------------------------------------------
    moteurs = [x for x in m.moteurs.values() if x.actif]
    if bilan.mobilite_libre > 0 and m.etude.type == "cinematique":
        corrections = []
        candidates = sorted(
            (l for l in m.liaisons.values() if l.PILOTAGE is not None and m.moteur_de_liaison(l.id) is None),
            key=lambda l: (ID_BATI not in (l.solide_a, l.solide_b), l.id),
        )
        bloquantes: List[Correction] = []
        for liaison in candidates:
            essai = _essayer(m, lambda c, lid=liaison.id: c.creer_moteur(lid, _loi_par_defaut(c.liaisons[lid])))
            if essai is None or essai[1].mobilite_libre >= bilan.mobilite_libre or essai[1].proche_singularite:
                continue
            correction = Correction("motoriser", {"liaison": liaison.nom},
                                    lambda c, lid=liaison.id: c.creer_moteur(lid, _loi_par_defaut(c.liaisons[lid])))
            # un moteur qui ne peut pas faire un tour complet bloquerait l'étude : proposé seulement à défaut d'autre
            if liaison.type == "pivot" and plage_du_moteur(essai[0], liaison.id, pas_deg=10.0) is not None:
                bloquantes.append(correction)
            else:
                corrections.append(correction)
            if len(corrections) >= MAX_CORRECTIONS:
                break
        corrections = (corrections or bloquantes)[:MAX_CORRECTIONS]
        code = "libre" if not moteurs else "hypostatique"
        constats.append(Constat("attention", code, {"mobilite": bilan.mobilite, "moteurs": len(moteurs), "libres": bilan.mobilite_libre}, [], corrections))
    if bilan.moteurs_surabondants > 0:
        corrections = []
        for moteur in moteurs:
            essai = _essayer(m, lambda c, mid=moteur.id: c.supprimer_moteur(mid))
            if essai is not None and essai[1].moteurs_surabondants < bilan.moteurs_surabondants and essai[1].mobilite_libre == 0:
                corrections.append(Correction("retirer_moteur", {"moteur": moteur.nom}, lambda c, mid=moteur.id: c.supprimer_moteur(mid)))
        constats.append(Constat("attention", "surpilote", {"mobilite": bilan.mobilite, "moteurs": len(moteurs)},
                                [("moteur", x.id) for x in moteurs], corrections[:MAX_CORRECTIONS]))

    # -- hyperstatisme --------------------------------------------------------------
    if bilan.hyperstatisme > 0:
        corrections = []
        for liaison in m.liaisons.values():
            essai = _essayer(m, lambda c, lid=liaison.id: c.supprimer_liaison(lid))
            if essai is not None and essai[1].hyperstatisme < bilan.hyperstatisme and essai[1].mobilite == bilan.mobilite:
                corrections.append(Correction("retirer_liaison", {"liaison": liaison.nom}, lambda c, lid=liaison.id: c.supprimer_liaison(lid)))
            plus_libre = {"encastrement": "pivot", "glissiere": "ponctuelle", "pivot": "ponctuelle"}.get(liaison.type)
            if plus_libre is not None:
                essai = _essayer(m, lambda c, lid=liaison.id, t=plus_libre: c.changer_type_liaison(lid, t))
                if essai is not None and essai[1].hyperstatisme < bilan.hyperstatisme and essai[1].mobilite == bilan.mobilite:
                    corrections.append(Correction("remplacer_liaison", {"liaison": liaison.nom, "type": plus_libre},
                                                  lambda c, lid=liaison.id, t=plus_libre: c.changer_type_liaison(lid, t)))
            if len(corrections) >= MAX_CORRECTIONS:
                break
        constats.append(Constat("attention", "hyperstatique", {"h": bilan.hyperstatisme},
                                [("liaison", l) for l in _hyperstatiques(bilan)][:6], corrections))

    # -- assemblage et singularité ---------------------------------------------------
    if residu_de_fermeture(m) > TOLERANCE_FERMETURE * max(m.longueur_caracteristique(), 1e-3):
        corrections = [Correction("refermer", {}, lambda c: (refermer(c) or None))]
        essai = _essayer(m, lambda c: refermer(c))
        constats.append(Constat("erreur", "non_assemble", {}, [], corrections if essai is not None and residu_de_fermeture(essai[0]) <= TOLERANCE_FERMETURE * max(m.longueur_caracteristique(), 1e-3) else []))
    if bilan.proche_singularite:
        constats.append(Constat("attention", "singulier", {}, [("moteur", x.id) for x in moteurs]))

    # -- plage atteignable du moteur -------------------------------------------------
    for moteur in moteurs:
        liaison = m.liaisons.get(moteur.liaison)
        if liaison is None or liaison.type != "pivot" or moteur.loi.type != "vitesse_constante":
            continue
        plage = plage_du_moteur(m, liaison.id)
        if plage is None:
            continue
        bas, haut = plage
        vitesse = float(moteur.loi.parametres.get("vitesse", 0.0))
        demande = vitesse * m.etude.duree
        depart = coordonnee_liaison(m, liaison.id)
        limite = haut - depart if vitesse > 0 else depart - bas
        if abs(demande) > limite + 1e-9 and vitesse != 0.0:
            duree = max(limite / abs(vitesse) * 0.98, m.etude.pas)
            constats.append(Constat("attention", "plage_moteur",
                                    {"moteur": moteur.nom, "bas": f"{math.degrees(bas):.0f}", "haut": f"{math.degrees(haut):.0f}"},
                                    [("moteur", moteur.id)],
                                    [Correction("limiter_duree", {"duree": f"{duree:.3g}"}, lambda c, d=duree: setattr(c.etude, "duree", d))]))

    if not constats:
        constats.append(Constat("info", "coherent", {"mobilite": bilan.mobilite, "moteurs": len(moteurs), "h": bilan.hyperstatisme}))
    ordre = {"erreur": 0, "attention": 1, "info": 2}
    constats.sort(key=lambda c: ordre[c.gravite])
    return constats


def plage_du_moteur(m: Mecanisme, liaison_id: str, pas_deg: float = 5.0) -> Optional[Tuple[float, float]]:
    """(bas, haut) : angles de la liaison motorisée que le mécanisme peut atteindre depuis sa position.

    ``None`` si un tour complet est possible dans les deux sens (aucune limite).
    """
    depart = coordonnee_liaison(m, liaison_id)
    limites = []
    for sens in (1.0, -1.0):
        copie = m.copie()
        atteint = depart
        bloque = False
        for k in range(1, int(360 / pas_deg) + 1):
            angle = depart + sens * math.radians(pas_deg * k)
            if not regler_liaison(copie, liaison_id, angle):
                bloque = True
                break
            atteint = angle
        if not bloque:
            return None
        limites.append(atteint)
    return (min(limites), max(limites))
