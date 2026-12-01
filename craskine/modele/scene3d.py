"""Scène 3D d'un mécanisme : les volumes de chaque pièce, de ses axes et du bâti.

Chaque élément est rattaché à un solide : il est décrit dans le repère de ce
solide (x, y) et à sa cote z (profondeur), et suit le solide dans son
mouvement plan (la vue applique la pose calculée à chaque instant).

- pièces mobiles : barre à bouts ronds autour de chaque trait du squelette,
  plaque arrondie autour des points, disque, roue dentée (module et nombre
  de dents de l'engrenage, dents en prise avec la roue voisine), crémaillère,
  bloc pour un coulisseau ;
- liaisons : axe (cylindre) de chaque pivot, traversant les deux pièces ;
  galet d'un poussoir de came ;
- bâti : un socle sous chaque articulation, deux rails le long de chaque
  glissière, un guide sous chaque contact ponctuel, les couronnes fixes.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from ..geometrie import maillage3d as M
from ..geometrie.maillage3d import Maillage
from .geometrie3d import Modele3D, cercle_engrene, couches_detaillees

COULEUR_BATI = "#7F8AA0"
COULEUR_AXE = "#C9D3E0"
COULEUR_RAIL = "#5E6B82"


@dataclass
class Element3D:
    solide: str
    """Solide auquel l'élément est lié (il en suit la pose)."""
    maillage: Maillage
    couleur: str
    role: str
    """``piece``, ``axe``, ``galet``, ``socle``, ``rail``, ``guide``."""
    objet: str
    """Solide ou liaison représenté (sélection, isolement)."""
    confirme: bool = True
    couche: int = 0


def _local(mecanisme, solide_id: str, point_id: str) -> Tuple[float, float]:
    p = mecanisme.solides[solide_id].points[point_id]
    return (p.x, p.y)


def _vers_local(mecanisme, solide_id: str, g: Tuple[float, float]) -> Tuple[float, float]:
    return mecanisme.solides[solide_id].pose.vers_local(*g)


def _segments(solide) -> List[Tuple[Tuple[float, float], Tuple[float, float]]]:
    traits = [((solide.points[a].x, solide.points[a].y), (solide.points[b].x, solide.points[b].y))
              for a, b in solide.segments if a in solide.points and b in solide.points]
    if not traits:
        pts = [(p.x, p.y) for p in solide.points.values()]
        traits = list(zip(pts, pts[1:]))
    return traits


def _profil_roue(mecanisme, solide_id: str, cercle_id: str) -> Optional[Tuple[List[Tuple[float, float]], bool]]:
    """(contour, couronne) d'un cercle qui engrène, dents placées pour être en prise ; ``None`` sinon."""
    solide = mecanisme.solides[solide_id]
    cercle = solide.cercles[cercle_id]
    centre = (solide.points[cercle.centre].x, solide.points[cercle.centre].y)
    for liaison in mecanisme.liaisons.values():
        if liaison.type != "engrenage" or solide_id not in (liaison.solide_a, liaison.solide_b):
            continue
        if cercle_engrene(mecanisme, liaison, solide_id) != cercle_id:
            continue
        cote_a = solide_id == liaison.solide_a
        z = int(round(liaison.z_a if cote_a else liaison.z_b))
        if z < 3:
            return None
        module = liaison.module
        contact = mecanisme.contact(liaison)
        gx, gy = solide.pose.vers_global(*centre)
        direction = math.atan2(contact.point[1] - gy, contact.point[0] - gx) - solide.pose.angle
        pas = 2 * math.pi / z
        couronne = not cote_a and liaison.nature == "interieur"
        # roue A : une dent au point de contact ; roue B : un creux (dent décalée d'un demi-pas)
        phase = direction if cote_a else direction + pas / 2
        if couronne:
            return M.couronne(centre, z, module, phase, 2.5 * module), True
        return M.roue_dentee(centre, z, module, phase), False
    return None


