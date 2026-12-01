"""Cotations de contrôle : la distance entre deux points, mesurée sans rien imposer.

Reprises de CRASKINE 1.1 (outil « Cotation », D). Une cotation de contrôle
*mesure* la géométrie ; elle n'est pas une contrainte pilotante. Chaque
extrémité est fixée dans le repère d'un solide (le bâti pour un point du
plan) : quand le mécanisme bouge, la cote suit et affiche la distance à
l'instant affiché. Sur des résultats de calcul, on en connaît aussi la plus
petite et la plus grande valeur au cours du mouvement (course d'un piston,
débattement…).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

import numpy as np


@dataclass
class Cotation:
    id: str
    nom: str
    solide_a: str
    xa: float
    """Extrémité A dans le repère de ``solide_a`` (m)."""
    ya: float
    solide_b: str
    xb: float
    yb: float
    decalage: float = 0.0
    """Décalage de la ligne de cote, perpendiculaire à AB (m, positif à gauche de A → B) ; 0 : automatique."""


def _positions(resultats, mecanisme, solide_id: str, x: float, y: float) -> np.ndarray:
    """Positions globales (N × 2) d'un point fixe dans un solide, à chaque instant des résultats."""
    n = resultats.nb_instants
    if solide_id in resultats.solides and resultats.q.size:
        k = resultats.solides.index(solide_id)
        ox, oy, angle = resultats.q[:, 3 * k], resultats.q[:, 3 * k + 1], resultats.q[:, 3 * k + 2]
    else:  # bâti, ou solide absent des résultats : immobile dans sa pose du modèle
        pose = mecanisme.solides[solide_id].pose
        ox, oy, angle = np.full(n, pose.x), np.full(n, pose.y), np.full(n, pose.angle)
    c, s = np.cos(angle), np.sin(angle)
    return np.column_stack((ox + c * x - s * y, oy + s * x + c * y))


def longueurs(resultats, mecanisme, cotation: Cotation) -> Optional[np.ndarray]:
    """Longueur de la cote à chaque instant des résultats, ou ``None`` sans résultat exploitable."""
    if resultats is None or resultats.nb_instants == 0:
        return None
    if cotation.solide_a not in mecanisme.solides or cotation.solide_b not in mecanisme.solides:
        return None
    a = _positions(resultats, mecanisme, cotation.solide_a, cotation.xa, cotation.ya)
    b = _positions(resultats, mecanisme, cotation.solide_b, cotation.xb, cotation.yb)
    return np.hypot(b[:, 0] - a[:, 0], b[:, 1] - a[:, 1])


def plage(resultats, mecanisme, cotation: Cotation) -> Optional[Tuple[float, float]]:
    """(minimum, maximum) de la cote au cours du mouvement calculé."""
    valeurs = longueurs(resultats, mecanisme, cotation)
    if valeurs is None or valeurs.size == 0 or not np.isfinite(valeurs).any():
        return None
    return float(np.nanmin(valeurs)), float(np.nanmax(valeurs))
