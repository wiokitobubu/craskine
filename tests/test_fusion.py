"""Fusion CRASKINE 1.1 + Sikax : ouverture des projets de l'application web, identité, démarrage.

Les fichiers de ``tests/donnees/craskine_1_1`` ont été produits par CRASKINE 1.1
lui-même (ses quatre exemples, enregistrés tels quels).
"""

import base64
import json
import math
from pathlib import Path

import numpy as np
import pytest

from craskine.calcul import analyser_topologie, lancer_etude
from craskine.fichiers import ErreurLecture, charger, depuis_json, vers_json
from craskine.fichiers.import_web import est_projet_web
from craskine.modele import Mecanisme, bibliotheque as B

DONNEES = Path(__file__).resolve().parent / "donnees" / "craskine_1_1"


def lire(nom):
    return charger(str(DONNEES / nom))


def test_les_quatre_exemples_de_craskine_1_1_s_ouvrent():
    attendus = {
        "bielle_manivelle_coulisseau.craskine": (["Manivelle", "Bielle", "Coulisseau"], ["pivot", "pivot", "pivot", "glissiere"], 1),
        "bielle_manivelle_guidee.craskine": (["Manivelle", "Bielle"], ["pivot", "pivot", "ponctuelle"], 1),
        "quatre_barres.craskine": (["Manivelle", "Bielle", "Balancier"], ["pivot"] * 4, 1),
        "pendule_double.craskine": (["Barre 1", "Barre 2"], ["pivot", "pivot"], 2),
    }
    for nom, (solides, liaisons, moteurs) in attendus.items():
        resultat = lire(nom)
        m = resultat.mecanisme
        assert [s.nom for s in m.solides_mobiles()] == solides, nom
        assert [l.type for l in m.liaisons.values()] == liaisons, nom
        assert len(m.moteurs) == moteurs, nom
        assert "projet_craskine_1" in resultat.rapport.codes()
        assert not resultat.rapport.erreurs


def test_bielle_manivelle_importee_exacte():
    """Le coulisseau suit exactement la loi de la bielle-manivelle de CRASKINE 1.1 (ω = 100 rad/s, F = −500 N)."""
    m = lire("bielle_manivelle_coulisseau.craskine").mecanisme
    assert analyser_topologie(m).mobilite == 1
    (force,) = [a for a in m.actions.values() if a.type == "force"]
    assert (force.fx, force.fy) == (-500.0, 0.0)
    (moteur,) = m.moteurs.values()
    assert moteur.loi.parametres["vitesse"] == 100.0
    res = lancer_etude(m)
    assert res.complet
    articulation = next(l for l in m.liaisons.values() if l.type == "pivot" and {l.solide_a, l.solide_b} == {"S2", "S3"})
    theta = res.valeurs("solide/S1/angle") + math.atan2(0.0433, 0.025)
    r, l = math.hypot(0.025, 0.0433), math.hypot(0.1686 - 0.025, 0.0433)
    attendu = r * np.cos(theta) + np.sqrt(l * l - (r * np.sin(theta)) ** 2)
    assert res.valeurs(f"point/S3/{articulation.point_b}/x") == pytest.approx(attendu, abs=1e-9)


def test_quatre_barres_non_grashof_s_arrete_a_sa_limite():
    """Le quatre barres de CRASKINE 1.1 ne fait pas un tour complet (0,03 + 0,08 > 0,051 + 0,054) : arrêt expliqué."""
    m = lire("quatre_barres.craskine").mecanisme
    res = lancer_etude(m)
    assert not res.complet and "mouvement_impossible" in [x.code for x in res.messages]


def test_projet_importe_reenregistre_au_format_craskine_2():
    m = lire("bielle_manivelle_guidee.craskine").mecanisme
    texte = vers_json(m, horodatage="h")
    donnees = json.loads(texte)
    assert donnees["format"] == "craskine" and not est_projet_web(donnees)
    relu = depuis_json(texte)
    assert relu.mecanisme == m and not relu.rapport.diagnostics


