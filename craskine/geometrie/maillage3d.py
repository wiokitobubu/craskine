"""Volumes des pièces pour la représentation 3D : prismes extrudés dans la profondeur (axe z).

Chaque pièce est un *prisme* : un contour plan (dans le repère du solide)
extrudé entre deux cotes z. Les faces sont des polygones (pas des
triangles) : la vue les dessine directement, et un contour non convexe
(roue dentée) reste une seule face.

Contours disponibles : barre à bouts ronds autour d'un segment, plaque
arrondie autour d'un nuage de points (enveloppe convexe épaissie), disque,
roue dentée (module, nombre de dents, phase), couronne à denture intérieure,
crémaillère, rectangle.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

import numpy as np

Point2 = Tuple[float, float]


@dataclass
class Maillage:
    """Sommets (N × 3) et faces (listes d'indices, sens trigonométrique vu de l'extérieur)."""

    sommets: np.ndarray
    faces: List[np.ndarray]

    @property
    def nb_faces(self) -> int:
        return len(self.faces)


def _sens_direct(contour: np.ndarray) -> np.ndarray:
    """Contour orienté dans le sens trigonométrique (aire signée positive)."""
    x, y = contour[:, 0], contour[:, 1]
    aire = 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))
    return contour if aire >= 0 else contour[::-1]


def prisme(contour: Sequence[Point2], z0: float, z1: float) -> Maillage:
    """Extrusion d'un contour fermé entre z0 et z1 : deux faces planes et une face par côté."""
    c = _sens_direct(np.asarray(contour, dtype=float))
    n = len(c)
    bas = np.column_stack([c, np.full(n, z0)])
    haut = np.column_stack([c, np.full(n, z1)])
    sommets = np.vstack([bas, haut])
    faces = [np.arange(n)[::-1], np.arange(n, 2 * n)]  # dessous vers −z, dessus vers +z
    for i in range(n):
        j = (i + 1) % n
        faces.append(np.array([i, j, n + j, n + i]))
    return Maillage(sommets, faces)


def fusionner(maillages: Sequence[Maillage]) -> Maillage:
    sommets, faces, decalage = [], [], 0
    for m in maillages:
        sommets.append(m.sommets)
        faces.extend(f + decalage for f in m.faces)
        decalage += len(m.sommets)
    return Maillage(np.vstack(sommets) if sommets else np.zeros((0, 3)), faces)


# --------------------------------------------------------------------- contours

def _arc(cx: float, cy: float, r: float, a0: float, a1: float, n: int) -> List[Point2]:
    return [(cx + r * math.cos(a0 + (a1 - a0) * k / n), cy + r * math.sin(a0 + (a1 - a0) * k / n)) for k in range(n + 1)]


def stade(a: Point2, b: Point2, demi_largeur: float, pas_arc: int = 12) -> List[Point2]:
    """Barre à bouts ronds autour du segment ab."""
    angle = math.atan2(b[1] - a[1], b[0] - a[0])
    contour = _arc(b[0], b[1], demi_largeur, angle - math.pi / 2, angle + math.pi / 2, pas_arc)
    contour += _arc(a[0], a[1], demi_largeur, angle + math.pi / 2, angle + 3 * math.pi / 2, pas_arc)
    return contour


def cercle(c: Point2, r: float, n: int = 48) -> List[Point2]:
    return [(c[0] + r * math.cos(2 * math.pi * k / n), c[1] + r * math.sin(2 * math.pi * k / n)) for k in range(n)]


def rectangle(xmin: float, ymin: float, xmax: float, ymax: float) -> List[Point2]:
    return [(xmin, ymin), (xmax, ymin), (xmax, ymax), (xmin, ymax)]


