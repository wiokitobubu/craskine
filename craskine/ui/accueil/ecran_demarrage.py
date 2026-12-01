"""Écran de démarrage : l'animation de CRASKINE et la progression réelle du lancement.

Reprise de l'écran de démarrage de CRASKINE 1.1 : nom, sous-titre, devise,
barre de progression, opération en cours, version ; à droite, l'animation
(schéma 2D → construction → assemblage 3D → simulation) sur un fond de plan
d'ingénieur, avec les quatre étapes sous elle. Le logo n'y figure pas.

La barre avance au rythme des opérations réellement effectuées (lecture des
préférences, auto-test du solveur, construction de l'interface…) : l'écran ne
simule rien. Un clic ou une touche le fait passer.
"""

from __future__ import annotations

import time
from typing import List, Optional

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QKeyEvent, QLinearGradient, QPainter
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ...i18n import tr
from .. import marque
from . import animation


class ZoneAnimation(QWidget):
    """Zone où l'animation est dessinée ; l'instant est fourni par son propriétaire."""

    phase_change = Signal(int)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.instant = 0.0
        self._phase = 0

    def regler(self, instant: float) -> None:
        self.instant = instant
        self.update()

    def paintEvent(self, evenement) -> None:
        p = QPainter(self)
        ph = animation.dessiner(p, self.width(), self.height(), self.instant)
        p.end()
        if ph != self._phase:
            self._phase = ph
            self.phase_change.emit(ph)


