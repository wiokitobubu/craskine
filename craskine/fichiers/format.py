"""Constantes du format de fichier ``.craskine``.

Un projet CRASKINE est un document JSON encodé en UTF-8. Toutes les grandeurs
sont en unités SI (m, rad, kg, N, s) ; le bloc ``unites`` ne décrit que les
unités d'affichage choisies par l'utilisateur.

Le numéro ``version`` augmente à chaque évolution du format ;
``craskine.fichiers.migrations`` convertit les anciens fichiers.

- version 1 : Sikax 1.0 (format « sikax », extension ``.sikax``) ;
- version 2 : Sikax 2.0 — cercles des solides, engrenages et cames, méthode
  d'intégration de l'étude dynamique, photo de fond.

- version 3 : CRASKINE 2.0 — représentation 3D (``modele_3d`` : dimensions des
  pièces et des axes), statique sur plusieurs positions (``etude.balayage``).

CRASKINE 2.0 est la fusion de Sikax et de CRASKINE 1.1 (application web) :
il écrit le format « craskine » et relit les projets Sikax (``.sikax``) ainsi
que ceux de CRASKINE 1.1 (``.craskine`` et ``.solve``, d'une autre structure,
convertis par ``craskine.fichiers.import_web``).
"""

from __future__ import annotations

FORMAT = "craskine"
FORMATS_ACCEPTES = ("craskine", "sikax")
"""Marques de format reconnues : celle de CRASKINE et celle de Sikax, dont il descend."""
VERSION = 3
EXTENSION = ".craskine"
EXTENSIONS_LUES = (".craskine", ".sikax", ".solve", ".json")
"""Extensions proposées à l'ouverture : projets CRASKINE, Sikax et CRASKINE 1.1."""
DIMENSION = 2
TAILLE_MAX = 50 * 1024 * 1024  # octets : au-delà, le fichier n'est pas un projet CRASKINE