def _png():
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice
    from PySide6.QtGui import QColor, QImage

    image = QImage(40, 20, QImage.Format_RGB32)
    image.fill(QColor("white"))
    octets = QByteArray()
    tampon = QBuffer(octets)
    tampon.open(QIODevice.WriteOnly)
    image.save(tampon, "PNG")
    return bytes(octets)


def test_fond_et_mode_statique_de_craskine_1_1():
    donnees = json.loads((DONNEES / "bielle_manivelle_guidee.craskine").read_text())
    donnees["BG"] = {"img": "data:image/png;base64," + base64.b64encode(_png()).decode(), "w": 0.4, "x": -0.1, "y": 0.2, "o": 0.6}
    donnees["mode"], donnees["gv"] = "stat", 0
    resultat = depuis_json(json.dumps(donnees))
    m = resultat.mecanisme
    assert m.fond is not None and (m.fond.largeur_px, m.fond.hauteur_px) == (40, 20)
    assert m.fond.largeur == pytest.approx(0.4) and m.fond.opacite == pytest.approx(0.6)
    # CRASKINE 1.1 donnait le coin supérieur gauche : il est conservé
    assert m.fond.vers_modele(0, 0) == pytest.approx((-0.1, 0.2))
    assert m.etude.inertie is False and m.etude.pesanteur is False
    assert "mode_statique_web" in resultat.rapport.codes()


def test_ancien_format_solve_et_formes_diverses():
    """Un ``.solve`` (modèle seul) avec rectangle, polygone, arc, cercle, point, contact linéaire et couple."""
    modele = {
        "bodies": [
            {"id": 1, "name": "Bâti", "ground": True, "shapes": [{"t": "line", "a": [-0.1, 0], "b": [0.3, 0]}]},
            {"id": 2, "name": "Plaque", "m": 1, "J": 0.01, "g": [0.05, 0.05], "color": "#ff9f43",
             "shapes": [{"t": "rect", "a": [0, 0], "b": [0.1, 0.1]}, {"t": "circle", "c": [0.05, 0.05], "r": 0.02},
                        {"t": "arc", "c": [0.05, 0.05], "r": 0.04, "a0": 0, "a1": math.pi}, {"t": "point", "p": [0.08, 0.02]},
                        {"t": "poly", "pts": [[0.0, 0.1], [0.05, 0.15], [0.1, 0.1]]}, {"t": "spline"}]},
        ],
        "joints": [{"id": 1, "type": "cl", "a": 1, "b": 2, "p": [0, 0], "ang": 0}, {"id": 2, "type": "cardan", "a": 1, "b": 2, "p": [0, 0]}],
        "forces": [{"id": 1, "body": 2, "p": [0.1, 0.1], "fx": 0, "fy": 0, "c": 2.5}],
    }
    resultat = depuis_json(json.dumps(modele))
    m = resultat.mecanisme
    plaque = m.solides["S1"]
    assert plaque.couleur == "#FF9F43" and plaque.inertie.masse == 1 and plaque.inertie.jz == 0.01
    assert plaque.pose.vers_global(plaque.inertie.gx, plaque.inertie.gy) == pytest.approx((0.05, 0.05))  # G de CRASKINE 1.1
    assert len(plaque.cercles) == 1
    (liaison,) = m.liaisons.values()
    assert liaison.type == "glissiere" and liaison.modele_spatial == "appui_plan_y"
    (couple,) = m.actions.values()
    assert couple.type == "couple" and couple.mz == 2.5
    codes = resultat.rapport.codes()
    for code in ("arc_en_polyligne", "forme_ignoree", "liaison_ignoree", "contact_lineaire_en_glissiere"):
        assert code in codes, code


def test_projet_web_sans_solide_refuse():
    with pytest.raises(ErreurLecture):
        depuis_json(json.dumps({"v": 1, "M": {"bodies": [], "joints": []}}))


