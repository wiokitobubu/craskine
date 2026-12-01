"""Assistant de correction : les constats sur le mécanisme et leurs corrections vérifiées.

Repris de CRASKINE 1.1 : chaque constat est une carte (bord coloré selon la
gravité), avec les éléments en cause (un clic les désigne sur le schéma) et
des corrections. Une correction s'applique en **aperçu** : le mécanisme la
montre aussitôt, un bandeau propose de la garder ou de l'annuler.
"""

from __future__ import annotations

from typing import List, Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ...calcul.assistant import Constat, Correction, diagnostiquer
from ...i18n import tr, traducteur
from ..document import Document, Ref
from ..theme import theme

COULEURS_GRAVITE = {"erreur": "erreur", "attention": "attention", "info": "accent"}


class PanneauAssistant(QWidget):
    correction_appliquee = Signal(str)

    def __init__(self, document: Document, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.doc = document
        self.constats: List[Constat] = []
        self.apercu: Optional[str] = None
        """Texte de la correction en aperçu (gardée ou annulée par le bandeau)."""
        self._a_jour = False

        self.bandeau = QFrame()
        self.bandeau.setObjectName("bandeau_apercu")
        self.texte_apercu = QLabel()
        self.texte_apercu.setWordWrap(True)
        self.bouton_garder = QPushButton()
        self.bouton_garder.clicked.connect(self.garder)
        self.bouton_annuler = QPushButton()
        self.bouton_annuler.clicked.connect(self.annuler_apercu)
        rangee = QHBoxLayout(self.bandeau)
        rangee.setContentsMargins(12, 6, 8, 6)
        rangee.addWidget(self.texte_apercu, 1)
        rangee.addWidget(self.bouton_garder)
        rangee.addWidget(self.bouton_annuler)
        self.bandeau.hide()

        self.titre = QLabel()
        self.titre.setProperty("role", "secondaire")
        self.bouton_analyser = QPushButton()
        self.bouton_analyser.clicked.connect(self.analyser)
        haut = QHBoxLayout()
        haut.setContentsMargins(10, 6, 10, 2)
        haut.addWidget(self.titre, 1)
        haut.addWidget(self.bouton_analyser)

        self.contenu = QWidget()
        self.cartes = QVBoxLayout(self.contenu)
        self.cartes.setContentsMargins(10, 4, 10, 10)
        self.cartes.setSpacing(8)
        defilement = QScrollArea()
        defilement.setWidgetResizable(True)
        defilement.setFrameShape(QFrame.NoFrame)
        defilement.setWidget(self.contenu)

        disposition = QVBoxLayout(self)
        disposition.setContentsMargins(0, 0, 0, 0)
        disposition.addLayout(haut)
        disposition.addWidget(self.bandeau)
        disposition.addWidget(defilement, 1)

        self._minuteur = QTimer(self)
        self._minuteur.setSingleShot(True)
        self._minuteur.setInterval(250)
        self._minuteur.timeout.connect(self.analyser)
        document.modele_change.connect(self._planifier)
        traducteur.abonner(self.traduire)
        theme.change.connect(self._sur_theme)
        self.traduire()

    # ------------------------------------------------------------- analyse
    def _planifier(self) -> None:
        self._a_jour = False
        if self.isVisible():
            self._minuteur.start()

    def showEvent(self, evenement) -> None:
        super().showEvent(evenement)
        if not self._a_jour:
            self.analyser()

    def analyser(self) -> None:
        self.constats = diagnostiquer(self.doc.mecanisme)
        self._a_jour = True
        self._afficher()

    def traduire(self) -> None:
        self.bouton_analyser.setText(tr("assistant.analyser"))
        self.bouton_garder.setText(tr("assistant.garder"))
        self.bouton_annuler.setText(tr("assistant.annuler"))
        self._afficher()

    def _sur_theme(self, _nom: str) -> None:
        self._afficher()

    def _vider(self) -> None:
        while self.cartes.count():
            element = self.cartes.takeAt(0)
            ancien = element.widget()
            if ancien is not None:
                ancien.hide()
                ancien.deleteLater()

    def _afficher(self) -> None:
        self._vider()
        erreurs = sum(c.gravite == "erreur" for c in self.constats)
        attentions = sum(c.gravite == "attention" for c in self.constats)
        self.titre.setText(tr("assistant.resume", erreurs=erreurs, attentions=attentions) if self.constats else tr("assistant.intro"))
        for constat in self.constats:
            self.cartes.addWidget(self._carte(constat))
        self.cartes.addStretch(1)
        c = theme.hex
        self.bandeau.setStyleSheet(
            f"#bandeau_apercu {{ background: {c('succes')}; border-radius: 8px; margin: 2px 10px; }}"
            f"#bandeau_apercu QLabel {{ color: #ffffff; font-weight: 600; }}"
            f"#bandeau_apercu QPushButton {{ background: #ffffff; color: #146c43; border: none; padding: 4px 12px; }}"
        )

    def _carte(self, constat: Constat) -> QFrame:
        c = theme.hex
        carte = QFrame()
        carte.setObjectName("carte_constat")
        couleur = c(COULEURS_GRAVITE[constat.gravite])
        carte.setStyleSheet(
            f"#carte_constat {{ background: {c('surface_haute')}; border: 1px solid {c('bordure')};"
            f" border-left: 4px solid {couleur}; border-radius: 6px; }}"
        )
        pile = QVBoxLayout(carte)
        pile.setContentsMargins(10, 6, 10, 8)
        pile.setSpacing(4)
        entete = QLabel(f"<b style='color:{couleur}'>{tr(f'assistant.gravite.{constat.gravite}').upper()}</b>&nbsp;&nbsp;"
                        + tr(f"assistant.constat.{constat.code}", **constat.parametres))
        entete.setWordWrap(True)
        entete.setTextFormat(Qt.RichText)
        pile.addWidget(entete)
        if constat.objets:
            liens = []
            for genre, identifiant in constat.objets:
                objet = self.doc.objet(Ref(genre, identifiant))
                nom = getattr(objet, "nom", identifiant) if objet is not None else identifiant
                liens.append(f"<a href='{genre}:{identifiant}' style='color:{c('cyan')}'>{nom}</a>")
            elements = QLabel(tr("assistant.elements") + " " + ", ".join(liens))
            elements.setTextFormat(Qt.RichText)
            elements.setProperty("role", "secondaire")
            elements.linkActivated.connect(self._designer)
            pile.addWidget(elements)
        for correction in constat.corrections:
            rangee = QHBoxLayout()
            texte = QLabel(self.texte_correction(correction))
            texte.setWordWrap(True)
            bouton = QPushButton(tr("assistant.appliquer"))
            bouton.setObjectName("appliquer_correction")
            bouton.setProperty("principal", True)
            bouton.clicked.connect(lambda _=False, cor=correction: self.appliquer(cor))
            rangee.addWidget(texte, 1)
            rangee.addWidget(bouton)
            pile.addLayout(rangee)
        return carte

    def _designer(self, lien: str) -> None:
        genre, identifiant = lien.split(":", 1)
        self.doc.selectionner(Ref(genre, identifiant))

    # ------------------------------------------------------------ corrections
    @staticmethod
    def texte_correction(correction: Correction) -> str:
        parametres = dict(correction.parametres)
        if "type" in parametres:
            parametres["type"] = tr(f"liaison.type.{parametres['type']}").lower()
        return tr(f"assistant.correction.{correction.code}", **parametres)

    def appliquer(self, correction: Correction) -> None:
        """Applique la correction (annulable) et la montre en aperçu : le bandeau permet de revenir en arrière."""
        texte = self.texte_correction(correction)
        with self.doc.modification() as m:
            correction.appliquer(m)
        self.apercu = texte
        self.texte_apercu.setText(tr("assistant.apercu", correction=texte))
        self.bandeau.show()
        self.analyser()
        self.correction_appliquee.emit(texte)

    def garder(self) -> None:
        self.apercu = None
        self.bandeau.hide()

    def annuler_apercu(self) -> None:
        if self.apercu is not None:
            self.doc.annuler()
        self.apercu = None
        self.bandeau.hide()
        self.analyser()
