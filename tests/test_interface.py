"""Interface graphique, pilotée sans écran : outils, panneaux, fichiers, calcul."""

import json
import math
import re
import time

import numpy as np
import pyqtgraph as pg
import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QImage, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QComboBox, QLabel, QPushButton, QToolBar
from openpyxl import load_workbook

from craskine.application import creer_application, detruire_fenetre
from craskine.calcul import residu_de_fermeture
from craskine.chemins import dossier_exemples
from craskine.fichiers import ErreurLecture, charger, depuis_json, vers_json
from craskine.i18n import tr, traducteur
from craskine.modele import LoiMouvement, Mecanisme, bibliotheque as B
from craskine.modele.liaisons import Glissiere, Pivot
from craskine.i18n import texte_diagnostic
from craskine.ui.dialogues.diagnostics import DialogueDiagnostics
from craskine.ui.document import Document, Ref
from craskine.ui.fenetre_principale import FenetrePrincipale
from craskine.ui.theme import PALETTES, theme
from craskine.ui.theme.gestionnaire import charger_palette, feuille_de_style
from craskine.ui.widgets.champs import ChampNombre


@pytest.fixture(scope="session")
def application():
    return creer_application([])


def traiter(tours=6):
    for _ in range(tours):
        QApplication.processEvents()


@pytest.fixture
def fenetre(application):
    traducteur.charger("fr")
    traducteur.cles_manquantes.clear()
    theme.appliquer("clair")
    f = FenetrePrincipale(persistant=False)
    f.resize(1400, 900)
    f.show()
    traiter()
    yield f
    f.arreter_calcul()
    f.attendre_calcul()
    f.doc.modifie = False
    f.close()
    traiter()
    # Comme l'application en quittant : la fenêtre est détruite, pas seulement fermée.
    # Sans cela, chaque test laisse une fenêtre complète en mémoire (plus de soixante-dix
    # à la fin de la suite), ce que Windows supporte mal.
    detruire_fenetre(f)
    assert sorted(traducteur.cles_manquantes) == [], "textes non traduits"


def ecran(vue, x, y):
    return vue.ecran(x, y).toPoint()


def cliquer(vue, x, y, bouton=Qt.LeftButton, modificateur=Qt.NoModifier):
    QTest.mouseClick(vue, bouton, modificateur, ecran(vue, x, y))
    traiter()


def glisser(vue, depart, arrivee, etapes=6):
    a, b = ecran(vue, *depart), ecran(vue, *arrivee)
    QTest.mousePress(vue, Qt.LeftButton, Qt.NoModifier, a)
    for i in range(1, etapes + 1):
        point = QPoint(round(a.x() + (b.x() - a.x()) * i / etapes), round(a.y() + (b.y() - a.y()) * i / etapes))
        # QTest.mouseMove ne transmet pas l'état des boutons : l'événement est construit à la main
        evenement = QMouseEvent(QEvent.MouseMove, QPointF(point), QPointF(vue.mapToGlobal(point)), Qt.NoButton, Qt.LeftButton, Qt.NoModifier)
        QApplication.sendEvent(vue, evenement)
    QTest.mouseRelease(vue, Qt.LeftButton, Qt.NoModifier, b)
    traiter()


def calculer(f):
    f.lancer_etude()
    assert f.attendre_calcul()
    traiter(20)
    f.lecteur.arreter()


def saisir(champ, texte):
    champ.setFocus()
    champ.setText(texte)
    champ.setModified(True)
    champ.editingFinished.emit()
    traiter()


def champs_du_panneau(panneau, classe=ChampNombre):
    return panneau._zone.widget().findChildren(classe)


# --------------------------------------------------------------------- thèmes

def test_palettes_des_fichiers_identiques_aux_valeurs_par_defaut():
    for nom, palette in PALETTES.items():
        assert charger_palette(nom) == palette
    assert set(PALETTES["clair"]) == set(PALETTES["sombre"])


def test_feuille_de_style_sans_jeton_oublie():
    for nom in PALETTES:
        style = feuille_de_style(charger_palette(nom), nom)
        assert len(style) > 2000
        assert "{{" not in style and "#FF00FF" not in style
        for chemin in re.findall(r"url\(([^)]+)\)", style):
            assert __import__("os").path.isfile(chemin), chemin


def test_bascule_du_theme(fenetre):
    f = fenetre
    assert not theme.sombre and not f.commandes["theme_sombre"].isChecked()
    clair = f.vue.image(1.0)
    f.commandes["theme_sombre"].trigger()
    traiter()
    assert theme.sombre and theme.hex("canevas") == PALETTES["sombre"]["canevas"]
    assert QApplication.instance().styleSheet().count(PALETTES["sombre"]["fenetre"]) > 0
    sombre = f.vue.image(1.0)
    assert clair.pixelColor(5, 5).lightness() > 200 and sombre.pixelColor(5, 5).lightness() < 40
    f.commandes["theme_sombre"].trigger()
    traiter()
    assert not theme.sombre


# --------------------------------------------------------------------- langue

def test_changement_de_langue(fenetre):
    f = fenetre
    assert f.menus["fichier"].title() == "&Fichier" and f.onglets_droite.tabText(0) == "Propriétés"
    f.changer_langue("en")
    traiter()
    assert f.menus["fichier"].title() == "&File" and f.onglets_droite.tabText(0) == "Properties"
    assert [f.onglets_bas.tabText(i) for i in range(f.onglets_bas.count())] == ["Validation", "Assistant", "Plots", "Forces", "Trajectories", "Log"]
    assert f.commandes["lancer"].text() == "Run Study"
    f.doc.nouveau(B.bielle_manivelle())
    f.doc.selectionner(Ref("liaison", "L4"))
    calculer(f)
    assert "Kinematics" in f.journal.textes()[-1]
    f.changer_langue("fr")
    traiter()
    assert f.commandes["lancer"].text() == "Lancer l'étude"


# --------------------------------------------------------------------- dessin

def test_dessiner_un_mecanisme_a_la_souris(fenetre):
    """Bielle-manivelle construite entièrement avec les outils, puis calculée."""
    f, vue, doc = fenetre, fenetre.vue, fenetre.doc
    m = lambda: doc.mecanisme  # noqa: E731

    f.commandes["outil_point"].trigger()
    cliquer(vue, 0.0, 0.0)  # point du bâti
    assert len(m().bati.points) == 1 and doc.selection == Ref("point", "S0", "P1")

    f.commandes["outil_barre"].trigger()
    cliquer(vue, 0.0, 0.0)
    cliquer(vue, 0.03, 0.04)
    QTest.keyClick(vue, Qt.Key_Return)
    traiter()
    assert sorted(m().solides) == ["S0", "S1"]
    assert [type(l) for l in m().liaisons.values()] == [Pivot]  # pivot automatique avec le bâti
    assert m().solides["S1"].position_globale("P2") == pytest.approx((0.03, 0.04))

    cliquer(vue, 0.03, 0.04)
    cliquer(vue, 0.15, 0.0)
    QTest.mouseDClick(vue, Qt.LeftButton, Qt.NoModifier, ecran(vue, 0.15, 0.0))
    traiter()
    assert sorted(m().solides) == ["S0", "S1", "S2"] and len(m().liaisons) == 2
    assert {m().liaisons["L2"].solide_a, m().liaisons["L2"].solide_b} == {"S1", "S2"}

    f.commandes["outil_glissiere"].trigger()
    cliquer(vue, 0.15, 0.0)  # un seul solide ici : glissière avec le bâti
    glissiere = m().liaisons["L3"]
    assert isinstance(glissiere, Glissiere) and (glissiere.solide_a, glissiere.solide_b) == ("S0", "S2")
    assert glissiere.angle_axe == 0.0

    f.commandes["outil_moteur"].trigger()
    cliquer(vue, 0.0, 0.0)
    assert list(m().moteurs) == ["M1"] and doc.selection == Ref("moteur", "M1")

    f.commandes["outil_force"].trigger()
    glisser(vue, (0.15, 0.0), (0.15 - vue.pixels(80), 0.0))
    force = m().actions["A1"]
    assert (force.solide, force.point) == ("S2", "P2") and force.fx == pytest.approx(-80.0) and force.fy == 0.0

    # manivelle + bielle guidée par le bâti (pivot, pivot, glissière) : 2×3 − 6 = 0, c'est une structure
    assert (f.validation.bilan_plan.mobilite, f.validation.bilan_plan.hyperstatisme) == (0, 0)
    for solide in m().solides_mobiles():
        solide.inertie = solide.inertie_barres_homogenes(1.0)
    m().etude.type = "statique"
    m().supprimer_moteur("M1")
    calculer(f)
    assert doc.resultats is not None and doc.resultats.equilibre


def test_piston_articule_donne_une_mobilite(fenetre):
    f, vue, doc = fenetre, fenetre.vue, fenetre.doc
    f.commandes["outil_barre"].trigger()
    for sommets in ([(0.0, 0.0), (0.03, 0.04)], [(0.03, 0.04), (0.15, 0.0)], [(0.15, 0.0), (0.19, 0.0)]):
        for x, y in sommets:
            cliquer(vue, x, y)
        QTest.keyClick(vue, Qt.Key_Return)
        traiter()
    assert len(doc.mecanisme.liaisons) == 2  # deux pivots automatiques, aucun avec le bâti encore
    f.commandes["outil_pivot"].trigger()
    cliquer(vue, 0.0, 0.0)  # manivelle – bâti
    f.commandes["outil_glissiere"].trigger()
    cliquer(vue, 0.19, 0.0)  # piston – bâti
    traiter()
    assert (f.validation.bilan_plan.mobilite, f.validation.bilan_plan.hyperstatisme) == (1, 0)
    assert f.validation.bilan_espace.hyperstatisme == 3
    assert "m = 1" in f.etiquette_bilan.text()


def test_axe_de_glissiere_oriente_au_glisser(fenetre):
    f, vue, doc = fenetre, fenetre.vue, fenetre.doc
    doc.nouveau()
    with doc.modification() as m:
        m.creer_barre([(0.0, 0.0), (0.1, 0.0)])
    traiter()
    f.commandes["outil_glissiere"].trigger()
    glisser(vue, (0.0, 0.0), (vue.pixels(60), vue.pixels(60)))  # tiré à 45°
    liaison = doc.mecanisme.liaisons["L1"]
    assert isinstance(liaison, Glissiere) and liaison.angle_axe == pytest.approx(math.pi / 4)


