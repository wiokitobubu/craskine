"""Démarrage de l'application graphique."""

from __future__ import annotations

import argparse
import importlib
import logging
import os
import sys
from typing import List, Optional

from PySide6.QtCore import QLibraryInfo, QLocale, QSettings, Qt, QTimer, QTranslator
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from . import __app_name__, __organisation__, __version__
from . import journal
from .chemins import dossier_cours, dossier_exemples, icone_application
from .i18n import LANGUE_PAR_DEFAUT, tr, traducteur
from .ui.theme import THEME_PAR_DEFAUT, THEMES, theme


def _arguments(argv: List[str]) -> argparse.Namespace:
    analyseur = argparse.ArgumentParser(prog=__app_name__, description="Modélisation et simulation de mécanismes plans.")
    analyseur.add_argument("fichier", nargs="?", help="projet .craskine à ouvrir")
    analyseur.add_argument("--langue", help="code de langue de l'interface (fr, en…)")
    analyseur.add_argument("--theme", choices=THEMES, help="thème de l'interface")
    analyseur.add_argument("--version", action="version", version=f"{__app_name__} {__version__}")
    analyseur.add_argument("--autotest", action="store_true", help="vérifie l'installation sans ouvrir de fenêtre, puis quitte")
    analyseur.add_argument("--rapport", metavar="FICHIER", help="avec --autotest : écrit aussi le compte rendu dans ce fichier")
    return analyseur.parse_args(argv)


def creer_application(argv: Optional[List[str]] = None) -> QApplication:
    """Crée (ou retrouve) l'application Qt, avec son identité et son style."""
    existante = QApplication.instance()
    if existante is not None:
        return existante  # type: ignore[return-value]
    if sys.platform == "win32":
        # Sans cet identifiant, Windows regroupe la fenêtre sous l'icône de python.exe.
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f"{__organisation__}.{__app_name__}")
        except (AttributeError, OSError):
            pass
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    application = QApplication(argv if argv is not None else sys.argv)
    application.setApplicationName(__app_name__)
    application.setApplicationDisplayName(__app_name__)
    application.setOrganizationName(__organisation__)
    application.setApplicationVersion(__version__)
    application.setStyle("Fusion")
    application.setWindowIcon(QIcon(str(icone_application())))
    return application


