"""Rapport d'analyse en PDF.

Repris de CRASKINE 1.1 (« Rapport PDF ») et complété : schéma, solides,
liaisons, moteurs, actions, mobilité et hyperstatisme, torseurs des actions de
liaison, courbes, trajectoires, représentation 3D et diagnostic de
l'assistant. Tout vient du modèle et des résultats du calcul ; une section
sans données n'est pas écrite (aucune valeur n'est inventée).

Le rapport est imprimé en couleurs claires quel que soit le thème de l'écran ;
les images sont rendues à haute résolution pour rester nettes à l'impression.
"""

from __future__ import annotations

import html
import math
from datetime import datetime
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from PySide6.QtCore import QMarginsF, QPointF, QRectF, QSizeF, Qt, QUrl
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QImage,
    QPageLayout,
    QPageSize,
    QPainter,
    QPainterPath,
    QPdfWriter,
    QPen,
    QTextCursor,
    QTextDocument,
    QTextFormat,
)

from .. import __version__
from ..calcul import analyser_topologie
from ..calcul.assistant import diagnostiquer
from ..i18n import tr
from ..modele.lois import LOIS, dimension_du_role
from . import marque
from .panneaux.courbes import echelle_robuste, plage_constante
from .panneaux.validation import detail_du_calcul
from .theme import theme

POLICES_IMPRESSION = ("Segoe UI", "Arial", "Helvetica Neue", "Helvetica", "Liberation Sans", "DejaVu Sans")
"""Polices du rapport : des polices statiques que le PDF peut embarquer. Les polices variables de
l'interface (Bahnschrift, Segoe UI Variable sous Windows) seraient écrites en contours : le texte
du rapport ne pourrait plus être sélectionné, cherché ni copié."""

LARGEUR_PAGE = 620
"""Largeur utile d'une page A4 (marges de 2 cm) en pixels « 96 dpi » de QTextDocument."""

ENCRE = "#1d252e"
MARINE = "#0b1f3a"
BLEU = "#2563b8"
GRIS = "#5f6b79"
BORDURE = "#c7cfd9"
ENTETE_TABLE = "#e8edf3"


# ============================================================ graphiques
def _pas(etendue: float, cible: int = 5) -> float:
    """Pas de graduation « 1, 2, 2,5, 5 × 10ⁿ » pour environ ``cible`` intervalles."""
    if not math.isfinite(etendue) or etendue <= 0:
        return 1.0
    brut = etendue / cible
    puissance = 10 ** math.floor(math.log10(brut))
    for facteur in (1.0, 2.0, 2.5, 5.0, 10.0):
        if facteur * puissance >= brut * 0.999:
            return facteur * puissance
    return 10.0 * puissance


def _graduations(bas: float, haut: float, cible: int = 5) -> List[float]:
    pas = _pas(haut - bas, cible)
    debut = math.ceil(bas / pas - 1e-9) * pas
    sortie, v = [], debut
    while v <= haut + pas * 1e-9 and len(sortie) < 40:
        sortie.append(0.0 if abs(v) < pas * 1e-9 else v)
        v += pas
    return sortie


def _texte_nombre(v: float, pas: float) -> str:
    decimales = max(0, -int(math.floor(math.log10(pas))) + (1 if round(pas / 10 ** math.floor(math.log10(pas)), 6) == 2.5 else 0)) if pas > 0 else 0
    texte = f"{v:.{min(decimales, 6)}f}" if abs(v) < 1e6 else f"{v:.3g}"
    return texte.replace("-", "−")


def _plage(valeurs: Sequence[np.ndarray]) -> Optional[Tuple[float, float]]:
    finies = [v[np.isfinite(v)] for v in valeurs]
    finies = [v for v in finies if v.size]
    if not finies:
        return None
    return float(min(v.min() for v in finies)), float(max(v.max() for v in finies))