def test_messages_des_outils(fenetre):
    f, vue = fenetre, fenetre.vue
    f.commandes["outil_pivot"].trigger()
    cliquer(vue, 0.5, 0.5)
    assert f.etiquette_aide.text() == tr("outil.liaison.aucun_solide")
    f.commandes["outil_point"].trigger()
    cliquer(vue, 0.0, 0.0)
    f.commandes["outil_pivot"].trigger()
    cliquer(vue, 0.0, 0.0)  # un point du bâti seul : on attend le solide à y articuler
    assert f.etiquette_aide.text() == tr("outil.liaison.second", nom="Bâti")
    assert not f.doc.mecanisme.liaisons
    QTest.keyClick(vue, Qt.Key_Escape)  # abandon de la liaison en attente
    traiter()
    assert vue.outil.nom == "pivot" and not f.doc.mecanisme.liaisons
    f.commandes["outil_moteur"].trigger()
    cliquer(vue, 0.3, 0.3)
    assert f.etiquette_aide.text() == tr("outil.moteur.aucune_liaison")
    QTest.keyClick(vue, Qt.Key_Escape)
    traiter()
    assert vue.outil.nom == "selection" and f.commandes["outil_selection"].isChecked()


# ------------------------------------------------- sélection, édition, annulation

def test_selection_cyclique_et_suppression(fenetre):
    f, vue, doc = fenetre, fenetre.vue, fenetre.doc
    doc.nouveau(B.quatre_barres())
    traiter()
    vue.ajuster()
    a = doc.mecanisme.point_global("S1", "P2")
    cliquer(vue, *a)
    assert doc.selection == Ref("liaison", "L2")
    cliquer(vue, *a)  # second clic : objet suivant sous le pointeur
    assert doc.selection.genre == "point"
    assert f.arbre.arbre.currentItem().text(0) == "B"
    cliquer(vue, 0.9, 0.9)
    assert doc.selection is None
    doc.selectionner(Ref("liaison", "L2"))
    QTest.keyClick(vue, Qt.Key_Delete)
    traiter()
    assert "L2" not in doc.mecanisme.liaisons and doc.peut_annuler
    f.commandes["annuler"].trigger()
    traiter()
    assert "L2" in doc.mecanisme.liaisons and doc.peut_retablir
    f.commandes["retablir"].trigger()
    assert "L2" not in doc.mecanisme.liaisons


def test_glisser_une_articulation_modifie_la_geometrie(fenetre):
    f, vue, doc = fenetre, fenetre.vue, fenetre.doc
    doc.nouveau(B.quatre_barres())
    traiter()
    vue.ajuster()
    doc.mecanisme.affichage["aimantation"] = False
    avant = doc.mecanisme.point_global("S1", "P2")
    cible = (avant[0] + 0.02, avant[1] + 0.01)
    glisser(vue, avant, cible)
    m = doc.mecanisme
    # les deux points de l'articulation ont suivi et le mécanisme reste assemblé
    assert m.point_global("S1", "P2") == pytest.approx(m.point_global("S2", "P1"), abs=1e-9)
    assert residu_de_fermeture(m) < 1e-9
    assert math.hypot(m.solides["S1"].points["P2"].x, m.solides["S1"].points["P2"].y) != pytest.approx(0.10, abs=1e-4)
    # un seul pas d'annulation pour tout le glisser
    f.commandes["annuler"].trigger()
    assert doc.mecanisme.point_global("S1", "P2") == pytest.approx(avant)
    assert not doc.peut_annuler


def test_manipuler_deplace_le_mecanisme_sans_le_deformer(fenetre):
    f, vue, doc = fenetre, fenetre.vue, fenetre.doc
    doc.nouveau(B.quatre_barres())
    traiter()
    vue.ajuster()
    f.commandes["outil_manipuler"].trigger()
    depart = doc.mecanisme.point_global("S1", "P2")
    glisser(vue, depart, (depart[0] - 0.08, depart[1] - 0.02), etapes=12)
    m = doc.mecanisme
    arrivee = m.point_global("S1", "P2")
    assert math.hypot(arrivee[0] - depart[0], arrivee[1] - depart[1]) > 0.03
    assert math.hypot(*arrivee) == pytest.approx(0.10, abs=1e-9)  # la manivelle garde sa longueur
    assert residu_de_fermeture(m) < 1e-9
    assert m == depuis_json(vers_json(m)).mecanisme  # géométrie intacte : seules les poses ont changé
    f.commandes["annuler"].trigger()
    assert doc.mecanisme.point_global("S1", "P2") == pytest.approx(depart)


def test_historique_et_etat_modifie():
    doc = Document()
    assert not doc.modifie and not doc.peut_annuler
    with doc.modification():
        doc.mecanisme.creer_barre([(0.0, 0.0), (1.0, 0.0)])
    for i in range(5):  # saisie continue : une seule étape
        with doc.modification(fusion="deplacement"):
            doc.mecanisme.solides["S1"].pose.x = float(i)
    doc.terminer_fusion()
    with doc.modification(fusion="deplacement"):
        doc.mecanisme.solides["S1"].pose.x = 99.0
    assert doc.modifie
    doc.annuler()
    assert doc.mecanisme.solides["S1"].pose.x == 4.0
    doc.annuler()
    assert doc.mecanisme.solides["S1"].pose.x == 0.0
    doc.annuler()
    assert doc.mecanisme.est_vide() and not doc.peut_annuler
    doc.retablir()
    doc.retablir()
    assert doc.mecanisme.solides["S1"].pose.x == 4.0
    with doc.modification():  # une nouvelle modification efface la suite à rétablir
        doc.mecanisme.titre = "x"
    assert not doc.peut_retablir
    doc.selectionner(Ref("solide", "S1"))
    doc.supprimer(doc.selection)
    assert doc.selection is None and "S1" not in doc.mecanisme.solides


# ------------------------------------------------------------------ propriétés

def test_proprietes_d_un_solide_et_unites(fenetre):
    f, doc = fenetre, fenetre.doc
    doc.nouveau(B.pendule_simple(longueur=0.5, masse=1.0))
    doc.selectionner(Ref("solide", "S1"))
    traiter()
    masse = next(c for c in champs_du_panneau(f.proprietes) if c.dimension == "masse")
    assert masse.text() == "1"
    saisir(masse, "2,5")
    assert doc.mecanisme.solides["S1"].inertie.masse == 2.5 and doc.peut_annuler
    saisir(masse, "-3")
    assert masse.property("invalide") is True and doc.mecanisme.solides["S1"].inertie.masse == 2.5
    saisir(masse, "abc")
    assert masse.property("invalide") is True
    # les longueurs sont saisies en mm et stockées en m
    gx = [c for c in champs_du_panneau(f.proprietes) if c.dimension == "longueur"][0]
    assert float(gx.text()) == pytest.approx(doc.mecanisme.solides["S1"].inertie.gx * 1000.0, rel=1e-6)
    saisir(gx, "100")
    assert doc.mecanisme.solides["S1"].inertie.gx == pytest.approx(0.1)
    with doc.modification():
        doc.mecanisme.unites.longueur = "m"
    traiter()
    gx = [c for c in champs_du_panneau(f.proprietes) if c.dimension == "longueur"][0]
    assert float(gx.text()) == pytest.approx(0.1)


def test_proprietes_d_une_liaison(fenetre):
    f, doc = fenetre, fenetre.doc
    doc.nouveau(B.bielle_manivelle())
    doc.selectionner(Ref("liaison", "L1"))
    traiter()
    angle = next(c for c in champs_du_panneau(f.proprietes) if c.dimension == "angle")
    saisir(angle, "60")  # régler l'angle de la manivelle déplace tout le mécanisme
    m = doc.mecanisme
    assert m.point_global("S1", "P2") == pytest.approx((0.05 * math.cos(math.radians(60)), 0.05 * math.sin(math.radians(60))), abs=1e-9)
    assert residu_de_fermeture(m) < 1e-9 and m.point_global("S3", "P1")[1] == pytest.approx(0.0, abs=1e-9)
    # changer le modèle spatial met à jour l'analyse dans l'espace
    assert f.validation.bilan_espace.hyperstatisme == 3
    listes = champs_du_panneau(f.proprietes, QComboBox)
    spatial = next(l for l in listes if l.findData("rotule") >= 0)
    spatial.setCurrentIndex(spatial.findData("rotule"))
    spatial.activated.emit(spatial.currentIndex())
    traiter()
    assert doc.mecanisme.liaisons["L1"].modele_spatial == "rotule"
    assert f.validation.bilan_espace.hyperstatisme == 1
    # changer le type de la liaison depuis le panneau
    doc.selectionner(Ref("liaison", "L4"))
    traiter()
    types = next(l for l in champs_du_panneau(f.proprietes, QComboBox) if l.findData("ponctuelle") >= 0)
    types.setCurrentIndex(types.findData("ponctuelle"))
    types.activated.emit(types.currentIndex())
    traiter()
    assert doc.mecanisme.liaisons["L4"].type == "ponctuelle"
    assert f.validation.bilan_plan.mobilite == 2


def test_proprietes_d_un_moteur_et_d_une_force(fenetre):
    f, doc = fenetre, fenetre.doc
    doc.nouveau(B.bielle_manivelle())
    doc.selectionner(Ref("moteur", "M1"))
    traiter()
    vitesse = next(c for c in champs_du_panneau(f.proprietes) if c.dimension == "vitesse_angulaire")
    saisir(vitesse, "10")
    assert doc.mecanisme.moteurs["M1"].loi.parametres["vitesse"] == 10.0
    lois = next(l for l in champs_du_panneau(f.proprietes, QComboBox) if l.findData("sinusoidale") >= 0)
    lois.setCurrentIndex(lois.findData("sinusoidale"))
    lois.activated.emit(lois.currentIndex())
    traiter()
    assert doc.mecanisme.moteurs["M1"].loi.type == "sinusoidale"
    assert any(c.dimension == "frequence" for c in champs_du_panneau(f.proprietes))
    with doc.modification() as m:
        force = m.creer_force("S3", "P1", 0.0, -100.0)
    doc.selectionner(Ref("action", force.id))
    traiter()
    fx = next(c for c in champs_du_panneau(f.proprietes) if c.dimension == "force")
    saisir(fx, "50*sin(2*pi*t)")
    assert doc.mecanisme.actions[force.id].fx == "50*sin(2*pi*t)"
    saisir(fx, "50*sin(")
    assert fx.property("invalide") is True and doc.mecanisme.actions[force.id].fx == "50*sin(2*pi*t)"


