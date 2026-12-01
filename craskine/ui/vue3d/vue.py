"""Vue 3D : rendu des volumes du mécanisme, caméra en orbite, synchronisée avec l'animation.

Le rendu est fait avec ``QPainter`` (algorithme du peintre) : chaque face est
éclairée (lumière diffuse et reflet), les faces cachées sont écartées, les
autres sont dessinées de la plus lointaine à la plus proche. Aucune carte
graphique n'est nécessaire : la vue fonctionne sur tous les ordinateurs, et
dans les tests sans écran.

Souris : glisser (bouton gauche) pour tourner autour du mécanisme, bouton
droit ou du milieu pour déplacer, molette pour zoomer, double-clic pour
ajuster. Clic sur une pièce : elle est sélectionnée (comme dans le schéma).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QMouseEvent, QPainter, QPen, QPolygonF, QWheelEvent
from PySide6.QtWidgets import QWidget

from ...geometrie.maillage3d import normales
from ...i18n import tr
from ...modele.scene3d import Element3D
from ..theme import theme

LUMIERE = np.array([-0.35, 0.55, -0.76])
LUMIERE = LUMIERE / np.linalg.norm(LUMIERE)
VUES = {"face": (0.0, 0.0), "dessus": (0.0, 89.0), "iso": (-35.0, 25.0), "cote": (-89.0, 0.0)}


@dataclass
class _Cache:
    """Données précalculées d'un élément : faces, centres et normales dans le repère du solide."""

    element: Element3D
    faces: List[np.ndarray]
    centres: np.ndarray
    normales: np.ndarray


class Camera:
    """Caméra en orbite autour d'une cible (axes du monde : x à droite, y vers le haut, z vers l'observateur)."""

    def __init__(self) -> None:
        self.cible = np.zeros(3)
        self.distance = 1.0
        self.lacet, self.tangage = VUES["iso"]
        self.champ = 32.0
        self.perspective = True

    def axes(self) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """(œil, droite, haut, avant)."""
        l, t = math.radians(self.lacet), math.radians(self.tangage)
        direction = np.array([math.cos(t) * math.sin(l), math.sin(t), math.cos(t) * math.cos(l)])
        oeil = self.cible + self.distance * direction
        avant = -direction
        droite = np.cross(avant, [0.0, 1.0, 0.0])
        if np.linalg.norm(droite) < 1e-9:
            droite = np.array([1.0, 0.0, 0.0])
        droite /= np.linalg.norm(droite)
        haut = np.cross(droite, avant)
        return oeil, droite, haut, avant

    def vers_vue(self, points: np.ndarray) -> np.ndarray:
        oeil, droite, haut, avant = self.axes()
        d = points - oeil
        return np.column_stack([d @ droite, d @ haut, d @ avant])

    def projeter(self, vue: np.ndarray, largeur: float, hauteur: float) -> np.ndarray:
        focale = 0.5 * hauteur / math.tan(math.radians(self.champ) / 2)
        if self.perspective:
            profondeur = np.maximum(vue[:, 2], 1e-6 * self.distance)
            echelle = focale / profondeur
        else:
            echelle = np.full(len(vue), focale / self.distance)
        return np.column_stack([largeur / 2 + vue[:, 0] * echelle, hauteur / 2 - vue[:, 1] * echelle])


def _teinte(couleur: str, eclairement: float, alpha: int) -> QColor:
    base = QColor(couleur)
    r, g, b = base.redF(), base.greenF(), base.blueF()
    # un peu de « métal » : les couleurs claires restent lisibles, les reflets blanchissent
    k = max(0.0, min(1.6, eclairement))
    blanc = max(0.0, k - 1.0)
    c = QColor.fromRgbF(min(1.0, r * min(k, 1.0) + blanc), min(1.0, g * min(k, 1.0) + blanc), min(1.0, b * min(k, 1.0) + blanc))
    c.setAlpha(alpha)
    return c


