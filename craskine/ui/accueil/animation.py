"""Animation de démarrage de CRASKINE : schéma cinématique 2D → pièces → assemblage 3D → simulation.

Portage fidèle, sur ``QPainter``, de l'animation de CRASKINE 1.1 (``drawSplash``,
dessinée en HTML sur un canevas) : mêmes durées, mêmes proportions, mêmes
couleurs. Une bielle-manivelle et un couple d'engrenages se tracent d'abord
au trait (01), deviennent des pièces (02), prennent du volume (03) puis
tournent (04).

Conventions du canevas HTML reprises telles quelles : y vers le bas, angles en
radians, arcs parcourus dans le sens des aiguilles d'une montre à l'écran. Les
arcs sont échantillonnés en segments, ce qui reproduit exactement le tracé
progressif (pointillé « [longueur, 1e6] ») du canevas.
"""

from __future__ import annotations

import math
from typing import Callable, List, Tuple

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient

DUREES_PHASES = (1.0, 1.0, 1.0)
"""Durées (s) des phases 01 à 03 ; la phase 04 (simulation) dure ensuite indéfiniment."""

DUREE_MIN = 4.6
"""Durée minimale (s) de l'écran de démarrage, sauf si l'utilisateur le passe."""

N1, N2, ALPHA_ENGRENAGE = 14, 22, 2.4
"""Nombres de dents des deux roues et direction (rad) de la ligne des centres."""

PHASES = ("01 · Schéma 2D", "02 · Construction", "03 · Assemblage 3D", "04 · Simulation")

CYAN = "#35d4ff"
FOND = "#050b1a"


def borne(v: float, a: float = 0.0, b: float = 1.0) -> float:
    return max(a, min(b, v))


def adoucir(k: float) -> float:
    """Transition douce (smoothstep) entre 0 et 1."""
    k = borne(k)
    return k * k * (3.0 - 2.0 * k)


def phase(t: float) -> int:
    """Numéro de la phase (1 à 4) à l'instant t (s)."""
    d1, d2, d3 = DUREES_PHASES
    if t < d1:
        return 1
    if t < d1 + d2:
        return 2
    if t < d1 + d2 + d3:
        return 3
    return 4


def angle_manivelle(t: float) -> float:
    """Angle de la manivelle : immobile avant la simulation, puis démarrage progressif."""
    tm = max(0.0, t - sum(DUREES_PHASES))
    return 0.8 + 2.4 * (tm ** 3 - tm ** 4 / 2.0 if tm < 1.0 else tm - 0.5)


def angles_engrenages(t: float) -> Tuple[float, float]:
    """Rotation des deux roues : la seconde engrène la première (rapport N1/N2)."""
    f1 = -angle_manivelle(t)
    return f1, ALPHA_ENGRENAGE * (1 + N1 / N2) + math.pi - math.pi / N2 - (N1 / N2) * f1


# ------------------------------------------------------------------ chemins

def _arc(chemin: QPainterPath, cx: float, cy: float, r: float, a0: float, a1: float, premier: bool = False) -> None:
    """Arc du canevas HTML (sens horaire à l'écran de a0 à a1), relié au point courant."""
    pas = max(8, int(abs(a1 - a0) / (math.pi / 24)) + 1)
    for i in range(pas + 1):
        a = a0 + (a1 - a0) * i / pas
        point = QPointF(cx + r * math.cos(a), cy + r * math.sin(a))
        if premier and i == 0:
            chemin.moveTo(point)
        else:
            chemin.lineTo(point)


def stade(longueur: float, demi_largeur: float) -> QPainterPath:
    """Barre à bouts ronds, de l'origine à (longueur, 0)."""
    c = QPainterPath()
    c.moveTo(0, -demi_largeur)
    c.lineTo(longueur, -demi_largeur)
    _arc(c, longueur, 0, demi_largeur, -math.pi / 2, math.pi / 2)
    c.lineTo(0, demi_largeur)
    _arc(c, 0, 0, demi_largeur, math.pi / 2, math.pi * 1.5)
    c.closeSubpath()
    return c