def test_exemple_de_craskine_1_1_repris_dans_la_bibliotheque():
    m = B.bielle_manivelle_guidee()
    bilan = analyser_topologie(m)
    assert (bilan.mobilite, bilan.hyperstatisme) == (1, 0)
    res = lancer_etude(m)
    assert res.complet and res.nb_instants == 361


def test_auto_test_du_demarrage():
    from craskine.application import auto_test_solveur

    auto_test_solveur()  # ne lève rien : le solveur retrouve la position exacte du piston


# ------------------------------------------------------------------ points suivis

def test_point_suivi_cinematique_exacte():
    """Un point suivi sur une articulation reproduit exactement les grandeurs de ce point."""
    from craskine.calcul.traces import completer_traces

    m = B.bielle_manivelle()
    bielle = m.solides["S2"]
    a, c = [bielle.pose.vers_global(p.x, p.y) for p in bielle.points.values()]
    sur_c = m.creer_trace("S2", *c)
    milieu = m.creer_trace("S2", (a[0] + c[0]) / 2, (a[1] + c[1]) / 2, "Milieu")
    res = lancer_etude(m)
    completer_traces(res, m)
    pc = list(bielle.points)[1]
    for g in ("x", "y", "vx", "vy", "v", "ax", "ay", "a"):
        assert res.valeurs(f"point/S2/{sur_c.id}/{g}") == pytest.approx(res.valeurs(f"point/S2/{pc}/{g}"), abs=1e-12)
    pa = list(bielle.points)[0]
    for g in ("x", "vx", "ax"):
        attendu = (res.valeurs(f"point/S2/{pa}/{g}") + res.valeurs(f"point/S2/{pc}/{g}")) / 2
        assert res.valeurs(f"point/S2/{milieu.id}/{g}") == pytest.approx(attendu, abs=1e-12)
    assert res.canaux[f"point/S2/{milieu.id}/x"].objet == "Milieu (Bielle)"
    assert completer_traces(res, m) == 0  # rien à refaire


def test_points_suivis_enregistres_et_nettoyes():
    m = B.quatre_barres()
    trace = m.creer_trace("S2", 0.05, 0.05)
    with pytest.raises(ValueError):
        m.creer_trace("S0", 0.0, 0.0)  # le bâti ne bouge pas
    relu = depuis_json(vers_json(m, horodatage="h"))
    assert relu.mecanisme.traces == m.traces and not relu.rapport.diagnostics
    document = json.loads(vers_json(m, horodatage="h"))
    document["points_suivis"].append({"id": "T9", "solide": "S99", "x": 0, "y": 0})
    document["points_suivis"].append({"id": "T8", "solide": "S1", "x": "abc", "y": 0})
    relu = depuis_json(json.dumps(document))
    assert list(relu.mecanisme.traces) == [trace.id] and relu.rapport.codes().count("point_suivi_ignore") == 2
    m.supprimer_solide("S2")
    assert not m.traces


# ----------------------------------------------------------- assistant de correction

def _codes(m):
    from craskine.calcul.assistant import diagnostiquer

    return [(c.code, [x.code for x in c.corrections]) for c in diagnostiquer(m)]


def test_assistant_modele_coherent():
    assert _codes(B.bielle_manivelle()) == [("coherent", [])]


def test_assistant_moteur_manquant_puis_en_trop():
    from craskine.calcul.assistant import diagnostiquer

    m = B.bielle_manivelle()
    m.supprimer_moteur("M1")
    (constat,) = diagnostiquer(m)
    assert constat.code == "libre" and constat.corrections
    for correction in constat.corrections:  # chaque correction proposée règle vraiment le problème
        copie = m.copie()
        correction.appliquer(copie)
        assert [c.code for c in diagnostiquer(copie)] == ["coherent"]
    m = B.bielle_manivelle()
    m.creer_moteur("L2")
    (constat,) = diagnostiquer(m)
    assert constat.code == "surpilote" and constat.corrections