def test_panneaux_pour_chaque_type_d_objet(fenetre):
    """Aucun panneau ne lève d'erreur ni ne laisse de texte non traduit, dans les deux langues."""
    f, doc = fenetre, fenetre.doc
    m = B.bielle_manivelle()
    m.creer_force("S3", "P1", "10*t", -5.0, repere="local")
    m.creer_couple("S2", 2.0)
    m.creer_ressort("S0", "P1", "S2", "P2", 100.0, 1.0)
    m.creer_moteur("L4")
    doc.nouveau(m)
    references = [None, Ref("solide", "S0"), Ref("solide", "S2"), Ref("point", "S2", "P1"), Ref("point", "S0", "P1")]
    references += [Ref("liaison", l) for l in m.liaisons] + [Ref("action", a) for a in m.actions] + [Ref("moteur", x) for x in m.moteurs]
    for langue in ("fr", "en"):
        f.changer_langue(langue)
        for avec_resultats in (False, True):
            if avec_resultats:
                doc.mecanisme.supprimer_moteur("M2")
                calculer(f)
                assert doc.resultats is not None, f.journal.textes()[-1]
            for ref in references:
                if ref is None or doc.objet(ref) is not None:
                    doc.selectionner(ref)
                    traiter()
            if avec_resultats:
                with doc.modification() as modele:
                    modele.creer_moteur("L4")
        for type_loi in ("trapeze", "expression", "blocage", "uniformement_accelere", "sinusoidale"):
            with doc.modification() as modele:
                modele.moteurs["M1"].loi = LoiMouvement(type_loi)
            doc.selectionner(Ref("moteur", "M1"))
            traiter()
        with doc.modification() as modele:
            modele.moteurs["M1"].loi = LoiMouvement("vitesse_constante", {"vitesse": 6.0})
    f.changer_langue("fr")


# ------------------------------------------------------------- calcul et résultats

def test_etude_cinematique_depuis_la_fenetre(fenetre):
    f, doc = fenetre, fenetre.doc
    doc.nouveau(B.bielle_manivelle(angle_initial=math.radians(40)))
    traiter()
    calculer(f)
    resultats = doc.resultats
    assert resultats is not None and resultats.nb_instants == 401
    assert f.lecteur.isVisible() and f.lecteur.curseur.maximum() == 400
    # courbes cinématiques tracées d'emblée : position, vitesse et accélération du point qui bouge le plus
    assert f.courbes.categorie == "cinematique" and f.courbes.bandes == ["longueur", "vitesse", "acceleration"]
    # les efforts de cette étude (PFD) sont dans la catégorie dynamique
    f.courbes.choisir_categorie("dynamique")
    assert [c.cle for c in f.courbes.courbes()][0] == "moteur/M1/effort"
    f.courbes.choisir_categorie("cinematique")
    assert f.resultats.table.rowCount() == 5  # quatre liaisons et un moteur
    # se déplacer dans le temps met à jour la vue, le tableau et le panneau de propriétés
    doc.selectionner(Ref("liaison", "L2"))
    f.lecteur.curseur.setValue(100)
    traiter()
    assert doc.indice == 100 and doc.temps == pytest.approx(resultats.temps[100])
    assert float(f.resultats.table.item(1, 3).text()) == pytest.approx(resultats.valeur("liaison/L2/X", 100), rel=1e-4)
    assert doc.pose("S1")[2] == pytest.approx(resultats.valeur("solide/S1/angle", 100))
    # tracer d'autres grandeurs, changer d'abscisse
    f.courbes.vider()
    assert f.courbes.ajouter_courbe("point/S3/P1/x") and f.courbes.ajouter_courbe("point/S3/P1/vx")
    assert not f.courbes.ajouter_courbe("point/S3/P1/x")  # déjà tracée
    f.courbes.definir_abscisse("liaison/L1/angle")
    x, _ = f.courbes.graphes[0].listDataItems()[0].getData()
    assert x[-1] == pytest.approx(math.degrees(resultats.valeur("liaison/L1/angle")))  # affiché en degrés
    f.courbes.definir_abscisse(None)
    # modifier le modèle invalide les résultats
    with doc.modification() as m:
        m.solides["S1"].inertie.masse = 3.0
    traiter()
    assert doc.resultats is None and not f.lecteur.isVisible() and f.resultats.table.rowCount() == 0


def test_etude_statique_et_tableau_des_efforts(fenetre):
    f, doc = fenetre, fenetre.doc
    doc.nouveau(B.poutre_sur_deux_appuis(1.0, 0.4, 1000.0))
    calculer(f)
    assert doc.resultats.equilibre is True
    table = f.resultats.table
    assert table.rowCount() == 2
    assert float(table.item(0, 4).text()) == pytest.approx(600.0) and float(table.item(1, 4).text()) == pytest.approx(400.0)
    assert not f.lecteur.isVisible()
    assert "terminée" in f.etude.bilan.text()


def test_erreurs_de_calcul_expliquees(fenetre):
    f, doc = fenetre, fenetre.doc
    m = B.double_pendule()
    m.etude.type = "cinematique"
    doc.nouveau(m)
    calculer(f)
    assert doc.resultats is None
    assert "2 mobilité(s)" in f.etude.bilan.text() and f.etude.bilan.property("etat") == "erreur"
    assert f.journal.textes()[-1].startswith("✕")
    doc.nouveau(Mecanisme())
    calculer(f)
    assert "aucun solide mobile" in f.etude.bilan.text()


def test_resultats_ignores_si_le_modele_change_pendant_le_calcul(fenetre):
    f, doc = fenetre, fenetre.doc
    m = B.double_pendule()
    m.etude.duree = 4.0
    doc.nouveau(m)
    f.lancer_etude()
    with doc.modification() as modele:
        modele.solides["S1"].inertie.masse = 2.0  # change la physique : le calcul en cours est périmé
    assert f.attendre_calcul()
    traiter(20)
    assert doc.resultats is None
    assert tr("etude.modele_modifie") in f.journal.textes()[-1]


def test_modifications_sans_effet_sur_le_calcul_gardent_les_resultats(fenetre):
    """Titre, unités d'affichage, représentation 3D : les résultats restent valables."""
    f, doc = fenetre, fenetre.doc
    doc.nouveau(B.bielle_manivelle())
    calculer(f)
    resultats = doc.resultats
    with doc.modification() as modele:
        modele.titre = "Nouveau titre"
        modele.unites.longueur = "m"
    f.transformer_en_3d()
    traiter()
    assert doc.resultats is resultats and doc.mecanisme.modele3d is not None
    f.lancer_etude()
    with doc.modification() as modele:
        modele.titre = "modifié pendant le calcul"
    assert f.attendre_calcul()
    traiter(20)
    assert doc.resultats is not None and doc.resultats is not resultats  # le nouveau calcul est gardé


def test_arret_du_calcul(fenetre):
    f, doc = fenetre, fenetre.doc
    m = B.double_pendule()
    m.etude.duree, m.etude.pas = 150.0, 0.001  # assez long pour être interrompu en route
    doc.nouveau(m)
    f.lancer_etude()
    traiter()
    assert not f.commandes["lancer"].isEnabled() and f.commandes["arreter"].isEnabled()
    debut = time.time()
    f.arreter_calcul()
    assert f.attendre_calcul(20000)
    traiter(20)
    assert time.time() - debut < 15 and doc.resultats is None
    assert f.commandes["lancer"].isEnabled() and tr("etude.interrompu") in f.etude.bilan.text()


def test_position_d_equilibre_et_configuration_adoptee(fenetre):
    f, doc = fenetre, fenetre.doc
    doc.nouveau(B.pendule_simple(angle=math.radians(20)))
    f.chercher_equilibre()
    traiter()
    g = doc.mecanisme.solides["S1"].centre_gravite_global()
    assert g[0] == pytest.approx(0.0, abs=1e-5) and g[1] == pytest.approx(-0.25, abs=1e-8)
    f.commandes["annuler"].trigger()
    assert doc.mecanisme.solides["S1"].centre_gravite_global()[1] > 0
    calculer(f)
    doc.definir_indice(150)
    attendu = doc.resultats.pose("S1", 150)
    f.adopter_configuration()
    traiter()
    pose = doc.mecanisme.solides["S1"].pose
    assert (pose.x, pose.y, pose.angle) == pytest.approx(attendu)
    assert doc.resultats is None and residu_de_fermeture(doc.mecanisme) < 1e-9


def test_lecture_animee(fenetre):
    f, doc = fenetre, fenetre.doc
    doc.nouveau(B.pendule_simple())
    calculer(f)
    doc.definir_indice(0)
    f.lecteur.vitesse.setCurrentIndex(f.lecteur.vitesse.count() - 1)
    f.lecteur.lire()
    assert f.lecteur.en_lecture
    fin = time.time() + 0.4
    while time.time() < fin:
        QApplication.processEvents()
    assert doc.indice > 20
    f.lecteur.basculer()
    assert not f.lecteur.en_lecture