def rectangle_arrondi(x: float, y: float, w: float, h: float, r: float) -> QPainterPath:
    c = QPainterPath()
    c.moveTo(x + r, y)
    c.lineTo(x + w - r, y)
    _arc(c, x + w - r, y + r, r, -math.pi / 2, 0)
    c.lineTo(x + w, y + h - r)
    _arc(c, x + w - r, y + h - r, r, 0, math.pi / 2)
    c.lineTo(x + r, y + h)
    _arc(c, x + r, y + h - r, r, math.pi / 2, math.pi)
    c.lineTo(x, y + r)
    _arc(c, x + r, y + r, r, math.pi, math.pi * 1.5)
    c.closeSubpath()
    return c


def roue_dentee(n: int, rayon_primitif: float) -> QPainterPath:
    """Profil simplifié d'une roue dentée (dents trapézoïdales), centré à l'origine."""
    m = rayon_primitif * 2 / n
    r_tete, r_pied, w = rayon_primitif + m * 0.9, rayon_primitif - m * 1.1, math.pi / n
    c = QPainterPath()
    for i in range(n):
        for j, (f, r) in enumerate(((-0.45, r_pied), (-0.27, r_tete), (0.27, r_tete), (0.45, r_pied))):
            a = i * 2 * w + f * w * 2 * 0.5
            point = QPointF(r * math.cos(a), r * math.sin(a))
            if i == 0 and j == 0:
                c.moveTo(point)
            else:
                c.lineTo(point)
    c.closeSubpath()
    return c


def _acier(demi_largeur: float) -> QLinearGradient:
    g = QLinearGradient(0, -demi_largeur, 0, demi_largeur)
    g.setColorAt(0.0, QColor("#dbe5f3"))
    g.setColorAt(0.45, QColor("#8f9db2"))
    g.setColorAt(1.0, QColor("#3d4a60"))
    return g


def _rgba(r: int, g: int, b: int, a: float) -> QColor:
    return QColor(r, g, b, int(round(255 * borne(a))))


Placement = Callable[[QPainter], None]


def _extruder(p: QPainter, placer: Placement, chemin: QPainterPath, profondeur: float, demi_largeur: float) -> None:
    """Volume par empilement de copies décalées (faces arrière sombres), puis face avant en acier."""
    n = max(1, round(profondeur / 1.6))
    for i in range(n, 0, -1):
        p.save()
        p.translate(i * profondeur / n * 0.62, -i * profondeur / n * 0.46)
        placer(p)
        p.fillPath(chemin, QColor("#1a2540" if i > n / 2 else "#26365a"))
        p.restore()
    p.save()
    placer(p)
    p.fillPath(chemin, QBrush(_acier(demi_largeur)))
    p.strokePath(chemin, QPen(_rgba(255, 255, 255, 0.4), 1.0))
    p.restore()


def _axe(p: QPainter, x: float, y: float, r: float) -> None:
    """Axe de liaison : cylindre éclairé en haut à gauche, trou sombre au centre."""
    g = QRadialGradient(QPointF(x, y), r, QPointF(x - r * 0.3, y - r * 0.3), r * 0.1)
    g.setColorAt(0.0, QColor("#f4f8fc"))
    g.setColorAt(0.6, QColor("#9fadbf"))
    g.setColorAt(1.0, QColor("#46525f"))
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(g))
    p.drawEllipse(QPointF(x, y), r, r)
    p.setBrush(QColor("#1a2540"))
    p.drawEllipse(QPointF(x, y), r * 0.38, r * 0.38)


def _plume(couleur: QColor, largeur: float, pointilles: List[float] = None) -> QPen:
    plume = QPen(couleur, largeur)
    plume.setCapStyle(Qt.RoundCap)
    plume.setJoinStyle(Qt.RoundJoin)
    if pointilles:
        # Qt compte les pointillés en largeurs de trait, le canevas en pixels
        plume.setDashPattern([max(v / largeur, 1e-3) for v in pointilles])
    return plume