def test_assistant_hyperstatisme_et_solide_isole():
    from craskine.calcul.assistant import diagnostiquer

    (constat,) = diagnostiquer(B.poutre_bi_articulee())
    assert constat.code == "hyperstatique" and constat.parametres == {"h": 1}
    assert {c.code for c in constat.corrections} == {"remplacer_liaison"}
    m = B.bielle_manivelle()
    m.creer_barre([(0.4, 0.1), (0.5, 0.1)])
    (constat,) = diagnostiquer(m)
    assert constat.code == "non_relie" and constat.corrections
    constat.corrections[0].appliquer(m)
    assert [c.code for c in diagnostiquer(m)] != ["non_relie"]


def test_assistant_plage_du_moteur():
    """Le quatre barres non Grashof de CRASKINE 1.1 : le moteur ne peut aller que de −200° à 80°."""
    from craskine.calcul.assistant import diagnostiquer

    m = lire("quatre_barres.craskine").mecanisme
    (constat,) = diagnostiquer(m)
    assert constat.code == "plage_moteur" and (constat.parametres["bas"], constat.parametres["haut"]) == ("-200", "80")
    constat.corrections[0].appliquer(m)
    assert lancer_etude(m).complet  # l'étude limitée à la plage atteignable va jusqu'au bout


# ------------------------------------------------------------- import d'un PDF

@pytest.fixture(scope="module")
def application():
    from craskine.application import creer_application

    return creer_application([])


def _pdf_de_test(chemin):
    """Un PDF d'une page A4 paysage : fond blanc, un trait noir épais en diagonale."""
    from PySide6.QtCore import QMarginsF, QPointF
    from PySide6.QtGui import QColor, QPageLayout, QPageSize, QPainter, QPdfWriter, QPen

    ecrivain = QPdfWriter(str(chemin))
    ecrivain.setPageLayout(QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Landscape, QMarginsF(0, 0, 0, 0)))
    ecrivain.setResolution(72)
    p = QPainter(ecrivain)
    p.setPen(QPen(QColor(0, 0, 0), 12))
    p.drawLine(QPointF(0, 0), QPointF(842, 595))
    p.end()