@pytest.mark.parametrize("nom", list(B.EXEMPLES))
def test_chaque_exemple_s_ouvre_et_se_calcule(fenetre, nom):
    f, doc = fenetre, fenetre.doc
    assert f.ouvrir_exemple(str(dossier_exemples() / f"{nom}.craskine"))
    traiter()
    assert doc.chemin is None and not doc.modifie  # ouvert comme nouveau projet
    assert doc.mecanisme == B.EXEMPLES[nom]() or doc.mecanisme.auteur == "CRASKINE"
    calculer(f)
    assert doc.resultats is not None and doc.resultats.complet, f.journal.textes()[-1]
    for cle in ("reactions", "vitesses", "trajectoires"):
        f.commandes[f"montrer_{cle}"].setChecked(True)
    doc.definir_indice(doc.resultats.nb_instants // 2)
    traiter()
    image = f.vue.image(1.0)
    assert image.width() == f.vue.width() and not image.isNull()


# ------------------------------------------------------------------- fichiers

def test_enregistrer_puis_rouvrir(fenetre, tmp_path):
    f, doc = fenetre, fenetre.doc
    doc.nouveau(B.quatre_barres())
    with doc.modification() as m:
        m.titre = "Essai d'enregistrement"
    chemin = tmp_path / "essai.craskine"
    assert f._ecrire(str(chemin)) and not doc.modifie and doc.chemin == str(chemin)
    assert "essai.craskine" in f.windowTitle() and "•" not in f.windowTitle()
    with doc.modification() as m:
        m.solides["S1"].nom = "Modifiée"
    assert "•" in f.windowTitle()
    assert f.enregistrer() and (tmp_path / "essai.craskine.bak").exists()
    sauvegarde = doc.mecanisme.copie()
    doc.nouveau()
    assert f.ouvrir(str(chemin))
    assert doc.mecanisme == sauvegarde and doc.chemin == str(chemin) and not doc.modifie
    assert f.journal.textes()[-1].endswith("essai.craskine ouvert.")


def test_ouverture_d_un_fichier_illisible(fenetre, tmp_path, monkeypatch):
    f, doc = fenetre, fenetre.doc
    messages = []
    monkeypatch.setattr("craskine.ui.fenetre_principale.QMessageBox.critical", lambda *a: messages.append(a[2]))
    doc.nouveau(B.pendule_simple())
    avant = doc.mecanisme.copie()
    casse = tmp_path / "casse.craskine"
    casse.write_text('{"format": "craskine", "solides": [', encoding="utf-8")
    assert not f.ouvrir(str(casse))
    assert "erreur de syntaxe ligne 1" in messages[-1]
    autre = tmp_path / "image.craskine"
    autre.write_bytes(b"\x89PNG\r\n\x1a\n" + bytes(200))
    assert not f.ouvrir(str(autre))
    assert messages[-1] == tr("fichier.erreur.format_inconnu")
    assert not f.ouvrir(str(tmp_path / "absent.craskine"))
    assert doc.mecanisme == avant  # le projet ouvert n'a pas été touché


def test_ouverture_tolerante_apres_compte_rendu(fenetre, tmp_path, monkeypatch):
    f, doc = fenetre, fenetre.doc
    donnees = json.loads(vers_json(B.bielle_manivelle()))
    donnees["liaisons"][1]["type"] = "cardan"
    donnees["liaisons"][2]["point_b"] = "P42"
    chemin = tmp_path / "partiel.craskine"
    chemin.write_text(json.dumps(donnees), encoding="utf-8")
    with pytest.raises(ErreurLecture) as info:
        charger(str(chemin))
    dialogue = DialogueDiagnostics(info.value.rapport, "partiel.craskine", proposer_ouverture=True)
    textes = [texte_diagnostic(d) for d in info.value.rapport.erreurs]
    assert textes[0].startswith("liaisons[1] (L2) : type de liaison inconnu « cardan »")
    assert "le point « P42 » n'existe pas dans le solide « S3 »" in textes[1]
    dialogue.close()

    monkeypatch.setattr(DialogueDiagnostics, "exec", lambda self: DialogueDiagnostics.Rejected)
    assert not f.ouvrir(str(chemin))
    monkeypatch.setattr(DialogueDiagnostics, "exec", lambda self: DialogueDiagnostics.Accepted)
    assert f.ouvrir(str(chemin))
    assert sorted(doc.mecanisme.liaisons) == ["L1", "L4"] and doc.modifie
    assert sum(t.startswith("✕") for t in f.journal.textes()) == 2


def test_exports(fenetre, tmp_path):
    f, doc = fenetre, fenetre.doc
    doc.nouveau(B.bielle_manivelle())
    traiter()
    assert f.exporter_image(str(tmp_path / "schema.png"))
    image = QImage(str(tmp_path / "schema.png"))
    assert image.width() == 3 * f.vue.width() and image.height() == 3 * f.vue.height()
    assert f.exporter_image(str(tmp_path / "schema.svg"))
    assert (tmp_path / "schema.svg").read_text(encoding="utf-8").lstrip().startswith("<?xml")
    assert not f.exporter_resultats([], str(tmp_path / "rien.xlsx"))  # pas encore de résultats
    calculer(f)
    assert f.exporter_resultats(["moteur/M1/effort", "point/S3/P1/x"], str(tmp_path / "courbes.xlsx"))
    classeur = load_workbook(str(tmp_path / "courbes.xlsx"))
    assert classeur.sheetnames == ["Résultats", "Graphiques", "Informations"]
    feuille = classeur["Résultats"]
    assert [c.value for c in feuille[1]] == ["t (s)", "Moteur manivelle · Effort (N·m)", "C (Piston) · Position x (mm)"]
    assert feuille.max_row == 402 and feuille.freeze_panes == "B2"
    t, effort, x = (c.value for c in feuille[52])
    assert isinstance(effort, float)  # de vrais nombres : aucun problème de virgule
    assert t == pytest.approx(doc.resultats.temps[50])
    assert effort == pytest.approx(doc.resultats.valeur("moteur/M1/effort", 50))
    assert x == pytest.approx(1000.0 * doc.resultats.valeur("point/S3/P1/x", 50))
    assert classeur["Graphiques"]._charts  # les courbes de la vue d'ensemble
    assert f.exporter_resultats([], str(tmp_path / "tout"))  # l'extension est ajoutée
    tout = load_workbook(str(tmp_path / "tout.xlsx"))["Résultats"]
    assert tout.max_column == len(doc.resultats.canaux) + 1


def test_fermeture_avec_modifications_non_enregistrees(fenetre, monkeypatch):
    f, doc = fenetre, fenetre.doc
    with doc.modification() as m:
        m.titre = "à enregistrer"
    reponses = iter([False, True])
    monkeypatch.setattr(f, "_confirmer_abandon", lambda: next(reponses))
    f.close()
    assert f.isVisible()  # l'utilisateur a annulé
    f.close()
    assert not f.isVisible()
    doc.modifie = False


def test_vue_zoom_et_cadrage(fenetre):
    vue, doc = fenetre.vue, fenetre.doc
    doc.nouveau(B.quatre_barres())
    traiter()
    vue.ajuster()
    for solide in doc.mecanisme.solides.values():
        for point_id in solide.points:
            p = vue.ecran(*solide.position_globale(point_id))
            assert 0 < p.x() < vue.width() and 0 < p.y() < vue.height()
    centre = QPointF(200.0, 150.0)
    avant = vue.monde(centre)
    vue.zoomer(2.0, centre)
    assert vue.monde(centre) == pytest.approx(avant)  # le point sous le pointeur ne bouge pas
    x, y = 0.0123, -0.0456
    assert vue.monde(vue.ecran(x, y)) == pytest.approx((x, y))
    assert vue.aimanter(0.1001, -0.0499) == pytest.approx((0.1, -0.05))  # grille de 10 mm, loin des barres
    b = doc.mecanisme.point_global("S1", "P2")
    assert vue.aimanter(b[0] + vue.pixels(4), b[1]) == pytest.approx(b)  # un point existant l'emporte
    # puis le milieu d'une barre, puis la barre elle-même
    a = doc.mecanisme.point_global("S1", "P1")
    milieu = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)
    x, y, nature = vue.accrocher(milieu[0] + vue.pixels(3), milieu[1])
    assert nature == "milieu" and (x, y) == pytest.approx(milieu)
    quart = (a[0] + 0.25 * (b[0] - a[0]), a[1] + 0.25 * (b[1] - a[1]))
    dx, dy = -(b[1] - a[1]), b[0] - a[0]
    norme = math.hypot(dx, dy)
    x, y, nature = vue.accrocher(quart[0] + vue.pixels(3) * dx / norme, quart[1] + vue.pixels(3) * dy / norme)
    assert nature == "trait" and (x, y) == pytest.approx(quart, abs=vue.pixels(0.01))
    # sans aimantation : seuls les points existants accrochent
    doc.mecanisme.affichage["aimantation"] = False
    assert vue.accrocher(milieu[0] + vue.pixels(3), milieu[1])[2] == "libre"
    doc.mecanisme.affichage["aimantation"] = True


def test_modification_refusee_ne_laisse_aucune_trace():
    """Une opération qui échoue ne modifie ni le modèle ni l'historique."""
    doc = Document()
    doc.nouveau(B.pendule_simple())
    avant = doc.mecanisme.copie()
    with pytest.raises(ValueError):
        with doc.modification() as m:
            m.solides["S1"].nom = "changé avant l'échec"
            m.creer_liaison("pivot", "S1", "P1", "S1", "P2")  # refusé : même solide
    assert doc.mecanisme == avant and not doc.peut_annuler and not doc.modifie


def test_suppression_de_l_objet_selectionne_avec_resultats(fenetre):
    """Supprimer l'objet sélectionné pendant l'affichage de résultats ne provoque aucune erreur."""
    f, doc = fenetre, fenetre.doc
    doc.nouveau(B.bielle_manivelle())
    calculer(f)
    for ref in (Ref("moteur", "M1"), Ref("liaison", "L3"), Ref("point", "S2", "P1"), Ref("solide", "S3")):
        doc.selectionner(ref)
        traiter()
        assert doc.supprimer(ref)
        traiter()
        assert doc.selection is None and doc.resultats is None
    while doc.peut_annuler:
        f.commandes["annuler"].trigger()
        traiter()
    assert doc.mecanisme == B.bielle_manivelle()


def test_choix_de_la_paire_quand_trois_solides_partagent_un_point(fenetre, monkeypatch):
    """Au point C de la bielle-manivelle se rejoignent bâti, bielle et piston : un menu propose les paires."""
    f, vue, doc = fenetre, fenetre.vue, fenetre.doc
    doc.nouveau(B.bielle_manivelle(angle_initial=math.radians(40)))
    with doc.modification() as m:
        m.supprimer_liaison("L3")  # bielle et piston ne sont plus articulés
    traiter()
    vue.ajuster()
    propositions = []

    def choisir(paires, _position):
        propositions.extend(paires)
        return ("S2", "S3")

    monkeypatch.setattr(vue.outils["pivot"], "choisir_paire", choisir)
    f.commandes["outil_pivot"].trigger()
    cliquer(vue, *doc.mecanisme.point_global("S3", "P1"))
    assert sorted(propositions) == [("S0", "S2"), ("S0", "S3"), ("S2", "S3")]  # le bâti toujours en A
    nouvelle = doc.mecanisme.liaisons[doc.selection.id]
    assert (nouvelle.solide_a, nouvelle.solide_b, nouvelle.type) == ("S2", "S3", "pivot")
    assert f.validation.bilan_plan.mobilite == 1