def _tracer_progressif(p: QPainter, chemin: QPainterPath, avancement: float, plume: QPen) -> None:
    """Trace la fraction ``avancement`` du contour, comme ``setLineDash([longueur·p, 1e6])``."""
    if avancement <= 0.0:
        return
    if avancement >= 1.0:
        p.strokePath(chemin, plume)
        return
    longueur = chemin.length()
    plume = QPen(plume)
    largeur = max(plume.widthF(), 1e-3)
    plume.setDashPattern([max(longueur * avancement / largeur, 1e-3), 1e6 / largeur])
    p.strokePath(chemin, plume)


# ----------------------------------------------------------------- dessin

def dessiner(p: QPainter, largeur: float, hauteur: float, t: float) -> int:
    """Dessine l'animation à l'instant t (s) dans un rectangle de la taille donnée ; retourne la phase."""
    W, H = float(largeur), float(hauteur)
    if W <= 0 or H <= 0:
        return 1
    p.setRenderHint(QPainter.Antialiasing)
    ph = phase(t)
    d1, d2, d3 = DUREES_PHASES
    k = min(W / 540.0, H / 340.0)
    ox, oy = W * 0.27, H * 0.46
    R, Lr, hh = 58 * k, 168 * k, 15 * k
    p1, p2, p3 = adoucir(t / d1), adoucir((t - d1) / d2), adoucir((t - d1 - d2) / d3)
    th = angle_manivelle(t)
    Ax, Ay = ox + R * math.cos(th), oy - R * math.sin(th)
    Bx, By = Ax + math.sqrt(max(Lr * Lr - (R * math.sin(th)) ** 2, 0.0)), oy
    Rp1 = 34 * k
    Rp2 = Rp1 * N2 / N1
    dd = Rp1 + Rp2
    gx, gy = ox + dd * math.cos(ALPHA_ENGRENAGE), oy + dd * math.sin(ALPHA_ENGRENAGE)
    f1, f2 = angles_engrenages(t)
    rx1, rx2 = ox + Lr * 0.42, ox + R + Lr + 78 * k
    rl, ra = math.hypot(Bx - Ax, By - Ay), math.atan2(By - Ay, Bx - Ax)

    # 1 · schéma cinématique : traits fins qui se tracent
    sa = 1.0 if ph == 1 else 0.9 if ph == 2 else 0.4 if ph == 3 else 0.26

    def part(a: float, b: float) -> float:
        return borne((p1 - a) / (b - a))

    trait = _plume(QColor(CYAN), 1.4)

    def ligne(x1, y1, x2, y2, f, plume=trait):
        if f <= 0:
            return
        p.setPen(plume)
        p.drawLine(QPointF(x1, y1), QPointF(x1 + (x2 - x1) * f, y1 + (y2 - y1) * f))

    def cercle(x, y, r, f, plume=trait):
        if f <= 0:
            return
        c = QPainterPath()
        _arc(c, x, y, r, -math.pi / 2, -math.pi / 2 + math.pi * 2 * f, premier=True)
        p.strokePath(c, plume)

    p.save()
    p.setOpacity(sa)
    ligne(rx1, oy - hh - 9 * k, rx2, oy - hh - 9 * k, part(0, 0.3))
    ligne(rx1, oy + hh + 9 * k, rx2, oy + hh + 9 * k, part(0.05, 0.35))
    for i in range(14):
        x = rx1 + i * (rx2 - rx1) / 14
        f = part(0.2 + i * 0.012, 0.4 + i * 0.012)
        ligne(x, oy - hh - 9 * k, x - 6 * k, oy - hh - 17 * k, f)
        ligne(x, oy + hh + 9 * k, x - 6 * k, oy + hh + 17 * k, f)
    ligne(ox - 26 * k, oy + 32 * k, ox + 26 * k, oy + 32 * k, part(0, 0.25))
    ligne(ox, oy + 8 * k, ox - 20 * k, oy + 32 * k, part(0, 0.25))
    ligne(ox, oy + 8 * k, ox + 20 * k, oy + 32 * k, part(0, 0.25))
    for i in range(5):
        ligne(ox - 24 * k + i * 12 * k, oy + 32 * k, ox - 30 * k + i * 12 * k, oy + 40 * k, part(0.1, 0.3))
    tirets = _plume(QColor(CYAN), 1.4, [4 * k, 4 * k])
    cercle(ox, oy, Rp1, part(0.1, 0.45), tirets)
    cercle(gx, gy, Rp2, part(0.15, 0.5), tirets)
    ligne(ox, oy, gx, gy, part(0.15, 0.5), tirets)
    ligne(ox, oy, Ax, Ay, part(0.15, 0.5))
    ligne(Ax, Ay, Bx, By, part(0.35, 0.7))
    f = part(0.55, 0.85)
    if f > 0:
        p.save()
        p.translate(Bx, By)
        _tracer_progressif(p, rectangle_arrondi(-27 * k, -hh, 54 * k, 2 * hh, 3 * k), f, trait)
        p.restore()
    cercle(ox, oy, 7 * k, part(0.1, 0.4))
    cercle(Ax, Ay, 7 * k, part(0.3, 0.6))
    cercle(Bx, By, 7 * k, part(0.5, 0.8))
    f = part(0.7, 1.0)
    if f > 0:
        p.setOpacity(sa * f)
        police = QFont("Consolas")
        police.setStyleHint(QFont.Monospace)
        police.setPixelSize(max(1, round(11 * k)))
        p.setFont(police)
        a = math.atan2(Ay - oy, Ax - ox)
        nx, ny = -math.sin(a) * 24 * k, math.cos(a) * 24 * k
        ligne(ox + nx, oy + ny, Ax + nx, Ay + ny, 1)
        p.setPen(QColor(CYAN))
        p.drawText(QPointF((ox + Ax) / 2 + nx * 1.25 - 4, (oy + Ay) / 2 + ny * 1.25 + 4), "R")
        qx, qy = math.sin(ra) * 26 * k, -math.cos(ra) * 26 * k
        ligne(Ax + qx, Ay + qy, Bx + qx, By + qy, 1)
        p.setPen(QColor(CYAN))
        p.drawText(QPointF((Ax + Bx) / 2 + qx * 1.3 - 4, (Ay + By) / 2 + qy * 1.3 + 4), "L")
        ligne(W * 0.07, H * 0.93, W * 0.07 + 34 * k, H * 0.93, 1)
        ligne(W * 0.07, H * 0.93, W * 0.07, H * 0.93 - 34 * k, 1)
        p.setPen(QColor(CYAN))
        p.drawText(QPointF(W * 0.07 + 38 * k, H * 0.93 + 4), "X")
        p.drawText(QPointF(W * 0.07 - 3, H * 0.93 - 40 * k), "Y")
    p.restore()

    # 2 · construction : les segments deviennent des pièces
    def manivelle(q: QPainter):
        q.translate(ox, oy)
        q.rotate(math.degrees(-th))

    def bielle(q: QPainter):
        q.translate(Ax, Ay)
        q.rotate(math.degrees(ra))

    def coulisseau(q: QPainter):
        q.translate(Bx, By)

    def roue1(q: QPainter):
        q.translate(ox, oy)
        q.rotate(math.degrees(f1))

    def roue2(q: QPainter):
        q.translate(gx, gy)
        q.rotate(math.degrees(f2))

    def fixe(q: QPainter):
        pass

    pieces = [
        (fixe, rectangle_arrondi(rx1, oy - hh - 23 * k, rx2 - rx1, 13 * k, 3 * k), 2 * (rx2 - rx1)),
        (fixe, rectangle_arrondi(rx1, oy + hh + 10 * k, rx2 - rx1, 13 * k, 3 * k), 2 * (rx2 - rx1)),
        (roue1, roue_dentee(N1, Rp1), 2 * math.pi * Rp1 * 1.25),
        (roue2, roue_dentee(N2, Rp2), 2 * math.pi * Rp2 * 1.25),
        (manivelle, stade(R, 13 * k), 2 * R + 80 * k),
        (bielle, stade(rl, 10.5 * k), 2 * rl + 70 * k),
        (coulisseau, rectangle_arrondi(-27 * k, -hh, 54 * k, 2 * hh, 4 * k), 2 * (54 * k + 2 * hh)),
    ]
    if ph in (2, 3):
        a = p2 if ph == 2 else 1 - p3
        for placer, chemin, _longueur in pieces:
            p.save()
            placer(p)
            p.fillPath(chemin, _rgba(47, 128, 255, 0.2 * a))
            _tracer_progressif(p, chemin, p2 if ph == 2 else 1.0, _plume(_rgba(127, 211, 255, 0.4 + 0.6 * a), 1.6))
            p.restore()

    # 3 · assemblage 3D puis 4 · simulation
    if ph >= 3:
        D, a = 15 * k * p3, borne(p3 * 1.8)
        p.save()
        p.setOpacity(a)
        p.setPen(Qt.NoPen)
        p.setBrush(_rgba(0, 0, 0, 0.38))
        p.drawEllipse(QPointF((ox + rx2) / 2, oy + 118 * k), (rx2 - ox) * 0.62, 15 * k)
        _extruder(p, roue2, pieces[3][1], D, Rp2)
        _extruder(p, roue1, pieces[2][1], D, Rp1)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#1a2540"))
        p.drawEllipse(QPointF(gx, gy), Rp2 * 0.5, Rp2 * 0.5)
        _extruder(p, fixe, pieces[0][1], D, hh)
        _extruder(p, fixe, pieces[1][1], D, hh)
        _extruder(p, coulisseau, pieces[6][1], D, hh)
        _extruder(p, bielle, pieces[5][1], D, 10.5 * k)
        _extruder(p, manivelle, pieces[4][1], D, 13 * k)
        for x, y, r in ((ox, oy, 9 * k), (Ax, Ay, 8 * k), (Bx, By, 8 * k), (gx, gy, 7 * k)):
            _axe(p, x, y, r)
        p.restore()
    return ph


