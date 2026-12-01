"""Régénère les captures d'écran de la documentation (``docs/images``) depuis l'application réelle.

    python outils/generer_captures.py

Sans écran (plateforme Qt « offscreen ») : accueil, espace de travail en
thème sombre et clair, vue 3D et assistant. Chaque capture est faite sur un
exemple fourni, après un vrai calcul ; rien n'est retouché.
"""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

from PySide6.QtWidgets import QApplication  # noqa: E402

from craskine.application import creer_application  # noqa: E402
from craskine.chemins import dossier_exemples  # noqa: E402
from craskine.i18n import traducteur  # noqa: E402
from craskine.ui.fenetre_principale import FenetrePrincipale  # noqa: E402
from craskine.ui.theme import theme  # noqa: E402

TAILLE = (1440, 900)


def attendre(tours: int = 20) -> None:
    for _ in range(tours):
        QApplication.processEvents()


def fenetre_sur(exemple: str, etude: str) -> FenetrePrincipale:
    f = FenetrePrincipale(persistant=False)
    f.resize(*TAILLE)
    f.show()
    attendre()
    f.ouvrir_exemple(str(dossier_exemples() / f"{exemple}.craskine"))
    attendre()
    f.vue.ajuster()
    f.lancer_etude_de_type(etude)
    f.attendre_calcul()
    attendre(30)
    f.lecteur.arreter()
    f.doc.definir_indice(f.doc.resultats.nb_instants // 6)
    attendre()
    return f


def fermer(f: FenetrePrincipale) -> None:
    f.doc.modifie = False
    f.close()
    attendre()


def main() -> None:
    application = creer_application([])
    traducteur.charger("fr")
    sortie = RACINE / "docs" / "images"
    sortie.mkdir(parents=True, exist_ok=True)

    theme.appliquer("sombre")
    f = FenetrePrincipale(persistant=False)
    f.resize(*TAILLE)
    f.show()
    attendre()
    f.accueillir()
    attendre(40)
    f.grab().save(str(sortie / "craskine_accueil.png"))
    fermer(f)

    f = fenetre_sur("bielle_manivelle", "dynamique")
    f.onglets_bas.setCurrentWidget(f.courbes)
    attendre()
    f.grab().save(str(sortie / "craskine_sombre.png"))
    f.transformer_en_3d()
    attendre(20)
    f.grab().save(str(sortie / "craskine_3d.png"))
    fermer(f)

    theme.appliquer("clair")
    f = fenetre_sur("quatre_barres", "cinematique")
    f.onglets_bas.setCurrentWidget(f.onglets["validation"])
    attendre()
    f.grab().save(str(sortie / "craskine_clair.png"))
    fermer(f)
    for image in sorted(sortie.glob("*.png")):
        print(image.relative_to(RACINE), f"{image.stat().st_size // 1024} ko")
    del application


if __name__ == "__main__":
    main()
