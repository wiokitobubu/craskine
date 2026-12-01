"""Cinématique exacte des points suivis, déduite des résultats du calcul.

Un point suivi est fixe dans le repère de son solide : sa position, sa
vitesse et son accélération se déduisent exactement de celles du centre de
gravité et de la rotation du solide (champ des vitesses d'un solide), comme
pour les points du schéma. On les ajoute aux résultats sous la forme
``point/<solide>/<trace>/…`` : les courbes, l'export Excel et l'animation
les traitent alors comme les autres points, sans recalcul.
"""

from __future__ import annotations

import numpy as np

from .resultats import Resultats


def completer_traces(resultats: Resultats, mecanisme) -> int:
    """Ajoute les canaux des points suivis qui manquent ; retourne leur nombre."""
    ajoutes = 0
    for trace in getattr(mecanisme, "traces", {}).values():
        sid = trace.solide
        base_solide = f"solide/{sid}/"
        base = f"point/{sid}/{trace.id}/"
        if base + "x" in resultats.canaux or base_solide + "angle" not in resultats.canaux or sid not in mecanisme.solides:
            continue
        solide = mecanisme.solides[sid]
        theta = resultats.valeurs(base_solide + "angle")
        omega, alpha = resultats.valeurs(base_solide + "omega"), resultats.valeurs(base_solide + "alpha")
        c, s = np.cos(theta), np.sin(theta)
        sx, sy = trace.x - solide.inertie.gx, trace.y - solide.inertie.gy
        bx, by = c * sx - s * sy, s * sx + c * sy
        vx = resultats.valeurs(base_solide + "vx") - by * omega
        vy = resultats.valeurs(base_solide + "vy") + bx * omega
        ax = resultats.valeurs(base_solide + "ax") - by * alpha - bx * omega * omega
        ay = resultats.valeurs(base_solide + "ay") + bx * alpha - by * omega * omega
        etiquette = f"{trace.nom or trace.id} ({solide.nom})"
        resultats.ajouter(base + "x", "longueur", resultats.valeurs(base_solide + "x") + bx, etiquette)
        resultats.ajouter(base + "y", "longueur", resultats.valeurs(base_solide + "y") + by, etiquette)
        resultats.ajouter(base + "vx", "vitesse", vx, etiquette)
        resultats.ajouter(base + "vy", "vitesse", vy, etiquette)
        resultats.ajouter(base + "v", "vitesse", np.hypot(vx, vy), etiquette)
        resultats.ajouter(base + "ax", "acceleration", ax, etiquette)
        resultats.ajouter(base + "ay", "acceleration", ay, etiquette)
        resultats.ajouter(base + "a", "acceleration", np.hypot(ax, ay), etiquette)
        ajoutes += 1
    return ajoutes
