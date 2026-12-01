"""Trajectoires : les points suivis, leurs coordonnées en direct pendant l'animation.

Repris de CRASKINE 1.1 : un tableau des points suivis (outil « Tracer », T)
donne, à l'instant affiché, la position, la vitesse et la distance déjà
parcourue de chacun. Les valeurs viennent des résultats du calcul (aucune
n'est estimée) ; sans résultat, seule la position actuelle est connue.
"""

from __future__ import annotations

from typing import List, Optional

import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ...i18n import tr, traducteur
from ..document import Document
from ..icones import icone


class PanneauTrajectoires(QWidget):
    outil_demande = Signal(str)

    COLONNES = ("point", "solide", "x", "y", "v", "parcours")

    def __init__(self, document: Document, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.doc = document
        self.table = QTableWidget(0, len(self.COLONNES) + 1)
        self.table.setObjectName("table_trajectoires")
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionMode(QTableWidget.NoSelection)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.note = QLabel()
        self.note.setProperty("role", "secondaire")
        self.note.setWordWrap(True)
        self.bouton_tracer = QPushButton()
        self.bouton_tracer.setProperty("principal", True)
        self.bouton_tracer.clicked.connect(lambda: self.outil_demande.emit("trace"))
        self.bouton_effacer = QPushButton()
        self.bouton_effacer.clicked.connect(self.tout_effacer)
        self.bouton_csv = QPushButton()
        self.bouton_csv.clicked.connect(self._demander_csv)
        barre = QHBoxLayout()
        barre.setContentsMargins(10, 6, 10, 2)
        barre.addWidget(self.bouton_tracer)
        barre.addWidget(self.bouton_effacer)
        barre.addStretch(1)
        barre.addWidget(self.bouton_csv)
        disposition = QVBoxLayout(self)
        disposition.setContentsMargins(0, 0, 0, 0)
        disposition.addLayout(barre)
        disposition.addWidget(self.note)
        disposition.addWidget(self.table, 1)
        self.note.setContentsMargins(10, 0, 10, 0)
        document.modele_change.connect(self.reconstruire)
        document.resultats_change.connect(self.reconstruire)
        document.temps_change.connect(lambda _: self.actualiser())
        traducteur.abonner(self.reconstruire)
        self.reconstruire()

    def reconstruire(self) -> None:
        self.bouton_tracer.setText(tr("trajectoires.tracer"))
        self.bouton_tracer.setIcon(icone("trace", couleur="#ffffff", taille=16))
        self.bouton_effacer.setText(tr("trajectoires.effacer"))
        self.bouton_csv.setText(tr("trajectoires.exporter"))
        self.bouton_csv.setIcon(icone("exporter", taille=16))
        unites = self.doc.mecanisme.unites
        entetes = [tr(f"trajectoires.colonne.{c}") for c in self.COLONNES]
        entetes[2] += f" ({unites.symbole('longueur')})"
        entetes[3] += f" ({unites.symbole('longueur')})"
        entetes[4] += f" ({unites.symbole('vitesse')})"
        entetes[5] += f" ({unites.symbole('longueur')})"
        self.table.setHorizontalHeaderLabels(entetes + [""])
        traces = list(self.doc.mecanisme.traces.values())
        self.table.setRowCount(len(traces))
        for ligne, trace in enumerate(traces):
            nom = QTableWidgetItem(trace.nom)
            nom.setIcon(icone("point", couleur=trace.couleur, taille=14))
            self.table.setItem(ligne, 0, nom)
            solide = self.doc.mecanisme.solides.get(trace.solide)
            self.table.setItem(ligne, 1, QTableWidgetItem(solide.nom if solide else trace.solide))
            retirer = QToolButton()
            retirer.setAutoRaise(True)
            retirer.setText("✕")
            retirer.setToolTip(tr("trajectoires.retirer"))
            retirer.clicked.connect(lambda _=False, tid=trace.id: self.retirer(tid))
            self.table.setCellWidget(ligne, len(self.COLONNES), retirer)
        self.bouton_effacer.setEnabled(bool(traces))
        self.bouton_csv.setEnabled(bool(traces) and self.doc.resultats is not None)
        if not traces:
            self.note.setText(tr("trajectoires.vide"))
        elif self.doc.resultats is None:
            self.note.setText(tr("trajectoires.sans_resultat"))
        else:
            self.note.setText(tr("trajectoires.en_direct"))
        self.actualiser()

    def valeurs(self, trace_id: str) -> Optional[List[float]]:
        """(x, y, v, parcours) en SI à l'instant affiché ; v et parcours valent NaN sans résultat."""
        trace = self.doc.mecanisme.traces.get(trace_id)
        if trace is None or trace.solide not in self.doc.mecanisme.solides:
            return None
        x, y = self.doc.vers_global(trace.solide, trace.x, trace.y)
        r = self.doc.resultats
        base = f"point/{trace.solide}/{trace.id}/"
        if r is None or base + "x" not in r.canaux:
            return [x, y, float("nan"), float("nan")]
        i = self.doc.indice
        xs, ys = r.valeurs(base + "x")[: i + 1], r.valeurs(base + "y")[: i + 1]
        parcours = float(np.sum(np.hypot(np.diff(xs), np.diff(ys)))) if xs.size > 1 else 0.0
        return [x, y, float(r.valeur(base + "v", i)), parcours]

    def actualiser(self) -> None:
        unites = self.doc.mecanisme.unites
        for ligne, trace in enumerate(self.doc.mecanisme.traces.values()):
            valeurs = self.valeurs(trace.id)
            if valeurs is None:
                continue
            for colonne, (valeur, dimension) in enumerate(zip(valeurs, ("longueur", "longueur", "vitesse", "longueur")), start=2):
                texte = "—" if not np.isfinite(valeur) else f"{valeur * unites.facteur(dimension)[0]:.4g}"
                element = QTableWidgetItem(texte)
                element.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.table.setItem(ligne, colonne, element)

    def retirer(self, trace_id: str) -> None:
        with self.doc.modification() as m:
            m.supprimer_trace(trace_id)

    def tout_effacer(self) -> None:
        with self.doc.modification() as m:
            m.traces.clear()

    def exporter_csv(self, chemin: str) -> int:
        r = self.doc.resultats
        if r is None:
            return 0
        cles = []
        for trace in self.doc.mecanisme.traces.values():
            base = f"point/{trace.solide}/{trace.id}/"
            cles += [base + g for g in ("x", "y", "v") if base + g in r.canaux]
        entetes = {c: f"{r.canaux[c].objet} · {tr('grandeur.' + c.rsplit('/', 1)[1])}" for c in cles}
        return r.vers_csv(chemin, cles, self.doc.mecanisme.unites, entetes=entetes)

    def _demander_csv(self) -> None:
        chemin, _ = QFileDialog.getSaveFileName(self, tr("trajectoires.exporter"), tr("trajectoires.fichier") + ".csv", "CSV (*.csv)")
        if chemin:
            self.exporter_csv(chemin if chemin.lower().endswith(".csv") else chemin + ".csv")
