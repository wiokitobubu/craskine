"""Identité de CRASKINE : nom, devise, polices et logo.

Le logo officiel (``resources/icons/craskine_logo.png``) est utilisé tel quel,
proportions et couleurs conservées : dans la barre supérieure, comme icône des
fenêtres, de l'exécutable Windows et de la barre des tâches. Il n'apparaît
pas sur l'écran de démarrage animé ni sur la page d'accueil, qui ne portent
que le nom (choix du cahier des charges de la fusion).
"""

from __future__ import annotations

from functools import lru_cache
from typing import Sequence

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QGuiApplication, QImage, QPixmap

from .. import __app_name__, __version__
from ..chemins import trouver

NOM = __app_name__
SOUS_TITRE = "Mechanical Design & Analysis"
"""Ligne sous le nom, reprise de CRASKINE 1.1."""
DEVISE = "Create, Analyze and Simulate a Kinematic Diagram"
"""Devise de l'application fusionnée (barre supérieure, à propos)."""

POLICES = ("Bahnschrift", "Segoe UI Variable", "Segoe UI", "Helvetica Neue", "Arial")
"""Familles de l'identité CRASKINE, de la préférée à la plus courante."""
POLICES_MONO = ("Cascadia Mono", "Consolas", "Menlo", "Courier New")


def version_courte() -> str:
    """« 2.0 » pour « 2.0.0 »."""
    return ".".join(__version__.split(".")[:2])


def mention_version() -> str:
    return f"{NOM} v{version_courte()} | Open Source"


def police(pixels: float, poids: int = QFont.Normal, familles: Sequence[str] = POLICES, espacement: float = 0.0) -> QFont:
    """Police de l'identité à une taille en pixels (comme les feuilles de style de CRASKINE)."""
    f = QFont()
    f.setFamilies(list(familles))
    f.setPixelSize(max(1, round(pixels)))
    f.setWeight(QFont.Weight(poids))
    if espacement:
        f.setLetterSpacing(QFont.AbsoluteSpacing, espacement)
    return f


def style_texte(pixels: float, couleur: str, poids: int = 400, mono: bool = False) -> str:
    """Feuille de style locale d'un texte de l'identité.

    La feuille de style générale fixe la taille de tous les widgets ; seule une
    feuille de style propre au widget l'emporte sur elle (``setFont`` ne suffit
    pas). L'espacement des lettres, absent des feuilles de style Qt, vient de
    la police donnée par ``police()``.
    """
    familles = ", ".join(f'"{f}"' for f in (POLICES_MONO if mono else POLICES))
    return f"font-family: {familles}; font-size: {pixels}px; font-weight: {poids}; color: {couleur}; background: transparent;"


@lru_cache(maxsize=1)
def _logo_source() -> QImage:
    return QImage(str(trouver("resources", "icons", "craskine_logo.png")))


def logo(cote: int, ratio: float = 0.0) -> QPixmap:
    """Logo officiel réduit dans un carré de ``cote`` pixels logiques, net sur les écrans haute densité."""
    ratio = ratio or (QGuiApplication.primaryScreen().devicePixelRatio() if QGuiApplication.primaryScreen() else 1.0)
    source = _logo_source()
    if source.isNull():
        return QPixmap()
    physique = max(1, round(cote * ratio))
    image = source
    while max(image.width(), image.height()) > 2 * physique:  # réductions successives : rendu fidèle
        image = image.scaled(image.width() // 2, image.height() // 2, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    pixmap = QPixmap.fromImage(image.scaled(physique, physique, Qt.KeepAspectRatio, Qt.SmoothTransformation))
    pixmap.setDevicePixelRatio(ratio)
    return pixmap