@pytest.mark.parametrize("graine", range(12))
def test_utilisation_aleatoire_sans_erreur(fenetre, graine, monkeypatch):
    """Suite d'actions tirées au hasard : jamais d'exception, le modèle reste cohérent."""
    import random

    rng = random.Random(graine)
    # le menu de choix d'une paire de solides attendrait une réponse : on prend la première
    for outil in fenetre.vue.outils.values():
        if hasattr(outil, "choisir_paire"):
            monkeypatch.setattr(outil, "choisir_paire", lambda paires, _position: paires[0])
    f, vue, doc = fenetre, fenetre.vue, fenetre.doc
    if graine % 2:
        doc.nouveau(B.EXEMPLES[rng.choice(list(B.EXEMPLES))]())
        traiter()
        vue.ajuster()
    outils = [
        "selection", "manipuler", "barre", "point", "cercle", "pivot", "glissiere", "encastrement", "ponctuelle",
        "engrenage", "came", "force", "couple", "ressort", "moteur",
    ]

    def position():
        """Tantôt un point existant, tantôt un endroit quelconque de la vue."""
        points = [(s.id, p) for s in doc.mecanisme.solides.values() for p in s.points]
        if points and rng.random() < 0.7:
            solide_id, point_id = rng.choice(points)
            return doc.position(solide_id, point_id)
        return vue.monde(QPointF(rng.uniform(20, vue.width() - 20), rng.uniform(20, vue.height() - 20)))

    def dessiner_barre():
        f.commandes["outil_barre"].trigger()
        for _ in range(rng.randint(2, 4)):
            cliquer(vue, *position())
        QTest.keyClick(vue, Qt.Key_Return)

    if not graine % 2:  # départ d'une page blanche : quelques solides pour commencer
        for _ in range(3):
            dessiner_barre()
    for etape in range(90):
        tirage = rng.random()
        if tirage < 0.08:
            dessiner_barre()
        elif tirage < 0.18:
            f.commandes[f"outil_{rng.choice(outils)}"].trigger()
        elif tirage < 0.50:
            cliquer(vue, *position())
        elif tirage < 0.66:
            glisser(vue, position(), position(), etapes=4)
        elif tirage < 0.72:
            QTest.keyClick(vue, rng.choice([Qt.Key_Return, Qt.Key_Escape, Qt.Key_Delete]))
        elif tirage < 0.80:
            f.commandes[rng.choice(["annuler", "retablir"])].trigger()
        elif tirage < 0.86:
            references = [Ref("solide", s) for s in doc.mecanisme.solides] + [Ref("liaison", l) for l in doc.mecanisme.liaisons]
            references += [Ref("action", a) for a in doc.mecanisme.actions] + [Ref("moteur", x) for x in doc.mecanisme.moteurs]
            doc.selectionner(rng.choice(references))
        elif tirage < 0.90:
            QTest.mouseDClick(vue, Qt.LeftButton, Qt.NoModifier, ecran(vue, *position()))
        elif tirage < 0.94:
            with doc.modification() as m:
                m.etude.type = rng.choice(["statique", "cinematique", "dynamique"])
                m.etude.duree, m.etude.pas = 0.05, 0.01
            calculer(f)
            if doc.resultats is not None and doc.resultats.nb_instants > 1:
                doc.definir_indice(rng.randrange(doc.resultats.nb_instants))
        elif tirage < 0.97:
            f.chercher_equilibre()
        elif tirage < 0.985:
            f.commandes[rng.choice(["ajuster", "zoom_plus", "zoom_moins", "theme_sombre", "montrer_vitesses", "montrer_trajectoires"])].trigger()
        else:
            f.courbes.choisir_categorie(rng.choice(["cinematique", "statique", "dynamique"]))
        traiter(3)
        assert not doc.mecanisme.erreurs(), (graine, etape, doc.mecanisme.erreurs())
    QTest.keyClick(vue, Qt.Key_Escape)
    relu = depuis_json(vers_json(doc.mecanisme))
    assert not relu.rapport.erreurs
    theme.appliquer("clair")


def test_les_onglets_suivent_le_travail_en_cours(fenetre):
    """Sélectionner montre les propriétés ; un calcul montre les courbes ou le tableau des efforts."""
    f, doc = fenetre, fenetre.doc
    doc.nouveau(B.bielle_manivelle())
    f.montrer("etude")
    assert f.onglets_droite.currentWidget() is f.etude
    doc.selectionner(Ref("liaison", "L1"))
    traiter()
    assert f.onglets_droite.currentWidget() is f.proprietes
    calculer(f)
    assert f.onglets_bas.currentWidget() is f.courbes
    doc.nouveau(B.poutre_sur_deux_appuis())
    calculer(f)
    assert f.onglets_bas.currentWidget() is f.resultats
    # aucune barre d'onglets orpheline ne traîne dans la fenêtre
    from PySide6.QtWidgets import QTabBar

    assert all(isinstance(barre.parent().parent(), type(f.onglets_bas)) or barre.parent() is not f for barre in f.findChildren(QTabBar))


def test_theme_sombre_par_defaut(application):
    """Sans réglage enregistré ni option, l'application démarre en thème sombre."""
    from craskine.ui.theme import THEME_PAR_DEFAUT, GestionnaireTheme

    assert THEME_PAR_DEFAUT == "sombre"
    neuf = GestionnaireTheme()
    assert neuf.sombre and neuf.hex("canevas") == PALETTES["sombre"]["canevas"]
    theme.appliquer("inconnu")  # un nom invalide retombe sur le thème par défaut
    assert theme.sombre
    f = FenetrePrincipale(persistant=False)
    assert f.commandes["theme_sombre"].isChecked()
    f.close()
    detruire_fenetre(f)
    theme.appliquer("clair")


# ------------------------------------------------------- version 2 : nouveaux outils

def test_outil_cercle_disque_puis_came_excentrique(fenetre):
    f, vue, doc = fenetre, fenetre.vue, fenetre.doc
    f.commandes["outil_cercle"].trigger()
    glisser(vue, (0.0, 0.0), (0.04, 0.0))
    (disque,) = doc.mecanisme.solides_mobiles()
    (cercle,) = disque.cercles.values()
    assert cercle.rayon == pytest.approx(0.04, abs=vue.pas_grille())
    assert disque.position_globale(cercle.centre) == pytest.approx((0.0, 0.0), abs=1e-9)
    # un cercle centré sur un point d'un solide existant s'ajoute à ce solide (came excentrique)
    f.commandes["outil_barre"].trigger()
    cliquer(vue, 0.1, 0.0)
    cliquer(vue, 0.2, 0.0)
    QTest.keyClick(vue, Qt.Key_Return)
    traiter()
    barre = [s for s in doc.mecanisme.solides_mobiles() if s.id != disque.id][0]
    f.commandes["outil_cercle"].trigger()
    glisser(vue, (0.1, 0.0), (0.13, 0.0))
    assert len(doc.mecanisme.solides_mobiles()) == 2 and len(barre.cercles) == 1
    f.commandes["annuler"].trigger()
    assert not doc.mecanisme.solides[barre.id].cercles


def test_liaison_en_deux_clics_sur_les_solides(fenetre):
    """Pivot entre deux barres qui se croisent : un clic sur chacune, sans créer de point à la main."""
    f, vue, doc = fenetre, fenetre.vue, fenetre.doc
    m = Mecanisme()
    m.creer_barre([(0.0, 0.0), (0.2, 0.0)])
    m.creer_barre([(0.1, -0.1), (0.1, 0.1)])
    doc.nouveau(m)
    traiter()
    vue.ajuster()
    traiter()
    avant = {s.id: len(s.points) for s in doc.mecanisme.solides_mobiles()}
    f.commandes["outil_pivot"].trigger()
    cliquer(vue, 0.1, 0.0)
    cliquer(vue, 0.1, 0.05)
    (liaison,) = doc.mecanisme.liaisons.values()
    assert {liaison.solide_a, liaison.solide_b} == set(avant)
    for solide in doc.mecanisme.solides_mobiles():
        assert len(solide.points) == avant[solide.id] + 1  # un seul point ajouté par solide, au croisement
    assert doc.mecanisme.position_liaison(liaison) == pytest.approx((0.1, 0.0), abs=vue.pas_grille())
    assert residu_de_fermeture(doc.mecanisme) < 1e-9


def _deux_roues():
    m = Mecanisme()
    for x, rayon in ((0.0, 0.03), (0.075, 0.045)):
        roue = m.creer_disque(x, 0.0, rayon)
        m.creer_liaison_en("pivot", x, 0.0, "S0", roue.id)
    return m


def test_outil_engrenage_entre_deux_roues(fenetre):
    f, vue, doc = fenetre, fenetre.vue, fenetre.doc
    doc.nouveau(_deux_roues())
    traiter()
    vue.ajuster()
    traiter()
    f.commandes["outil_engrenage"].trigger()
    cliquer(vue, 0.0, 0.03)  # bord de la première roue
    cliquer(vue, 0.075, 0.045)  # bord de la seconde
    engrenages = [l for l in doc.mecanisme.liaisons.values() if l.type == "engrenage"]
    assert len(engrenages) == 1
    e = engrenages[0]
    assert e.z_b / e.z_a == pytest.approx(1.5)
    with doc.modification() as m:
        pivot = next(l for l in m.liaisons.values() if l.type == "pivot" and l.concerne(e.solide_a))
        m.creer_moteur(pivot.id, LoiMouvement("vitesse_constante", {"vitesse": 3.0}))
        m.etude.type, m.etude.duree, m.etude.pas = "cinematique", 0.5, 0.01
    calculer(f)
    res = doc.resultats
    omega_a = np.gradient(res.valeurs(f"solide/{e.solide_a}/angle"), res.temps)
    omega_b = np.gradient(res.valeurs(f"solide/{e.solide_b}/angle"), res.temps)
    assert omega_b[5:-5] == pytest.approx(-omega_a[5:-5] / 1.5, rel=1e-6)  # engrènement extérieur : sens inverse


def test_outil_engrenage_refuse_une_roue_sans_pivot(fenetre):
    f, vue, doc = fenetre, fenetre.vue, fenetre.doc
    m = Mecanisme()
    m.creer_disque(0.0, 0.0, 0.03)
    doc.nouveau(m)
    traiter()
    vue.ajuster()
    traiter()
    f.commandes["outil_engrenage"].trigger()
    cliquer(vue, 0.0, 0.03)
    assert not doc.mecanisme.liaisons
    assert f.etiquette_aide.text() == tr("outil.engrenage.sans_pivot", nom=doc.mecanisme.solides["S1"].nom)


def test_outil_came_relie_le_cercle_et_le_poussoir(fenetre):
    f, vue, doc = fenetre, fenetre.vue, fenetre.doc
    m = B.came_poussoir()
    came = next(l for l in m.liaisons.values() if l.type == "came")
    m.supprimer_liaison(came.id)
    doc.nouveau(m)
    traiter()
    vue.ajuster()
    traiter()
    solide_came = m.solides[came.solide_a]
    centre = solide_came.position_globale(solide_came.cercles[came.cercle].centre)
    f.commandes["outil_came"].trigger()
    cliquer(vue, *centre)  # dans le disque de la came
    pointe = doc.mecanisme.solides[came.solide_b].position_globale(came.point_b)
    cliquer(vue, *pointe)
    cames = [l for l in doc.mecanisme.liaisons.values() if l.type == "came"]
    assert len(cames) == 1 and cames[0].solide_b == came.solide_b
    assert residu_de_fermeture(doc.mecanisme) < 1e-9
    calculer(f)
    assert doc.resultats is not None and doc.resultats.complet


