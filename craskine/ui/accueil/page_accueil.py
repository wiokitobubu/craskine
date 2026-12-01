"""Page d'accueil de CRASKINE : démarrer, projets récents, exemples, aide — et l'animation en continu.

Reprise de l'accueil de CRASKINE 1.1 : une colonne de commandes à gauche
(sur la couleur des panneaux du thème), l'animation de démarrage qui tourne en
boucle à droite sur le fond de plan d'ingénieur. Le logo n'y figure pas.

La question de bienvenue de Sikax (« Es-tu nouveau sur … ? ») ouvre la
colonne : elle lance le tutoriel ou mène directement au travail.

La page recouvre toute la fenêtre principale ; elle émet ``demande`` avec le
nom de l'action choisie, et la fenêtre fait le reste.
"""

from __future__ import annotations

import os
import time
from datetime import datetime
from typing import List, Optional, Sequence, Tuple

from PySide6.QtCore import QEvent, QObject, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QKeyEvent, QPainter
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ...i18n import tr, traducteur
from ..icones import icone
from ..theme import theme
from .. import marque
from . import animation

VITESSE_BOUCLE = 0.55
"""Vitesse de l'animation de l'accueil (CRASKINE : ``5 + temps × 0,55``, en pleine simulation)."""


class BoutonAccueil(QPushButton):
    """Commande de l'accueil : pictogramme cyan, titre et ligne d'explication."""

    def __init__(self, pictogramme: str, titre: str, detail: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("bouton_accueil")
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.pictogramme = pictogramme
        self.icone = QLabel()
        self.icone.setFixedSize(22, 22)
        self.titre = QLabel(titre)
        self.titre.setObjectName("titre_bouton")
        self.detail = QLabel(detail)
        self.detail.setObjectName("detail_bouton")
        self.detail.setVisible(bool(detail))
        textes = QVBoxLayout()
        textes.setSpacing(0)
        textes.addWidget(self.titre)
        textes.addWidget(self.detail)
        rangee = QHBoxLayout(self)
        rangee.setContentsMargins(12, 7, 12, 7)
        rangee.setSpacing(10)
        rangee.addWidget(self.icone, 0, Qt.AlignVCenter)
        rangee.addLayout(textes, 1)
        for etiquette in (self.icone, self.titre, self.detail):
            etiquette.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setProperty("double", bool(detail))  # hauteur fixée par la feuille de style de la page
        self.colorer()

    def colorer(self) -> None:
        self.icone.setPixmap(icone(self.pictogramme, couleur=theme.hex("cyan"), taille=20).pixmap(20, 20))


class ScenePlan(QWidget):
    """Moitié droite : fond de plan, animation en boucle et légende."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._t0 = time.monotonic()
        self.legende = tr("accueil.slogan")
        self._minuteur = QTimer(self)
        self._minuteur.setInterval(16)
        self._minuteur.timeout.connect(self.update)

    def animer(self, actif: bool) -> None:
        if actif:
            self._minuteur.start()
        else:
            self._minuteur.stop()

    @property
    def instant(self) -> float:
        return 5.0 + (time.monotonic() - self._t0) * VITESSE_BOUCLE

    def paintEvent(self, evenement) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(animation.FOND))
        animation.dessiner_plan(p, self.width(), self.height())
        largeur, hauteur = self.width() * 0.92, self.height() * 0.80
        p.save()
        p.translate((self.width() - largeur) / 2, (self.height() - hauteur) / 2)
        animation.dessiner(p, largeur, hauteur, self.instant)
        p.restore()
        p.setFont(marque.police(12.5, espacement=2))
        p.setPen(QColor("#4d6591"))
        p.drawText(QRectF(0, self.height() - 46, self.width(), 20), Qt.AlignCenter, self.legende)
        p.end()


class PageAccueil(QFrame):
    """Page d'accueil, superposée à toute la fenêtre principale."""

    demande = Signal(str, str)
    """(action, argument) : ``nouveau``, ``ouvrir``, ``importer``, ``recent`` (chemin), ``exemple`` (chemin),
    ``tutoriel``, ``cours``, ``travailler``."""

    def __init__(self, fenetre: QWidget) -> None:
        super().__init__(fenetre)
        self.setObjectName("page_accueil")
        self.fenetre = fenetre
        self.recents: List[str] = []
        self.exemples: List[Tuple[str, str, str]] = []  # (titre, détail, chemin)
        self.boutons: List[BoutonAccueil] = []

        self.colonne = QWidget()
        self.colonne.setObjectName("colonne_accueil")
        self.contenu = QVBoxLayout(self.colonne)
        self.contenu.setContentsMargins(40, 34, 40, 24)
        self.contenu.setSpacing(5)
        defilement = QScrollArea()
        defilement.setObjectName("defilement_accueil")
        defilement.setWidgetResizable(True)
        defilement.setFrameShape(QFrame.NoFrame)
        defilement.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        defilement.setWidget(self.colonne)
        self.defilement = defilement
        self.scene = ScenePlan()
        self.fermer = QToolButton(self)
        self.fermer.setObjectName("fermer_accueil")
        self.fermer.setText("✕")
        self.fermer.setFixedSize(32, 32)
        self.fermer.setCursor(Qt.PointingHandCursor)
        self.fermer.clicked.connect(lambda: self.demande.emit("travailler", ""))

        rangee = QHBoxLayout(self)
        rangee.setContentsMargins(0, 0, 0, 0)
        rangee.setSpacing(0)
        rangee.addWidget(defilement)
        rangee.addWidget(self.scene, 1)

        fenetre.installEventFilter(self)
        traducteur.abonner(self.reconstruire)
        theme.change.connect(self._sur_theme)
        self.hide()

    # ------------------------------------------------------------ contenu
    def remplir(self, recents: Sequence[str], exemples: Sequence[Tuple[str, str, str]]) -> None:
        self.recents = list(recents)
        self.exemples = list(exemples)
        self.reconstruire()

    def _vider(self) -> None:
        while self.contenu.count():
            element = self.contenu.takeAt(0)
            ancien = element.widget()
            if ancien is not None:
                ancien.hide()
                ancien.deleteLater()

    def _rubrique(self, texte: str) -> None:
        etiquette = QLabel(texte.upper())
        etiquette.setObjectName("rubrique_accueil")
        self.contenu.addSpacing(17)
        self.contenu.addWidget(etiquette)
        self.contenu.addSpacing(1)

    def _bouton(self, pictogramme: str, titre: str, detail: str, action: str, argument: str = "") -> BoutonAccueil:
        bouton = BoutonAccueil(pictogramme, titre, detail)
        bouton.setObjectName(f"accueil_{action}")
        bouton.clicked.connect(lambda _=False, a=action, g=argument: self.demande.emit(a, g))
        self.contenu.addWidget(bouton)
        self.boutons.append(bouton)
        return bouton

    def reconstruire(self) -> None:
        self._vider()
        self.boutons = []
        titre = QLabel(marque.NOM)
        titre.setObjectName("titre_accueil")
        titre.setFont(marque.police(34, QFont.DemiBold, espacement=1))
        titre.setStyleSheet(marque.style_texte(34, theme.hex("texte"), 600))
        sous_titre = QLabel(marque.SOUS_TITRE)
        sous_titre.setObjectName("sous_titre_accueil")
        self.contenu.addWidget(titre)
        self.contenu.addWidget(sous_titre)

        self._rubrique(tr("accueil.prise_en_main"))
        question = QLabel(tr("accueil_dialogue.question"))
        question.setObjectName("question_accueil")
        self.contenu.addWidget(question)
        self._bouton("tutoriel", tr("accueil_dialogue.nouveau"), tr("accueil_dialogue.nouveau_detail"), "tutoriel").setProperty("principal", True)
        self._bouton("selection", tr("accueil_dialogue.habitue"), tr("accueil_dialogue.habitue_detail"), "travailler")

        self._rubrique(tr("accueil.demarrer"))
        self._bouton("nouveau", tr("accueil.nouveau"), tr("accueil.nouveau_detail"), "nouveau")
        self._bouton("ouvrir", tr("accueil.ouvrir"), tr("accueil.ouvrir_detail"), "ouvrir")
        self._bouton("photo", tr("accueil.importer"), tr("accueil.importer_detail"), "importer")

        self._rubrique(tr("accueil.recents"))
        presents = [c for c in self.recents if os.path.isfile(c)]
        if presents:
            for chemin in presents[:6]:
                date = datetime.fromtimestamp(os.path.getmtime(chemin)).strftime("%d/%m/%Y %H:%M")
                self._bouton("dossier", os.path.basename(chemin), f"{os.path.dirname(chemin)} · {date}", "recent", chemin)
        else:
            aucun = QLabel(tr("accueil.aucun_recent"))
            aucun.setObjectName("aucun_recent")
            self.contenu.addWidget(aucun)

        self._rubrique(tr("accueil.exemples"))
        for titre_exemple, detail, chemin in self.exemples:
            self._bouton("barre", titre_exemple, detail, "exemple", chemin)

        self._rubrique(tr("accueil.aide"))
        self._bouton("tutoriel", tr("accueil.apprentissage"), tr("accueil.apprentissage_detail"), "tutoriel")
        self._bouton("cours", tr("accueil.cours"), tr("accueil.cours_detail"), "cours")

        self.contenu.addStretch(1)
        version = QLabel(marque.mention_version())
        version.setObjectName("version_accueil")
        self.contenu.addSpacing(18)
        self.contenu.addWidget(version)
        self.scene.legende = tr("accueil.slogan")
        self.fermer.setToolTip(tr("accueil.fermer"))
        self._habiller()

    def _habiller(self) -> None:
        c = theme.hex
        self.setStyleSheet(
            f"#page_accueil {{ background: {c('fenetre')}; }}"
            f"#defilement_accueil, #colonne_accueil {{ background: {c('surface')}; }}"
            f"#defilement_accueil {{ border-right: 1px solid {c('bordure')}; }}"
            f"#sous_titre_accueil, #aucun_recent, #version_accueil {{ color: {c('texte_secondaire')}; }}"
            f"#rubrique_accueil {{ color: {c('texte_secondaire')}; font-size: 11px; letter-spacing: 0.6px; font-weight: 600; }}"
            f"#question_accueil {{ color: {c('texte')}; font-size: 14px; padding: 2px 0 6px 0; }}"
            f"QPushButton[objectName^='accueil_'] {{ text-align: left; background: {c('surface_haute')};"
            f" border: 1px solid {c('bordure')}; border-radius: 7px; padding: 0; margin: 0; min-height: 34px; }}"
            f"QPushButton[objectName^='accueil_'][double='true'] {{ min-height: 44px; }}"
            f"QPushButton[objectName^='accueil_']:hover {{ border-color: {c('accent')}; background: {c('selection')}; }}"
            f"QPushButton[objectName^='accueil_']:focus {{ border-color: {c('cyan')}; }}"
            f"QPushButton[principal='true'] {{ background: {c('selection')}; border-color: {c('accent')}; }}"
            f"#titre_bouton {{ color: {c('texte')}; font-size: 13px; }}"
            f"#detail_bouton {{ color: {c('texte_secondaire')}; font-size: 11.5px; }}"
            f"#fermer_accueil {{ color: #8d9cc0; background: #0e1a3dd9; border: 1px solid #2a4378; border-radius: 16px;"
            f" font-size: 14px; padding: 0; }}"
            f"#fermer_accueil:hover {{ color: #ffffff; border-color: #35d4ff; }}"
            f"QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}"
            f"QScrollBar::handle:vertical {{ background: {c('bordure')}; border-radius: 4px; margin: 2px; min-height: 28px; }}"
            f"QScrollBar::handle:vertical:hover {{ background: {c('texte_inactif')}; }}"
            f"QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}"
            f"QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}"
        )
        for bouton in self.boutons:
            bouton.colorer()

    def _sur_theme(self, _nom: str) -> None:
        self._habiller()

    # ------------------------------------------------------------ affichage
    def montrer(self) -> None:
        self._placer()
        self.show()
        self.raise_()
        self.scene.animer(True)
        self.setFocus()

    def cacher(self) -> None:
        self.scene.animer(False)
        self.hide()

    def _placer(self) -> None:
        self.setGeometry(self.fenetre.rect())
        self.defilement.setFixedWidth(min(480, max(320, int(self.width() * 0.48))))
        self.fermer.move(self.width() - 48, 12)
        self.fermer.raise_()

    def eventFilter(self, objet: QObject, evenement: QEvent) -> bool:
        if objet is self.fenetre and evenement.type() == QEvent.Resize and self.isVisible():
            self._placer()
        return False

    def keyPressEvent(self, evenement: QKeyEvent) -> None:
        if evenement.key() == Qt.Key_Escape:
            self.demande.emit("travailler", "")
        else:
            super().keyPressEvent(evenement)