def enveloppe_convexe(points: Sequence[Point2]) -> List[Point2]:
    """Enveloppe convexe (algorithme de la chaîne monotone), sens trigonométrique."""
    pts = sorted(set((round(x, 12), round(y, 12)) for x, y in points))
    if len(pts) <= 2:
        return list(pts)

    def croix(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    bas: List[Point2] = []
    for p in pts:
        while len(bas) >= 2 and croix(bas[-2], bas[-1], p) <= 0:
            bas.pop()
        bas.append(p)
    haut: List[Point2] = []
    for p in reversed(pts):
        while len(haut) >= 2 and croix(haut[-2], haut[-1], p) <= 0:
            haut.pop()
        haut.append(p)
    return bas[:-1] + haut[:-1]


def plaque(points: Sequence[Point2], marge: float, pas_arc: int = 8) -> List[Point2]:
    """Plaque arrondie : l'enveloppe convexe des points, épaissie de ``marge`` tout autour."""
    env = enveloppe_convexe(points)
    if len(env) == 1:
        return cercle(env[0], marge)
    if len(env) == 2:
        return stade(env[0], env[1], marge)
    contour: List[Point2] = []
    n = len(env)
    for i in range(n):
        p, precedent, suivant = env[i], env[i - 1], env[(i + 1) % n]
        a0 = math.atan2(p[1] - precedent[1], p[0] - precedent[0]) - math.pi / 2
        a1 = math.atan2(suivant[1] - p[1], suivant[0] - p[0]) - math.pi / 2
        while a1 < a0:
            a1 += 2 * math.pi
        contour += _arc(p[0], p[1], marge, a0, a1, max(2, int(pas_arc * (a1 - a0) / (math.pi / 2))))
    return contour


def roue_dentee(c: Point2, dents: int, module: float, phase: float = 0.0, interieure: bool = False) -> List[Point2]:
    """Profil d'une roue à denture droite : saillie m, creux 1,25·m, dent centrée sur ``phase`` (rad).

    ``interieure`` : profil intérieur d'une couronne (les dents pointent vers le centre).
    """
    rp = module * dents / 2.0
    if interieure:
        r_sommet, r_base = rp - module, rp + 1.25 * module
    else:
        r_sommet, r_base = rp + module, max(rp - 1.25 * module, 0.2 * rp)
    p = 2 * math.pi / dents
    contour: List[Point2] = []
    for i in range(dents):
        centre = phase + i * p
        for f, r in ((-0.30, r_base), (-0.13, r_sommet), (0.13, r_sommet), (0.30, r_base)):
            a = centre + f * p
            contour.append((c[0] + r * math.cos(a), c[1] + r * math.sin(a)))
    return contour


def couronne(c: Point2, dents: int, module: float, phase: float, epaisseur_jante: float) -> List[Point2]:
    """Couronne à denture intérieure en un seul contour : jante extérieure, pont, denture intérieure."""
    rp = module * dents / 2.0
    exterieur = cercle(c, rp + 1.25 * module + epaisseur_jante, 72)
    interieur = roue_dentee(c, dents, module, phase, interieure=True)
    # le contour intérieur est parcouru dans l'autre sens et relié à l'extérieur par un pont d'épaisseur nulle
    return exterieur + [exterieur[0]] + [interieur[0]] + interieur[::-1] + [interieur[0]]


def cremaillere(origine: Point2, direction: float, longueur: float, module: float, hauteur_corps: float, phase: float = 0.0) -> List[Point2]:
    """Crémaillère : corps rectangulaire sous la ligne primitive, dents vers le haut (côté +normale)."""
    ux, uy = math.cos(direction), math.sin(direction)
    nx, ny = -uy, ux
    pas = math.pi * module

    def point(s: float, h: float) -> Point2:
        return (origine[0] + s * ux + h * nx, origine[1] + s * uy + h * ny)

    debut, fin = -longueur / 2, longueur / 2
    contour = [point(debut, -1.25 * module - hauteur_corps), point(fin, -1.25 * module - hauteur_corps)]
    k = math.ceil((fin - phase) / pas)
    dents = []
    while phase + k * pas > debut:
        s = phase + k * pas
        for f, h in ((0.30, -1.25 * module), (0.13, module), (-0.13, module), (-0.30, -1.25 * module)):
            if debut <= s + f * pas <= fin:
                dents.append(point(s + f * pas, h))
        k -= 1
    contour += [point(fin, -1.25 * module)] + dents + [point(debut, -1.25 * module)]
    return contour


def cylindre(c: Point2, r: float, z0: float, z1: float, n: int = 24) -> Maillage:
    return prisme(cercle(c, r, n), z0, z1)


def boite(xmin: float, ymin: float, xmax: float, ymax: float, z0: float, z1: float) -> Maillage:
    return prisme(rectangle(xmin, ymin, xmax, ymax), z0, z1)


def boite_orientee(centre: Point2, angle: float, longueur: float, largeur: float, z0: float, z1: float) -> Maillage:
    """Boîte de longueur donnée le long de la direction ``angle``, centrée sur ``centre``."""
    ux, uy = math.cos(angle), math.sin(angle)
    nx, ny = -uy, ux
    l, w = longueur / 2, largeur / 2
    coins = [(centre[0] + sx * l * ux + sy * w * nx, centre[1] + sx * l * uy + sy * w * ny) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    return prisme(coins, z0, z1)


def normales(m: Maillage) -> np.ndarray:
    """Normale unitaire de chaque face (méthode de Newell, robuste pour les polygones)."""
    sortie = np.zeros((len(m.faces), 3))
    for k, face in enumerate(m.faces):
        p = m.sommets[face]
        q = np.roll(p, -1, axis=0)
        n = np.array([np.sum((p[:, 1] - q[:, 1]) * (p[:, 2] + q[:, 2])),
                      np.sum((p[:, 2] - q[:, 2]) * (p[:, 0] + q[:, 0])),
                      np.sum((p[:, 0] - q[:, 0]) * (p[:, 1] + q[:, 1]))])
        norme = float(np.linalg.norm(n))
        sortie[k] = n / norme if norme > 0 else n
    return sortie


def boite_englobante(maillages: Sequence[Maillage]) -> Optional[Tuple[np.ndarray, np.ndarray]]:
    tous = [m.sommets for m in maillages if len(m.sommets)]
    if not tous:
        return None
    s = np.vstack(tous)
    return s.min(axis=0), s.max(axis=0)