# ------------------------------------------------------------------ photo de fond

def _png_schema(chemin=None):
    """Quadrilatère dessiné comme dans un cours (barres, pivots blancs cerclés), en PNG."""
    from PySide6.QtGui import QColor, QPainter, QPen

    image = QImage(600, 400, QImage.Format_RGB32)
    image.fill(QColor("white"))
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    articulations = [QPointF(60, 330), QPointF(130, 130), QPointF(420, 110), QPointF(520, 330)]
    p.setPen(QPen(QColor(30, 30, 30), 5))
    for a, b in zip(articulations, articulations[1:]):
        p.drawLine(a, b)
    p.setPen(QPen(QColor(30, 30, 30), 3))
    p.setBrush(QColor("white"))
    for centre in articulations:
        p.drawEllipse(centre, 11, 11)
    p.end()
    if chemin is not None:
        assert image.save(str(chemin), "PNG")
    return image


def test_importer_puis_etalonner_une_photo(fenetre, tmp_path, monkeypatch):
    f, vue, doc = fenetre, fenetre.vue, fenetre.doc
    chemin = tmp_path / "schema.png"
    _png_schema(chemin)
    assert f.importer_photo(str(chemin))
    fond = doc.mecanisme.fond
    assert fond is not None and (fond.largeur_px, fond.hauteur_px) == (600, 400) and fond.format == "png"
    assert vue.outil.nom == "etalonnage"
    # l'étalonnage : deux clics sur les pivots du haut, distants de 290,7 px, déclarés à 145 mm
    monkeypatch.setattr(type(vue.outil), "demander_longueur", lambda self, mesure: 0.145)
    a, b = fond.vers_modele(130, 130), fond.vers_modele(420, 110)
    avant = fond.metres_par_pixel  # échelle de l'import : dépend de la taille de la vue, donc du système
    cliquer(vue, *a)
    cliquer(vue, *b)
    fond = doc.mecanisme.fond
    pixels = math.hypot(290, 20)
    assert fond.metres_par_pixel == pytest.approx(0.145 / pixels, rel=0.03)  # à la précision du clic près
    assert vue.outil.nom == "selection"
    f.commandes["annuler"].trigger()
    assert doc.mecanisme.fond.metres_par_pixel == avant  # l'annulation rend exactement l'échelle d'avant


def test_photo_enregistree_avec_le_projet(fenetre, tmp_path):
    f, doc = fenetre, fenetre.doc
    _png_schema(tmp_path / "schema.png")
    assert f.importer_photo(str(tmp_path / "schema.png"))
    assert f._ecrire(str(tmp_path / "projet.craskine"))
    relu = charger(str(tmp_path / "projet.craskine")).mecanisme
    assert relu.fond is not None and relu.fond.donnees == doc.mecanisme.fond.donnees


def test_importer_un_schema_en_pdf(fenetre, tmp_path):
    """Un schéma scanné en PDF : la première page est rendue hors ligne, puis s'étalonne comme une photo."""
    from PySide6.QtCore import QMarginsF, QRectF
    from PySide6.QtGui import QPageLayout, QPageSize, QPainter, QPdfWriter

    image = _png_schema(None)
    chemin = tmp_path / "schema.pdf"
    ecrivain = QPdfWriter(str(chemin))
    ecrivain.setPageLayout(QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Landscape, QMarginsF(0, 0, 0, 0)))
    p = QPainter(ecrivain)
    p.drawImage(QRectF(0, 0, ecrivain.width(), ecrivain.height()), image)
    p.end()
    assert fenetre.importer_photo(str(chemin))
    fond = fenetre.doc.mecanisme.fond
    assert fond.format == "png" and fond.largeur_px == 2000 and fond.nom == "schema.pdf"
    assert fenetre.vue.outil.nom == "etalonnage"
    faux = tmp_path / "faux.pdf"
    faux.write_bytes(b"%PDF-1.4 tronque")
    assert not fenetre.importer_photo(str(faux))


def test_importer_une_image_illisible(fenetre, tmp_path):
    chemin = tmp_path / "faux.png"
    chemin.write_bytes(b"pas une image")
    assert not fenetre.importer_photo(str(chemin))
    assert fenetre.doc.mecanisme.fond is None


def test_detection_des_formes_depuis_la_fenetre(fenetre, tmp_path, monkeypatch):
    pytest.importorskip("cv2")
    from PySide6.QtWidgets import QDialog
    from craskine.ui.dialogues import detection as dialogue_detection

    f, doc = fenetre, fenetre.doc
    _png_schema(tmp_path / "schema.png")
    assert f.importer_photo(str(tmp_path / "schema.png"))
    vus = {}

    def accepter(dialogue):
        vus["bilan"] = dialogue.bilan.text()
        dialogue.pivots.setChecked(True)
        return QDialog.Accepted

    monkeypatch.setattr(dialogue_detection.DialogueDetection, "exec", accepter)
    f.detecter_formes()
    assert "3" in vus["bilan"]  # trois traits annoncés dans l'aperçu
    assert len(doc.mecanisme.solides_mobiles()) == 3
    assert len(doc.mecanisme.liaisons) == 4  # deux pivots avec le bâti, deux entre barres
    assert not doc.mecanisme.erreurs()


# ------------------------------------------------------------- accueil et tutoriel

def test_tutoriel_complet(fenetre):
    from craskine.ui.tutoriel.etapes import ETAPES

    f = fenetre
    superposition = f.tutoriel()
    traiter()
    assert superposition.isVisible() and superposition.geometry() == f.rect()
    vus = []
    for i in range(len(ETAPES)):
        assert superposition.indice == i
        assert superposition.titre.text() and superposition.puces.count() >= 2
        vus.append(superposition.titre.text())
        action = f.commandes.get(superposition.etape_courante.action)
        en_barre = action is not None and any(b.widgetForAction(action) is not None for b in f.findChildren(QToolBar))
        zone = superposition.zone_mise_en_lumiere()
        assert (zone is not None) == en_barre  # le bouton présenté est mis en lumière (s'il est dans une barre)
        if zone is not None:
            assert f.rect().contains(zone.center())
        superposition.grab()  # dessin de la superposition et de l'animation
        if i < len(ETAPES) - 1:
            QTest.keyClick(superposition, Qt.Key_Right)
            traiter()
    assert len(set(vus)) == len(ETAPES)
    QTest.keyClick(superposition, Qt.Key_Left)
    assert superposition.indice == len(ETAPES) - 2
    superposition.compris.click()
    traiter()
    assert f._tutoriel is None


def test_tutoriel_echap_et_clics_bloques(fenetre):
    f = fenetre
    superposition = f.tutoriel(debut=2)
    traiter()
    assert superposition.indice == 2
    avant = len(f.doc.mecanisme.solides)
    QTest.mouseClick(superposition, Qt.LeftButton, Qt.NoModifier, f.vue.mapTo(f, f.vue.rect().center()))
    assert len(f.doc.mecanisme.solides) == avant  # la fenêtre derrière ne réagit pas
    QTest.keyClick(superposition, Qt.Key_Escape)
    traiter()
    assert f._tutoriel is None
    f.resize(1000, 700)
    traiter()


@pytest.mark.parametrize("choix", ["tutoriel", "travailler"])
def test_page_d_accueil_question_de_bienvenue(fenetre, choix):
    """La page d'accueil de CRASKINE pose la question de bienvenue de Sikax."""
    f = fenetre
    f.accueillir()
    traiter()
    page = f.page_accueil
    assert page.isVisible() and page.geometry() == f.rect()
    bouton = page.findChild(QPushButton, f"accueil_{choix}")
    bouton.click()
    traiter()
    assert not page.isVisible()
    assert (f._tutoriel is not None) == (choix == "tutoriel")
    if f._tutoriel is not None:
        f._tutoriel.fermer()
        traiter()


def test_page_d_accueil_exemples_et_recents(fenetre, tmp_path, monkeypatch):
    f = fenetre
    chemin = tmp_path / "essai.craskine"
    f.doc.nouveau(B.quatre_barres())
    assert f._ecrire(str(chemin))
    monkeypatch.setattr(f, "recents", lambda: [str(chemin)])  # fenêtre de test : pas de réglages enregistrés
    f.accueillir()
    traiter()
    page = f.page_accueil
    titres = [b.titre.text() for b in page.boutons]
    assert "essai.craskine" in titres  # projet récent
    assert tr("exemple.came_poussoir") in titres and tr("exemple.train_engrenages") in titres
    exemple = next(b for b in page.boutons if b.titre.text() == tr("exemple.came_poussoir"))
    exemple.click()
    traiter()
    assert not page.isVisible() and any(l.type == "came" for l in f.doc.mecanisme.liaisons.values())
    f.accueillir()
    QTest.keyClick(page, Qt.Key_Escape)
    traiter()
    assert not page.isVisible()


def test_logo_dans_la_barre_superieure(fenetre):
    from craskine.ui.accueil import BandeauMarque

    bandeau = fenetre.findChild(BandeauMarque)
    assert bandeau is not None and bandeau.isVisible() and bandeau.y() < fenetre.barre_menus.y()
    assert not bandeau.logo.pixmap().isNull() and bandeau.nom.text() == "CRASKINE"
    assert not fenetre.windowIcon().isNull()


# ------------------------------------------------------------------ aide et cours

def test_boutons_d_aide_ouvrent_la_bonne_fiche(fenetre):
    from PySide6.QtWidgets import QToolButton
    from craskine.ui.panneaux.cours import FICHES

    f = fenetre
    f.doc.nouveau(B.EXEMPLES["train_engrenages"]())
    traiter()
    # un engrenage sélectionné : son panneau de propriétés porte aussi des boutons « ? »
    engrenage = next(l for l in f.doc.mecanisme.liaisons.values() if l.type == "engrenage")
    f.doc.selectionner(Ref("liaison", engrenage.id))
    traiter()
    boutons = [b for b in f.findChildren(QToolButton) if b.property("role") == "aide"]
    assert len(boutons) >= 5
    for bouton in boutons:
        assert bouton.toolTip()
        bouton.click()
        traiter(2)
        assert f.cours.fiche in FICHES
        nom = bouton.objectName()[len("aide_"):]
        assert nom.startswith(f.cours.fiche)
        section = nom[len(f.cours.fiche) + 1:]
        if section:
            assert section in f.cours.sections(f.cours.fiche), nom


