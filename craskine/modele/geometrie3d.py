"""Représentation 3D d'un mécanisme plan : les dimensions que le schéma 2D ne contient pas.

Un schéma cinématique donne les longueurs et les positions des points dans
le plan du mouvement ; il ne dit rien de l'épaisseur des pièces, de leur
largeur, du diamètre des axes ni de l'ordre des pièces dans la profondeur.
Ces dimensions sont donc **demandées** à l'utilisateur :

- ``proposer`` calcule des valeurs de départ raisonnables (proportionnées
  au mécanisme) et les marque « à confirmer » (``confirme = False``) ;
- tant qu'une pièce n'est pas confirmée, la vue 3D la montre translucide et
  le signale : la géométrie proposée n'est pas présentée comme réelle.

Les couches (profondeur, axe z) : deux solides en contact dans le plan
(engrenage, came, contact ponctuel) partagent la même couche ; deux solides
articulés (pivot, glissière, encastrement) sont sur des couches différentes,
l'axe les traversant toutes deux.

Ce module ne fait aucun calcul de mouvement : la vue 3D rejoue le mouvement
plan calculé par l'étude. Il n'existe pas de simulation dynamique 3D.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from typing import Dict, List, Optional, Set

FORMES = ("barre", "plaque", "disque", "bloc")
"""Formes d'une pièce mobile : barre à bouts ronds, plaque arrondie autour de ses points, disque, bloc."""
FORMES_BATI = ("supports", "masque")
"""Le bâti : des socles sous ses articulations et des rails sous ses glissières, ou rien."""

LIAISONS_CONTACT = ("engrenage", "came", "ponctuelle")
"""Liaisons dont les deux solides travaillent dans la même couche."""


@dataclass
class Piece3D:
    """Dimensions 3D d'un solide (unités SI)."""

    forme: str = "barre"
    epaisseur: float = 0.005
    """Épaisseur dans la profondeur (m)."""
    largeur: float = 0.010
    """Largeur d'une barre, marge d'une plaque, côté d'un bloc (m)."""
    couche: int = 1
    """Rang dans la profondeur (0 : le bâti)."""
    confirme: bool = False
    """Vrai quand l'utilisateur a validé ces dimensions ; faux : proposées, à confirmer."""


@dataclass
class Axe3D:
    """Axe matériel d'une liaison (pivot) : son diamètre (m)."""

    diametre: float = 0.006
    confirme: bool = False


@dataclass
class Modele3D:
    pieces: Dict[str, Piece3D] = field(default_factory=dict)
    axes: Dict[str, Axe3D] = field(default_factory=dict)
    jeu: float = 0.002
    """Espace entre deux couches (m)."""

    def copie(self) -> "Modele3D":
        return Modele3D({k: replace(v) for k, v in self.pieces.items()}, {k: replace(v) for k, v in self.axes.items()}, self.jeu)

    def a_confirmer(self) -> List[str]:
        """Identifiants des solides et liaisons dont les dimensions sont encore proposées."""
        return [k for k, p in self.pieces.items() if not p.confirme] + [k for k, a in self.axes.items() if not a.confirme]

    def tout_confirmer(self) -> None:
        for p in self.pieces.values():
            p.confirme = True
        for a in self.axes.values():
            a.confirme = True

    def epaisseur_max(self) -> float:
        return max((p.epaisseur for p in self.pieces.values()), default=0.005)

    def z_couche(self, couche: int) -> float:
        """Cote z (m) de la face arrière d'une couche ; la couche 1 commence en z = 0."""
        return (couche - 1) * (self.epaisseur_max() + self.jeu)


# ------------------------------------------------------------------ propositions

def cercle_engrene(mecanisme, liaison, solide_id: str) -> Optional[str]:
    """Cercle (primitif) du solide qui engrène dans cette liaison : celui centré sur son point de liaison."""
    solide = mecanisme.solides[solide_id]
    point = liaison.point_a if solide_id == liaison.solide_a else liaison.point_b
    if liaison.type == "came":
        return liaison.cercle if solide_id == liaison.solide_a else None
    if liaison.type != "engrenage" or (liaison.nature == "cremaillere" and solide_id == liaison.solide_b):
        return None
    z = liaison.z_a if solide_id == liaison.solide_a else liaison.z_b
    rayon = liaison.module * z / 2.0
    candidats = [c for c in solide.cercles.values() if c.centre == point]
    if not candidats:
        return None
    return min(candidats, key=lambda c: abs(c.rayon - rayon)).id