def installer_traduction_qt(application: QApplication, langue: str) -> None:
    """Traduit les textes fournis par Qt lui-même (boutons des dialogues standard…)."""
    ancien = getattr(application, "_traducteur_qt", None)
    if ancien is not None:
        application.removeTranslator(ancien)
    traducteur_qt = QTranslator(application)
    if traducteur_qt.load(QLocale(langue), "qtbase", "_", QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        application.installTranslator(traducteur_qt)
    application._traducteur_qt = traducteur_qt  # type: ignore[attr-defined]
    QLocale.setDefault(QLocale(langue))


def autotest(rapport: Optional[str] = None) -> int:
    """Vérifie l'installation sans rien afficher. Code de retour 0 si tout réussit.

    1. Ressources : fichiers de langue, thèmes et exemples sont trouvés.
    2. Calcul : chaque exemple livré est chargé et son étude exécutée.
    3. Interface : Qt démarre, la fenêtre principale se construit (sans être
       montrée), ouvre un exemple, calcule et produit une image du schéma.

    C'est le contrôle exécuté sur la distribution après sa fabrication. Une
    application sans console (``CRASKINE.exe``) n'a pas de sortie standard : le
    compte rendu peut alors être écrit dans le fichier ``rapport``.
    """
    import traceback

    from .calcul import lancer_etude
    from .chemins import dossier_locales, dossier_themes
    from .fichiers import EXTENSION, charger

    echecs = 0
    lignes: List[str] = []

    def noter(texte: str) -> None:
        lignes.append(texte)
        if sys.stdout is not None:
            try:
                print(texte)
            except (OSError, UnicodeError):
                pass
        if rapport:
            try:
                with open(rapport, "w", encoding="utf-8") as fichier:
                    fichier.write("\n".join(lignes) + "\n")
            except OSError:
                pass

    def verifier(condition: bool, texte: str) -> None:
        nonlocal echecs
        echecs += 0 if condition else 1
        noter(f"{'OK    ' if condition else 'ÉCHEC '} {texte}")

    dossier = dossier_exemples()
    fichiers = sorted(dossier.glob(f"*{EXTENSION}")) if dossier.is_dir() else []
    verifier(traducteur.charger(LANGUE_PAR_DEFAUT), f"langue par défaut dans {dossier_locales()}")
    verifier((dossier_themes() / "style.qss").is_file(), f"thèmes dans {dossier_themes()}")
    verifier(bool(fichiers), f"{len(fichiers)} exemples dans {dossier}")
    verifier(icone_application().is_file(), f"icône {icone_application().name}")

    verifier((dossier_cours() / LANGUE_PAR_DEFAUT).is_dir() and len(list((dossier_cours() / LANGUE_PAR_DEFAUT).glob("*.html"))) >= 12, f"fiches de cours dans {dossier_cours()}")

    for module in ("scipy.integrate", "openpyxl", "cv2", "pypdfium2"):
        try:
            importlib.import_module(module)
            verifier(True, f"module {module}")
        except Exception as erreur:  # noqa: BLE001
            verifier(False, f"module {module} : {type(erreur).__name__} : {erreur}")

    for fichier in fichiers:
        try:
            etude = lancer_etude(charger(str(fichier)).mecanisme)
            verifier(etude.complet, f"{fichier.name:34s} {etude.type_etude:12s} {etude.nb_instants:5d} instants")
        except Exception as erreur:  # le but est de tout signaler
            verifier(False, f"{fichier.name} : {type(erreur).__name__} : {erreur}")

    # dynamique : chaque intégrateur proposé, sur un pendule
    try:
        from .modele import bibliotheque
        from .modele.etude import METHODES

        for methode in METHODES:
            pendule = bibliotheque.pendule_simple()
            pendule.etude.duree, pendule.etude.methode = 0.5, methode
            etude = lancer_etude(pendule)
            verifier(etude.complet and etude.methode == methode, f"dynamique, intégrateur {methode}")
    except Exception as erreur:  # noqa: BLE001
        verifier(False, f"dynamique : {type(erreur).__name__} : {erreur}")

    # export Excel et détection des formes d'une photo
    try:
        import tempfile

        from .fichiers.excel import exporter_excel

        with tempfile.TemporaryDirectory() as dossier_temporaire:
            chemin = os.path.join(dossier_temporaire, "autotest.xlsx")
            etude = lancer_etude(charger(str(fichiers[0])).mecanisme) if fichiers else None
            ecrites = exporter_excel(etude, chemin) if etude is not None else 0
            from openpyxl import load_workbook

            verifier(ecrites > 0 and load_workbook(chemin).active.max_row == ecrites + 1, f"export Excel ({ecrites} lignes)")
    except Exception as erreur:  # noqa: BLE001
        verifier(False, f"export Excel : {type(erreur).__name__} : {erreur}")
    try:
        import cv2
        import numpy as np

        from .vision import detecter

        image = np.full((300, 400, 3), 255, np.uint8)
        cv2.line(image, (50, 250), (200, 60), (20, 20, 20), 5)
        cv2.line(image, (200, 60), (350, 250), (20, 20, 20), 5)
        cv2.circle(image, (200, 200), 45, (20, 20, 20), 3)
        detection = detecter(cv2.imencode(".png", image)[1].tobytes())
        verifier(len(detection.segments) == 2 and len(detection.disques()) == 1, f"détection sur une photo ({len(detection.segments)} traits, {len(detection.disques())} disque)")
    except Exception as erreur:  # noqa: BLE001
        verifier(False, f"détection : {type(erreur).__name__} : {erreur}")

    try:
        application = creer_application([])
        theme.appliquer("sombre")
        from .ui.fenetre_principale import FenetrePrincipale

        fenetre = FenetrePrincipale(persistant=False)
        fenetre.resize(1280, 800)
        ouvert = bool(fichiers) and fenetre.ouvrir_exemple(str(fichiers[0]))
        fenetre.lancer_etude()
        fenetre.attendre_calcul()
        application.processEvents()
        fenetre.lecteur.arreter()
        image = fenetre.vue.image(1.0)
        verifier(ouvert and fenetre.doc.resultats is not None, "interface : exemple ouvert et calculé dans la fenêtre")
        verifier(not image.isNull() and image.width() > 0, f"interface : schéma dessiné ({image.width()} × {image.height()} px)")
        # les ajouts de la fusion : schéma importé d'un PDF, représentation 3D, rapport PDF
        import tempfile

        from PySide6.QtCore import QMarginsF, QPointF
        from PySide6.QtGui import QPageLayout, QPageSize, QPainter, QPdfWriter, QPen

        with tempfile.TemporaryDirectory() as dossier_temporaire:
            schema = os.path.join(dossier_temporaire, "schema.pdf")
            ecrivain = QPdfWriter(schema)
            ecrivain.setPageLayout(QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Landscape, QMarginsF(0, 0, 0, 0)))
            peintre = QPainter(ecrivain)
            peintre.setPen(QPen(Qt.black, 40))
            peintre.drawLine(QPointF(0, 0), QPointF(ecrivain.width(), ecrivain.height()))
            peintre.end()
            fond = fenetre.importer_photo(schema) and fenetre.doc.mecanisme.fond
            verifier(bool(fond) and fond.largeur_px > 0, f"import d'un schéma en PDF ({fond.largeur_px if fond else 0} px de large)")
            fenetre.vue.choisir_outil("selection")
            fenetre.transformer_en_3d()
            application.processEvents()
            verifier(fenetre.doc.mecanisme.modele3d is not None and fenetre.page3d.vue.boite() is not None, "représentation 3D construite")
            rapport_pdf = os.path.join(dossier_temporaire, "rapport.pdf")
            ecrit = fenetre.exporter_rapport(rapport_pdf)
            import pypdfium2

            document = pypdfium2.PdfDocument(rapport_pdf) if ecrit else None
            pages = len(document) if document is not None else 0
            texte = document[0].get_textpage().get_text_range() if pages else ""
            if document is not None:
                document.close()
            verifier(pages >= 2, f"rapport PDF ({pages} pages)")
            # un texte écrit en contours (police non embarquable) ne se sélectionne plus dans le PDF
            verifier("CRASKINE" in texte and tr("rapport.titre") in texte, "rapport PDF : texte sélectionnable")
        verifier(not traducteur.cles_manquantes, "interface : tous les textes sont traduits")
        fenetre.doc.modifie = False
        fenetre.close()
        detruire_fenetre(fenetre)
    except Exception as erreur:
        verifier(False, f"interface : {type(erreur).__name__} : {erreur}")
        noter(traceback.format_exc())

    noter("Tout est en ordre." if not echecs else f"{echecs} vérification(s) en échec.")
    return 1 if echecs else 0