@pytest.mark.parametrize("langue", ["fr", "en"])
def test_chaque_fiche_de_cours_s_affiche(fenetre, langue):
    from craskine.ui.panneaux.cours import FICHES, fichier_de_fiche

    traducteur.charger(langue)
    for fiche in FICHES:
        assert fichier_de_fiche(fiche, langue) is not None, fiche
        fenetre.ouvrir_cours(fiche)
        traiter(2)
        texte = fenetre.cours.lecteur.toPlainText()
        assert len(texte) > 300 and fenetre.cours.fiche == fiche
    traducteur.charger("fr")


def test_liens_entre_fiches(fenetre):
    from PySide6.QtCore import QUrl

    fenetre.ouvrir_cours("etudes")
    fenetre.cours._sur_lien(QUrl("fiche:engrenages#rapport"))
    assert fenetre.cours.fiche == "engrenages"


# ------------------------------------------------------- courbes par catégorie d'étude

def test_courbes_trois_categories(fenetre):
    """Cinématique, statique et dynamique : chaque catégorie montre ses derniers résultats réels."""
    f = fenetre
    f.doc.nouveau(B.EXEMPLES["bielle_manivelle"]())
    traiter()
    courbes = f.courbes
    # aucune étude encore : chaque catégorie invite à la lancer
    for categorie in ("cinematique", "statique", "dynamique"):
        courbes.choisir_categorie(categorie)
        assert courbes.droite.currentWidget() is courbes.vide and courbes.bouton_lancer.text()
    with f.doc.modification() as m:
        m.etude.duree, m.etude.pas = 0.5, 0.01
    courbes.choisir_categorie("cinematique")
    courbes.bouton_lancer.click()  # « Lancer l'étude cinématique »
    assert f.attendre_calcul()
    traiter(20)
    assert f.doc.resultats.type_etude == "cinematique" and courbes.categorie == "cinematique"
    assert set(f.doc.resultats_par_categorie) == {"cinematique", "dynamique"}  # efforts par le PFD
    courbes.choisir_categorie("statique")
    assert courbes.droite.currentWidget() is courbes.vide
    # statique sur plusieurs positions : en fonction de l'angle du moteur
    with f.doc.modification() as m:
        m.etude.type, m.etude.balayage = "statique", True
    calculer(f)
    assert courbes.categorie == "statique" and not courbes.mode_barres
    assert courbes.etat.abscisse == "moteur/M1/position" and courbes.bandes[0] == "moment"
    assert "cinematique" not in f.doc.resultats_par_categorie  # la modification a effacé les anciens résultats
    # statique dans une seule position : diagramme des réactions
    with f.doc.modification() as m:
        m.etude.balayage = False
    calculer(f)
    assert courbes.mode_barres and courbes.bandes == ["barres"]
    assert courbes.choix_diagramme.count() >= 3
    courbes.choisir_diagramme("XY")
    barres = [i for i in courbes.graphes[0].items if isinstance(i, pg.BarGraphItem)]
    assert len(barres) == 2
    hauteurs = barres[1].opts["height"]
    assert list(hauteurs) == pytest.approx([f.doc.resultats.valeur(f"liaison/{l}/Y", 0) for l in ("L1", "L2", "L3", "L4")])


def test_courbes_reglages_et_exports(fenetre, tmp_path):
    f = fenetre
    f.doc.nouveau(B.EXEMPLES["came_poussoir"]())
    traiter()
    with f.doc.modification() as m:
        m.etude.duree, m.etude.pas = 0.5, 0.005
    calculer(f)
    courbes = f.courbes
    courbes.vider()
    assert courbes.ajouter_courbe("trajectoire:point/S2/P1")  # trajectoire du galet
    assert courbes.ajouter_courbe("point/S2/P1/v")
    assert courbes.bandes == ["trajectoire", "vitesse"]
    trajectoire = courbes.graphes[0]
    assert trajectoire.vb.state["aspectLocked"]  # mêmes échelles en x et en y
    courbe = courbes.courbes()[1]
    courbes.colorer_courbe(courbe, "#123456")
    assert courbes.graphes[1].listDataItems()[0].opts["pen"].color().name() == "#123456"
    courbes.montrer_courbe(courbe, False)
    assert courbes.bandes == ["trajectoire"]
    courbes.montrer_courbe(courbe, True)
    # curseur et repères suivent l'animation
    f.doc.definir_indice(60)
    traiter()
    ligne = courbes._lignes[1]
    assert ligne.value() == pytest.approx(f.doc.resultats.temps[60])
    (point,) = courbes._reperes[1][0].getData()[1]
    assert point == pytest.approx(1000.0 * f.doc.resultats.valeur("point/S2/P1/v", 60))
    # déplacer le curseur déplace l'animation
    ligne.setValue(f.doc.resultats.temps[100])
    traiter()
    assert f.doc.indice == 100
    # exports
    assert courbes.exporter_png(str(tmp_path / "courbes.png"))
    assert not QImage(str(tmp_path / "courbes.png")).isNull()
    lignes = courbes.exporter_csv(str(tmp_path / "courbes.csv"))
    assert lignes == f.doc.resultats.nb_instants
    entetes = (tmp_path / "courbes.csv").read_text(encoding="utf-8-sig").splitlines()[0].split(";")
    assert entetes[0] == "t (s)" and len(entetes) == 1 + 3  # x et y du galet, sa vitesse
    assert courbes.graphiques_excel() and courbes.cles_affichees()
    courbes.courbes_par_defaut()
    assert courbes.courbes() and courbes.bandes


def test_aucune_donnee_inventee_aux_points_morts(fenetre):
    """Une valeur indéfinie laisse un trou dans la courbe ; elle n'est jamais remplacée."""
    from craskine.ui.panneaux.courbes import plage_constante

    assert plage_constante([np.full(10, 6.283185307179586) + np.linspace(0, 1e-14, 10)]) == pytest.approx((5.654866776461628, 6.911503837897545))
    assert plage_constante([np.linspace(-1e-15, 1e-15, 10)]) == (-1.0, 1.0)
    assert plage_constante([np.linspace(0, 1, 10)]) is None
    f = fenetre
    f.doc.nouveau(B.EXEMPLES["bielle_manivelle"]())
    traiter()
    calculer(f)
    resultats = f.doc.resultats
    canal = resultats.canaux["point/S3/P1/x"]
    canal.valeurs[10] = np.nan  # une grandeur indéfinie à un instant
    f.courbes.vider()
    f.courbes.ajouter_courbe("point/S3/P1/x")
    _, y = f.courbes.graphes[0].listDataItems()[0].getData()
    assert np.isnan(y[10]) and np.all(np.isfinite(np.delete(y, 10)))


# ---------------------------------------------------------------------- vue 3D

def test_transformer_en_3d_depuis_la_fenetre(fenetre):
    f, doc = fenetre, fenetre.doc
    page = f.page3d
    assert page.invitation.isVisibleTo(page) and not page.separateur.isVisibleTo(page)
    doc.nouveau(B.EXEMPLES["bielle_manivelle"]())
    calculer(f)
    f.commandes["transformer_3d"].trigger()
    traiter()
    assert f.onglets_centre.currentWidget() is page and page.separateur.isVisible()
    modele = doc.mecanisme.modele3d
    assert modele is not None and page.vue.a_confirmer == len(modele.a_confirmer()) > 0
    assert page.vue.nb_faces_dessinees > 0 or page.vue.grab()  # dessinée
    # saisir une épaisseur : la pièce est confirmée, et l'on peut annuler
    panneau = page.panneau
    panneau.solide = "S1"
    panneau.actualiser()
    saisir(panneau.epaisseur, "7")
    piece = doc.mecanisme.modele3d.pieces["S1"]
    assert piece.epaisseur == pytest.approx(0.007) and piece.confirme
    f.commandes["annuler"].trigger()
    traiter()
    assert not doc.mecanisme.modele3d.pieces["S1"].confirme
    panneau.bouton_confirmer.click()
    traiter()
    assert not doc.mecanisme.modele3d.a_confirmer() and page.vue.a_confirmer == 0
    # l'animation pilote aussi la vue 3D
    doc.definir_indice(100)
    traiter()
    assert page.vue.poses["S1"] == pytest.approx(doc.pose("S1"))
    # retour au schéma 2D
    panneau.bouton_retour.click()
    assert f.onglets_centre.currentIndex() == 0
    assert doc.resultats is not None  # la 3D ne touche pas aux résultats du calcul


def test_transformer_en_3d_sans_mecanisme(fenetre):
    fenetre.transformer_en_3d()
    assert fenetre.doc.mecanisme.modele3d is None
    assert tr("vue3d.rien_a_transformer") in fenetre.journal.textes()[-1]


def test_tracer_une_trajectoire_a_la_souris(fenetre, tmp_path):
    f, doc, vue = fenetre, fenetre.doc, fenetre.vue
    doc.nouveau(B.EXEMPLES["quatre_barres"]())
    traiter()
    vue.ajuster()
    traiter()
    calculer(f)
    resultats = doc.resultats
    f.commandes["outil_trace"].trigger()
    a, c = [doc.position("S2", p) for p in doc.mecanisme.solides["S2"].points]
    cliquer(vue, (a[0] + c[0]) / 2, (a[1] + c[1]) / 2)
    (trace,) = doc.mecanisme.traces.values()
    assert trace.solide == "S2" and doc.resultats is resultats  # ajouter un point suivi ne refait pas le calcul
    assert f"point/S2/{trace.id}/x" in doc.resultats.canaux
    doc.definir_indice(150)
    traiter()
    x, y, v, parcours = f.trajectoires.valeurs(trace.id)
    assert x == pytest.approx(doc.resultats.valeur(f"point/S2/{trace.id}/x", 150))
    assert v == pytest.approx(doc.resultats.valeur(f"point/S2/{trace.id}/v", 150)) and parcours > 0
    assert f.trajectoires.table.rowCount() == 1
    assert f.trajectoires.exporter_csv(str(tmp_path / "t.csv")) == doc.resultats.nb_instants
    # il apparaît aussi dans les courbes, comme les autres points
    f.courbes.choisir_categorie("cinematique")
    assert f.courbes.ajouter_courbe(f"trajectoire:point/S2/{trace.id}")
    f.trajectoires.retirer(trace.id)
    assert not doc.mecanisme.traces


