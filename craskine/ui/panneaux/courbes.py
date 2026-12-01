"""Courbes, organisées selon les trois études : cinématique, statique, dynamique.

Chaque catégorie montre les derniers résultats qui la concernent, tous calculés
sur le modèle actuel (voir ``Resultats.categories``) :

- **Cinématique** : positions, vitesses et accélérations linéaires et
  angulaires, trajectoires des points (y en fonction de x) ;
- **Statique** : réactions des liaisons (composantes X, Y, résultante,
  moment transmissible), efforts de contact, forces appliquées, efforts
  moteurs — en diagramme pour une seule position, en courbes en fonction de
  la position ou de l'angle pour un balayage ;
- **Dynamique** : réactions dynamiques, couples moteurs et résistants,
  puissance, énergies, vitesses et accélérations pendant le mouvement.

L'utilisateur choisit l'objet (solide, point, liaison, moteur, action), la
grandeur — parmi celles que le calcul a réellement produites — et l'axe
horizontal (le temps, l'angle d'un moteur ou une autre grandeur). Les courbes
s'empilent par unité (une bande par unité, axe horizontal commun) ; chacune
peut être masquée, recolorée, retirée. Un curseur vertical et un repère sur
chaque courbe suivent l'animation. Export PNG, CSV et Excel.

Aucune valeur n'est inventée : une grandeur indéfinie (point mort) laisse un
trou dans la courbe, et une valeur isolée démesurée ne règle pas l'échelle
(elle est signalée). Les intervalles proches d'un point mort sont grisés.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

os.environ.setdefault("PYQTGRAPH_QT_LIB", "PySide6")

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QButtonGroup,
    QColorDialog,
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
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ...calcul import Resultats
from ...calcul.resultats import CATEGORIES
from ...fichiers.excel import Graphique
from ...i18n import tr, traducteur
from ..document import Document, Ref
from ..icones import icone
from ..theme import theme

COULEURS = ("#3B82F6", "#F97316", "#22C55E", "#EC4899", "#A855F7", "#EAB308", "#14B8A6", "#EF4444", "#0EA5E9", "#84CC16")

GRANDEURS: Dict[str, Dict[str, Tuple[str, ...]]] = {
    "cinematique": {
        "point": ("x", "y", "trajectoire", "v", "vx", "vy", "a", "ax", "ay"),
        "solide": ("angle", "omega", "alpha", "x", "y", "v", "vx", "vy", "a", "ax", "ay"),
        "liaison": ("angle", "deplacement", "vitesse_angulaire", "vitesse"),
        "moteur": ("position", "vitesse"),
    },
    "statique": {
        "liaison": ("R", "X", "Y", "N", "Fn", "Ft", "Fr", "couple_a", "couple_b"),
        "moteur": ("effort",),
        "action": ("f", "fx", "fy", "mz", "effort", "longueur"),
    },
    "dynamique": {
        "liaison": ("R", "X", "Y", "N", "Fn", "Ft", "Fr", "couple_a", "couple_b"),
        "moteur": ("effort", "puissance", "vitesse"),
        "action": ("f", "fx", "fy", "mz", "effort"),
        "energie": ("mecanique", "cinetique", "potentielle"),
        "solide": ("omega", "alpha", "v", "a", "vx", "vy", "ax", "ay"),
        "point": ("v", "a", "vx", "vy", "ax", "ay"),
    },
}
"""Grandeurs proposées dans chaque catégorie, par famille d'objets, dans l'ordre d'affichage."""

FAMILLES = ("point", "solide", "liaison", "moteur", "action", "energie")

DIAGRAMMES = ("R", "XY", "N", "contacts", "actions", "moteurs")
"""Diagrammes de l'étude statique dans une seule position."""

PIC = 20.0
"""Une valeur plus de 20 fois au-dessus du 99e centile est un pic : elle ne règle pas l'échelle."""

TRAJECTOIRE = "trajectoire:"

HAUTEUR_BANDE = 130
"""Hauteur minimale (px) d'une bande de courbes ; au-delà de ce que le panneau peut montrer, on fait défiler."""


def echelle_robuste(series: List[np.ndarray]) -> Optional[Tuple[float, float, float]]:
    """(bas, haut, pic) : plage d'affichage et valeur du pic écarté, ou ``None`` s'il n'y a pas de pic."""
    if not series:
        return None
    valeurs = np.concatenate([np.asarray(v, dtype=float).ravel() for v in series])
    valeurs = valeurs[np.isfinite(valeurs)]
    if valeurs.size < 8:
        return None
    absolues = np.abs(valeurs)
    ordinaire = float(np.percentile(absolues, 99.0))
    extreme = float(np.max(absolues))
    if extreme <= PIC * max(ordinaire, 1e-300):
        return None
    garde = valeurs[absolues <= 2.0 * ordinaire]
    bas, haut = float(np.min(garde)), float(np.max(garde))
    marge = 0.08 * max(haut - bas, ordinaire, 1e-300)
    return bas - marge, haut + marge, float(valeurs[np.argmax(absolues)])


def plage_constante(series: List[np.ndarray]) -> Optional[Tuple[float, float]]:
    """Plage d'affichage d'une grandeur constante (ou nulle), ``None`` si elle varie vraiment.

    Sans cela, l'échelle automatique grossit le bruit d'arrondi (10⁻¹⁴ sur
    une vitesse constante, 10⁻¹⁵ sur une accélération nulle) jusqu'à remplir
    le graphique : une vitesse constante semblerait trembler.
    """
    if not series:
        return None
    valeurs = np.concatenate([np.asarray(v, dtype=float).ravel() for v in series])
    valeurs = valeurs[np.isfinite(valeurs)]
    if valeurs.size == 0:
        return None
    haut, bas = float(np.max(valeurs)), float(np.min(valeurs))
    ampleur = max(abs(haut), abs(bas))
    if ampleur < 1e-9:
        return -1.0, 1.0
    if haut - bas <= 1e-7 * ampleur:
        centre = 0.5 * (haut + bas)
        demi = 0.1 * abs(centre)
        return centre - demi, centre + demi
    return None


@dataclass
class Courbe:
    cle: str
    """Canal des résultats, ou ``trajectoire:point/<solide>/<point>`` pour une trajectoire."""
    couleur: str
    visible: bool = True

    @property
    def trajectoire(self) -> bool:
        return self.cle.startswith(TRAJECTOIRE)

    @property
    def base(self) -> str:
        """Préfixe ``point/S1/P2/`` d'une trajectoire."""
        return self.cle[len(TRAJECTOIRE):] + "/"