def _profil_cremaillere(mecanisme, solide_id: str, largeur: float, etendue: Optional[float]) -> Optional[List[Tuple[float, float]]]:
    for liaison in mecanisme.liaisons.values():
        if liaison.type == "engrenage" and liaison.nature == "cremaillere" and liaison.solide_b == solide_id:
            solide = mecanisme.solides[solide_id]
            origine = _local(mecanisme, solide_id, liaison.point_b)
            contact = mecanisme.contact(liaison)
            cx, cy = solide.pose.vers_local(*contact.point)
            ux, uy = math.cos(liaison.angle_axe), math.sin(liaison.angle_axe)
            s_contact = (cx - origine[0]) * ux + (cy - origine[1]) * uy
            pas = math.pi * liaison.module
            longueur = max(etendue or 0.0, 12 * pas)
            # normale de la crémaillère tournée vers le pignon : les dents de ce côté
            pa = solide.pose.vers_local(*mecanisme.solides[liaison.solide_a].pose.vers_global(*_local(mecanisme, liaison.solide_a, liaison.point_a)))
            nx, ny = -uy, ux
            direction = liaison.angle_axe if nx * (pa[0] - origine[0]) + ny * (pa[1] - origine[1]) >= 0 else liaison.angle_axe + math.pi
            signe = 1.0 if direction == liaison.angle_axe else -1.0
            return M.cremaillere((origine[0] + signe * 0.0, origine[1]), direction, longueur, liaison.module, max(largeur, 3 * liaison.module), signe * s_contact + pas / 2)
    return None