def dessiner_graphique(
    series: Sequence[Tuple[str, str, np.ndarray, np.ndarray]],
    titre_x: str,
    titre_y: str,
    largeur: int = 1800,
    hauteur: int = 720,
    egal: bool = False,
    temps: bool = False,
    zones: Sequence[Tuple[float, float]] = (),
    instant: Optional[float] = None,
) -> QImage:
    """Graphique imprimable (fond blanc) : courbes, axes gradués, légende ; ``egal`` garde x et y à la même échelle."""
    k = largeur / 900.0  # tailles exprimées pour une image de 900 px de large
    image = QImage(largeur, hauteur, QImage.Format_ARGB32)
    image.fill(QColor("white"))
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    police = marque.police(13 * k, familles=POLICES_IMPRESSION)
    p.setFont(police)
    mesure = QFontMetricsF(police)

    xs = [np.asarray(s[2], dtype=float) for s in series]
    ys = [np.asarray(s[3], dtype=float) for s in series]
    plage_x = _plage(xs) or (0.0, 1.0)
    constante = plage_constante(ys) if not egal else None
    robuste = echelle_robuste(ys) if temps and constante is None and not egal else None
    plage_y = constante or (robuste[:2] if robuste else None) or _plage(ys) or (0.0, 1.0)
    (x0, x1), (y0, y1) = plage_x, plage_y
    if x1 - x0 <= 1e-15:
        x0, x1 = x0 - 0.5, x1 + 0.5
    if y1 - y0 <= 1e-15 * max(1.0, abs(y0)):
        y0, y1 = y0 - max(0.5, abs(y0) * 0.1), y1 + max(0.5, abs(y1) * 0.1)
    if constante is None:
        marge = 0.06 * (y1 - y0)
        y0, y1 = y0 - marge, y1 + marge

    gauche, droite, haut, bas = 78 * k, 18 * k, 34 * k, 52 * k
    cadre = QRectF(gauche, haut, largeur - gauche - droite, hauteur - haut - bas)
    if egal:  # même échelle sur x et y : on élargit la plage la plus courte
        echelle = max((x1 - x0) / cadre.width(), (y1 - y0) / cadre.height())
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        x0, x1 = cx - echelle * cadre.width() / 2, cx + echelle * cadre.width() / 2
        y0, y1 = cy - echelle * cadre.height() / 2, cy + echelle * cadre.height() / 2

    def ecran(x: np.ndarray, y: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        return (cadre.left() + (x - x0) / (x1 - x0) * cadre.width(),
                cadre.bottom() - (y - y0) / (y1 - y0) * cadre.height())

    # zones de point mort, grille et graduations
    for debut, fin in zones:
        a, _ = ecran(np.array([max(debut, x0)]), np.array([0.0]))
        b, _ = ecran(np.array([min(max(fin, debut + (x1 - x0) * 2e-3), x1)]), np.array([0.0]))
        p.fillRect(QRectF(float(a[0]), cadre.top(), max(1.0, float(b[0] - a[0])), cadre.height()), QColor(245, 158, 11, 40))
    grille = QPen(QColor("#e3e8ee"), 1.0 * k)
    p.setPen(QColor(GRIS))
    for gx in _graduations(x0, x1, 8):
        X, _ = ecran(np.array([gx]), np.array([0.0]))
        p.setPen(grille)
        p.drawLine(QPointF(X[0], cadre.top()), QPointF(X[0], cadre.bottom()))
        p.setPen(QColor(GRIS))
        texte = _texte_nombre(gx, _pas(x1 - x0, 8))
        p.drawText(QPointF(X[0] - mesure.horizontalAdvance(texte) / 2, cadre.bottom() + 18 * k), texte)
    for gy in _graduations(y0, y1, 5):
        _, Y = ecran(np.array([0.0]), np.array([gy]))
        p.setPen(grille)
        p.drawLine(QPointF(cadre.left(), Y[0]), QPointF(cadre.right(), Y[0]))
        p.setPen(QColor(GRIS))
        texte = _texte_nombre(gy, _pas(y1 - y0, 5))
        p.drawText(QPointF(cadre.left() - 8 * k - mesure.horizontalAdvance(texte), Y[0] + 4.5 * k), texte)
    if y0 < 0 < y1:
        _, Y = ecran(np.array([0.0]), np.array([0.0]))
        p.setPen(QPen(QColor("#9aa5b1"), 1.2 * k))
        p.drawLine(QPointF(cadre.left(), Y[0]), QPointF(cadre.right(), Y[0]))
    p.setPen(QPen(QColor("#9aa5b1"), 1.2 * k))
    p.setBrush(Qt.NoBrush)
    p.drawRect(cadre)

    # titres des axes
    p.setPen(QColor(ENCRE))
    p.drawText(QRectF(cadre.left(), hauteur - 26 * k, cadre.width(), 22 * k), Qt.AlignCenter, titre_x)
    p.save()
    p.translate(18 * k, cadre.center().y())
    p.rotate(-90)
    p.drawText(QRectF(-cadre.height() / 2, -12 * k, cadre.height(), 22 * k), Qt.AlignCenter, titre_y)
    p.restore()

    # courbes (coupées aux valeurs non définies), instant affiché
    p.save()
    p.setClipRect(cadre.adjusted(-1, -1, 1, 1))
    for (_nom, couleur, _x, _y), x, y in zip(series, xs, ys):
        X, Y = ecran(x, y)
        chemin = QPainterPath()
        ouvert = False
        for a, b, fini in zip(X, Y, np.isfinite(X) & np.isfinite(Y)):
            if not fini:
                ouvert = False
                continue
            if ouvert:
                chemin.lineTo(a, b)
            else:
                chemin.moveTo(a, b)
                ouvert = True
        p.setPen(QPen(QColor(couleur), 2.2 * k, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(chemin)
        if x.size == 1 and np.isfinite(X[0]) and np.isfinite(Y[0]):
            p.setBrush(QColor(couleur))
            p.drawEllipse(QPointF(X[0], Y[0]), 4.5 * k, 4.5 * k)
            p.setBrush(Qt.NoBrush)
    if instant is not None and temps and x0 <= instant <= x1:
        X, _ = ecran(np.array([instant]), np.array([0.0]))
        p.setPen(QPen(QColor(BLEU), 1.3 * k, Qt.DashLine))
        p.drawLine(QPointF(X[0], cadre.top()), QPointF(X[0], cadre.bottom()))
    p.restore()

    # légende
    lignes = [(nom, couleur) for nom, couleur, _x, _y in series]
    if lignes:
        largeur_legende = min(cadre.width() * 0.6, max(mesure.horizontalAdvance(n) for n, _ in lignes) + 40 * k)
        boite = QRectF(cadre.right() - largeur_legende - 8 * k, cadre.top() + 8 * k, largeur_legende, (len(lignes) * 19 + 8) * k)
        p.setPen(QPen(QColor(BORDURE), 1.0 * k))
        p.setBrush(QColor(255, 255, 255, 230))
        p.drawRoundedRect(boite, 5 * k, 5 * k)
        for i, (nom, couleur) in enumerate(lignes):
            y = boite.top() + (14 + 19 * i) * k
            p.setPen(QPen(QColor(couleur), 3 * k, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(boite.left() + 8 * k, y - 4 * k), QPointF(boite.left() + 26 * k, y - 4 * k))
            p.setPen(QColor(ENCRE))
            p.drawText(QPointF(boite.left() + 33 * k, y), mesure.elidedText(nom, Qt.ElideRight, boite.width() - 40 * k))
    if robuste is not None:
        p.setPen(QColor(GRIS))
        p.drawText(QRectF(cadre.left(), 6 * k, cadre.width(), 22 * k), Qt.AlignLeft | Qt.AlignVCenter,
                   tr("courbes.pic", valeur=f"{robuste[2]:.3g}", unite=titre_y))
    p.end()
    return image


# ================================================================ rapport
def _e(texte: object) -> str:
    return html.escape(str(texte))


def _nombre(v: float, chiffres: int = 4) -> str:
    if v is None or not math.isfinite(v):
        return "—"
    if v == 0:
        return "0"
    return f"{v:.{chiffres}g}".replace("-", "−")


def _table(entetes: Sequence[str], lignes: Sequence[Sequence[str]], alignements: str = "") -> str:
    """Tableau HTML (texte déjà échappé) ; ``alignements`` : une lettre par colonne, « d » pour aligner à droite."""
    sortie = [f"<table width='100%' cellspacing='0' cellpadding='4' border='1' style='border-collapse:collapse; border-color:{BORDURE}; margin-top:4px; font-size:9pt'>",
              "<tr>" + "".join(f"<th bgcolor='{ENTETE_TABLE}' align='left' style='color:{MARINE}'>{h}</th>" for h in entetes) + "</tr>"]
    for ligne in lignes:
        cellules = []
        for i, valeur in enumerate(ligne):
            droite = i < len(alignements) and alignements[i] == "d"
            cellules.append(f"<td{' align=right' if droite else ''}>{valeur}</td>")
        sortie.append("<tr>" + "".join(cellules) + "</tr>")
    sortie.append("</table>")
    return "".join(sortie)


class Rapport:
    """Rassemble le contenu du rapport à partir de la fenêtre principale, puis l'écrit en PDF."""

    def __init__(self, fenetre) -> None:
        self.f = fenetre
        self.doc = fenetre.doc
        self.m = fenetre.doc.mecanisme
        self.images: Dict[str, QImage] = {}
        self._numero = 0

    # ------------------------------------------------------------ outils
    def _image(self, nom: str, image: QImage, avant: str = "", largeur: int = LARGEUR_PAGE) -> str:
        """Image pleine largeur, précédée de ``avant`` (titres, gardés sur la même page qu'elle à la mise en page)."""
        url = f"craskine://{nom}"
        self.images[url] = image
        hauteur = int(round(largeur * image.height() / max(1, image.width())))
        return f"{avant}<p align='center'><img src='{url}' width='{largeur}' height='{hauteur}'></p>"

    def _section(self, titre: str) -> str:
        self._numero += 1
        return (f"<h2 style='color:{MARINE}; font-size:15pt; margin-top:18px; margin-bottom:2px'>"
                f"<span style='color:{BLEU}'>{self._numero}.</span> {_e(titre)}</h2>"
                f"<hr style='color:{BLEU}; background-color:{BLEU}; height:2px; border:none'>")

    def _l(self, valeur: float, dimension: str = "longueur") -> str:
        """Valeur SI dans l'unité d'affichage ; les résidus d'arrondi (< 1 nm) s'écrivent 0."""
        if valeur is not None and math.isfinite(valeur) and abs(valeur) < 1e-9:
            valeur = 0.0
        facteur, _ = self.m.unites.facteur(dimension)
        return _nombre(valeur * facteur)

    def _parametre(self, valeur, dimension: str) -> str:
        """Paramètre d'une loi de mouvement dans l'unité d'affichage (une expression reste telle quelle)."""
        if isinstance(valeur, str):
            return _e(valeur)
        facteur, symbole = self.m.unites.facteur(dimension)
        return _nombre(float(valeur) * facteur) + (f" {_e(symbole)}" if symbole else "")

    # ---------------------------------------------------------- sections
    def entete(self) -> str:
        self.images["craskine://logo"] = marque.logo(220, ratio=1.0).toImage()
        m, r = self.m, self.doc.resultats
        etude = tr(f"etude.type.{r.type_etude}") if r is not None else tr(f"etude.type.{m.etude.type}")
        details = [
            f"{tr('rapport.projet')} : <b>{_e(m.titre or self.doc.nom or tr('fenetre.sans_titre'))}</b>",
            f"{tr('rapport.date')} : {datetime.now().strftime('%d/%m/%Y %H:%M')}",
            f"{tr('rapport.etude')} : {_e(etude)} · {tr('rapport.pesanteur')} : {tr('rapport.oui') if m.etude.pesanteur else tr('rapport.non')}",
            f"{tr('rapport.unites')} : {_e(m.unites.symbole('longueur'))}, {_e(m.unites.symbole('angle'))}",
        ]
        if m.auteur:
            details.insert(1, f"{tr('rapport.auteur')} : {_e(m.auteur)}")
        return (
            "<table width='100%' cellspacing='0' cellpadding='0' border='0'><tr>"
            "<td width='86' valign='middle'><img src='craskine://logo' width='72' height='72'></td>"
            f"<td valign='middle'><span style='font-size:24pt; font-weight:600; color:{MARINE}'>CRASKINE</span>"
            f"<span style='font-size:12pt; color:{GRIS}'>&nbsp;&nbsp;{_e(marque.SOUS_TITRE)}</span><br>"
            f"<span style='font-size:15pt; color:{BLEU}'>{_e(tr('rapport.titre'))}</span></td></tr></table>"
            f"<hr style='background-color:{MARINE}; height:3px; border:none'>"
            f"<p style='color:{GRIS}; line-height:140%'>" + "<br>".join(details) + "</p>"
        )

    def schema(self) -> str:
        vue = self.f.vue
        if vue.width() < 50 or vue.height() < 50:
            return ""
        with theme.pour_impression():
            image = vue.image(max(2.0, 1800.0 / max(1, vue.width())))
        legende = tr("rapport.schema_instant", t=_nombre(self.doc.temps)) if self.doc.resultats is not None and self.doc.resultats.nb_instants > 1 else ""
        return self._image("schema", image, avant=self._section(tr("rapport.schema"))) + (f"<p align='center' style='color:{GRIS}'>{_e(legende)}</p>" if legende else "")

    def solides(self) -> str:
        m = self.m
        if not m.solides:
            return ""
        u = m.unites
        lignes = []
        for s in m.solides.values():
            gx, gy = s.centre_gravite_global()
            lignes.append([
                f"<span style='color:{s.couleur if not s.bati else ENCRE}'>■</span> {_e(s.nom)}",
                tr("rapport.oui") if s.bati else "",
                _nombre(s.inertie.masse), _nombre(s.inertie.jz),
                f"{self._l(gx)} ; {self._l(gy)}", str(len(s.points)),
            ])
        entetes = [tr("rapport.col.solide"), tr("rapport.col.bati"), f"{tr('rapport.col.masse')} (kg)",
                   f"{tr('rapport.col.inertie')} (kg·m²)", f"G ({_e(u.symbole('longueur'))})", tr("rapport.col.points")]
        return self._section(tr("rapport.solides")) + _table(entetes, lignes, "  dddd")

    def liaisons(self, bilan) -> str:
        m = self.m
        if not m.liaisons:
            return ""
        details = {d.id: d for d in bilan.liaisons}
        lignes = []
        for l in m.liaisons.values():
            a, b = m.solides.get(l.solide_a), m.solides.get(l.solide_b)
            point = ""
            if a is not None and l.point_a in a.points:
                q = a.points[l.point_a]
                x, y = self.doc.vers_global(a.id, q.x, q.y)
                point = f"{self._l(x)} ; {self._l(y)}"
            d = details.get(l.id)
            lignes.append([_e(l.nom), _e(tr(f"liaison.type.{l.type}")), f"{_e(a.nom if a else l.solide_a)} → {_e(b.nom if b else l.solide_b)}",
                           point, str(d.ddl) if d else "—", str(d.inconnues_statiques) if d else "—"])
        entetes = [tr("rapport.col.liaison"), tr("rapport.col.type"), tr("rapport.col.solides"),
                   f"{tr('rapport.col.point')} ({_e(m.unites.symbole('longueur'))})", tr("rapport.col.ddl"), tr("rapport.col.inconnues")]
        texte = self._section(tr("rapport.liaisons")) + _table(entetes, lignes, "   ddd")
        if m.moteurs:
            lignes = []
            for mo in m.moteurs.values():
                liaison = m.liaisons.get(mo.liaison)
                pilotage = liaison.PILOTAGE if liaison is not None else "rotation"
                roles = {nom: role for nom, role, _ in LOIS.get(mo.loi.type, ())}
                parametres = "<br>".join(
                    f"{_e(tr('loi.param.' + n))} = {self._parametre(v, dimension_du_role(roles.get(n, ''), pilotage))}"
                    for n, v in mo.loi.parametres.items())
                lignes.append([_e(mo.nom), _e(liaison.nom if liaison else mo.liaison), _e(tr(f"loi.{mo.loi.type}")), parametres,
                               tr("rapport.oui") if mo.actif else tr("rapport.non")])
            texte += f"<h3 style='color:{MARINE}'>{_e(tr('rapport.moteurs'))}</h3>" + _table(
                [tr("rapport.col.moteur"), tr("rapport.col.liaison"), tr("rapport.col.loi"), tr("rapport.col.parametres"), tr("rapport.col.actif")], lignes)
        actions = [a for a in m.actions.values()] if hasattr(m, "actions") else []
        if actions:
            lignes = []
            for a in actions:
                solide = m.solides.get(getattr(a, "solide", "") or getattr(a, "solide_a", ""))
                if hasattr(a, "fx"):
                    valeur = f"Fx = {_e(a.fx)} N, Fy = {_e(a.fy)} N"
                elif hasattr(a, "mz"):
                    valeur = f"Mz = {_e(a.mz)} N·m"
                else:
                    valeur = f"k = {_nombre(a.raideur)} N/m"
                lignes.append([_e(a.nom), _e(tr(f"rapport.action.{type(a).__name__.lower()}")), _e(solide.nom if solide else ""), valeur,
                               tr("rapport.oui") if a.actif else tr("rapport.non")])
            texte += f"<h3 style='color:{MARINE}'>{_e(tr('rapport.actions'))}</h3>" + _table(
                [tr("rapport.col.action"), tr("rapport.col.type"), tr("rapport.col.solide"), tr("rapport.col.valeur"), tr("rapport.col.actif")], lignes)
        return texte

    def mobilite(self, bilan) -> str:
        if bilan.nb_liaisons == 0:
            return ""
        if bilan.isostatique:
            verdict, couleur = tr("validation.verdict.isostatique"), "#15803d"
        else:
            verdict, couleur = tr("validation.verdict.hyperstatique", h=bilan.hyperstatisme), "#b45309"
        lignes = [
            [tr("rapport.mob.mobilite"), str(bilan.mobilite)],
            [tr("rapport.mob.pilotee"), str(bilan.mobilite_pilotee)],
            [tr("rapport.mob.libre"), str(bilan.mobilite_libre)],
            [tr("rapport.mob.hyperstatisme"), str(bilan.hyperstatisme)],
            [tr("rapport.mob.boucles"), str(bilan.nb_boucles)],
            ["I<sub>c</sub> / E<sub>c</sub> / " + _e(tr("rapport.mob.rang")), f"{bilan.ic} / {bilan.ec} / {bilan.rang}"],
            ["I<sub>s</sub> / E<sub>s</sub>", f"{bilan.is_} / {bilan.es}"],
        ]
        return (self._section(tr("rapport.mobilite"))
                + f"<p><b style='color:{couleur}'>{_e(verdict)}</b></p>"
                + _table([tr("rapport.col.grandeur"), tr("rapport.col.valeur")], lignes, " d")
                + f"<p style='color:{GRIS}'>{_e(detail_du_calcul(bilan))}</p>")

    def torseurs(self) -> str:
        table = self.f.resultats.table
        if table.rowCount() == 0:
            return ""
        entetes = [table.horizontalHeaderItem(c).text() for c in range(min(7, table.columnCount()))]
        lignes = []
        for ligne in range(table.rowCount()):
            cellules = []
            for colonne in range(len(entetes)):
                element = table.item(ligne, colonne)
                cellules.append(_e(element.text().replace("-", "−")) if element is not None else "")
            lignes.append(cellules)
        r = self.doc.resultats
        quand = tr("rapport.torseurs_instant", t=_nombre(self.doc.temps)) if r.nb_instants > 1 else tr("rapport.torseurs_position")
        return (self._section(tr("rapport.torseurs")) + f"<p style='color:{GRIS}'>{_e(quand)}</p>"
                + _table(entetes, lignes, "   dddd"))

    def courbes(self) -> str:
        panneau = self.f.courbes
        texte = ""
        for categorie in ("cinematique", "statique", "dynamique"):
            bandes = panneau.bandes_pour_rapport(categorie)
            if not bandes:
                continue
            titres = "" if texte else self._section(tr("rapport.courbes"))
            titres += f"<h3 style='color:{MARINE}'>{_e(tr(f'courbes.categorie.{categorie}'))}</h3>"
            for i, bande in enumerate(bandes):
                image = dessiner_graphique(bande["series"], bande["titre_x"], bande["titre_y"], hauteur=900 if bande["egal"] else 680,
                                           egal=bande["egal"], temps=bande["temps"], zones=bande["zones"],
                                           instant=self.doc.temps if self.doc.resultats is not None else None)
                texte += self._image(f"courbe_{categorie}_{i}", image, avant=titres if i == 0 else "")
        return texte

    def trajectoires(self) -> str:
        m = self.m
        if not m.traces:
            return ""
        panneau = self.f.trajectoires
        u = m.unites
        lignes = []
        for trace in m.traces.values():
            valeurs = panneau.valeurs(trace.id)
            if valeurs is None:
                continue
            solide = m.solides.get(trace.solide)
            x, y, v, parcours = valeurs
            lignes.append([f"<span style='color:{trace.couleur}'>◆</span> {_e(trace.nom)}", _e(solide.nom if solide else ""),
                           self._l(x), self._l(y), self._l(v, "vitesse"), self._l(parcours)])
        if not lignes:
            return ""
        lo, vi = _e(u.symbole("longueur")), _e(u.symbole("vitesse"))
        return self._section(tr("rapport.trajectoires")) + _table(
            [tr("trajectoires.colonne.point"), tr("trajectoires.colonne.solide"), f"x ({lo})", f"y ({lo})", f"v ({vi})",
             f"{tr('trajectoires.colonne.parcours')} ({lo})"], lignes, "  dddd")

    def cotations(self) -> str:
        from ..modele.cotations import plage

        m = self.m
        if not m.cotations:
            return ""
        mouvement = self.doc.resultats is not None and self.doc.resultats.nb_instants > 1
        lignes = []
        for cote in m.cotations.values():
            if cote.solide_a not in m.solides or cote.solide_b not in m.solides:
                continue
            maintenant = math.dist(self.doc.vers_global(cote.solide_a, cote.xa, cote.ya), self.doc.vers_global(cote.solide_b, cote.xb, cote.yb))
            ligne = [_e(cote.nom), f"{_e(m.solides[cote.solide_a].nom)} → {_e(m.solides[cote.solide_b].nom)}", self._l(maintenant)]
            if mouvement:
                etendue = plage(self.doc.resultats, m, cote)
                ligne += [self._l(etendue[0]), self._l(etendue[1])] if etendue else ["—", "—"]
            lignes.append(ligne)
        if not lignes:
            return ""
        lo = _e(m.unites.symbole("longueur"))
        entetes = [tr("rapport.col.cotation"), tr("rapport.col.solides"), f"{tr('rapport.col.longueur')} ({lo})"]
        if mouvement:
            entetes += [f"{tr('rapport.col.minimum')} ({lo})", f"{tr('rapport.col.maximum')} ({lo})"]
        return self._section(tr("rapport.cotations")) + _table(entetes, lignes, "  ddd") + f"<p style='color:{GRIS}'>{_e(tr('proprietes.cotation.note'))}</p>"

    def vue3d(self) -> str:
        modele = self.m.modele3d
        if modele is None:
            return ""
        page = self.f.page3d
        page.actualiser()
        with theme.pour_impression():
            image = QImage(1800, 1100, QImage.Format_ARGB32)
            image.fill(QColor("white"))
            p = QPainter(image)
            p.setRenderHint(QPainter.Antialiasing)
            p.scale(1800 / 900, 1100 / 550)
            camera = page.vue.camera
            cible, distance = camera.cible.copy(), camera.distance
            page.vue.ajuster(900, 550)  # cadrage au format de l'image, puis la vue de l'écran est rendue telle quelle
            try:
                page.vue.dessiner(p, 900, 550)
            finally:
                camera.cible, camera.distance = cible, distance
            p.end()
        lignes = []
        for sid, piece in modele.pieces.items():
            solide = self.m.solides.get(sid)
            if solide is None:
                continue
            lignes.append([_e(solide.nom), _e(tr(f"vue3d.formes.{piece.forme}")), self._l(piece.epaisseur), self._l(piece.largeur),
                           str(piece.couche), tr("rapport.oui") if piece.confirme else f"<span style='color:#b45309'>{_e(tr('rapport.a_confirmer'))}</span>"])
        lo = _e(self.m.unites.symbole("longueur"))
        texte = self._image("vue3d", image, avant=self._section(tr("rapport.vue3d")))
        restants = len(modele.a_confirmer())
        if restants:
            texte += f"<p style='color:#b45309'>{_e(tr('rapport.vue3d_a_confirmer', n=restants))}</p>"
        texte += _table([tr("rapport.col.solide"), tr("rapport.col.forme"), f"{tr('rapport.col.epaisseur')} ({lo})",
                         f"{tr('rapport.col.largeur')} ({lo})", tr("rapport.col.couche"), tr("rapport.col.confirme")], lignes, "  ddd ")
        return texte

    def diagnostic(self) -> str:
        constats = [c for c in diagnostiquer(self.m) if c.code != "coherent"]
        if not constats:
            return ""
        couleurs = {"erreur": "#b91c1c", "attention": "#b45309", "info": BLEU}
        lignes = [[f"<b style='color:{couleurs.get(c.gravite, ENCRE)}'>{_e(tr(f'assistant.gravite.{c.gravite}'))}</b>",
                   _e(tr(f"assistant.constat.{c.code}", **c.parametres))] for c in constats]
        return self._section(tr("rapport.diagnostic")) + _table([tr("rapport.col.gravite"), tr("rapport.col.constat")], lignes)

    # --------------------------------------------------------------- tout
    def html(self) -> str:
        self.images.clear()
        self._numero = 0
        bilan = analyser_topologie(self.m)
        corps = [self.entete(), self.schema(), self.solides(), self.liaisons(bilan), self.mobilite(bilan)]
        if self.doc.resultats is not None:
            corps += [self.torseurs(), self.courbes()]
        else:
            corps.append(f"<p style='color:{GRIS}'><i>{_e(tr('rapport.sans_resultat'))}</i></p>")
        corps += [self.trajectoires(), self.cotations(), self.vue3d(), self.diagnostic()]
        pied = (f"<p align='center' style='color:{GRIS}; margin-top:24px'>{_e(tr('rapport.genere', version=__version__))}"
                f"<br><i>{_e(marque.NOM)} : {_e(marque.DEVISE)}</i></p>")
        return (f"<html><body style='color:{ENCRE}; font-size:10pt'>" + "".join(c for c in corps if c) + pied + "</body></html>")

    def ecrire_pdf(self, chemin: str) -> bool:
        """Écrit le rapport : A4, marges de 2 cm, pied de page « CRASKINE · titre · page n / N »."""
        contenu = self.html()
        ecrivain = QPdfWriter(chemin)
        ecrivain.setPageLayout(QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Portrait, QMarginsF(0, 0, 0, 0)))
        ecrivain.setResolution(300)
        titre = self.m.titre or self.doc.nom or tr("rapport.titre")
        ecrivain.setTitle(f"CRASKINE · {titre}")
        ecrivain.setCreator(f"CRASKINE {__version__}")

        document = QTextDocument()
        # mise en page à la résolution du PDF : points et pixels « 96 dpi » à leur taille réelle
        document.documentLayout().setPaintDevice(ecrivain)
        document.setDocumentMargin(0)
        police = QFont(marque.police(13, familles=POLICES_IMPRESSION))
        police.setPointSizeF(10.0)
        document.setDefaultFont(police)
        for url, image in self.images.items():
            document.addResource(QTextDocument.ImageResource, QUrl(url), image)
        document.setHtml(contenu)
        mm = ecrivain.resolution() / 25.4
        marge, pied = 20 * mm, 9 * mm
        corps = QSizeF(ecrivain.width() - 2 * marge, ecrivain.height() - 2 * marge - pied)
        document.setPageSize(corps)
        garder_titres_avec_la_suite(document, corps.height())

        p = QPainter(ecrivain)
        total = document.pageCount()
        police_pied = marque.police(10, familles=POLICES_IMPRESSION)
        police_pied.setPointSizeF(8.0)
        for page in range(total):
            if page:
                ecrivain.newPage()
            p.save()
            p.translate(marge, marge - page * corps.height())
            document.drawContents(p, QRectF(0, page * corps.height(), corps.width(), corps.height()))
            p.restore()
            y = ecrivain.height() - marge - pied * 0.35
            p.setPen(QPen(QColor(BORDURE), 0.25 * mm))
            p.drawLine(QPointF(marge, y - 4 * mm), QPointF(ecrivain.width() - marge, y - 4 * mm))
            p.setFont(police_pied)
            p.setPen(QColor(GRIS))
            zone = QRectF(marge, y - 3.5 * mm, corps.width(), 5 * mm)
            p.drawText(zone, Qt.AlignLeft | Qt.AlignVCenter, f"CRASKINE · {titre}")
            p.drawText(zone, Qt.AlignRight | Qt.AlignVCenter, tr("rapport.page", n=page + 1, total=total))
        p.end()
        return True


def _est_titre(bloc) -> bool:
    return bloc.blockFormat().headingLevel() > 0


def _est_filet(bloc) -> bool:
    return bloc.blockFormat().hasProperty(QTextFormat.BlockTrailingHorizontalRulerWidth)


def garder_titres_avec_la_suite(document: QTextDocument, hauteur_page: float, essais: int = 30) -> int:
    """Un titre (et son filet) en bas de page alors que la suite commence à la page suivante : saut de page avant lui.

    Les sauts ajoutés décalent la suite ; on recommence jusqu'à ce que plus
    aucun titre ne reste seul. Rend le nombre de sauts ajoutés.
    """
    ajoutes = 0
    for _ in range(essais):
        mise_en_page = document.documentLayout()
        groupe = []  # titres consécutifs (h2 puis h3) et leurs filets
        deplace = False
        bloc = document.begin()
        while bloc.isValid():
            if _est_titre(bloc) or (groupe and _est_filet(bloc)):
                groupe.append(bloc)
            elif groupe and bloc.text().strip() == "" and not _contient_image(bloc):
                pass  # paragraphe vide entre un titre et sa suite
            elif groupe:
                premier = groupe[0]
                haut = _haut_premiere_ligne(mise_en_page, premier)
                suite = _haut_premiere_ligne(mise_en_page, bloc)
                # une ligne repoussée commence pile en haut de page : tolérance d'un pixel sur la division
                if int((haut + 1.0) // hauteur_page) < int((suite + 1.0) // hauteur_page) and premier.blockFormat().pageBreakPolicy() == QTextFormat.PageBreak_Auto:
                    curseur = QTextCursor(premier)
                    format_ = premier.blockFormat()
                    format_.setPageBreakPolicy(QTextFormat.PageBreak_AlwaysBefore)
                    curseur.setBlockFormat(format_)
                    ajoutes += 1
                    deplace = True
                    break
                groupe = []
            bloc = bloc.next()
        if not deplace:
            break
    return ajoutes


def _haut_premiere_ligne(mise_en_page, bloc) -> float:
    """Ordonnée (document) de la première ligne du bloc : une ligne repoussée à la page suivante y est comptée."""
    cadre = mise_en_page.blockBoundingRect(bloc)
    disposition = bloc.layout()
    if disposition is None or disposition.lineCount() == 0:
        return cadre.top()
    return cadre.top() + disposition.lineAt(0).y()  # le cadre part de la position du bloc ; la ligne peut être décalée


def _contient_image(bloc) -> bool:
    iterateur = bloc.begin()
    while not iterateur.atEnd():
        if iterateur.fragment().charFormat().isImageFormat():
            return True
        iterateur += 1
    return False