@dataclass
class EtatCategorie:
    courbes: List[Courbe]
    abscisse: Optional[str] = None
    """Canal porté en abscisse ; ``None`` : le temps."""
    resultats: Optional[Resultats] = None
    """Résultats pour lesquels les courbes ont été choisies (on les réinitialise sur de nouveaux)."""
    diagramme: str = "R"


class LigneCourbe(QWidget):
    """Une courbe de la liste : visibilité, couleur, nom, retrait."""

    change = Signal()

    def __init__(self, panneau: "PanneauCourbes", courbe: Courbe, texte: str) -> None:
        super().__init__()
        self.panneau = panneau
        self.courbe = courbe
        self.case = QToolButton()
        self.case.setCheckable(True)
        self.case.setChecked(courbe.visible)
        self.case.setAutoRaise(True)
        self.case.setFixedSize(22, 22)
        self.case.clicked.connect(self._basculer)
        self.pastille = QToolButton()
        self.pastille.setFixedSize(18, 18)
        self.pastille.setCursor(Qt.PointingHandCursor)
        self.pastille.clicked.connect(self._choisir_couleur)
        self.nom = QLabel(texte)
        self.nom.setToolTip(texte)
        self.nom.setMinimumWidth(20)
        self.nom.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)  # un nom trop long est coupé, pas la liste
        self.retirer = QToolButton()
        self.retirer.setAutoRaise(True)
        self.retirer.setText("✕")
        self.retirer.setFixedSize(22, 22)
        self.retirer.clicked.connect(lambda: self.panneau.retirer_courbe(self.courbe))
        rangee = QHBoxLayout(self)
        rangee.setContentsMargins(4, 1, 2, 1)
        rangee.setSpacing(6)
        rangee.addWidget(self.case)
        rangee.addWidget(self.pastille)
        rangee.addWidget(self.nom, 1)
        rangee.addWidget(self.retirer)
        self.habiller()

    def habiller(self) -> None:
        self.case.setIcon(icone("valider" if self.courbe.visible else "supprimer", taille=14))
        self.case.setToolTip(tr("courbes.masquer") if self.courbe.visible else tr("courbes.afficher"))
        self.pastille.setStyleSheet(
            f"QToolButton {{ background: {self.courbe.couleur}; border: 1px solid {theme.hex('bordure')}; border-radius: 9px; }}"
        )
        self.pastille.setToolTip(tr("courbes.changer_couleur"))
        self.retirer.setToolTip(tr("courbes.retirer"))
        self.nom.setEnabled(self.courbe.visible)

    def _basculer(self) -> None:
        self.panneau.montrer_courbe(self.courbe, self.case.isChecked())

    def _choisir_couleur(self) -> None:
        couleur = QColorDialog.getColor(QColor(self.courbe.couleur), self, tr("courbes.changer_couleur"))
        if couleur.isValid():
            self.panneau.colorer_courbe(self.courbe, couleur.name().upper())