def couches_detaillees(mecanisme) -> Dict[str, int]:
    """Couche de chaque solide (clé ``S1``) et de chacun de ses cercles (clé ``S1#C2``).

    Deux cercles en prise (engrenage, came) et deux solides en contact
    ponctuel partagent une couche ; deux solides articulés, ou deux cercles
    d'un même solide, occupent des couches différentes. Le bâti est en
    couche 0, mais ses cercles (couronne fixe) prennent la couche de leurs roues.
    """
    noeuds: List[str] = []
    for solide in mecanisme.solides.values():
        noeuds.append(solide.id)
        noeuds.extend(f"{solide.id}#{c}" for c in solide.cercles)
    parent: Dict[str, str] = {n: n for n in noeuds}

    def racine(n: str) -> str:
        while parent[n] != n:
            parent[n] = parent[parent[n]]
            n = parent[n]
        return n

    def unir(a: str, b: str) -> None:
        parent[racine(a)] = racine(b)

    bati = next((s.id for s in mecanisme.solides.values() if s.bati), None)
    for solide in mecanisme.solides.values():  # un solide et son premier cercle : même couche
        if solide.cercles and not solide.bati:
            unir(solide.id, f"{solide.id}#{next(iter(solide.cercles))}")

    def noeud(liaison, solide_id: str) -> str:
        cercle = cercle_engrene(mecanisme, liaison, solide_id)
        return f"{solide_id}#{cercle}" if cercle else solide_id

    contacts = [l for l in mecanisme.liaisons.values() if l.type in LIAISONS_CONTACT]
    for liaison in contacts:
        a, b = noeud(liaison, liaison.solide_a), noeud(liaison, liaison.solide_b)
        if bati in (a, b):  # contact sur le bâti lui-même (rail, plan) : rien à unir
            continue
        unir(a, b)
    voisins: Dict[str, Set[str]] = {}

    def separer(a: str, b: str) -> None:
        ra, rb = racine(a), racine(b)
        if ra != rb:
            voisins.setdefault(ra, set()).add(rb)
            voisins.setdefault(rb, set()).add(ra)

    for liaison in mecanisme.liaisons.values():
        if liaison.type not in LIAISONS_CONTACT:
            separer(liaison.solide_a, liaison.solide_b)
    for solide in mecanisme.solides.values():
        cercles = [f"{solide.id}#{c}" for c in solide.cercles]
        for i, a in enumerate(cercles):
            for b in cercles[i + 1:]:
                separer(a, b)
    groupe_bati = racine(bati) if bati is not None else None
    ordre: List[str] = []
    if groupe_bati is not None:
        file, vus = [groupe_bati], {groupe_bati}
        while file:
            g = file.pop(0)
            ordre.append(g)
            for v in sorted(voisins.get(g, ())):
                if v not in vus:
                    vus.add(v)
                    file.append(v)
    ordre += sorted({racine(n) for n in noeuds} - set(ordre))
    couches: Dict[str, int] = {}
    for g in ordre:
        if g == groupe_bati:
            couches[g] = 0
            continue
        prises = {couches[v] for v in voisins.get(g, ()) if v in couches}
        couche = 1
        while couche in prises:
            couche += 1
        couches[g] = couche
    return {n: couches[racine(n)] for n in noeuds}


def _couches(mecanisme) -> Dict[str, int]:
    detail = couches_detaillees(mecanisme)
    return {sid: detail[sid] for sid in mecanisme.solides}


def _forme(mecanisme, solide) -> str:
    if any(l.type == "glissiere" and l.solide_b == solide.id and mecanisme.solides[l.solide_a].bati for l in mecanisme.liaisons.values()):
        return "bloc"
    if solide.cercles and len(solide.points) <= 2 + len(solide.cercles):
        return "disque"
    points = [(p.x, p.y) for p in solide.points.values()]
    if len(points) >= 3:
        (x0, y0), (x1, y1) = points[0], points[1]
        for x2, y2 in points[2:]:
            if abs((x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)) > 1e-12:
                return "plaque"
    return "barre"


def proposer(mecanisme, existant: Optional[Modele3D] = None) -> Modele3D:
    """Dimensions proposées pour chaque solide et chaque pivot, « à confirmer ».

    Les dimensions déjà confirmées dans ``existant`` sont conservées telles
    quelles ; les solides et liaisons disparus sont oubliés.
    """
    longueur = max(mecanisme.longueur_caracteristique(), 1e-3)
    largeur = _arrondi(0.08 * longueur)
    epaisseur = _arrondi(0.4 * largeur)
    diametre = _arrondi(0.55 * largeur)
    couches = _couches(mecanisme)
    modele = Modele3D(jeu=_arrondi(0.35 * epaisseur))
    for solide in mecanisme.solides.values():
        ancienne = existant.pieces.get(solide.id) if existant is not None else None
        if ancienne is not None and ancienne.confirme:
            modele.pieces[solide.id] = replace(ancienne)
            continue
        if solide.bati:
            modele.pieces[solide.id] = Piece3D("supports", epaisseur, largeur, 0, False)
            continue
        forme = _forme(mecanisme, solide)
        modele.pieces[solide.id] = Piece3D(forme, epaisseur * (1.6 if forme == "bloc" else 1.0), largeur * (1.4 if forme == "bloc" else 1.0), max(1, couches[solide.id]), False)
    for liaison in mecanisme.liaisons.values():
        if liaison.type not in ("pivot",):
            continue
        ancien = existant.axes.get(liaison.id) if existant is not None else None
        modele.axes[liaison.id] = replace(ancien) if ancien is not None and ancien.confirme else Axe3D(diametre, False)
    if existant is not None and existant.pieces and all(p.confirme for p in existant.pieces.values()):
        modele.jeu = existant.jeu
    return modele


def _arrondi(valeur: float) -> float:
    """Valeur « de bureau d'études » : 1, 2 ou 5 × 10ⁿ au plus proche (en mètres)."""
    if valeur <= 0.0:
        return 0.001
    exposant = math.floor(math.log10(valeur))
    base = valeur / 10 ** exposant
    pas = min((1.0, 2.0, 2.5, 5.0, 10.0), key=lambda p: abs(p - base))
    return round(pas * 10 ** exposant, 6)