class BarreProgression(QWidget):
    """Barre fine (3 px) à dégradé bleu → cyan, comme celle de CRASKINE."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(3)
        self.fraction = 0.0

    def regler(self, fraction: float) -> None:
        self.fraction = max(0.0, min(1.0, fraction))
        self.update()

    def paintEvent(self, evenement) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(255, 255, 255, 0x22))
        largeur = round(self.width() * self.fraction)
        if largeur > 0:
            degrade = QLinearGradient(0, 0, largeur, 0)
            degrade.setColorAt(0.0, QColor("#2f80ff"))
            degrade.setColorAt(1.0, QColor("#35d4ff"))
            p.fillRect(QRectF(0, 0, largeur, self.height()), degrade)
        p.end()


class EcranDemarrage(QWidget):
    """Fenêtre sans bordure affichée pendant le lancement."""

    def __init__(self, parent: Optional[QWidget] = None, duree_min: float = animation.DUREE_MIN) -> None:
        super().__init__(parent, Qt.SplashScreen | Qt.FramelessWindowHint)
        self.setObjectName("ecran_demarrage")
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle(marque.NOM)
        self.duree_min = duree_min
        self.passe = False
        self.alerte = ""
        self._t0 = time.monotonic()

        titre = QLabel(marque.NOM)
        titre.setFont(marque.police(44, QFont.DemiBold, espacement=3))
        titre.setStyleSheet(marque.style_texte(44, "#ffffff", 600))
        sous_titre = QLabel(marque.SOUS_TITRE)
        sous_titre.setFont(marque.police(17, QFont.Medium, espacement=0.6))
        sous_titre.setStyleSheet(marque.style_texte(17, "#dbe7f7", 500) + " margin-top: 10px;")
        devise = QLabel(tr("accueil.slogan"))
        devise.setFont(marque.police(12.5, espacement=2))
        devise.setStyleSheet(marque.style_texte(12.5, "#8fa6c4"))
        self.barre = BarreProgression()
        self.operation = QLabel(tr("demarrage.debut"))
        self.operation.setFont(marque.police(12.5))
        self.operation.setStyleSheet(marque.style_texte(12.5, "#9db3cf"))
        self.operation.setMinimumHeight(18)
        self.operation.setWordWrap(True)
        version = QLabel(marque.mention_version())
        version.setFont(marque.police(12, espacement=0.5))
        version.setStyleSheet(marque.style_texte(12, "#6d82a1"))

        gauche = QVBoxLayout()
        gauche.setSpacing(0)
        gauche.addStretch(1)
        gauche.addWidget(titre)
        gauche.addWidget(sous_titre)
        gauche.addSpacing(2)
        gauche.addWidget(devise)
        gauche.addSpacing(34)
        gauche.addWidget(self.barre)
        gauche.addSpacing(10)
        gauche.addWidget(self.operation)
        gauche.addSpacing(26)
        gauche.addWidget(version)
        gauche.addStretch(1)
        colonne = QWidget()
        colonne.setLayout(gauche)
        colonne.setFixedWidth(380)

        self.zone = ZoneAnimation()
        self.zone.setMinimumSize(420, 260)
        self.zone.phase_change.connect(self._sur_phase)
        self.etapes: List[QLabel] = []
        rangee = QHBoxLayout()
        rangee.setSpacing(8)
        for texte in animation.PHASES:
            etiquette = QLabel(texte)
            etiquette.setFont(marque.police(11.5, familles=marque.POLICES_MONO))
            self.etapes.append(etiquette)
            rangee.addWidget(etiquette, 1)
        self.passer = QLabel(tr("demarrage.passer"))
        self.passer.setFont(marque.police(11.5))
        self.passer.setStyleSheet(marque.style_texte(11.5, "#4d6591"))
        droite = QVBoxLayout()
        droite.setSpacing(10)
        droite.addWidget(self.zone, 1)
        droite.addLayout(rangee)
        droite.addWidget(self.passer)

        boite = QHBoxLayout(self)
        boite.setContentsMargins(56, 40, 56, 40)
        boite.setSpacing(48)
        boite.addWidget(colonne)
        boite.addLayout(droite, 1)

        ecran = QGuiApplication.primaryScreen()
        if ecran is not None:
            zone = ecran.availableGeometry()
            largeur, hauteur = max(960, int(zone.width() * 0.78)), max(600, int(zone.height() * 0.74))
            largeur, hauteur = min(largeur, zone.width()), min(hauteur, zone.height())
            self.setGeometry(zone.x() + (zone.width() - largeur) // 2, zone.y() + (zone.height() - hauteur) // 2, largeur, hauteur)
        else:
            self.resize(1180, 680)
        self._sur_phase(1)
        self._minuteur = QTimer(self)
        self._minuteur.setInterval(16)
        self._minuteur.timeout.connect(self._avancer)
        self._minuteur.start()

    # ------------------------------------------------------------------ état
    @property
    def instant(self) -> float:
        return time.monotonic() - self._t0

    def _avancer(self) -> None:
        self.zone.regler(self.instant)

    def _sur_phase(self, ph: int) -> None:
        for i, etiquette in enumerate(self.etapes, start=1):
            if i < ph:
                couleur, trait = "#8fb0e6", "#2f80ff"
            elif i == ph:
                couleur, trait = "#35d4ff", "#35d4ff"
            else:
                couleur, trait = "#4d6591", "#1b2d5a"
            etiquette.setStyleSheet(marque.style_texte(11.5, couleur, mono=True) + f" border-top: 2px solid {trait}; padding-top: 6px;")

    def etape(self, texte: str, fraction: float) -> None:
        """Affiche l'opération en cours et l'avancement (0 à 1), puis laisse l'animation respirer."""
        self.operation.setText(texte)
        self.barre.regler(fraction)
        self.zone.regler(self.instant)
        QApplication.processEvents()

    def signaler(self, message: str) -> None:
        """Une opération a échoué : le démarrage continue, l'alerte est affichée."""
        self.alerte = message

    def attendre(self) -> None:
        """Laisse l'animation jusqu'à sa durée minimale (plus courte après une alerte), sauf si on la passe."""
        self.passer.setText(tr("demarrage.commencer"))
        duree = 1.5 if self.alerte else self.duree_min
        while not self.passe and self.instant < duree:
            QApplication.processEvents()
            time.sleep(0.01)

    def terminer(self) -> None:
        """Fondu de sortie (0,35 s) puis fermeture."""
        self._minuteur.stop()
        fondu = QPropertyAnimation(self, b"windowOpacity", self)
        fondu.setDuration(350)
        fondu.setStartValue(1.0)
        fondu.setEndValue(0.0)
        fondu.setEasingCurve(QEasingCurve.InOutQuad)
        fondu.finished.connect(self.close)
        fondu.start()

    # ------------------------------------------------------------- événements
    def paintEvent(self, evenement) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(animation.FOND))
        animation.dessiner_plan(p, self.width(), self.height())
        p.end()

    def mousePressEvent(self, evenement) -> None:
        self.passe = True

    def keyPressEvent(self, evenement: QKeyEvent) -> None:
        self.passe = True
