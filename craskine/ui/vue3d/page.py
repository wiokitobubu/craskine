"""Espace 3D : la vue du mécanisme en volume et le panneau de ses dimensions.

« Transformer en 3D » crée la représentation (dimensions proposées, à
confirmer) et ouvre cet espace. L'utilisateur y complète les dimensions que
le schéma 2D ne donne pas — forme, épaisseur, largeur, couche de chaque
pièce, diamètre des axes — puis tourne autour du mécanisme, l'éclate, isole
une pièce, rejoue le mouvement calculé, et revient au schéma 2D.

La vue représente le mécanisme ; elle ne fait aucun calcul en 3D : le
mouvement affiché est celui de l'étude plane.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QSplitter,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ...i18n import tr, traducteur
from ...modele.geometrie3d import FORMES, FORMES_BATI, proposer
from ...modele.scene3d import construire
from ..document import Document, Ref
from ..icones import icone
from ..theme import theme
from ..widgets.champs import ChampNombre
from .vue import Vue3D


class PanneauDimensions(QWidget):
    """Les dimensions de chaque pièce et de chaque axe, et les réglages de la vue."""

    retour_2d = Signal()

    def __init__(self, document: Document, vue: Vue3D, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.doc = document
        self.vue = vue
        unites = lambda: self.doc.mecanisme.unites  # noqa: E731
        self.solide: Optional[str] = None
        self._silence = False

        self.titre = QLabel()
        self.titre.setProperty("role", "titre")
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setProperty("role", "secondaire")
        self.liste = QListWidget()
        self.liste.setObjectName("pieces_3d")
        self.liste.setMaximumHeight(170)
        self.liste.currentItemChanged.connect(self._sur_choix)

        self.forme = QComboBox()
        self.forme.activated.connect(lambda _: self._ecrire("forme", self.forme.currentData()))
        self.epaisseur = ChampNombre("longueur", unites, minimum=0.0, strict=True)
        self.epaisseur.modifie.connect(lambda v: self._ecrire("epaisseur", v))
        self.largeur = ChampNombre("longueur", unites, minimum=0.0, strict=True)
        self.largeur.modifie.connect(lambda v: self._ecrire("largeur", v))
        self.couche = QSpinBox()
        self.couche.setRange(1, 30)
        self.couche.valueChanged.connect(lambda v: self._ecrire("couche", int(v)))
        self.confirme = QCheckBox()
        self.confirme.clicked.connect(lambda etat: self._ecrire("confirme", bool(etat)))
        self.e_forme, self.e_epaisseur, self.e_largeur, self.e_couche = QLabel(), QLabel(), QLabel(), QLabel()
        formulaire = QFormLayout()
        formulaire.setSpacing(6)
        formulaire.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        formulaire.addRow(self.e_forme, self.forme)
        formulaire.addRow(self.e_epaisseur, self.epaisseur)
        formulaire.addRow(self.e_largeur, self.largeur)
        formulaire.addRow(self.e_couche, self.couche)
        self.cadre_piece = QFrame()
        self.cadre_piece.setProperty("role", "carte")
        pile_piece = QVBoxLayout(self.cadre_piece)
        pile_piece.setContentsMargins(10, 8, 10, 8)
        self.nom_piece = QLabel()
        self.nom_piece.setProperty("role", "rubrique")
        pile_piece.addWidget(self.nom_piece)
        pile_piece.addLayout(formulaire)
        pile_piece.addWidget(self.confirme)
        self.axes = QFormLayout()
        self.axes.setSpacing(6)
        self.e_axes = QLabel()
        self.e_axes.setProperty("role", "rubrique")
        pile_piece.addWidget(self.e_axes)
        pile_piece.addLayout(self.axes)
        self._champs_axes: Dict[str, ChampNombre] = {}

        self.bouton_confirmer = QPushButton()
        self.bouton_confirmer.setProperty("principal", True)
        self.bouton_confirmer.clicked.connect(self.tout_confirmer)
        self.bouton_proposer = QPushButton()
        self.bouton_proposer.clicked.connect(self.proposer_a_nouveau)
        actions = QHBoxLayout()
        actions.addWidget(self.bouton_confirmer)
        actions.addWidget(self.bouton_proposer)

        # -- vue -------------------------------------------------------------------------
        self.e_vue = QLabel()
        self.e_vue.setProperty("role", "rubrique")
        self.boutons_vues: Dict[str, QToolButton] = {}
        rangee_vues = QHBoxLayout()
        rangee_vues.setSpacing(4)
        for nom in ("iso", "face", "dessus", "cote"):
            bouton = QToolButton()
            bouton.setObjectName(f"vue_{nom}")
            bouton.clicked.connect(lambda _=False, n=nom: self.vue.vue(n))
            self.boutons_vues[nom] = bouton
            rangee_vues.addWidget(bouton)
        self.bouton_ajuster = QToolButton()
        self.bouton_ajuster.clicked.connect(self.vue.ajuster)
        rangee_vues.addWidget(self.bouton_ajuster)
        rangee_vues.addStretch(1)
        self.perspective = QCheckBox()
        self.perspective.setChecked(True)
        self.perspective.clicked.connect(self._sur_perspective)
        self.e_eclate = QLabel()
        self.eclate = QSlider(Qt.Horizontal)
        self.eclate.setRange(0, 100)
        self.eclate.valueChanged.connect(self._sur_eclate)
        self.isoler = QCheckBox()
        self.isoler.clicked.connect(self._sur_isoler)
        self.bouton_image = QPushButton()
        self.bouton_image.setIcon(icone("image", taille=16))
        self.bouton_image.clicked.connect(self._demander_image)
        self.bouton_retour = QPushButton()
        self.bouton_retour.setIcon(icone("barre", taille=16))
        self.bouton_retour.clicked.connect(self.retour_2d.emit)

        contenu = QWidget()
        pile = QVBoxLayout(contenu)
        pile.setContentsMargins(12, 10, 12, 10)
        pile.setSpacing(8)
        pile.addWidget(self.titre)
        pile.addWidget(self.note)
        pile.addWidget(self.liste)
        pile.addWidget(self.cadre_piece)
        pile.addLayout(actions)
        pile.addSpacing(6)
        pile.addWidget(self.e_vue)
        pile.addLayout(rangee_vues)
        pile.addWidget(self.perspective)
        pile.addWidget(self.e_eclate)
        pile.addWidget(self.eclate)
        pile.addWidget(self.isoler)
        pile.addWidget(self.bouton_image)
        pile.addStretch(1)
        pile.addWidget(self.bouton_retour)
        defilement = QScrollArea()
        defilement.setWidgetResizable(True)
        defilement.setFrameShape(QFrame.NoFrame)
        defilement.setWidget(contenu)
        disposition = QVBoxLayout(self)
        disposition.setContentsMargins(0, 0, 0, 0)
        disposition.addWidget(defilement)
        self.setMinimumWidth(270)
        traducteur.abonner(self.traduire)
        self.traduire()

    # ------------------------------------------------------------------ contenu
    def traduire(self) -> None:
        self.titre.setText(tr("vue3d.dimensions"))
        self.note.setText(tr("vue3d.note"))
        self.e_forme.setText(tr("vue3d.forme"))
        self.e_epaisseur.setText(tr("vue3d.epaisseur"))
        self.e_largeur.setText(tr("vue3d.largeur"))
        self.e_couche.setText(tr("vue3d.couche"))
        self.confirme.setText(tr("vue3d.confirme"))
        self.e_axes.setText(tr("vue3d.axes"))
        self.bouton_confirmer.setText(tr("vue3d.tout_confirmer"))
        self.bouton_proposer.setText(tr("vue3d.proposer"))
        self.bouton_proposer.setToolTip(tr("vue3d.proposer_aide"))
        self.e_vue.setText(tr("vue3d.vue"))
        for nom, bouton in self.boutons_vues.items():
            bouton.setText(tr(f"vue3d.vue_{nom}"))
        self.bouton_ajuster.setText(tr("vue3d.ajuster"))
        self.perspective.setText(tr("vue3d.perspective"))
        self.e_eclate.setText(tr("vue3d.eclate"))
        self.isoler.setText(tr("vue3d.isoler"))
        self.bouton_image.setText(tr("vue3d.image"))
        self.bouton_retour.setText(tr("vue3d.retour"))
        self.actualiser()

    def actualiser(self) -> None:
        """Remplit la liste des pièces et le formulaire de la pièce choisie."""
        m = self.doc.mecanisme
        modele = m.modele3d
        self._silence = True
        self.liste.clear()
        if modele is not None:
            for solide in m.solides.values():
                piece = modele.pieces.get(solide.id)
                if piece is None:
                    continue
                forme = tr(f"vue3d.formes.{piece.forme}")
                etat = "valider" if piece.confirme else "info"
                element = QListWidgetItem(icone(etat, couleur=theme.hex("succes" if piece.confirme else "attention"), taille=16), f"{solide.nom} — {forme}")
                element.setData(Qt.UserRole, solide.id)
                element.setToolTip(tr("vue3d.statut_confirme") if piece.confirme else tr("vue3d.statut_propose"))
                self.liste.addItem(element)
                if solide.id == self.solide:
                    self.liste.setCurrentItem(element)
        if self.liste.currentItem() is None and self.liste.count():
            self.liste.setCurrentRow(1 if self.liste.count() > 1 else 0)
        self._silence = False
        self._remplir_piece()
        a_confirmer = len(modele.a_confirmer()) if modele is not None else 0
        self.bouton_confirmer.setEnabled(a_confirmer > 0)

    def _sur_choix(self, element: Optional[QListWidgetItem], _precedent) -> None:
        if self._silence or element is None:
            return
        self.solide = element.data(Qt.UserRole)
        self._remplir_piece()
        if self.isoler.isChecked():
            self.vue.isoler = self.solide
        self.vue.surbrillance = self.solide
        self.vue.update()

    def _remplir_piece(self) -> None:
        m = self.doc.mecanisme
        modele = m.modele3d
        element = self.liste.currentItem()
        self.solide = element.data(Qt.UserRole) if element is not None else None
        piece = modele.pieces.get(self.solide) if modele is not None and self.solide else None
        self.cadre_piece.setEnabled(piece is not None)
        if piece is None:
            return
        self._silence = True
        solide = m.solides[self.solide]
        self.nom_piece.setText(solide.nom)
        self.forme.clear()
        for forme in (FORMES_BATI if solide.bati else FORMES):
            self.forme.addItem(tr(f"vue3d.formes.{forme}"), forme)
        self.forme.setCurrentIndex(max(0, self.forme.findData(piece.forme)))
        self.epaisseur.definir(piece.epaisseur)
        self.largeur.definir(piece.largeur)
        self.couche.setValue(max(1, piece.couche))
        for composant in (self.couche, self.e_couche, self.epaisseur, self.e_epaisseur):
            composant.setEnabled(not solide.bati)
        self.confirme.setChecked(piece.confirme)
        while self.axes.rowCount():
            self.axes.removeRow(0)
        self._champs_axes = {}
        for liaison in m.liaisons.values():
            if liaison.id in modele.axes and self.solide in (liaison.solide_a, liaison.solide_b):
                champ = ChampNombre("longueur", lambda: self.doc.mecanisme.unites, minimum=0.0, strict=True)
                champ.definir(modele.axes[liaison.id].diametre)
                champ.modifie.connect(lambda v, lid=liaison.id: self._ecrire_axe(lid, v))
                self.axes.addRow(QLabel(tr("vue3d.diametre", nom=liaison.nom)), champ)
                self._champs_axes[liaison.id] = champ
        self.e_axes.setVisible(bool(self._champs_axes))
        self._silence = False

    # --------------------------------------------------------------- écriture
    def _ecrire(self, champ: str, valeur) -> None:
        if self._silence or self.solide is None or self.doc.mecanisme.modele3d is None:
            return
        sid = self.solide
        with self.doc.modification(fusion=f"3d:{sid}:{champ}") as m:
            piece = m.modele3d.pieces[sid]
            setattr(piece, champ, valeur)
            if champ != "confirme":
                piece.confirme = True  # une dimension saisie est une dimension voulue
        self.doc.terminer_fusion()

    def _ecrire_axe(self, liaison_id: str, valeur) -> None:
        if self._silence or self.doc.mecanisme.modele3d is None:
            return
        with self.doc.modification() as m:
            axe = m.modele3d.axes[liaison_id]
            axe.diametre = valeur
            axe.confirme = True

    def tout_confirmer(self) -> None:
        if self.doc.mecanisme.modele3d is None:
            return
        with self.doc.modification() as m:
            m.modele3d.tout_confirmer()

    def proposer_a_nouveau(self) -> None:
        """Propositions recalculées pour tout ce qui n'est pas confirmé (les dimensions confirmées restent)."""
        with self.doc.modification() as m:
            m.modele3d = proposer(m, m.modele3d)

    # ------------------------------------------------------------------ vue
    def _sur_perspective(self, etat: bool) -> None:
        self.vue.camera.perspective = bool(etat)
        self.vue.update()

    def _sur_eclate(self, valeur: int) -> None:
        self.vue.eclate = valeur / 100.0
        self.vue.update()

    def _sur_isoler(self, etat: bool) -> None:
        self.vue.isoler = self.solide if etat else None
        self.vue.ajuster()

    def _demander_image(self) -> None:
        chemin, _ = QFileDialog.getSaveFileName(self, tr("vue3d.image"), tr("vue3d.titre_onglet") + ".png", "PNG (*.png)")
        if chemin:
            self.vue.grab().save(chemin if chemin.lower().endswith(".png") else chemin + ".png", "PNG")