def construire(mecanisme, modele: Modele3D, etendues: Optional[Dict[str, float]] = None) -> List[Element3D]:
    """Éléments 3D de la scène ; ``etendues`` : course (m) de chaque glissière, pour la longueur des rails."""
    etendues = etendues or {}
    detail = couches_detaillees(mecanisme)
    elements: List[Element3D] = []
    longueur = max(mecanisme.longueur_caracteristique(), 1e-3)

    def piece(sid):
        return modele.pieces.get(sid)

    def cotes(sid: str, noeud: Optional[str] = None) -> Tuple[float, float]:
        p = piece(sid)
        couche = p.couche + (detail.get(noeud, detail.get(sid, 0)) - detail.get(sid, 0) if noeud else 0)
        z0 = modele.z_couche(max(couche, 1))
        return z0, z0 + (p.epaisseur if p else 0.005)

    bati = next((s for s in mecanisme.solides.values() if s.bati), None)

    # -------------------------------------------------------------- pièces mobiles
    for solide in mecanisme.solides_mobiles():
        p = piece(solide.id)
        if p is None:
            continue
        z0, z1 = cotes(solide.id)
        demi = p.largeur / 2.0
        volumes: List[Maillage] = []
        cercles_dessines = set()
        if p.forme == "disque" or (p.forme == "barre" and solide.cercles):
            for cid, cercle in solide.cercles.items():
                c0, c1 = cotes(solide.id, f"{solide.id}#{cid}")
                c1 = c0 + p.epaisseur
                profil = _profil_roue(mecanisme, solide.id, cid)
                centre = _local(mecanisme, solide.id, cercle.centre)
                volumes.append(M.prisme(profil[0] if profil else M.cercle(centre, cercle.rayon, 64), c0, c1))
                cercles_dessines.add(cid)
        if p.forme == "barre":
            volumes += [M.prisme(M.stade(a, b, demi), z0, z1) for a, b in _segments(solide) if math.dist(a, b) > 1e-12]
        elif p.forme == "plaque":
            pts = [(q.x, q.y) for q in solide.points.values()]
            for cercle in solide.cercles.values():
                cx, cy = _local(mecanisme, solide.id, cercle.centre)
                pts += M.cercle((cx, cy), cercle.rayon, 16)
            volumes.append(M.prisme(M.plaque(pts, demi), z0, z1))
        elif p.forme == "bloc":
            profil = _profil_cremaillere(mecanisme, solide.id, p.largeur, etendues.get(solide.id))
            if profil is not None:
                volumes.append(M.prisme(profil, z0, z1))
            else:
                xs = [q.x for q in solide.points.values()] or [0.0]
                ys = [q.y for q in solide.points.values()] or [0.0]
                cote = max(p.largeur, 1e-3)
                volumes.append(M.boite(min(xs) - cote / 2, min(ys) - cote / 2, max(xs) + cote / 2, max(ys) + cote / 2, z0, z1))
        elif p.forme == "disque" and not solide.cercles:
            volumes.append(M.prisme(M.plaque([(q.x, q.y) for q in solide.points.values()], demi), z0, z1))
        if not volumes:  # solide sans trait ni cercle : un petit disque à chaque point
            volumes = [M.cylindre((q.x, q.y), demi, z0, z1) for q in solide.points.values()]
        for volume in volumes:
            elements.append(Element3D(solide.id, volume, solide.couleur, "piece", solide.id, p.confirme, p.couche))

    # ------------------------------------------------------- liaisons et bâti
    pied = -1.5 * modele.epaisseur_max()
    for liaison in mecanisme.liaisons.values():
        sa, sb = mecanisme.solides[liaison.solide_a], mecanisme.solides[liaison.solide_b]
        mobile = sb if not sb.bati else sa
        fixe = sa if sa.bati else (sb if sb.bati else None)
        point_mobile = liaison.point_b if mobile is sb else liaison.point_a
        pm = _local(mecanisme, mobile.id, point_mobile)
        if liaison.type == "pivot":
            axe = modele.axes.get(liaison.id)
            rayon = (axe.diametre if axe else 0.006) / 2.0
            bornes = [cotes(s.id) for s in (sa, sb) if not s.bati]
            if fixe is not None:
                bornes.append((pied, pied))
            zmin = min(b[0] for b in bornes)
            zmax = max(b[1] for b in bornes)
            depasse = 0.6 * modele.epaisseur_max()
            elements.append(Element3D(mobile.id, M.cylindre(pm, rayon, zmin - (0 if fixe else depasse), zmax + depasse, 28),
                                      COULEUR_AXE, "axe", liaison.id, axe.confirme if axe else False))
        if fixe is not None and piece(fixe.id) is not None and piece(fixe.id).forme == "supports":
            pf = _local(mecanisme, fixe.id, liaison.point_a if fixe is sa else liaison.point_b)
            cote = piece(fixe.id).largeur
            confirme = piece(fixe.id).confirme
            if liaison.type in ("pivot", "encastrement"):
                haut = cotes(mobile.id)[0] - modele.jeu
                elements.append(Element3D(fixe.id, M.boite(pf[0] - cote / 2, pf[1] - cote / 2, pf[0] + cote / 2, pf[1] + cote / 2, pied - modele.epaisseur_max(), haut),
                                          COULEUR_BATI, "socle", liaison.id, confirme))
            elif liaison.type in ("glissiere", "ponctuelle"):
                z0, z1 = cotes(mobile.id)
                pm_mobile = piece(mobile.id)
                course = max(etendues.get(mobile.id, 0.0), 0.5 * longueur)
                # angle_axe est donné dans le repère du solide A ; on le veut dans celui du bâti
                direction = liaison.angle_axe if fixe is sa else liaison.angle_axe + mobile.pose.angle - fixe.pose.angle
                if liaison.type == "glissiere":
                    ecart = (pm_mobile.largeur if pm_mobile else cote) / 2 + cote * 0.35
                    for signe in (-1, 1):
                        nx, ny = -math.sin(direction) * signe * ecart, math.cos(direction) * signe * ecart
                        elements.append(Element3D(fixe.id, M.boite_orientee((pf[0] + nx, pf[1] + ny), direction, course + 2 * cote, cote * 0.5, z0 - modele.jeu, z1 + modele.jeu),
                                                  COULEUR_RAIL, "rail", liaison.id, confirme))
                else:
                    nx, ny = -math.sin(direction) * cote * 0.5, math.cos(direction) * cote * 0.5
                    elements.append(Element3D(fixe.id, M.boite_orientee((pf[0] - nx, pf[1] - ny), direction, course + 2 * cote, cote * 0.4, z0, z1),
                                              COULEUR_RAIL, "guide", liaison.id, confirme))
        if liaison.type == "came" and liaison.nature == "galet" and liaison.rayon_galet > 0:
            z0, z1 = cotes(liaison.solide_b)
            elements.append(Element3D(liaison.solide_b, M.cylindre(_local(mecanisme, liaison.solide_b, liaison.point_b), liaison.rayon_galet, z0, z1, 32),
                                      COULEUR_AXE, "galet", liaison.id, True))

    # couronnes fixes (cercles du bâti qui engrènent)
    if bati is not None and piece(bati.id) is not None and piece(bati.id).forme == "supports":
        for cid in bati.cercles:
            profil = _profil_roue(mecanisme, bati.id, cid)
            if profil is None:
                continue
            couche = detail.get(f"{bati.id}#{cid}", 1)
            z0 = modele.z_couche(max(couche, 1))
            elements.append(Element3D(bati.id, M.prisme(profil[0], z0, z0 + modele.epaisseur_max()), COULEUR_BATI, "piece", bati.id, piece(bati.id).confirme, couche))
    return elements