def test_pdf_rendu_en_image(tmp_path, application):
    from craskine.fichiers.pdf import nombre_de_pages, rendre_page

    chemin = tmp_path / "schema.pdf"
    _pdf_de_test(chemin)
    assert nombre_de_pages(str(chemin)) == 1
    image = rendre_page(str(chemin), cote=1000)
    assert image.shape[1] == 1000 and image.shape[0] in (706, 707)  # A4 paysage
    assert image[5, 990].min() > 240  # coin haut-droit : blanc
    assert image[image.shape[0] // 2, 500].max() < 60  # milieu de la diagonale : noir
    with pytest.raises(ValueError):
        rendre_page(str(chemin), page=3)
    faux = tmp_path / "faux.pdf"
    faux.write_bytes(b"pas un pdf")
    with pytest.raises(ValueError):
        rendre_page(str(faux))


# ------------------------------------------------ esquisse et cotations de contrôle

def test_contour_ferme_et_points_de_construction():
    m = Mecanisme()
    carre = m.creer_barre([(0, 0), (0.1, 0), (0.1, 0.1), (0, 0.1)], ferme=True)
    assert len(carre.points) == 4 and len(carre.segments) == 4
    arc = m.creer_barre([(0.2, 0), (0.21, 0.01), (0.22, 0.02), (0.23, 0.0)], auxiliaires=(1, 2))
    noms = [p.nom for p in arc.points.values()]
    assert [p.auxiliaire for p in arc.points.values()] == [False, True, True, False]
    assert noms[1:3] == [f"{noms[0]}·1", f"{noms[0]}·2"]  # nommés d'après le point qui précède
    assert noms[3] == chr(ord(noms[0]) + 1)  # les points de construction ne consomment pas de lettre
    relu = depuis_json(vers_json(m, horodatage="h")).mecanisme
    assert relu == m and [p.auxiliaire for p in relu.solides[arc.id].points.values()] == [False, True, True, False]


def test_cotation_de_controle_mesure_la_course_du_piston():
    """Entre l'axe de la manivelle et l'axe du piston : de L − r à L + r au cours d'un tour."""
    from craskine.modele.cotations import longueurs, plage

    m = B.bielle_manivelle()
    piston = next(s for s in m.solides.values() if s.nom == "Piston")
    pivot_bielle_piston = next(l for l in m.liaisons.values() if l.type == "pivot" and piston.id in (l.solide_a, l.solide_b))
    point_piston = pivot_bielle_piston.point_a if pivot_bielle_piston.solide_a == piston.id else pivot_bielle_piston.point_b
    cote = m.creer_cotation(("S0", 0.0, 0.0), (piston.id, *piston.position_globale(point_piston)))
    assert cote.nom == "Cote 1" and cote.solide_b == piston.id
    m.etude.type = "cinematique"
    resultats = lancer_etude(m)
    r = math.hypot(*m.solides["S1"].position_globale(next(p for p in m.solides["S1"].points if p != "P1")))
    bas, haut = plage(resultats, m, cote)
    course = haut - bas
    assert course == pytest.approx(2 * r, rel=1e-6)  # la course d'un bielle-manivelle centré vaut 2r
    assert longueurs(resultats, m, cote).size == resultats.nb_instants
    # la cote est enregistrée avec le projet ; un solide supprimé emporte ses cotes
    relu = depuis_json(vers_json(m, horodatage="h"))
    assert relu.mecanisme.cotations == m.cotations and not relu.rapport.diagnostics
    m.supprimer_solide(piston.id)
    assert not m.cotations


def test_cotation_abimee_ignoree_sans_perdre_le_projet():
    m = B.quatre_barres()
    m.creer_cotation(("S0", 0, 0), ("S1", 0.01, 0.02))
    document = json.loads(vers_json(m, horodatage="h"))
    document["cotations"].append({"id": "D9", "a": {"solide": "S42", "x": 0, "y": 0}, "b": {"solide": "S1", "x": 0, "y": 0}})
    document["cotations"].append({"id": "D1", "a": {"solide": "S1", "x": 0, "y": 0}, "b": {"solide": "S1", "x": 1, "y": 0}})  # id en double
    relu = depuis_json(json.dumps(document))
    assert list(relu.mecanisme.cotations) == ["D1"]
    assert relu.rapport.codes().count("cotation_ignoree") == 2


def test_projet_craskine_1_avec_arc_et_cotation():
    modele = {
        "bodies": [
            {"id": 1, "name": "Bâti", "ground": True, "shapes": [{"t": "line", "a": [-0.1, 0], "b": [0.3, 0]}]},
            {"id": 2, "name": "Came", "m": 1, "J": 0.01, "g": [0, 0],
             "shapes": [{"t": "arc", "c": [0, 0], "r": 0.04, "a0": 0, "a1": math.pi}]},
        ],
        "joints": [{"id": 1, "type": "rev", "a": 1, "b": 2, "p": [0, 0]}],
        "dims": [{"id": 1, "a": [0, 0], "b": [0.3, 0]}, {"id": 2, "a": [0, 0], "b": [0, 0]}],
    }
    resultat = depuis_json(json.dumps(modele))
    m = resultat.mecanisme
    came = next(s for s in m.solides.values() if s.nom == "Came")
    visibles = [p for p in came.points.values() if not p.auxiliaire]
    assert len(visibles) == 3 and len(came.points) > 5  # les extrémités de l'arc et le pivot ; le reste : construction
    (cote,) = m.cotations.values()
    assert (cote.solide_a, cote.solide_b) == ("S0", "S0") and math.hypot(cote.xb - cote.xa, cote.yb - cote.ya) == pytest.approx(0.3)
    assert "cotation_ignoree" in resultat.rapport.codes()