def test_assistant_apercu_garder_annuler(fenetre):
    f, doc = fenetre, fenetre.doc
    doc.nouveau(B.poutre_bi_articulee())
    f.commandes["assistant"].trigger()
    traiter()
    assistant = f.assistant
    assert assistant.constats[0].code == "hyperstatique"
    bouton = assistant.contenu.findChild(QPushButton, "appliquer_correction")
    bouton.click()
    traiter()
    assert assistant.bandeau.isVisible() and assistant.constats[0].code == "coherent"
    assistant.bouton_annuler.click()
    traiter()
    assert [l.type for l in doc.mecanisme.liaisons.values()] == ["pivot", "pivot"]
    assert assistant.constats[0].code == "hyperstatique" and not assistant.bandeau.isVisible()
    assistant.contenu.findChild(QPushButton, "appliquer_correction").click()
    assistant.bouton_garder.click()
    traiter()
    assert not assistant.bandeau.isVisible() and "ponctuelle" in [l.type for l in doc.mecanisme.liaisons.values()]


# ------------------------------------------------------------ rapport PDF

def _texte_pdf(chemin):
    import pypdfium2 as pdfium

    document = pdfium.PdfDocument(str(chemin))
    try:
        pages = [document[i].get_textpage().get_text_range() for i in range(len(document))]
    finally:
        document.close()
    return pages


def _lire_rapport(fenetre, chemin):
    """(pages, texte, texte_du_pdf) : le texte du PDF, ou celui du document qui y a été imprimé.

    Sous Windows sans écran, la plateforme Qt « offscreen » n'a pas accès aux polices du
    système : le PDF y est écrit en contours, sans texte à extraire. Le contenu se vérifie
    alors sur le document mis en page ; avec les vraies polices, l'auto-contrôle de
    CRASKINE.exe vérifie que le texte du PDF se sélectionne.
    """
    import sys

    from PySide6.QtGui import QGuiApplication, QTextDocument
    from craskine.ui.rapport import Rapport

    pages = _texte_pdf(chemin)
    texte = "\n".join(pages)
    if texte.strip() or not (sys.platform == "win32" and QGuiApplication.platformName() == "offscreen"):
        return pages, texte, True
    document = QTextDocument()
    document.setHtml(Rapport(fenetre).html())
    return pages, document.toPlainText(), False


def test_rapport_pdf_complet(fenetre, tmp_path):
    """Le rapport reprend schéma, tables, mobilité, torseurs, courbes, trajectoires et 3D, avec un pied de page numéroté."""
    f, doc = fenetre, fenetre.doc
    m = B.bielle_manivelle()
    m.creer_trace("S2", *m.solides["S2"].position_globale(next(iter(m.solides["S2"].points))), "Milieu")
    doc.nouveau(m)
    f.transformer_en_3d()
    calculer(f)
    chemin = tmp_path / "rapport.pdf"
    assert f.exporter_rapport(str(chemin))
    pages, texte, extrait = _lire_rapport(f, chemin)
    assert len(pages) >= 3
    for cle in ("rapport.titre", "rapport.schema", "rapport.solides", "rapport.liaisons", "rapport.moteurs", "rapport.mobilite",
                "rapport.torseurs", "rapport.courbes", "rapport.trajectoires", "rapport.vue3d"):
        assert tr(cle) in texte, cle
    assert "Manivelle" in texte and "Pivot A" in texte and "Milieu" in texte
    assert tr("rapport.sans_resultat") not in texte
    assert not extrait or all(tr("rapport.page", n=i + 1, total=len(pages)) in page for i, page in enumerate(pages))
    assert not traducteur.cles_manquantes


def test_rapport_sans_calcul_sans_valeur_inventee(fenetre, tmp_path):
    f, doc = fenetre, fenetre.doc
    doc.nouveau(B.quatre_barres())
    chemin = tmp_path / "rapport.pdf"
    assert f.exporter_rapport(str(chemin)[:-4])  # l'extension est ajoutée
    _pages, texte, _extrait = _lire_rapport(f, chemin)
    assert tr("rapport.sans_resultat") in texte and tr("rapport.mobilite") in texte
    assert tr("rapport.torseurs") not in texte and tr("rapport.courbes") not in texte and tr("rapport.vue3d") not in texte


def test_rapport_garde_les_titres_avec_leur_suite(application):
    """Un titre en bas de page dont l'image passe à la page suivante y est envoyé avec elle."""
    from PySide6.QtCore import QSizeF, QUrl
    from PySide6.QtGui import QTextDocument
    from craskine.ui.rapport import _haut_premiere_ligne, garder_titres_avec_la_suite

    image = QImage(900, 400, QImage.Format_RGB32)
    image.fill(0)
    for lignes in range(20, 34):
        document = QTextDocument()
        document.addResource(QTextDocument.ImageResource, QUrl("x://image"), image)
        document.setHtml("".join(f"<p>ligne {i}</p>" for i in range(lignes))
                         + "<h2>Titre</h2><hr><h3>Sous-titre</h3><p><img src='x://image' width='450' height='200'></p>")
        document.setPageSize(QSizeF(500, 700))
        garder_titres_avec_la_suite(document, 700)
        mise_en_page = document.documentLayout()
        blocs = []
        bloc = document.begin()
        while bloc.isValid():
            blocs.append(bloc)
            bloc = bloc.next()
        titre = next(b for b in blocs if b.text() == "Titre")
        image_bloc = blocs[-1]
        page = lambda b: int((_haut_premiere_ligne(mise_en_page, b) + 1.0) // 700)
        assert page(titre) == page(image_bloc), lignes


def test_palette_d_impression_temporaire(application):
    theme.appliquer("sombre")
    try:
        fond_ecran = theme.hex("canevas")
        with pytest.raises(RuntimeError):
            with theme.pour_impression():
                assert not theme.sombre and theme.hex("canevas") != fond_ecran
                raise RuntimeError
        assert theme.sombre and theme.hex("canevas") == fond_ecran
    finally:
        theme.appliquer("clair")


# --------------------------------------------- esquisse et cotations (CRASKINE 1.1)

def test_outils_rectangle_polygone_arc(fenetre):
    f, vue, doc = fenetre, fenetre.vue, fenetre.doc
    doc.nouveau()
    traiter()
    avant = set(doc.mecanisme.solides)
    vue.choisir_outil("rectangle")
    cliquer(vue, 0.0, 0.0)
    cliquer(vue, 0.1, 0.06)
    (rectangle,) = [doc.mecanisme.solides[s] for s in set(doc.mecanisme.solides) - avant]
    coins = sorted(tuple(round(c, 6) for c in rectangle.position_globale(p)) for p in rectangle.points)
    assert coins == [(0.0, 0.0), (0.0, 0.06), (0.1, 0.0), (0.1, 0.06)] and len(rectangle.segments) == 4

    avant = set(doc.mecanisme.solides)
    vue.choisir_outil("polygone")
    QTest.keyClick(vue, Qt.Key_5)
    cliquer(vue, 0.3, 0.0)
    cliquer(vue, 0.35, 0.0)
    (pentagone,) = [doc.mecanisme.solides[s] for s in set(doc.mecanisme.solides) - avant]
    assert len(pentagone.points) == 5 and len(pentagone.segments) == 5
    assert all(math.hypot(x - 0.3, y) == pytest.approx(0.05) for x, y in (pentagone.position_globale(p) for p in pentagone.points))

    avant = set(doc.mecanisme.solides)
    vue.choisir_outil("arc")
    cliquer(vue, 0.0, -0.2)
    cliquer(vue, 0.05, -0.2)
    cliquer(vue, -0.05, -0.2)  # demi-tour, dans le sens trigonométrique
    (arc,) = [doc.mecanisme.solides[s] for s in set(doc.mecanisme.solides) - avant]
    points = list(arc.points.values())
    assert [p.auxiliaire for p in (points[0], points[-1])] == [False, False] and all(p.auxiliaire for p in points[1:-1])
    assert len(points) == 19  # 180° par pas de 10°
    assert all(arc.position_globale(p.id)[1] >= -0.2 - 1e-9 for p in points)  # l'arc passe par le haut
    assert f.vue.image(1.0).width() > 0
    assert f.commandes["outil_rectangle"].shortcut().toString() == "Shift+R"
    assert not traducteur.cles_manquantes


def test_cotation_de_controle_dans_la_fenetre(fenetre):
    f, vue, doc = fenetre, fenetre.vue, fenetre.doc
    doc.nouveau(B.bielle_manivelle())
    traiter()
    m = doc.mecanisme
    piston = next(s for s in m.solides.values() if s.nom == "Piston")
    centre_piston = piston.position_globale(next(iter(piston.points)))
    vue.choisir_outil("cotation")
    cliquer(vue, 0.0, 0.0)  # l'axe de la manivelle
    cliquer(vue, *centre_piston)
    (cote,) = doc.mecanisme.cotations.values()
    assert not m.solides[cote.solide_b].bati and doc.selection == Ref("cotation", cote.id)  # le point mobile, pas le bâti
    assert tr("proprietes.cotation.titre") in [l.text() for l in f.proprietes.findChildren(QLabel)]
    calculer(f)
    textes = [l.text() for l in f.proprietes.findChildren(QLabel)]
    doc.selectionner(None)
    doc.selectionner(Ref("cotation", cote.id))
    traiter()
    textes = [l.text() for l in f.proprietes.findChildren(QLabel)]
    assert tr("proprietes.cotation.course") in textes
    # la ligne de cote se désigne au clic, et se supprime
    vue.choisir_outil("selection")
    a, b, a2, b2 = vue.rendu.geometrie_cotation(vue.ecran, cote)
    milieu = QPointF((a2.x() + b2.x()) / 2, (a2.y() + b2.y()) / 2)
    assert Ref("cotation", cote.id) in vue.objets_sous(milieu)
    f.commandes["supprimer"].trigger()
    assert not doc.mecanisme.cotations
    f.commandes["annuler"].trigger()
    assert list(doc.mecanisme.cotations) == [cote.id]


def test_barre_d_outils_sans_debordement(fenetre):
    """Sur une fenêtre de 1400 × 900, chaque outil de la barre verticale est visible (aucun ne passe dans « » »)."""
    barre = fenetre.barre_outils
    for action in barre.actions():
        if action.isSeparator():
            continue
        bouton = barre.widgetForAction(action)
        assert bouton is not None and bouton.isVisible(), action.text() or action.objectName()
    # les formes : un seul bouton, qui reprend la dernière forme choisie
    formes = fenetre.bouton_formes
    assert [a.objectName() or a.text() for a in formes.menu().actions()] == [fenetre.commandes[f"outil_{n}"].objectName() or fenetre.commandes[f"outil_{n}"].text() for n in ("rectangle", "polygone", "arc")]
    fenetre.vue.choisir_outil("arc")
    traiter()
    assert formes.defaultAction() is fenetre.commandes["outil_arc"] and formes.isChecked()
    QTest.mouseClick(fenetre.bouton_formes, Qt.LeftButton)
    assert fenetre.vue.outil.nom == "arc"