class Vue3D(QWidget):
    selection_demandee = Signal(str)
    """Identifiant du solide cliqué dans la vue."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("vue3d")
        self.setMinimumSize(240, 200)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.camera = Camera()
        self._caches: List[_Cache] = []
        self.poses: Dict[str, Tuple[float, float, float]] = {}
        self.eclate = 0.0
        """Écartement des couches (0 : assemblé, 1 : vue éclatée)."""
        self.pas_couche = 0.01
        self.isoler: Optional[str] = None
        """Solide montré seul (avec ses axes), ou ``None``."""
        self.surbrillance: Optional[str] = None
        self.a_confirmer = 0
        self._polygones: List[Tuple[QPolygonF, str]] = []
        self._souris: Optional[QPointF] = None
        self._bouton = Qt.NoButton
        self._deplace = False
        self.nb_faces_dessinees = 0

    # ---------------------------------------------------------------- scène
    def definir_scene(self, elements: List[Element3D], ajuster: bool = False) -> None:
        self._caches = []
        for e in elements:
            faces = e.maillage.faces
            centres = np.array([e.maillage.sommets[f].mean(axis=0) for f in faces]) if faces else np.zeros((0, 3))
            self._caches.append(_Cache(e, faces, centres, normales(e.maillage) if faces else np.zeros((0, 3))))
        if ajuster:
            self.ajuster()
        self.update()

    def definir_poses(self, poses: Dict[str, Tuple[float, float, float]]) -> None:
        self.poses = dict(poses)
        self.update()

    def _monde(self, cache: _Cache, points: np.ndarray, couche_dz: float) -> np.ndarray:
        x, y, a = self.poses.get(cache.element.solide, (0.0, 0.0, 0.0))
        c, s = math.cos(a), math.sin(a)
        sortie = np.empty_like(points)
        sortie[:, 0] = x + c * points[:, 0] - s * points[:, 1]
        sortie[:, 1] = y + s * points[:, 0] + c * points[:, 1]
        sortie[:, 2] = points[:, 2] + couche_dz
        return sortie

    def _decalage(self, element: Element3D) -> float:
        return self.eclate * 2.5 * self.pas_couche * element.couche

    def _visibles(self) -> List[_Cache]:
        if self.isoler is None:
            return self._caches
        return [c for c in self._caches if c.element.solide == self.isoler or c.element.objet == self.isoler]

    def boite(self) -> Optional[Tuple[np.ndarray, np.ndarray]]:
        tous = [self._monde(c, c.element.maillage.sommets, self._decalage(c.element)) for c in self._visibles() if len(c.element.maillage.sommets)]
        if not tous:
            return None
        s = np.vstack(tous)
        return s.min(axis=0), s.max(axis=0)

    # ---------------------------------------------------------------- caméra
    def ajuster(self, largeur: float = 0.0, hauteur: float = 0.0, marge: float = 1.12) -> None:
        """Cadre la scène au plus juste : les coins de sa boîte, vus de la caméra, tiennent dans la vue (largeur et hauteur)."""
        boite = self.boite()
        if boite is None:
            return
        bas, haut = boite
        centre = (bas + haut) / 2
        self.camera.cible = centre
        coins = np.array([[x, y, z] for x in (bas[0], haut[0]) for y in (bas[1], haut[1]) for z in (bas[2], haut[2])]) - centre
        _, droite, vers_le_haut, avant = self.camera.axes()
        x, y, z = np.abs(coins @ droite) * marge, np.abs(coins @ vers_le_haut) * marge, coins @ avant
        largeur, hauteur = largeur or self.width(), hauteur or self.height()
        tangente_v = math.tan(math.radians(self.camera.champ) / 2)
        tangente_h = tangente_v * max(largeur, 1.0) / max(hauteur, 1.0)
        rayon = max(float(np.linalg.norm(haut - bas)) / 2, 1e-4)
        if self.camera.perspective:
            # profondeur d'un coin depuis l'œil : distance + z ; il doit voir |x| et |y| sous les demi-champs
            distance = float(np.max(np.maximum(x / tangente_h, y / tangente_v) - z))
            distance = max(distance, float(np.max(-z)) + 0.2 * rayon)
        else:
            distance = float(max(np.max(x) / tangente_h, np.max(y) / tangente_v))
        self.camera.distance = max(distance, 1e-4)
        self.update()

    def vue(self, nom: str) -> None:
        self.camera.lacet, self.camera.tangage = VUES[nom]
        self.ajuster()

    # ----------------------------------------------------------------- rendu
    def paintEvent(self, evenement) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self.dessiner(p, self.width(), self.height())
        p.end()

    def dessiner(self, p: QPainter, largeur: float, hauteur: float) -> None:
        sombre = theme.sombre
        fond = QLinearGradient(0, 0, 0, hauteur)
        fond.setColorAt(0.0, QColor("#0b1736" if sombre else "#f6f8fb"))
        fond.setColorAt(1.0, QColor("#050b1a" if sombre else "#dde3ec"))
        p.fillRect(QRectF(0, 0, largeur, hauteur), fond)
        self._polygones = []
        visibles = self._visibles()
        if not visibles:
            self.nb_faces_dessinees = 0
            return
        self._grille(p, largeur, hauteur)
        oeil, droite, haut, avant = self.camera.axes()
        rotation = np.vstack([droite, haut, avant])
        faces = []  # (profondeur, polygone écran, couleur, plume, objet)
        selection = self.surbrillance
        for cache in visibles:
            e = cache.element
            if not cache.faces:
                continue
            dz = self._decalage(e)
            sommets_monde = self._monde(cache, e.maillage.sommets, dz)
            sommets_vue = (sommets_monde - oeil) @ rotation.T
            ecran = self.camera.projeter(sommets_vue, largeur, hauteur)
            x, y, a = self.poses.get(e.solide, (0.0, 0.0, 0.0))
            c, s = math.cos(a), math.sin(a)
            n = cache.normales
            n_monde = np.column_stack([c * n[:, 0] - s * n[:, 1], s * n[:, 0] + c * n[:, 1], n[:, 2]])
            n_vue = n_monde @ rotation.T
            centres_vue = (self._monde(cache, cache.centres, dz) - oeil) @ rotation.T
            if self.camera.perspective:
                face_visible = np.einsum("ij,ij->i", n_vue, centres_vue) < 0
            else:
                face_visible = n_vue[:, 2] < 0
            diffuse = np.clip(n_vue @ LUMIERE, 0.0, 1.0)
            moitie = LUMIERE + np.array([0.0, 0.0, -1.0])
            moitie /= np.linalg.norm(moitie)
            reflet = np.clip(n_vue @ moitie, 0.0, 1.0) ** 24
            eclairement = 0.38 + 0.62 * diffuse + 0.45 * reflet
            alpha = 255 if e.confirme else 120
            accent = selection is not None and (e.solide == selection or e.objet == selection)
            for k, face in enumerate(cache.faces):
                if not face_visible[k]:
                    continue
                poly = QPolygonF([QPointF(float(ecran[i, 0]), float(ecran[i, 1])) for i in face])
                couleur = _teinte(e.couleur, eclairement[k], alpha)
                if len(face) > 4:  # faces planes des profils : contour net (aspect « bureau d'études »)
                    plume = QPen(QColor(theme.couleur("cyan")) if accent else couleur.darker(165), 1.4 if accent else 0.9)
                    if not e.confirme:
                        plume.setStyle(Qt.DashLine)
                else:  # facettes latérales : trait de leur couleur, sans couture visible
                    plume = QPen(couleur, 0.8)
                faces.append((float(centres_vue[k, 2]), poly, couleur, plume, e.solide))
        faces.sort(key=lambda f: -f[0])
        for _, poly, couleur, plume, objet in faces:
            p.setPen(plume)
            p.setBrush(QBrush(couleur))
            p.drawPolygon(poly)
            self._polygones.append((poly, objet))
        self.nb_faces_dessinees = len(faces)
        self._triedre(p, rotation, hauteur)
        self._legende(p, largeur, hauteur)

    def _grille(self, p: QPainter, largeur: float, hauteur: float) -> None:
        """Plan de pose derrière le mécanisme (z minimal), quadrillé."""
        boite = self.boite()
        if boite is None:
            return
        bas, haut = boite
        etendue = float(max(haut[0] - bas[0], haut[1] - bas[1], 1e-3))
        pas = 10 ** math.floor(math.log10(etendue / 4))
        z = float(bas[2]) - 0.25 * pas
        x0, x1 = math.floor((bas[0] - etendue * 0.3) / pas) * pas, math.ceil((haut[0] + etendue * 0.3) / pas) * pas
        y0, y1 = math.floor((bas[1] - etendue * 0.3) / pas) * pas, math.ceil((haut[1] + etendue * 0.3) / pas) * pas
        couleur = QColor(theme.couleur("grille_forte"))
        couleur.setAlpha(150)
        p.setPen(QPen(couleur, 0.8))
        segments = []
        for x in np.arange(x0, x1 + pas / 2, pas):
            segments.append(((x, y0, z), (x, y1, z)))
        for y in np.arange(y0, y1 + pas / 2, pas):
            segments.append(((x0, y, z), (x1, y, z)))
        points = np.array([pt for seg in segments for pt in seg], dtype=float)
        vue = self.camera.vers_vue(points)
        if np.any(vue[:, 2] <= 0):
            return
        ecran = self.camera.projeter(vue, largeur, hauteur)
        for i in range(0, len(ecran), 2):
            p.drawLine(QPointF(*ecran[i]), QPointF(*ecran[i + 1]))

    def _triedre(self, p: QPainter, rotation: np.ndarray, hauteur: float) -> None:
        origine = QPointF(46, hauteur - 46)
        police = QFont()
        police.setPixelSize(11)
        police.setBold(True)
        p.setFont(police)
        for axe, couleur, nom in ((np.array([1.0, 0, 0]), "#ff5c6c", "x"), (np.array([0, 1.0, 0]), "#2ecc85", "y"), (np.array([0, 0, 1.0]), "#4a9bff", "z")):
            v = rotation @ axe
            bout = QPointF(origine.x() + 28 * v[0], origine.y() - 28 * v[1])
            p.setPen(QPen(QColor(couleur), 2.2))
            p.drawLine(origine, bout)
            p.drawText(QPointF(bout.x() + 3 * np.sign(v[0]) - 3, bout.y() - 3 * np.sign(v[1]) + 4), nom)

    def _legende(self, p: QPainter, largeur: float, hauteur: float) -> None:
        police = QFont()
        police.setPixelSize(12)
        p.setFont(police)
        p.setPen(QColor(theme.couleur("texte_secondaire")))
        mention = p.fontMetrics().elidedText(tr("vue3d.mention"), Qt.ElideRight, int(max(largeur - 110, 40)))
        p.drawText(QRectF(90, hauteur - 26, largeur - 100, 20), Qt.AlignRight | Qt.AlignVCenter, mention)
        if self.a_confirmer:
            texte = tr("vue3d.a_confirmer", nombre=self.a_confirmer)
            police.setBold(True)
            p.setFont(police)
            largeur_texte = p.fontMetrics().horizontalAdvance(texte) + 28
            cadre = QRectF((largeur - largeur_texte) / 2, 12, largeur_texte, 28)
            p.setPen(QPen(QColor("#ff9f43"), 1.2))
            fond = QColor("#ff9f43")
            fond.setAlpha(40)
            p.setBrush(fond)
            p.drawRoundedRect(cadre, 8, 8)
            p.setPen(QColor("#ffb768") if theme.sombre else QColor("#9a5300"))
            p.drawText(cadre, Qt.AlignCenter, texte)

    # -------------------------------------------------------------- souris
    def mousePressEvent(self, evenement: QMouseEvent) -> None:
        self._souris = evenement.position()
        self._bouton = evenement.button()
        self._deplace = False

    def mouseMoveEvent(self, evenement: QMouseEvent) -> None:
        if self._souris is None or self._bouton == Qt.NoButton:
            return
        d = evenement.position() - self._souris
        self._souris = evenement.position()
        if abs(d.x()) + abs(d.y()) > 0:
            self._deplace = True
        if self._bouton == Qt.LeftButton:
            self.camera.lacet -= d.x() * 0.4
            self.camera.tangage = max(-89.0, min(89.0, self.camera.tangage + d.y() * 0.4))
        else:
            _, droite, haut, _ = self.camera.axes()
            echelle = self.camera.distance * 2 * math.tan(math.radians(self.camera.champ) / 2) / max(self.height(), 1)
            self.camera.cible = self.camera.cible - droite * d.x() * echelle + haut * d.y() * echelle
        self.update()

    def mouseReleaseEvent(self, evenement: QMouseEvent) -> None:
        if not self._deplace and self._bouton == Qt.LeftButton:
            objet = self.objet_sous(evenement.position())
            if objet:
                self.selection_demandee.emit(objet)
        self._souris = None
        self._bouton = Qt.NoButton

    def mouseDoubleClickEvent(self, evenement) -> None:
        self.ajuster()

    def wheelEvent(self, evenement: QWheelEvent) -> None:
        facteur = 0.88 if evenement.angleDelta().y() > 0 else 1 / 0.88
        self.camera.distance = max(1e-4, self.camera.distance * facteur)
        self.update()

    def objet_sous(self, position: QPointF) -> Optional[str]:
        """Solide de la face visible la plus proche sous le pointeur."""
        for poly, objet in reversed(self._polygones):
            if poly.containsPoint(position, Qt.OddEvenFill):
                return objet
        return None
