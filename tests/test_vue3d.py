"""Représentation 3D : dimensions proposées, volumes, scène, fichier, rendu et espace 3D."""

import json
import math

import numpy as np
import pytest

from craskine.fichiers import depuis_json, vers_json
from craskine.geometrie import maillage3d as M
from craskine.modele import bibliotheque as B
from craskine.modele.geometrie3d import FORMES, couches_detaillees, proposer
from craskine.modele.scene3d import construire


def _aire(contour):
    c = np.asarray(contour)
    return 0.5 * float(np.sum(c[:, 0] * np.roll(c[:, 1], -1) - np.roll(c[:, 0], -1) * c[:, 1]))


def _dedans(point, contour):
    """Point dans un polygone (règle pair-impair)."""
    x, y = point
    dedans = False
    n = len(contour)
    for i in range(n):
        (x1, y1), (x2, y2) = contour[i], contour[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            dedans = not dedans
    return dedans


# ------------------------------------------------------------- propositions

def test_dimensions_proposees_a_confirmer():
    m = B.bielle_manivelle()
    modele = proposer(m)
    assert {sid: p.forme for sid, p in modele.pieces.items()} == {"S0": "supports", "S1": "barre", "S2": "barre", "S3": "bloc"}
    assert all(not p.confirme for p in modele.pieces.values()) and all(not a.confirme for a in modele.axes.values())
    assert set(modele.axes) == {"L1", "L2", "L3"}  # les pivots
    assert len(modele.a_confirmer()) == 4 + 3
    # couches : manivelle et bielle articulées → couches différentes ; piston et bielle aussi
    assert modele.pieces["S1"].couche != modele.pieces["S2"].couche
    assert modele.pieces["S3"].couche != modele.pieces["S2"].couche
    # valeurs « de bureau d'études » (1, 2, 2,5 ou 5 × 10ⁿ)
    for p in modele.pieces.values():
        mantisse = p.largeur / 10 ** math.floor(math.log10(p.largeur))
        assert round(mantisse, 6) in (1.0, 2.0, 2.5, 5.0) or p.forme == "bloc"


def test_dimensions_confirmees_conservees_et_elements_disparus_oublies():
    m = B.quatre_barres()
    modele = proposer(m)
    modele.pieces["S1"].epaisseur = 0.012
    modele.pieces["S1"].confirme = True
    modele.axes["L1"].diametre = 0.009
    modele.axes["L1"].confirme = True
    modele.pieces["S99"] = modele.pieces["S2"]  # un solide qui n'existe plus
    nouveau = proposer(m, modele)
    assert nouveau.pieces["S1"].epaisseur == 0.012 and nouveau.pieces["S1"].confirme
    assert nouveau.axes["L1"].diametre == 0.009
    assert "S99" not in nouveau.pieces and not nouveau.pieces["S2"].confirme


def test_couches_des_roues_dentees():
    """Deux roues sur un même arbre : deux couches ; chaque roue menée dans la couche de sa menante."""
    couches = couches_detaillees(B.train_engrenages())
    assert couches["S1#C1"] == couches["S2#C1"]
    assert couches["S2#C2"] == couches["S3#C1"]
    assert couches["S2#C1"] != couches["S2#C2"]
    epi = couches_detaillees(B.train_epicycloidal())
    assert epi["S1#C1"] == epi["S3#C1"] == epi["S0#C1"]  # soleil, satellite et couronne fixe engrènent
    assert epi["S2"] != epi["S3"]  # le porte-satellites porte le satellite par un pivot


@pytest.mark.parametrize("nom", list(B.EXEMPLES))
def test_chaque_exemple_se_transforme_en_3d(nom):
    m = B.EXEMPLES[nom]()
    modele = proposer(m)
    elements = construire(m, modele)
    assert elements and all(e.maillage.nb_faces >= 3 for e in elements)
    assert all(p.forme in FORMES + ("supports",) for p in modele.pieces.values())
    assert {e.solide for e in elements if e.role == "piece"} >= {s.id for s in m.solides_mobiles()}


# ------------------------------------------------------------------- volumes

def test_prisme_ferme_et_normales_exterieures():
    contour = M.stade((0, 0), (0.1, 0), 0.01)
    volume = M.prisme(contour, 0.0, 0.005)
    assert volume.nb_faces == len(contour) + 2
    normales = M.normales(volume)
    assert normales[0] == pytest.approx([0, 0, -1]) and normales[1] == pytest.approx([0, 0, 1])
    centre = volume.sommets.mean(axis=0)
    for face, n in zip(volume.faces[2:], normales[2:]):
        milieu = volume.sommets[face].mean(axis=0)
        assert np.dot(milieu - centre, n) > 0  # chaque côté regarde vers l'extérieur
    # chaque arête est partagée par exactement deux faces : le volume est fermé
    aretes = {}
    for face in volume.faces:
        for i in range(len(face)):
            a, b = int(face[i]), int(face[(i + 1) % len(face)])
            aretes[(min(a, b), max(a, b))] = aretes.get((min(a, b), max(a, b)), 0) + 1
    assert set(aretes.values()) == {2}


def test_plaque_et_enveloppe_convexe():
    points = [(0, 0), (0.1, 0), (0.05, 0.08), (0.05, 0.02)]
    assert len(M.enveloppe_convexe(points)) == 3  # le point intérieur n'est pas sur l'enveloppe
    contour = M.plaque(points, 0.01)
    assert _aire(contour) > 0
    for p in points:
        assert _dedans(p, contour)
    xs = [x for x, _ in contour]
    assert min(xs) == pytest.approx(-0.01, abs=1e-4) and max(xs) == pytest.approx(0.11, abs=1e-4)  # arcs échantillonnés


def test_profil_de_roue_dentee():
    module, dents = 0.002, 20
    profil = M.roue_dentee((0, 0), dents, module)
    rayons = np.hypot(*np.asarray(profil).T)
    assert len(profil) == 4 * dents
    assert rayons.max() == pytest.approx(module * dents / 2 + module)
    assert rayons.min() == pytest.approx(module * dents / 2 - 1.25 * module)


def test_les_dents_sont_en_prise():
    """Au point primitif, une dent de la roue menante et un creux de la menée : pas de chevauchement."""
    from craskine.modele.scene3d import _profil_roue

    for m, (a, b, liaison) in ((B.train_engrenages(), ("S1", "S2", "L4")), (B.train_epicycloidal(), ("S1", "S3", None))):
        liaison = next(l for l in m.liaisons.values() if l.type == "engrenage" and {l.solide_a, l.solide_b} == {a, b})
        contact = m.contact(liaison).point
        profils = {}
        for sid in (liaison.solide_a, liaison.solide_b):
            solide = m.solides[sid]
            cercle = next(iter(solide.cercles)) if sid != "S2" or len(solide.cercles) == 1 else "C1"
            profil, _ = _profil_roue(m, sid, cercle)
            profils[sid] = [solide.pose.vers_global(x, y) for x, y in profil]
        assert _dedans(contact, profils[liaison.solide_a])
        assert not _dedans(contact, profils[liaison.solide_b])


def test_scene_axes_traversant_les_deux_pieces():
    m = B.bielle_manivelle()
    modele = proposer(m)
    elements = construire(m, modele)
    axe = next(e for e in elements if e.role == "axe" and e.objet == "L2")  # manivelle-bielle
    z = axe.maillage.sommets[:, 2]
    for sid in ("S1", "S2"):
        z0 = modele.z_couche(modele.pieces[sid].couche)
        assert z.min() <= z0 and z.max() >= z0 + modele.pieces[sid].epaisseur
    assert sum(e.role == "rail" for e in elements) == 2  # deux rails de part et d'autre du piston
    assert any(e.role == "socle" for e in elements)
    cremaillere = construire(B.pignon_cremaillere(), proposer(B.pignon_cremaillere()))
    assert max(len(f) for e in cremaillere if e.solide == "S2" and e.role == "piece" for f in e.maillage.faces) > 20  # des dents


# -------------------------------------------------------------------- fichier

def test_representation_3d_enregistree():
    m = B.train_engrenages()
    m.modele3d = proposer(m)
    m.modele3d.pieces["S1"].epaisseur = 0.007
    m.modele3d.pieces["S1"].confirme = True
    texte = vers_json(m, horodatage="h")
    assert json.loads(texte)["version"] == 3
    relu = depuis_json(texte)
    assert relu.mecanisme == m and not relu.rapport.diagnostics


def test_representation_3d_abimee_ignoree_sans_perdre_le_projet():
    m = B.bielle_manivelle()
    m.modele3d = proposer(m)
    document = json.loads(vers_json(m, horodatage="h"))
    document["representation_3d"]["solides"][1]["epaisseur"] = -3
    document["representation_3d"]["solides"].append({"solide": "S42", "forme": "barre"})
    document["representation_3d"]["liaisons"][0]["diametre"] = "n'importe quoi"
    relu = depuis_json(json.dumps(document))
    assert len(relu.mecanisme.solides) == 4 and relu.mecanisme.modele3d is not None
    assert "S1" not in relu.mecanisme.modele3d.pieces and "L1" not in relu.mecanisme.modele3d.axes
    assert relu.rapport.codes().count("modele_3d_element_ignore") == 3
    document["representation_3d"] = "pas un dictionnaire"
    assert depuis_json(json.dumps(document)).mecanisme.modele3d is None


# ---------------------------------------------------------------------- rendu

@pytest.fixture(scope="module")
def application():
    from craskine.application import creer_application

    return creer_application([])


def _vue(m, application):
    from craskine.ui.vue3d import Vue3D

    modele = m.modele3d or proposer(m)
    vue = Vue3D()
    vue.resize(640, 420)
    vue.pas_couche = modele.epaisseur_max() + modele.jeu
    vue.definir_poses({sid: (s.pose.x, s.pose.y, s.pose.angle) for sid, s in m.solides.items()})
    vue.definir_scene(construire(m, modele), ajuster=True)
    return vue


def test_rendu_et_selection_par_clic(application):
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QColor, QImage, QPainter

    m = B.bielle_manivelle()
    vue = _vue(m, application)
    vue.vue("face")
    image = QImage(640, 420, QImage.Format_ARGB32)
    image.fill(QColor("black"))
    p = QPainter(image)
    vue.dessiner(p, 640, 420)
    p.end()
    assert vue.nb_faces_dessinees > 20
    # en vue de face, le milieu de la bielle est sous le pointeur : un clic la désigne
    milieu = np.mean([m.solides["S2"].pose.vers_global(q.x, q.y) for q in m.solides["S2"].points.values()], axis=0)
    modele = proposer(m)
    z = modele.z_couche(modele.pieces["S2"].couche) + modele.pieces["S2"].epaisseur / 2
    ecran = vue.camera.projeter(vue.camera.vers_vue(np.array([[milieu[0], milieu[1], z]])), 640, 420)[0]
    assert vue.objet_sous(QPointF(*ecran)) == "S2"


def test_vue_eclatee_et_isolement(application):
    m = B.bielle_manivelle()
    vue = _vue(m, application)
    bas, haut = vue.boite()
    vue.eclate = 1.0
    bas2, haut2 = vue.boite()
    assert haut2[2] - bas2[2] > haut[2] - bas[2]
    vue.isoler = "S1"
    assert {c.element.solide for c in vue._visibles()} == {"S1"}


def test_vues_predefinies(application):
    from craskine.ui.vue3d.vue import VUES

    vue = _vue(B.quatre_barres(), application)
    for nom in VUES:
        vue.vue(nom)
        assert (vue.camera.lacet, vue.camera.tangage) == VUES[nom]
        assert vue.camera.distance > 0
