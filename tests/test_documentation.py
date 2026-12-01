"""La documentation dit vrai : ses exemples s'exécutent et ses liens existent."""

import re
from pathlib import Path

import pytest

from craskine.fichiers import depuis_json

RACINE = Path(__file__).resolve().parent.parent
DOCUMENTS = [RACINE / "README.md"] + sorted((RACINE / "docs").glob("*.md"))


def blocs(chemin, langage):
    return re.findall(rf"```{langage}\n(.*?)```", chemin.read_text(encoding="utf-8"), flags=re.S)


def test_exemple_de_script_du_readme():
    (script,) = blocs(RACINE / "README.md", "python")
    espace = {}
    exec(compile(script, "README.md", "exec"), espace)  # noqa: S102 - code du dépôt
    assert (espace["bilan"].mobilite, espace["bilan"].hyperstatisme) == (1, 0)
    resultats = espace["resultats"]
    assert resultats.type_etude == "cinematique" and resultats.complet
    assert resultats.valeurs("point/S2/P2/x").size == resultats.nb_instants > 100
    assert resultats.valeurs("point/S2/P2/y") == pytest.approx(0.0, abs=1e-9)  # guidée par la ponctuelle


def test_exemple_de_fichier_de_la_documentation():
    exemple = blocs(RACINE / "docs" / "FORMAT_FICHIER.md", "json")[0]  # le projet complet ; les suivants sont des extraits
    resultat = depuis_json(exemple)
    assert not resultat.rapport.erreurs and not resultat.rapport.avertissements
    assert resultat.mecanisme.titre == "Pendule simple" and list(resultat.mecanisme.liaisons) == ["L1"]


@pytest.mark.parametrize("document", DOCUMENTS, ids=lambda p: p.name)
def test_liens_et_chemins_cites(document):
    texte = document.read_text(encoding="utf-8")
    for cible in re.findall(r"\]\(([^)#]+)\)", texte):
        if "://" not in cible:
            assert (document.parent / cible).exists(), f"lien cassé : {cible}"
    # fichiers et dossiers du projet cités entre accents graves
    for chemin in re.findall(r"`((?:craskine|tests|packaging|resources|locales|outils|docs)/[\w./-]+)`", texte):
        assert (RACINE / chemin.rstrip("/")).exists(), f"chemin cité inexistant : {chemin}"


def test_arborescence_du_readme():
    """Chaque fichier nommé dans l'arborescence du README existe réellement."""
    (arbre,) = [b for b in blocs(RACINE / "README.md", "text") if "├── craskine/" in b]
    attendus = [
        "main.py", "requirements.txt", "requirements-dev.txt", "pyproject.toml",
        "craskine/application.py", "craskine/chemins.py", "craskine/journal.py",
        "craskine/physique/torseur.py", "craskine/physique/unites.py", "craskine/util/expression.py",
        "craskine/modele/solide.py", "craskine/modele/liaisons.py", "craskine/modele/catalogue_spatial.py",
        "craskine/modele/actions.py", "craskine/modele/moteur.py", "craskine/modele/lois.py", "craskine/modele/etude.py",
        "craskine/modele/mecanisme.py", "craskine/modele/bibliotheque.py", "craskine/modele/contacts.py", "craskine/modele/fond.py",
        "craskine/calcul/contraintes.py", "craskine/calcul/systeme.py", "craskine/calcul/topologie.py",
        "craskine/calcul/assemblage.py", "craskine/calcul/cinematique.py", "craskine/calcul/statique.py",
        "craskine/calcul/dynamique.py", "craskine/calcul/resultats.py",
        "craskine/fichiers/lecture.py", "craskine/fichiers/ecriture.py", "craskine/fichiers/diagnostics.py", "craskine/fichiers/migrations.py",
        "craskine/fichiers/excel.py", "craskine/vision/detection.py", "craskine/ui/aide.py",
        "craskine/i18n/traducteur.py", "craskine/ui/fenetre_principale.py", "craskine/ui/document.py",
        "craskine/ui/schema/vue.py", "craskine/ui/schema/rendu.py", "craskine/ui/schema/outils.py",
        "locales/fr.json", "locales/en.json", "resources/icons/craskine.ico", "resources/themes/style.qss",
        "packaging/craskine.spec", "packaging/build_windows.ps1", "packaging/craskine.iss",
        # la fusion avec CRASKINE 1.1
        "craskine/modele/traces.py", "craskine/modele/cotations.py", "craskine/modele/geometrie3d.py", "craskine/modele/scene3d.py",
        "craskine/geometrie/maillage3d.py", "craskine/calcul/traces.py", "craskine/calcul/assistant.py",
        "craskine/fichiers/import_web.py", "craskine/fichiers/pdf.py", "craskine/ui/marque.py", "craskine/ui/rapport.py",
        "resources/icons/craskine_logo.png",
    ]
    for chemin in attendus:
        assert (RACINE / chemin).exists(), chemin
        assert chemin.rsplit("/", 1)[-1].split(".")[0] in arbre, f"{chemin} absent de l'arborescence"
    assert len(list((RACINE / "resources" / "exemples").glob("*.craskine"))) == 14  # « quatorze projets »