def dessiner_plan(p: QPainter, largeur: float, hauteur: float) -> None:
    """Fond « plan d'ingénieur » : grille fine et tracés de construction (symbole ``bp`` de CRASKINE).

    Boîte 1200 × 700 mise à l'échelle pour couvrir tout le rectangle, centrée
    (``preserveAspectRatio="xMidYMid slice"``).
    """
    echelle = max(largeur / 1200.0, hauteur / 700.0)
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.translate((largeur - 1200 * echelle) / 2, (hauteur - 700 * echelle) / 2)
    p.scale(echelle, echelle)
    grille = QColor("#7fb2f0")
    grille.setAlphaF(0.08)
    p.setPen(QPen(grille, 1.0))
    for x in range(0, 1201, 40):
        p.drawLine(QPointF(x, 0), QPointF(x, 700))
    for y in range(0, 701, 40):
        p.drawLine(QPointF(0, y), QPointF(1200, y))
    trace = QColor("#7fb2f0")
    trace.setAlphaF(0.13)
    p.setPen(QPen(trace, 1.0))
    p.setBrush(Qt.NoBrush)
    for r in (210, 120):
        p.drawEllipse(QPointF(880, 360), r, r)
    for (x1, y1, x2, y2) in (
        (640, 360, 1120, 360), (880, 120, 880, 600), (720, 200, 1040, 520), (1040, 200, 720, 520),
        (80, 600, 440, 600), (80, 590, 80, 610), (440, 590, 440, 610),
        (180, 590, 172, 600), (172, 600, 180, 610), (340, 590, 348, 600), (348, 600, 340, 610),
        (60, 135, 230, 135), (145, 80, 145, 190),
    ):
        p.drawLine(QPointF(x1, y1), QPointF(x2, y2))
    p.drawRect(QRectF(60, 80, 170, 110))
    p.restore()