class PageVue3D(QWidget):
    """Onglet « Vue 3D » : invitation à transformer, ou la vue et ses dimensions."""

    transformer_demande = Signal()
    retour_2d = Signal()

    def __init__(self, document: Document, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.doc = document
        self.vue = Vue3D()
        self.vue.selection_demandee.connect(lambda sid: self.doc.selectionner(Ref("solide", sid)))
        self.panneau = PanneauDimensions(document, self.vue)
        self.panneau.retour_2d.connect(self.retour_2d.emit)
        self.separateur = QSplitter(Qt.Horizontal)
        self.separateur.addWidget(self.vue)
        self.separateur.addWidget(self.panneau)
        self.separateur.setStretchFactor(0, 1)
        self.separateur.setSizes([900, 300])
        self.separateur.setChildrenCollapsible(False)

        self.invitation = QWidget()
        pile = QVBoxLayout(self.invitation)
        self.texte_invitation = QLabel()
        self.texte_invitation.setWordWrap(True)
        self.texte_invitation.setAlignment(Qt.AlignCenter)
        self.texte_invitation.setProperty("role", "secondaire")
        self.texte_invitation.setMaximumWidth(560)
        self.bouton_transformer = QPushButton()
        self.bouton_transformer.setProperty("principal", True)
        self.bouton_transformer.clicked.connect(self.transformer_demande.emit)
        pile.addStretch(1)
        pile.addWidget(self.texte_invitation, 0, Qt.AlignCenter)
        pile.addWidget(self.bouton_transformer, 0, Qt.AlignCenter)
        pile.addStretch(1)

        disposition = QVBoxLayout(self)
        disposition.setContentsMargins(0, 0, 0, 0)
        disposition.addWidget(self.separateur)
        disposition.addWidget(self.invitation)

        document.modele_change.connect(self.actualiser)
        document.temps_change.connect(lambda _: self._poses())
        document.resultats_change.connect(self._poses)
        document.selection_change.connect(self._sur_selection)
        traducteur.abonner(self.traduire)
        theme.change.connect(self._sur_theme)
        self.traduire()
        self._premiere = True

    def traduire(self) -> None:
        self.texte_invitation.setText(tr("vue3d.invitation"))
        self.bouton_transformer.setText(tr("vue3d.transformer"))
        self.actualiser()

    def _sur_theme(self, _nom: str) -> None:
        self.vue.update()

    def actualiser(self) -> None:
        m = self.doc.mecanisme
        actif = m.modele3d is not None
        self.separateur.setVisible(actif)
        self.invitation.setVisible(not actif)
        if not actif:
            self._premiere = True
            return
        self.vue.pas_couche = m.modele3d.epaisseur_max() + m.modele3d.jeu
        self.vue.a_confirmer = len(m.modele3d.a_confirmer())
        self.vue.definir_scene(construire(m, m.modele3d, self._etendues()), ajuster=self._premiere)
        self._premiere = False
        self._poses()
        self.panneau.actualiser()

    def _etendues(self) -> Dict[str, float]:
        """Course de chaque solide (m) dans les résultats : longueur utile des rails."""
        r = self.doc.resultats
        sortie: Dict[str, float] = {}
        if r is None or r.nb_instants < 2:
            return sortie
        for sid in self.doc.mecanisme.solides:
            if f"solide/{sid}/x" in r.canaux:
                xs, ys = r.valeurs(f"solide/{sid}/x"), r.valeurs(f"solide/{sid}/y")
                sortie[sid] = float(((xs.max() - xs.min()) ** 2 + (ys.max() - ys.min()) ** 2) ** 0.5)
        return sortie

    def _poses(self) -> None:
        m = self.doc.mecanisme
        if m.modele3d is None:
            return
        self.vue.definir_poses({sid: self.doc.pose(sid) for sid in m.solides})

    def _sur_selection(self) -> None:
        ref = self.doc.selection
        sid = ref.id if ref is not None and ref.genre in ("solide", "point") else None
        self.vue.surbrillance = sid
        if sid is not None:
            self.panneau.solide = sid
            self.panneau.actualiser()
        self.vue.update()