def detruire_fenetre(fenetre) -> None:
    """Détruit la fenêtre tant que l'application Qt existe encore.

    Sans cela, la fin de l'interpréteur Python libère l'application et la
    fenêtre dans un ordre quelconque : si l'application part la première, la
    destruction des panneaux (scènes des courbes, minuteries) fait planter le
    programme au moment de quitter (« Python a quitté de manière imprévue »).
    """
    from PySide6.QtCore import QCoreApplication, QEvent

    fenetre.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    QCoreApplication.processEvents()


def auto_test_solveur() -> None:
    """Vérifie le solveur sur une bielle-manivelle dont la position est connue exactement.

    Manivelle r = 50 mm, bielle l = 150 mm, réglée à 60° : le piston doit être
    en x = r·cos θ + √(l² − r²·sin² θ). Lève ``RuntimeError`` en cas d'écart.
    C'est l'auto-test que CRASKINE 1.1 exécutait à chaque démarrage.
    """
    import math

    from .calcul import regler_liaison, residu_de_fermeture
    from .modele import bibliotheque

    m = bibliotheque.bielle_manivelle()
    theta = math.radians(60.0)
    if not regler_liaison(m, "L1", theta) or residu_de_fermeture(m) > 1e-9:
        raise RuntimeError("le mécanisme d'essai ne se referme pas")
    r, l = 0.05, 0.15
    attendu = r * math.cos(theta) + math.sqrt(l * l - (r * math.sin(theta)) ** 2)
    x, _ = m.position_liaison(m.liaisons["L3"])  # articulation bielle-piston
    if abs(x - attendu) > 1e-8:
        raise RuntimeError(f"écart de {abs(x - attendu):.2e} m sur la position du piston")


