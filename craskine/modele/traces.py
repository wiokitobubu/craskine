"""Points suivis : un point quelconque d'un solide dont on trace la trajectoire.

Repris de CRASKINE 1.1 (« Résultats → Tracer ») : l'utilisateur clique un
point d'un solide — une articulation, un sommet, le centre de gravité ou
n'importe quel point de son contour — et sa trajectoire se dessine pendant
l'animation. Le point est fixe dans le repère du solide ; il est enregistré
dans le projet.
"""

from __future__ import annotations

from dataclasses import dataclass

COULEURS_TRACES = ("#35D4FF", "#FF9F43", "#2ECC85", "#FF5C6C", "#B79CFF", "#FACC15", "#F472B6", "#4ADE80")


@dataclass
class Trace:
    id: str
    solide: str
    x: float
    """Position dans le repère du solide (m)."""
    y: float
    nom: str = ""
    couleur: str = COULEURS_TRACES[0]