class PanneauCourbes(QWidget):
    exporter_demande = Signal(list)
    """Demande d'export Excel des grandeurs données (liste de clés)."""
    lancer_demande = Signal(str)
    """Demande de lancer une étude du type donné (depuis une catégorie encore vide)."""

    def __init__(self, document: Document, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.doc = document
        self.etats: Dict[str, EtatCategorie] = {c: EtatCategorie([]) for c in CATEGORIES}
        self.categorie = "cinematique"
        self._silence = False
        self.graphes: List[pg.PlotItem] = []
        self.bandes: List[str] = []
        self._lignes: List[pg.InfiniteLine] = []
        self._reperes: List[Tuple[pg.ScatterPlotItem, List[Courbe]]] = []
        self.message_pics = ""

        # -- barre du haut : catégories, source, exports --------------------------------
        self.boutons_categories: Dict[str, QToolButton] = {}
        self._groupe = QButtonGroup(self)
        self._groupe.setExclusive(True)
        barre = QHBoxLayout()
        barre.setContentsMargins(10, 6, 10, 4)
        barre.setSpacing(4)
        for i, categorie in enumerate(CATEGORIES):
            bouton = QToolButton()
            bouton.setObjectName(f"categorie_{categorie}")
            bouton.setCheckable(True)
            bouton.setToolButtonStyle(Qt.ToolButtonTextOnly)
            self._groupe.addButton(bouton, i)
            self.boutons_categories[categorie] = bouton
            barre.addWidget(bouton)
        self._groupe.idClicked.connect(lambda i: self.choisir_categorie(CATEGORIES[i]))
        self.source = QLabel()
        self.source.setProperty("role", "secondaire")
        self.source.setMinimumWidth(40)
        barre.addSpacing(10)
        barre.addWidget(self.source, 1)
        self.bouton_png = QToolButton()
        self.bouton_png.clicked.connect(self._demander_png)
        self.bouton_csv = QToolButton()
        self.bouton_csv.clicked.connect(self._demander_csv)
        self.bouton_excel = QToolButton()
        self.bouton_excel.clicked.connect(lambda: self.exporter_demande.emit(self.cles_affichees()))
        for bouton in (self.bouton_png, self.bouton_csv, self.bouton_excel):
            bouton.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            barre.addWidget(bouton)

        # -- colonne de gauche : ajouter une courbe, liste des courbes -------------------
        self.choix_objet = QComboBox()
        self.choix_objet.setMinimumWidth(120)
        self.choix_objet.activated.connect(lambda _: self._remplir_grandeurs())
        self.choix_grandeur = QComboBox()
        self.choix_grandeur.setMinimumWidth(120)
        self.choix_abscisse = QComboBox()
        self.choix_abscisse.setMinimumWidth(120)
        self.choix_abscisse.activated.connect(lambda i: self.definir_abscisse(self.choix_abscisse.itemData(i)))
        self.bouton_ajouter = QPushButton()
        self.bouton_ajouter.setProperty("principal", True)
        self.bouton_ajouter.clicked.connect(self._ajouter_choisie)
        self.e_objet, self.e_grandeur, self.e_abscisse = QLabel(), QLabel(), QLabel()
        formulaire = QFormLayout()
        formulaire.setContentsMargins(0, 0, 0, 0)
        formulaire.setSpacing(6)
        formulaire.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        formulaire.addRow(self.e_objet, self.choix_objet)
        formulaire.addRow(self.e_grandeur, self.choix_grandeur)
        formulaire.addRow(self.e_abscisse, self.choix_abscisse)
        self.liste = QListWidget()
        self.liste.setObjectName("liste_courbes")
        self.liste.setSelectionMode(QListWidget.NoSelection)
        self.liste.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.bouton_defaut = QToolButton()
        self.bouton_defaut.clicked.connect(self.courbes_par_defaut)
        self.bouton_vider = QToolButton()
        self.bouton_vider.clicked.connect(self.vider)
        actions = QHBoxLayout()
        actions.setSpacing(4)
        actions.addWidget(self.bouton_defaut)
        actions.addWidget(self.bouton_vider)
        actions.addStretch(1)
        self.e_liste = QLabel()
        self.e_liste.setProperty("role", "rubrique")
        self.colonne_courbes = QWidget()
        colonne = QVBoxLayout(self.colonne_courbes)
        colonne.setContentsMargins(0, 0, 0, 0)
        colonne.setSpacing(6)
        colonne.addLayout(formulaire)
        colonne.addWidget(self.bouton_ajouter)
        colonne.addWidget(self.e_liste)
        colonne.addWidget(self.liste, 1)
        colonne.addLayout(actions)

        # diagramme de la statique en une seule position
        self.choix_diagramme = QComboBox()
        self.choix_diagramme.activated.connect(lambda i: self.choisir_diagramme(self.choix_diagramme.itemData(i)))
        self.note_diagramme = QLabel()
        self.note_diagramme.setWordWrap(True)
        self.note_diagramme.setProperty("role", "secondaire")
        self.e_diagramme = QLabel()
        self.colonne_diagramme = QWidget()
        colonne_d = QVBoxLayout(self.colonne_diagramme)
        colonne_d.setContentsMargins(0, 0, 0, 0)
        colonne_d.addWidget(self.e_diagramme)
        colonne_d.addWidget(self.choix_diagramme)
        colonne_d.addWidget(self.note_diagramme)
        colonne_d.addStretch(1)

        self.gauche = QStackedWidget()
        self.gauche.addWidget(self.colonne_courbes)
        self.gauche.addWidget(self.colonne_diagramme)
        cadre_gauche = QWidget()
        cadre = QVBoxLayout(cadre_gauche)
        cadre.setContentsMargins(10, 4, 6, 8)
        cadre.addWidget(self.gauche)
        cadre_gauche.setMinimumWidth(210)

        # -- droite : graphiques, ou invitation à lancer l'étude -------------------------
        self.zone = pg.GraphicsLayoutWidget()
        self.zone.setObjectName("zone_courbes")
        self.vide = QWidget()
        pile_vide = QVBoxLayout(self.vide)
        self.message_vide = QLabel()
        self.message_vide.setWordWrap(True)
        self.message_vide.setAlignment(Qt.AlignCenter)
        self.message_vide.setProperty("role", "secondaire")
        self.bouton_lancer = QPushButton()
        self.bouton_lancer.setProperty("principal", True)
        self.bouton_lancer.clicked.connect(lambda: self.lancer_demande.emit(self.categorie))
        pile_vide.addStretch(1)
        pile_vide.addWidget(self.message_vide)
        pile_vide.addWidget(self.bouton_lancer, 0, Qt.AlignCenter)
        pile_vide.addStretch(1)
        self.defilement = QScrollArea()
        self.defilement.setWidgetResizable(True)
        self.defilement.setFrameShape(QFrame.NoFrame)
        self.defilement.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.defilement.setWidget(self.zone)
        self.droite = QStackedWidget()
        self.droite.addWidget(self.defilement)
        self.droite.addWidget(self.vide)

        self.separateur = QSplitter(Qt.Horizontal)
        self.separateur.addWidget(cadre_gauche)
        self.separateur.addWidget(self.droite)
        self.separateur.setStretchFactor(0, 0)
        self.separateur.setStretchFactor(1, 1)
        self.separateur.setSizes([250, 900])
        self.separateur.setChildrenCollapsible(False)

        disposition = QVBoxLayout(self)
        disposition.setContentsMargins(0, 0, 0, 0)
        disposition.setSpacing(0)
        disposition.addLayout(barre)
        disposition.addWidget(self.separateur, 1)

        document.resultats_change.connect(self._sur_resultats)
        document.selection_change.connect(self._sur_selection)
        document.temps_change.connect(lambda _: self._placer_curseurs())
        traducteur.abonner(self.traduire)
        theme.change.connect(self._sur_theme)  # méthode liée : déconnectée d'office à la destruction
        self.traduire()
        self._sur_resultats()

    # =============================================================== état
    @property
    def etat(self) -> EtatCategorie:
        return self.etats[self.categorie]

    @property
    def resultats(self) -> Optional[Resultats]:
        """Résultats de la catégorie affichée (calculés sur le modèle actuel), ou ``None``."""
        return self.doc.resultats_par_categorie.get(self.categorie)

    @property
    def mode_barres(self) -> bool:
        """Vrai pour une étude statique dans une seule position : diagramme plutôt que courbes."""
        r = self.resultats
        return r is not None and r.nb_instants == 1

    def courbes(self, categorie: Optional[str] = None) -> List[Courbe]:
        return self.etats[categorie or self.categorie].courbes

    def choisir_categorie(self, categorie: str) -> None:
        """Affiche une catégorie ; ses derniers résultats deviennent ceux de l'animation."""
        self.categorie = categorie
        bouton = self.boutons_categories[categorie]
        if not bouton.isChecked():
            bouton.setChecked(True)
        if self.resultats is not None and self.resultats is not self.doc.resultats:
            self._silence = True
            self.doc.montrer_categorie(categorie)
            self._silence = False
        self._preparer()
        self.tracer()

    def _sur_resultats(self) -> None:
        if self._silence:
            return
        courant = self.doc.resultats
        if courant is not None:
            # de nouveaux résultats : on montre la catégorie de l'étude qui vient d'être faite
            prioritaire = {"statique": "statique", "cinematique": "cinematique", "dynamique": "dynamique"}[courant.type_etude]
            if prioritaire in courant.categories:
                self.categorie = prioritaire
        self.boutons_categories[self.categorie].setChecked(True)
        self._preparer()
        self.tracer()

    def _preparer(self) -> None:
        """Remet les courbes de la catégorie en accord avec ses résultats (courbes par défaut au besoin)."""
        self._accorder()
        self._remplir_formulaire()

    def _accorder(self) -> None:
        etat, r = self.etat, self.resultats
        if r is None:
            return
        if etat.resultats is not r:
            gardees = [c for c in etat.courbes if self._existe(c, r)]
            etat.resultats = r
            if etat.abscisse is not None and etat.abscisse not in r.canaux:
                etat.abscisse = None
            etat.courbes = gardees or self._defaut(r)
            if not gardees:
                etat.abscisse = self._abscisse_defaut(r)

    @staticmethod
    def _existe(courbe: Courbe, r: Resultats) -> bool:
        if courbe.trajectoire:
            return f"{courbe.base}x" in r.canaux and f"{courbe.base}y" in r.canaux
        return courbe.cle in r.canaux

    # ======================================================== courbes par défaut
    def _couleur_libre(self) -> str:
        prises = {c.couleur for c in self.etat.courbes}
        return next((c for c in COULEURS if c not in prises), COULEURS[len(self.etat.courbes) % len(COULEURS)])

    def _defaut(self, r: Resultats) -> List[Courbe]:
        canaux = r.canaux
        cles: List[str] = []

        def ajouter(*liste: str) -> None:
            cles.extend(c for c in liste if c in canaux and c not in cles)

        if self.categorie == "cinematique":
            suivi = self.objet_suivi(r)
            if suivi is not None and suivi.genre == "point":
                base = f"point/{suivi.id}/{suivi.sous}/"
                ajouter(base + "x", base + "y", base + "v", base + "a")
            elif suivi is not None and suivi.genre == "solide":
                base = f"solide/{suivi.id}/"
                ajouter(base + "angle", base + "omega", base + "alpha")
        else:
            ajouter(*[c for c in canaux if c.startswith("moteur/") and c.endswith("/effort")])
            ajouter(*[c for c in canaux if c.startswith("liaison/") and c.endswith("/R")])
            if self.categorie == "dynamique":
                ajouter(*[c for c in canaux if c.startswith("moteur/") and c.endswith("/puissance")])
                if not any(c.startswith("moteur/") for c in cles):
                    ajouter("energie/mecanique", "energie/cinetique", "energie/potentielle")
        return [Courbe(c, COULEURS[i % len(COULEURS)]) for i, c in enumerate(cles)]

    def _abscisse_defaut(self, r: Resultats) -> Optional[str]:
        """Une statique sur plusieurs positions se lit en fonction de l'angle du moteur."""
        if self.categorie == "statique":
            positions = [c for c in r.canaux if c.startswith("moteur/") and c.endswith("/position")]
            if len(positions) == 1:
                return positions[0]
        return None

    def objet_suivi(self, r: Optional[Resultats] = None) -> Optional[Ref]:
        """Objet des courbes par défaut : la sélection, sinon ce qui bouge le plus."""
        r = r or self.resultats
        if r is None:
            return None
        ref = self.doc.selection
        if ref is not None:
            if ref.genre == "point" and f"point/{ref.id}/{ref.sous}/x" in r.canaux:
                return ref
            if ref.genre == "solide" and f"solide/{ref.id}/angle" in r.canaux:
                return ref
        meilleur, ampleur = None, 0.0
        longueur = self.doc.mecanisme.longueur_caracteristique()
        for cle in r.canaux:
            if cle.startswith("point/") and cle.endswith("/x"):
                base = cle[:-1]
                etendue = float(np.ptp(r.valeurs(base + "x")) + np.ptp(r.valeurs(base + "y")))
                if etendue > ampleur:
                    _, sid, pid, _ = cle.split("/")
                    meilleur, ampleur = Ref("point", sid, pid), etendue
        if ampleur > 1e-6 * longueur:  # un point se déplace : c'est lui le plus parlant
            return meilleur
        for cle in r.canaux:  # sinon (roues qui tournent sur place) : le solide qui tourne le plus
            if cle.startswith("solide/") and cle.endswith("/angle"):
                rotation = float(np.ptp(r.valeurs(cle)))
                if rotation > ampleur:
                    meilleur, ampleur = Ref("solide", cle.split("/")[1]), rotation
        return meilleur

    # ============================================================ formulaire
    def _objets(self, r: Resultats) -> List[Tuple[str, str]]:
        """(libellé, préfixe) des objets qui ont au moins une grandeur dans la catégorie."""
        familles = GRANDEURS[self.categorie]
        objets: Dict[str, str] = {}
        for cle, canal in r.canaux.items():
            parties = cle.split("/")
            famille, grandeur = parties[0], parties[-1]
            if famille not in familles or grandeur not in familles[famille]:
                continue
            prefixe = "/".join(parties[:-1])
            if prefixe not in objets:
                if famille == "energie":
                    objets[prefixe] = tr("courbes.mecanisme")
                else:
                    objets[prefixe] = f"{tr(f'courbes.famille_court.{famille}')} · {canal.objet or parties[1]}"
        ordre = {f: i for i, f in enumerate(FAMILLES)}
        return sorted(((texte, p) for p, texte in objets.items()), key=lambda e: (ordre.get(e[1].split("/")[0], 9), e[0]))

    def _remplir_formulaire(self) -> None:
        r = self.resultats
        self.gauche.setCurrentWidget(self.colonne_diagramme if self.mode_barres else self.colonne_courbes)
        precedent = self.choix_objet.currentData()
        self.choix_objet.clear()
        if r is not None and not self.mode_barres:
            for texte, prefixe in self._objets(r):
                self.choix_objet.addItem(texte, prefixe)
            suivi = self.objet_suivi(r)
            voulu = precedent
            if suivi is not None and self.doc.selection is not None:
                voulu = f"point/{suivi.id}/{suivi.sous}" if suivi.genre == "point" else f"{suivi.genre}/{suivi.id}"
            indice = self.choix_objet.findData(voulu) if voulu else -1
            self.choix_objet.setCurrentIndex(max(0, indice))
        self._remplir_grandeurs()
        self._remplir_abscisses()
        self._remplir_liste()
        self._remplir_diagrammes()
        for composant in (self.choix_objet, self.choix_grandeur, self.choix_abscisse, self.bouton_ajouter, self.bouton_defaut, self.bouton_vider):
            composant.setEnabled(r is not None)

    def _remplir_grandeurs(self) -> None:
        r = self.resultats
        self.choix_grandeur.clear()
        prefixe = self.choix_objet.currentData()
        if r is None or not prefixe:
            return
        famille = prefixe.split("/")[0]
        for grandeur in GRANDEURS[self.categorie].get(famille, ()):
            if grandeur == "trajectoire":
                if f"{prefixe}/x" in r.canaux and f"{prefixe}/y" in r.canaux:
                    self.choix_grandeur.addItem(tr("grandeur.trajectoire"), f"{TRAJECTOIRE}{prefixe}")
                continue
            cle = f"{prefixe}/{grandeur}"
            if cle in r.canaux:
                self.choix_grandeur.addItem(self._nom_grandeur(cle, avec_unite=True), cle)

    def _remplir_abscisses(self) -> None:
        r = self.resultats
        self.choix_abscisse.clear()
        self.choix_abscisse.addItem(tr("courbes.axe_temps"), None)
        if r is None:
            return
        candidates = [c for c in r.canaux if c.startswith("moteur/") and c.endswith("/position")]
        candidates += [c for c in r.canaux if c.startswith("liaison/") and c.endswith(("/angle", "/deplacement"))]
        candidates += [c for c in r.canaux if c.startswith("solide/") and c.endswith("/angle")]
        candidates += [c for c in r.canaux if c.startswith("point/") and c.endswith(("/x", "/y"))]
        for cle in candidates:
            self.choix_abscisse.addItem(self.libelle(cle), cle)
        indice = self.choix_abscisse.findData(self.etat.abscisse) if self.etat.abscisse else 0
        self.choix_abscisse.setCurrentIndex(max(0, indice))

    def _remplir_liste(self) -> None:
        self.liste.clear()
        for courbe in self.etat.courbes:
            ligne = LigneCourbe(self, courbe, self.nom_courbe(courbe))
            element = QListWidgetItem(self.liste)
            element.setSizeHint(ligne.sizeHint())
            self.liste.addItem(element)
            self.liste.setItemWidget(element, ligne)

    def _remplir_diagrammes(self) -> None:
        self.choix_diagramme.clear()
        r = self.resultats
        if r is None or not self.mode_barres:
            return
        for diagramme in DIAGRAMMES:
            if self._barres(diagramme, r):
                self.choix_diagramme.addItem(tr(f"courbes.diagramme.{diagramme}"), diagramme)
        indice = self.choix_diagramme.findData(self.etat.diagramme)
        if indice < 0 and self.choix_diagramme.count():
            self.etat.diagramme = self.choix_diagramme.itemData(0)
            indice = 0
        self.choix_diagramme.setCurrentIndex(max(0, indice))

    def _sur_selection(self) -> None:
        """Le formulaire propose l'objet sélectionné sur le schéma (les courbes, elles, ne changent pas)."""
        r = self.resultats
        if r is None or self.mode_barres:
            return
        ref = self.doc.selection
        if ref is None:
            return
        cible = {"point": f"point/{ref.id}/{ref.sous}", "solide": f"solide/{ref.id}", "liaison": f"liaison/{ref.id}",
                 "moteur": f"moteur/{ref.id}", "action": f"action/{ref.id}"}.get(ref.genre)
        indice = self.choix_objet.findData(cible) if cible else -1
        if indice >= 0:
            self.choix_objet.setCurrentIndex(indice)
            self._remplir_grandeurs()

    # ============================================================== actions
    def _ajouter_choisie(self) -> None:
        cle = self.choix_grandeur.currentData()
        if cle:
            self.ajouter_courbe(cle)

    def ajouter_courbe(self, cle: str) -> bool:
        """Ajoute une courbe (canal, ou ``trajectoire:point/…``) ; faux si elle n'existe pas ou est déjà là."""
        r = self.resultats
        courbe = Courbe(cle, self._couleur_libre())
        if r is None or not self._existe(courbe, r) or any(c.cle == cle for c in self.etat.courbes):
            return False
        self.etat.courbes.append(courbe)
        self._remplir_liste()
        self.tracer()
        return True

    def retirer_courbe(self, courbe: Courbe) -> None:
        if courbe in self.etat.courbes:
            self.etat.courbes.remove(courbe)
            self._remplir_liste()
            self.tracer()

    def montrer_courbe(self, courbe: Courbe, visible: bool) -> None:
        courbe.visible = visible
        self._remplir_liste()
        self.tracer()

    def colorer_courbe(self, courbe: Courbe, couleur: str) -> None:
        courbe.couleur = couleur
        self._remplir_liste()
        self.tracer()

    def definir_abscisse(self, cle: Optional[str]) -> None:
        self.etat.abscisse = cle
        indice = self.choix_abscisse.findData(cle) if cle else 0
        self.choix_abscisse.setCurrentIndex(max(0, indice))
        self.tracer()

    def courbes_par_defaut(self) -> None:
        r = self.resultats
        if r is None:
            return
        self.etat.courbes = self._defaut(r)
        self.etat.abscisse = self._abscisse_defaut(r)
        self._remplir_formulaire()
        self.tracer()

    def vider(self) -> None:
        self.etat.courbes = []
        self._remplir_liste()
        self.tracer()

    def choisir_diagramme(self, diagramme: str) -> None:
        self.etat.diagramme = diagramme
        self.tracer()

    # ================================================================ libellés
    def _nom_grandeur(self, cle: str, avec_unite: bool = False) -> str:
        parties = cle.split("/")
        texte = tr(f"grandeur.energie_{parties[-1]}") if parties[0] == "energie" else tr(f"grandeur.{parties[-1]}")
        r = self.resultats or self.doc.resultats
        if avec_unite and r is not None and cle in r.canaux:
            symbole = self.doc.mecanisme.unites.symbole(r.canaux[cle].dimension)
            if symbole:
                texte += f" ({symbole})"
        return texte

    def libelle(self, cle: str, avec_unite: bool = True) -> str:
        """« Objet · grandeur (unité) » d'un canal des résultats."""
        r = self.resultats or self.doc.resultats
        parties = cle.split("/")
        if parties[0] == "energie":
            texte = tr(f"grandeur.energie_{parties[-1]}")
        else:
            objet = r.canaux[cle].objet if r is not None and cle in r.canaux else parties[1]
            texte = f"{objet} · {tr('grandeur.' + parties[-1])}"
        if avec_unite and r is not None and cle in r.canaux:
            symbole = self.doc.mecanisme.unites.symbole(r.canaux[cle].dimension)
            if symbole:
                texte += f" ({symbole})"
        return texte

    def nom_courbe(self, courbe: Courbe) -> str:
        if courbe.trajectoire:
            r = self.resultats
            cle_x = f"{courbe.base}x"
            objet = r.canaux[cle_x].objet if r is not None and cle_x in r.canaux else courbe.base
            return f"{objet} · {tr('grandeur.trajectoire')}"
        return self.libelle(courbe.cle, avec_unite=False)

    def _valeurs(self, cle: str) -> np.ndarray:
        canal = self.resultats.canaux[cle]
        facteur, _ = self.doc.mecanisme.unites.facteur(canal.dimension)
        return canal.valeurs * facteur

    def _symbole(self, cle: str) -> str:
        return self.doc.mecanisme.unites.symbole(self.resultats.canaux[cle].dimension)

    # ============================================================== exports
    def cles_affichees(self) -> List[str]:
        """Canaux des courbes visibles (et l'abscisse choisie) : ce qu'exportent CSV et Excel."""
        r = self.resultats
        if r is None:
            return []
        cles: List[str] = []
        if self.etat.abscisse:
            cles.append(self.etat.abscisse)
        if self.mode_barres:
            for groupe in self._barres(self.etat.diagramme, r):
                cles.extend(c for _, c in groupe[1])
        for courbe in self.etat.courbes:
            if courbe.visible:
                cles.extend([f"{courbe.base}x", f"{courbe.base}y"] if courbe.trajectoire else [courbe.cle])
        return [c for c in dict.fromkeys(cles) if c in r.canaux]

    def graphiques_excel(self, cles: Optional[Sequence[str]] = None) -> List[Graphique]:
        """Graphiques du classeur Excel : une courbe Excel par unité.

        Ceux des bandes affichées ; si l'on exporte d'autres grandeurs
        (``cles``), elles sont regroupées par unité de la même façon.
        """
        r = self.resultats or self.doc.resultats
        sortie: List[Graphique] = []
        if r is None:
            return sortie
        if not self.mode_barres and r is self.resultats:
            for dimension, courbes in self._bandes(r):
                if dimension != "trajectoire":
                    choisies = [c.cle for c in courbes]
                    sortie.append(Graphique(tr(f"courbes.categorie.{self.categorie}"), self._symbole(choisies[0]), choisies))
        if cles is not None and not any(c in g.cles for g in sortie for c in cles):
            sortie = []
            par_dimension: Dict[str, List[str]] = {}
            for cle in cles:
                if cle in r.canaux:
                    par_dimension.setdefault(r.canaux[cle].dimension, []).append(cle)
            for dimension, choisies in par_dimension.items():
                sortie.append(Graphique(", ".join(self.libelle(c, avec_unite=False) for c in choisies)[:80],
                                        self.doc.mecanisme.unites.symbole(dimension), choisies))
        return sortie

    def bandes_pour_rapport(self, categorie: str) -> List[dict]:
        """Graphiques d'une catégorie pour le rapport : une bande par unité, valeurs dans les unités d'affichage.

        Les courbes sont celles choisies dans le panneau (ou celles par défaut si
        la catégorie n'a jamais été affichée) ; rien n'est inventé : sans
        résultat, ou pour une statique en une seule position, la liste est vide.
        """
        courante = self.categorie
        self.categorie = categorie
        try:
            r = self.resultats
            if r is None or self.mode_barres:
                return []
            self._accorder()
            abscisse = self.etat.abscisse if self.etat.abscisse in r.canaux else None
            temps = abscisse is None
            x = np.asarray(r.temps) if temps else self._valeurs(abscisse)
            nom_x = tr("courbes.axe_temps") if temps else self.libelle(abscisse)
            longueur = self.doc.mecanisme.unites.symbole("longueur")
            sortie = []
            for dimension, courbes in self._bandes(r):
                if dimension == "trajectoire":
                    series = [(self.nom_courbe(c), c.couleur, self._valeurs(f"{c.base}x"), self._valeurs(f"{c.base}y")) for c in courbes]
                    sortie.append(dict(series=series, titre_x=f"x ({longueur})", titre_y=f"y ({longueur})", egal=True, temps=False, zones=[]))
                    continue
                series = [(self.nom_courbe(c), c.couleur, x, self._valeurs(c.cle)) for c in courbes]
                sortie.append(dict(series=series, titre_x=nom_x, titre_y=self._symbole(courbes[0].cle), egal=False, temps=temps,
                                   zones=list(r.zones_singulieres) if temps else []))
            return sortie
        finally:
            self.categorie = courante

    def exporter_png(self, chemin: str) -> bool:
        """Image des graphiques affichés, à la résolution de l'écran (double sur écran haute densité)."""
        page = self.droite.currentWidget()
        image = (self.zone if page is self.defilement else page).grab()  # tout le graphique, même la partie défilée
        return bool(image.save(chemin, "PNG"))

    def exporter_csv(self, chemin: str) -> int:
        """Valeurs des courbes affichées (séparateur « ; », virgule décimale : s'ouvre dans Excel)."""
        r = self.resultats
        if r is None:
            return 0
        cles = self.cles_affichees()
        return r.vers_csv(chemin, cles, self.doc.mecanisme.unites, entetes={c: self.libelle(c, avec_unite=False) for c in cles})

    def _demander_png(self) -> None:
        chemin, _ = QFileDialog.getSaveFileName(self, tr("courbes.exporter_png"), tr(f"courbes.categorie.{self.categorie}") + ".png", "PNG (*.png)")
        if chemin:
            self.exporter_png(chemin if chemin.lower().endswith(".png") else chemin + ".png")

    def _demander_csv(self) -> None:
        chemin, _ = QFileDialog.getSaveFileName(self, tr("courbes.exporter_csv"), tr(f"courbes.categorie.{self.categorie}") + ".csv", "CSV (*.csv)")
        if chemin:
            self.exporter_csv(chemin if chemin.lower().endswith(".csv") else chemin + ".csv")

    # ================================================================ tracé
    def traduire(self) -> None:
        for categorie, bouton in self.boutons_categories.items():
            bouton.setText(tr(f"courbes.categorie.{categorie}"))
            bouton.setToolTip(tr(f"courbes.categorie_aide.{categorie}"))
        self.bouton_png.setText("PNG")
        self.bouton_png.setIcon(icone("image", taille=16))
        self.bouton_png.setToolTip(tr("courbes.exporter_png"))
        self.bouton_csv.setText("CSV")
        self.bouton_csv.setIcon(icone("exporter", taille=16))
        self.bouton_csv.setToolTip(tr("courbes.exporter_csv"))
        self.bouton_excel.setText("Excel")
        self.bouton_excel.setIcon(icone("tableur", taille=16))
        self.bouton_excel.setToolTip(tr("courbes.exporter_excel_aide"))
        self.e_objet.setText(tr("courbes.objet"))
        self.e_grandeur.setText(tr("courbes.grandeur"))
        self.e_abscisse.setText(tr("courbes.axe_horizontal"))
        self.bouton_ajouter.setText(tr("courbes.ajouter"))
        self.e_liste.setText(tr("courbes.liste"))
        self.bouton_defaut.setText(tr("courbes.par_defaut"))
        self.bouton_vider.setText(tr("courbes.vider"))
        self.e_diagramme.setText(tr("courbes.diagramme_titre"))
        self.note_diagramme.setText(tr("courbes.diagramme_note"))
        self._remplir_formulaire()
        self.tracer()

    def _sur_theme(self, _nom: str) -> None:
        self._remplir_liste()
        self.tracer()

    def _bandes(self, r: Resultats) -> List[Tuple[str, List[Courbe]]]:
        """Courbes visibles regroupées par unité (une bande par dimension), trajectoires à part."""
        bandes: Dict[str, List[Courbe]] = {}
        for courbe in self.etat.courbes:
            if not courbe.visible or not self._existe(courbe, r):
                continue
            cle = "trajectoire" if courbe.trajectoire else r.canaux[courbe.cle].dimension
            bandes.setdefault(cle, []).append(courbe)
        return list(bandes.items())

    def _vider_zone(self) -> None:
        self.zone.clear()
        self.graphes, self.bandes, self._lignes, self._reperes = [], [], [], []

    def _style_graphe(self, graphe: pg.PlotItem) -> None:
        graphe.setMenuEnabled(False)
        graphe.showGrid(x=True, y=True, alpha=0.22)
        for nom in ("left", "bottom"):
            axe = graphe.getAxis(nom)
            axe.setPen(pg.mkPen(theme.couleur("bordure")))
            axe.setTextPen(pg.mkPen(theme.couleur("texte_secondaire")))

    def _legende(self, graphe: pg.PlotItem) -> pg.LegendItem:
        legende = graphe.addLegend(offset=(6, 4), labelTextSize="8pt", verSpacing=-6, colCount=1)
        legende.setLabelTextColor(theme.couleur("texte"))
        legende.setBrush(pg.mkBrush(theme.couleur("surface_haute", 215)))
        legende.setPen(pg.mkPen(theme.couleur("bordure")))
        return legende

    def tracer(self) -> None:
        self.zone.setBackground(theme.couleur("surface"))
        self._vider_zone()
        r = self.resultats
        self.message_pics = ""
        for bouton in (self.bouton_png, self.bouton_csv, self.bouton_excel):
            bouton.setEnabled(r is not None)
        if r is None:
            self._afficher_vide()
            return
        self.droite.setCurrentWidget(self.defilement)
        self._afficher_source(r)
        if self.mode_barres:
            self._tracer_barres(r)
        else:
            self._tracer_courbes(r)
        self._placer_curseurs()

    def _afficher_vide(self) -> None:
        self.droite.setCurrentWidget(self.vide)
        self.source.setText("")
        self.message_vide.setText(tr(f"courbes.vide.{self.categorie}"))
        self.bouton_lancer.setText(tr(f"courbes.lancer.{self.categorie}"))

    def _afficher_source(self, r: Resultats) -> None:
        if r.type_etude == "statique":
            nature = tr("courbes.source.statique_balayage") if r.nb_instants > 1 else tr("courbes.source.statique")
        elif r.type_etude == "cinematique":
            nature = tr("courbes.source.cinematique_inertie") if r.inertie else tr("courbes.source.cinematique_quasi")
        else:
            nature = tr("courbes.source.dynamique")
        texte = tr("courbes.source.texte", etude=nature, instants=r.nb_instants)
        if not r.complet:
            texte += " · " + tr("courbes.source.incomplet")
        self.source.setText(texte)
        self.source.setToolTip(texte)

    def _tracer_courbes(self, r: Resultats) -> None:
        bandes = self._bandes(r)
        self.zone.setMinimumHeight(max(1, len(bandes)) * HAUTEUR_BANDE)
        abscisse = self.etat.abscisse if self.etat.abscisse in r.canaux else None
        temps = abscisse is None
        x = r.temps if temps else self._valeurs(abscisse)
        nom_x = tr("courbes.axe_temps") if temps else self.libelle(abscisse)
        premier: Optional[pg.PlotItem] = None
        pics = []
        if not bandes:
            graphe = self.zone.addPlot(row=0, col=0)
            self._style_graphe(graphe)
            graphe.setLabel("bottom", nom_x)
            texte = pg.TextItem(tr("courbes.aucune_courbe"), color=theme.couleur("texte_secondaire"), anchor=(0.5, 0.5))
            graphe.addItem(texte)
            texte.setPos(0.5, 0.5)
            graphe.setXRange(0, 1)
            graphe.setYRange(0, 1)
            self.graphes.append(graphe)
            return
        for rang, (dimension, courbes) in enumerate(bandes):
            graphe = self.zone.addPlot(row=rang, col=0)
            self._style_graphe(graphe)
            legende = self._legende(graphe)
            derniere = rang == len(bandes) - 1
            if dimension == "trajectoire":
                symbole = self.doc.mecanisme.unites.symbole("longueur")
                for courbe in courbes:
                    xs, ys = self._valeurs(f"{courbe.base}x"), self._valeurs(f"{courbe.base}y")
                    trace = graphe.plot(xs, ys, pen=pg.mkPen(courbe.couleur, width=2), connect="finite")
                    legende.addItem(trace, self.nom_courbe(courbe))
                graphe.setAspectLocked(True)
                graphe.setLabel("bottom", f"x ({symbole})")
                graphe.setLabel("left", f"y ({symbole})")
                self.graphes.append(graphe)
                self.bandes.append(dimension)
                self._reperes.append((pg.ScatterPlotItem(size=10), courbes))
                graphe.addItem(self._reperes[-1][0], ignoreBounds=True)
                self._lignes.append(None)
                continue
            donnees = []
            ponctuel = r.nb_instants == 1
            for courbe in courbes:
                valeurs = self._valeurs(courbe.cle)
                donnees.append(valeurs)
                options = dict(pen=pg.mkPen(courbe.couleur, width=2), connect="finite")
                if ponctuel:
                    options.update(symbol="o", symbolBrush=courbe.couleur, symbolSize=9)
                trace = graphe.plot(x, valeurs, **options)
                legende.addItem(trace, self.nom_courbe(courbe))
            graphe.setLabel("left", self._symbole(courbes[0].cle))
            graphe.setLabel("bottom", nom_x if derniere else "")
            if premier is None:
                premier = graphe
            else:
                graphe.setXLink(premier)
            constante = plage_constante(donnees)
            plage = echelle_robuste(donnees) if temps and not ponctuel and constante is None else None
            if constante is not None:
                graphe.enableAutoRange(axis="x")
                graphe.setYRange(constante[0], constante[1], padding=0.0)
            elif plage is not None:
                graphe.enableAutoRange(axis="x")
                graphe.setYRange(plage[0], plage[1], padding=0.0)
                pics.append(tr("courbes.pic", valeur=f"{plage[2]:.3g}", unite=self._symbole(courbes[0].cle)))
            else:
                graphe.enableAutoRange()
            ligne = pg.InfiniteLine(angle=90, movable=temps, pen=pg.mkPen(theme.couleur("accent"), width=1.4))
            ligne.sigPositionChanged.connect(self._sur_ligne)
            graphe.addItem(ligne, ignoreBounds=True)
            reperes = pg.ScatterPlotItem(size=9)
            graphe.addItem(reperes, ignoreBounds=True)
            if temps:
                for debut, fin in r.zones_singulieres:
                    zone = pg.LinearRegionItem(values=(debut, max(fin, debut + 1e-9)), movable=False, brush=pg.mkBrush(theme.couleur("attention", 45)))
                    zone.setToolTip(tr("courbes.zone_point_mort"))
                    graphe.addItem(zone, ignoreBounds=True)
            self.graphes.append(graphe)
            self.bandes.append(dimension)
            self._lignes.append(ligne)
            self._reperes.append((reperes, courbes))
        if pics:
            self.message_pics = " ".join(pics)
            self.source.setText(self.source.text() + " · " + self.message_pics)

    # ------------------------------------------------- statique en une position
    def _barres(self, diagramme: str, r: Resultats) -> List[Tuple[str, List[Tuple[str, str]]]]:
        """Séries d'un diagramme : [(nom de série, [(libellé de l'objet, canal), …]), …]."""
        canaux = r.canaux

        def liaisons(grandeur: str) -> List[Tuple[str, str]]:
            return [(canaux[c].objet or c.split("/")[1], c) for c in canaux if c.startswith("liaison/") and c.endswith(f"/{grandeur}")]

        if diagramme == "R":
            series = [(tr("grandeur.R"), liaisons("R"))]
        elif diagramme == "XY":
            series = [(tr("grandeur.X"), liaisons("X")), (tr("grandeur.Y"), liaisons("Y"))]
        elif diagramme == "N":
            series = [(tr("grandeur.N"), liaisons("N"))]
        elif diagramme == "contacts":
            series = [(tr(f"grandeur.{g}"), liaisons(g)) for g in ("Fn", "Ft", "Fr")]
        elif diagramme == "actions":
            series = [(tr("grandeur.f"), [(canaux[c].objet or c, c) for c in canaux if c.startswith("action/") and c.endswith("/f")])]
            series.append((tr("grandeur.mz"), [(canaux[c].objet or c, c) for c in canaux if c.startswith("action/") and c.endswith("/mz")]))
        else:
            series = [(tr("grandeur.effort"), [(canaux[c].objet or c, c) for c in canaux if c.startswith("moteur/") and c.endswith("/effort")])]
        series = [(nom, elements) for nom, elements in series if elements]
        if diagramme == "actions" and len({canaux[e[0][1]].dimension for _, e in series}) > 1:
            series = series[:1]  # forces et couples n'ont pas la même unité : les forces d'abord
        return series

    def _tracer_barres(self, r: Resultats) -> None:
        series = self._barres(self.etat.diagramme, r)
        self.zone.setMinimumHeight(HAUTEUR_BANDE)
        graphe = self.zone.addPlot(row=0, col=0)
        self._style_graphe(graphe)
        graphe.showGrid(x=False, y=True, alpha=0.1)
        self.graphes.append(graphe)
        self.bandes.append("barres")
        if not series:
            return
        legende = self._legende(graphe)
        objets = list(dict.fromkeys(nom for _, elements in series for nom, _ in elements))
        largeur = 0.7 / len(series)
        for rang, (nom, elements) in enumerate(series):
            positions, hauteurs = [], []
            for objet, cle in elements:
                positions.append(objets.index(objet) - 0.35 + largeur * (rang + 0.5))
                hauteurs.append(float(self._valeurs(cle)[0]))
            couleur = COULEURS[rang % len(COULEURS)]
            barres = pg.BarGraphItem(x=positions, height=hauteurs, width=largeur * 0.9, brush=pg.mkBrush(couleur), pen=pg.mkPen(couleur))
            graphe.addItem(barres)
            legende.addItem(barres, nom)
            echelle = max((abs(h) for h in hauteurs if np.isfinite(h)), default=0.0)
            for xp, h in zip(positions, hauteurs):
                if np.isfinite(h):
                    if abs(h) <= 1e-12 * max(echelle, 1e-300):
                        h = 0.0  # ni « -0 » ni bruit d'arrondi
                    etiquette = pg.TextItem(f"{h:.4g}", color=theme.couleur("texte"), anchor=(0.5, 1.0 if h >= 0 else 0.0))
                    etiquette.setPos(xp, h)
                    graphe.addItem(etiquette)
        graphe.getAxis("bottom").setTicks([[(i, nom) for i, nom in enumerate(objets)]])
        graphe.setLabel("left", self._symbole(series[0][1][0][1]))
        graphe.addLine(y=0, pen=pg.mkPen(theme.couleur("axes")))
        graphe.setXRange(-0.6, len(objets) - 0.4)
        graphe.enableAutoRange(axis="y")

    # =========================================================== synchronisation
    def _placer_curseurs(self) -> None:
        r = self.resultats
        if r is None or r.nb_instants == 0 or self.mode_barres or r is not self.doc.resultats:
            return
        i = min(self.doc.indice, r.nb_instants - 1)
        abscisse = self.etat.abscisse if self.etat.abscisse in r.canaux else None
        x = float(r.temps[i]) if abscisse is None else float(self._valeurs(abscisse)[i])
        self._silence = True
        for ligne, (reperes, courbes) in zip(self._lignes, self._reperes):
            if ligne is not None:
                ligne.setValue(x)
                ligne.setVisible(r.nb_instants > 1)
            points = []
            for courbe in courbes:
                if courbe.trajectoire:
                    px, py = float(self._valeurs(f"{courbe.base}x")[i]), float(self._valeurs(f"{courbe.base}y")[i])
                else:
                    px, py = x, float(self._valeurs(courbe.cle)[i])
                if np.isfinite(px) and np.isfinite(py):
                    points.append({"pos": (px, py), "brush": pg.mkBrush(courbe.couleur), "pen": pg.mkPen(theme.couleur("surface"), width=1.5)})
            reperes.setData(points)
        self._silence = False

    def _sur_ligne(self, ligne: pg.InfiniteLine) -> None:
        r = self.resultats
        if self._silence or r is None or r is not self.doc.resultats or self.etat.abscisse:
            return
        self.doc.definir_indice(r.indice_du_temps(float(ligne.value())))
