"""Barre supérieure de CRASKINE : le logo officiel, le nom et la devise.

Reprise de la barre ``#top`` de CRASKINE 1.1 (dégradé bleu nuit, toujours
sombre, quel que soit le thème) ; le logo est le logo officiel fourni, à ses
proportions et dans ses couleurs.
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from .. import marque

HAUTEUR = 42


class BandeauMarque(QWidget):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("bandeau_marque")
        self.setFixedHeight(HAUTEUR)
        self.logo = QLabel()
        self.logo.setObjectName("logo_bandeau")
        self.logo.setFixedSize(26, 26)
        self.logo.setPixmap(marque.logo(26))
        self.logo.setToolTip(marque.NOM)
        self.nom = QLabel(marque.NOM)
        self.nom.setFont(marque.police(22, QFont.DemiBold, espacement=1))
        self.nom.setStyleSheet(marque.style_texte(22, "#ffffff", 600))
        separateur = QWidget()
        separateur.setFixedSize(1, 20)
        separateur.setStyleSheet("background: #2a4378;")
        self.devise = QLabel(marque.DEVISE)
        self.devise.setFont(marque.police(13))
        self.devise.setStyleSheet(marque.style_texte(13, "#cfdcf5"))
        rangee = QHBoxLayout(self)
        rangee.setContentsMargins(14, 0, 14, 0)
        rangee.setSpacing(12)
        rangee.addWidget(self.logo, 0, Qt.AlignVCenter)
        rangee.addWidget(self.nom, 0, Qt.AlignVCenter)
        rangee.addWidget(separateur, 0, Qt.AlignVCenter)
        rangee.addWidget(self.devise, 0, Qt.AlignVCenter)
        rangee.addStretch(1)

    def paintEvent(self, evenement) -> None:
        p = QPainter(self)
        degrade = QLinearGradient(0, 0, 0, self.height())
        degrade.setColorAt(0.0, QColor("#0e1838"))
        degrade.setColorAt(1.0, QColor("#0a1230"))
        p.fillRect(self.rect(), degrade)
        p.setPen(QColor("#1b2d5a"))
        p.drawLine(0, self.height() - 1, self.width(), self.height() - 1)
        p.end()