def demarrer(ecran, options: argparse.Namespace, application: QApplication):
    """Lancement pas à pas, chaque étape affichée sur l'écran de démarrage ; retourne la fenêtre principale."""
    etapes = []

    def preferences() -> None:
        reglages = QSettings(__organisation__, __app_name__)
        langue = options.langue or str(reglages.value("langue", LANGUE_PAR_DEFAUT))
        if not traducteur.charger(langue):
            traducteur.charger(LANGUE_PAR_DEFAUT)
        installer_traduction_qt(application, traducteur.langue)
        traducteur.abonner(lambda: installer_traduction_qt(application, traducteur.langue))
        theme.appliquer(options.theme or str(reglages.value("theme", THEME_PAR_DEFAUT)))

    def noyau() -> None:
        from .calcul import SystemeMecanique
        from .modele import bibliotheque

        SystemeMecanique(bibliotheque.quatre_barres())

    fenetre_construite = {}

    def interface() -> None:
        from .ui.fenetre_principale import FenetrePrincipale

        fenetre_construite["f"] = FenetrePrincipale()

    def exemples() -> None:
        dossier = dossier_exemples()
        if not (dossier.is_dir() and any(dossier.iterdir())):
            raise RuntimeError(f"aucun exemple dans {dossier}")
        if not (dossier_cours() / traducteur.langue).is_dir() and not (dossier_cours() / LANGUE_PAR_DEFAUT).is_dir():
            raise RuntimeError("fiches de cours introuvables")

    def disposition() -> None:
        fenetre = fenetre_construite["f"]
        fenetre.vue.demander_ajustement()

    etapes = [
        ("demarrage.preferences", preferences),
        ("demarrage.noyau", noyau),
        ("demarrage.autotest", auto_test_solveur),
        ("demarrage.interface", interface),
        ("demarrage.exemples", exemples),
        ("demarrage.disposition", disposition),
    ]
    for i, (cle, operation) in enumerate(etapes):
        ecran.etape(tr(cle) + "…", i / len(etapes))
        try:
            operation()
        except Exception as erreur:  # le démarrage continue : l'alerte est montrée et journalisée
            ecran.signaler(str(erreur))
            logging.getLogger(journal.NOM).warning("démarrage — %s : %s", cle, erreur)
        ecran.etape(tr(cle) + "…", (i + 1) / len(etapes))
    if "f" not in fenetre_construite:  # l'interface elle-même a échoué : dernière tentative, sans filet
        from .ui.fenetre_principale import FenetrePrincipale

        fenetre_construite["f"] = FenetrePrincipale()
    ecran.etape(tr("demarrage.alerte", message=ecran.alerte) if ecran.alerte else tr("demarrage.pret"), 1.0)
    return fenetre_construite["f"]


def lancer(argv: Optional[List[str]] = None) -> int:
    """Point d'entrée : écran de démarrage, fenêtre principale, page d'accueil, boucle d'événements."""
    options = _arguments(list(sys.argv[1:] if argv is None else argv))
    journal.configurer()
    if options.autotest:
        return autotest(options.rapport)

    application = creer_application()
    traducteur.charger(options.langue or str(QSettings(__organisation__, __app_name__).value("langue", LANGUE_PAR_DEFAUT)))

    from .ui.accueil import EcranDemarrage

    ecran = EcranDemarrage()
    ecran.show()
    ecran.raise_()
    application.processEvents()
    fenetre = demarrer(ecran, options, application)

    def afficher_erreur(titre: str, detail: str) -> None:
        boite = QMessageBox(fenetre)
        boite.setIcon(QMessageBox.Critical)
        boite.setWindowTitle(__app_name__)
        boite.setText(tr("erreur.imprevue"))
        chemin = journal.chemin_journal()
        boite.setInformativeText(f"{titre}\n\n{tr('erreur.journal', chemin=str(chemin))}" if chemin else titre)
        boite.setDetailedText(detail)
        boite.exec()

    journal.installer_capture(afficher_erreur)
    ecran.attendre()
    if options.fichier:
        fenetre.show()
        fenetre.ouvrir(options.fichier)
    else:
        fenetre.accueillir()
        fenetre.show()
    fenetre.raise_()
    fenetre.activateWindow()
    ecran.terminer()
    code = application.exec()
    detruire_fenetre(fenetre)
    return code
