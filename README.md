# CRASKINE

**CRASKINE : Create, Analyze and Simulate a Kinematic Diagram.**

CRASKINE est une application d'ingénierie mécanique écrite en Python. Elle permet de
**dessiner** le schéma cinématique d'un mécanisme plan, de **valider** sa mobilité et son
isostatisme, de **calculer** sa cinématique, sa statique (PFS) et sa dynamique (PFD), d'en
**tracer** les résultats, de le **voir en 3D** et d'en **éditer un rapport**.

![CRASKINE, thème sombre : bielle-manivelle en étude dynamique](docs/images/craskine_sombre.png)

CRASKINE 2.0 réunit deux applications : **CRASKINE 1.1**, application web d'une seule page
(écran de démarrage animé, identité visuelle, esquisse, assistant de correction,
trajectoires, rapport), et **Sikax**, application de bureau PySide6 (moteur de calcul,
validation de l'isostatisme, bibliothèque de liaisons, études, courbes, fichiers). Le
résultat est une seule application de bureau : l'identité et l'accueil de CRASKINE, le
moteur et l'espace de travail de Sikax, et les fonctions des deux. Les projets de
CRASKINE 1.1 (`.craskine` de l'application web, `.solve`) et de Sikax (`.sikax`) s'ouvrent
directement.

| Besoin du cahier des charges | Dans CRASKINE |
|---|---|
| Écran de démarrage, animation, identité | Démarrage animé et page d'accueil de CRASKINE (projets récents, exemples, prise en main) ; couleurs et typographie de CRASKINE 1.1 ; logo « CR » dans la barre supérieure et en icône Windows, absent de l'animation d'accueil |
| Schéma cinématique 2D | Outils de dessin à la souris (barre, point, cercle, rectangle, polygone régulier, arc), arbre du modèle, panneau de propriétés |
| Bibliothèque de liaisons | Pivot, glissière, encastrement, ponctuelle, engrenages (extérieur, intérieur, crémaillère), came-poussoir ; modèle spatial de chaque liaison (pivot glissant, rotule, appui plan…) |
| Mobilité et hyperstatisme | Panneau *Validation* : `m`, `h`, détail du calcul, graphe des liaisons, dans le plan **et** dans l'espace |
| Assistant de correction | Constats (mécanisme libre, surpiloté, hyperstatique, non assemblé, position singulière…) et corrections **vérifiées sur une copie** avant d'être proposées, appliquées en aperçu |
| Études et torseurs | Statique (PFS, en une position ou en balayage), cinématique, dynamique (PFD) ; torseurs de liaison, efforts moteurs, énergie |
| Courbes | Onglet *Courbes* par type d'étude (**Cinématique**, **Statique**, **Dynamique**) : objet, grandeur, axe horizontal (temps, angle ou toute autre grandeur), plusieurs courbes, affichage, couleurs, curseur synchronisé avec l'animation, export **PNG** et **CSV** ; uniquement des résultats calculés |
| Trajectoires | Outil *Tracer* (`T`) : la trajectoire d'un point quelconque d'un solide, tableau en direct, export CSV |
| Cotations de contrôle | Outil *Cotation* (`Maj+D`) : une distance mesurée, jamais imposée ; minimum, maximum et course au cours du mouvement |
| Transformer en 3D | Onglet *Vue 3D* : solides, axes et liaisons en volume, rotation, zoom, déplacement, vue éclatée, isolement d'une pièce ; dimensions proposées **à confirmer** (rien n'est inventé en silence), retour au 2D à tout moment |
| Rapport | *Fichier → Rapport d'analyse (PDF)* (`Ctrl+Maj+R`) : schéma, solides, liaisons, mobilité, torseurs, courbes, trajectoires, cotations, 3D, diagnostic |
| Import de schémas | Photo **ou PDF** en fond (rendu hors ligne), étalonnage par deux clics, détection automatique des barres, disques et pivots |
| Enregistrer, ouvrir, exporter | Format `.craskine` (JSON) version 3, lecteur à diagnostics complets, écriture atomique ; export Excel (`.xlsx`) avec graphiques, image PNG ou SVG |
| Exemples | Quatorze mécanismes de référence (bielle-manivelle, quatre barres, came, engrenages, train épicycloïdal…) |
| Prise en main | Tutoriel animé (`F1`), fiches de cours et boutons « ? » (`Maj+F1`) |
| Langue | Français par défaut, anglais fourni, fichiers `locales/*.json` |
| Distribution Windows | Dossier `CRASKINE.exe` + bibliothèques + `locales/` + `resources/`, fabriqué par PyInstaller |

## Télécharger CRASKINE pour Windows

La version prête à l'emploi est sur la page des versions :
**<https://github.com/wiokitobubu/craskine/releases/latest>**

Téléchargez l'archive `CRASKINE-…-windows.zip`, décompressez-la et lancez `CRASKINE.exe`. Il
n'y a rien à installer. Le reste de cette page s'adresse à qui veut lire ou modifier le
code.

## 1. Installation et lancement (VS Code)

Il faut Python 3.9 ou plus récent (testé en 3.9 et 3.13).

```powershell
# dans le dossier du projet (celui qui contient main.py)
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Sous macOS ou Linux, la deuxième ligne devient `source .venv/bin/activate`.

Dans VS Code : *Fichier → Ouvrir le dossier*, choisir l'interpréteur `.venv`, puis `F5`
(configuration « CRASKINE »). Trois configurations de lancement et quatre tâches sont fournies
dans `.vscode/`.

```text
python main.py projet.craskine   ouvre un projet (.craskine, .sikax, .solve)
python main.py --theme clair     démarre en thème clair
python main.py --langue en       démarre en anglais
python main.py --autotest        vérifie l'installation sans ouvrir de fenêtre
```

## 2. Prise en main

![Page d'accueil de CRASKINE](docs/images/craskine_accueil.png)

CRASKINE démarre sur son animation, puis sur la **page d'accueil** : nouveau projet,
ouverture, import d'un schéma, projets récents et exemples. *Es-tu nouveau sur CRASKINE ?*
lance le **tutoriel** : la fenêtre s'assombrit, l'outil présenté est mis en lumière, et un
panneau montre une courte animation et deux ou trois consignes. On revient à l'accueil par
*Aide → Accueil* (`Ctrl+Maj+H`), au tutoriel par `F1`.

Le plus simple est de partir d'un exemple, *Bielle-manivelle* par exemple, puis `F5` pour
lancer l'étude.

Pour construire un mécanisme soi-même :

1. **Dessiner les solides.** Outil *Solide* (`B`) : un clic par point, `Entrée` ou
   double-clic pour terminer. *Rectangle* (`Maj+R`, deux coins), *Polygone régulier*
   (`Maj+P`, centre puis sommet ; touches `3` à `9` pour le nombre de côtés) et *Arc*
   (`Maj+A`, centre, début, fin) créent des solides à contour ; dans la barre d'outils, elles
   partagent un bouton (appui long ou clic droit pour choisir). Les points du bâti se posent
   avec l'outil *Point* (`P`) sans rien sélectionner. Avec *Pivots automatiques* (activé par
   défaut), un solide qui part d'un point existant y est articulé d'office.
2. **Poser les liaisons.** Outils *Pivot*, *Glissière*, *Encastrement*, *Ponctuelle*
   (`1` à `4`) : cliquer sur un point. La liaison relie les deux solides présents à cet
   endroit, ou le solide et le bâti. Pour une glissière ou une ponctuelle, glisser la
   souris oriente l'axe. Plus rapide : cliquer **n'importe où sur un premier solide, puis
   sur un second** ; les points manquants sont créés sur les deux solides.
3. **Valider.** Le panneau *Validation* donne en continu `m` et `h`, le détail du calcul
   (`Ic`, `Ec`, rang) et le graphe des liaisons. La colonne *Modèle spatial* permet de
   choisir comment chaque liaison est réalisée dans l'espace et de voir l'hyperstatisme
   réel évoluer. L'onglet **Assistant** (`Ctrl+Maj+A`) explique ce qui ne va pas et propose
   des corrections déjà vérifiées : *Appliquer* les montre aussitôt, *Garder* ou *Annuler*
   tranche.

   ![Validation d'un quatre barres, thème clair](docs/images/craskine_clair.png)

4. **Cercles, cames, engrenages.** Outil *Cercle* (`D`) : clic au centre, glisser jusqu'au
   rayon. Posé sur un point d'un solide, le cercle s'ajoute à ce solide (came
   excentrique). Outil *Came* (`K`) : cliquer le cercle de la came, puis la pointe du
   poussoir. Outil *Engrenage* (`E`) : cliquer deux roues articulées par des pivots (ou une
   roue et une crémaillère) ; nombres de dents, module, angle de pression et rendement se
   règlent dans les propriétés.
5. **Charger et motoriser.** Outils *Force* (`F`), *Couple* (`C`), *Ressort* (`R`),
   *Moteur* (`O`). Masse et inertie se règlent dans les propriétés de chaque solide ; le
   bouton *Calculer G et l'inertie* les déduit d'une masse répartie sur les barres.
6. **Étudier.** Onglet *Étude* : statique, cinématique ou dynamique, puis *Lancer l'étude*
   (`F5`). L'animation démarre. L'onglet **Courbes** se lit par type d'étude : choisir un
   objet (point, solide, liaison, moteur), une grandeur et l'axe horizontal, puis *Ajouter
   la courbe* ; chaque courbe se montre, se cache ou change de couleur. Un bouton de type
   d'étude sans résultat propose de lancer ce calcul. L'onglet *Efforts* donne les torseurs
   des liaisons à l'instant affiché.
7. **Suivre des points, coter.** Outil *Tracer* (`T`) : cliquer un point d'un solide, sa
   trajectoire se dessine pendant l'animation (onglet *Trajectoires*). Outil *Cotation*
   (`Maj+D`) : deux clics ; posée sur des points de solides, la cote les suit et donne sa
   course sur les résultats.
8. **Voir en 3D.** *Transformer en 3D* (`Ctrl+3`) : chaque solide devient une barre, une
   plaque, un disque ou un bloc ; épaisseurs, largeurs, couches et diamètres d'axes sont
   proposés et restent translucides tant qu'ils ne sont pas confirmés. Le mouvement affiché
   est celui calculé en 2D ; il n'y a pas de dynamique 3D.

   ![Vue 3D d'une bielle-manivelle](docs/images/craskine_3d.png)

9. **Rendre compte.** *Fichier → Rapport d'analyse (PDF)* (`Ctrl+Maj+R`), *Exporter les
   résultats (Excel)* (`Ctrl+E`), *Exporter le schéma en image*.

**Partir d'un schéma existant.** *Fichier → Importer une photo de schéma* (`Ctrl+Maj+I`) :
une photo (JPG, PNG…) ou la première page d'un **PDF** s'affiche en transparence sous la
grille. Cliquer deux points dont on connaît la distance, puis la saisir en mm : l'échelle
est réglée. *Modèle → Photo de fond → Détecter les formes* propose ensuite les barres, les
disques et les pivots reconnus, à corriger à la main. L'image est enregistrée dans le
projet.

Les boutons **« ? »** des panneaux donnent une définition en deux lignes ; un clic ouvre la
fiche de cours correspondante dans l'onglet *Cours* (`Maj+F1`).

### Raccourcis

| Touche | Action | Touche | Action |
|---|---|---|---|
| `S` | Sélectionner | `F5` | Lancer l'étude |
| `M` | Manipuler le mécanisme | `Espace` | Lire / mettre en pause |
| `B` | Solide (barre) | `A` | Ajuster la vue |
| `P` | Point | `G` | Grille |
| `D` | Cercle (disque, came) | `Maj+R` `Maj+P` `Maj+A` | Rectangle, polygone, arc |
| `1` `2` `3` `4` | Pivot, glissière, encastrement, ponctuelle | `Maj+D` | Cotation de contrôle |
| `E` `K` | Engrenage, came | `T` | Tracer une trajectoire |
| `F` `C` `R` `O` | Force, couple, ressort, moteur | `Ctrl+3` | Transformer en 3D |
| `Ctrl+Maj+A` | Assistant de correction | `Ctrl+Maj+R` | Rapport PDF |
| `Ctrl+E` | Exporter vers Excel | `Ctrl+Maj+I` | Importer une photo ou un PDF |
| `Ctrl+T` | Thème sombre / clair | `Ctrl+Maj+H` | Page d'accueil |
| `F1` | Tutoriel | `Maj+F1` | Fiches de cours |
| `Échap` | Abandonner, revenir à la sélection | `Ctrl+Z` / `Ctrl+Y` | Annuler / rétablir |
| `Suppr` | Supprimer | | |

Molette : zoom. Clic droit maintenu ou bouton du milieu : déplacer la vue.

## 3. Arborescence du projet

```text
craskine/                          dossier à ouvrir dans VS Code
├── main.py                        point d'entrée
├── requirements.txt               dépendances d'exécution
├── requirements-dev.txt           + tests et PyInstaller
├── pyproject.toml
│
├── craskine/                      le paquet Python
│   ├── application.py             démarrage : Qt, langue, thème, écran animé, fenêtre
│   ├── chemins.py                 où trouver locales/ et resources/ (source ou .exe)
│   ├── journal.py                 journal technique, capture des erreurs imprévues
│   ├── geometrie/                 vecteurs, pose d'un solide, maillage3d.py (volumes)
│   ├── physique/                  torseur.py, unites.py
│   ├── util/                      expression.py (formules du temps, sans eval)
│   ├── modele/                    LE MODÈLE MÉCANIQUE
│   │   ├── solide.py              Solide, Point, Cercle, Inertie
│   │   ├── liaisons.py            Liaison + Pivot, Glissiere, Encastrement, Ponctuelle, Engrenage, Came
│   │   ├── contacts.py            géométrie des engrenages et des cames
│   │   ├── fond.py                photo de fond et son étalonnage
│   │   ├── catalogue_spatial.py   liaisons normalisées 3D
│   │   ├── actions.py             Force, Couple, Ressort
│   │   ├── moteur.py, lois.py     moteurs et lois de mouvement
│   │   ├── etude.py               réglages de l'étude
│   │   ├── traces.py              points suivis (trajectoires)
│   │   ├── cotations.py           cotations de contrôle
│   │   ├── geometrie3d.py         dimensions de la représentation 3D
│   │   ├── scene3d.py             la scène 3D : pièces, axes, socles, rails
│   │   ├── mecanisme.py           Mecanisme : le conteneur
│   │   └── bibliotheque.py        mécanismes de référence
│   ├── calcul/                    LE MOTEUR DE CALCUL
│   │   ├── contraintes.py         équations de liaison
│   │   ├── systeme.py             mise en équations
│   │   ├── topologie.py           mobilité, hyperstatisme, graphe
│   │   ├── assemblage.py          résolution en position
│   │   ├── cinematique.py         étude cinématique + efforts, points morts
│   │   ├── statique.py            PFS, position d'équilibre
│   │   ├── dynamique.py           PFD, intégration (SciPy solve_ivp)
│   │   ├── traces.py              cinématique exacte des points suivis
│   │   ├── assistant.py           constats et corrections vérifiées
│   │   └── resultats.py           grandeurs calculées
│   ├── fichiers/                  LES FICHIERS .craskine
│   │   ├── lecture.py             lecteur robuste
│   │   ├── ecriture.py            écriture atomique
│   │   ├── diagnostics.py         rapport d'anomalies
│   │   ├── migrations.py          anciens formats
│   │   ├── import_web.py          projets de CRASKINE 1.1
│   │   ├── pdf.py                 schéma fourni en PDF
│   │   └── excel.py               export des résultats en .xlsx
│   ├── vision/                    detection.py : traits et cercles d'une photo (OpenCV)
│   ├── i18n/                      traducteur.py
│   └── ui/                        L'INTERFACE
│       ├── fenetre_principale.py
│       ├── document.py            modèle ouvert, sélection, annuler/rétablir, résultats
│       ├── marque.py              identité : nom, devise, logo, polices
│       ├── rapport.py             rapport d'analyse PDF
│       ├── aide.py                boutons « ? » vers les fiches de cours
│       ├── accueil/               écran de démarrage animé, page d'accueil, bandeau
│       ├── theme/                 gestionnaire des thèmes clair et sombre
│       ├── schema/                vue.py, rendu.py, outils.py
│       ├── vue3d/                 vue.py (rendu 3D), page.py (dimensions)
│       ├── panneaux/              arbre, propriétés, étude, validation, assistant, courbes, trajectoires…
│       ├── tutoriel/              superposition, étapes, animations
│       ├── dialogues/             à propos, compte rendu de lecture, détection
│       └── widgets/               champs de saisie avec unités
│
├── locales/                       fr.json (référence), en.json
├── resources/
│   ├── icons/                     craskine_logo.png (logo officiel), craskine.ico, craskine.png
│   ├── themes/                    style.qss, clair.json, sombre.json
│   ├── exemples/                  quatorze projets .craskine (dont came, engrenages, épicycloïdal)
│   ├── cours/                     fiches de cours, fr/ et en/
│   └── tutoriel/                  animations GIF facultatives du tutoriel
├── tests/                         plus de 750 tests
├── packaging/                     craskine.spec, build_windows.ps1, craskine.iss
├── outils/                        génération de l'icône, des exemples et des captures
└── docs/                          architecture, théorie, format, distribution
```

Les couches `modele`, `calcul` et `fichiers` n'importent jamais Qt. On peut donc s'en
servir dans un script :

```python
from craskine.modele import Mecanisme, LoiMouvement
from craskine.calcul import analyser_topologie, lancer_etude

m = Mecanisme()
manivelle = m.creer_barre([(0, 0), (0.03, 0.04)])
bielle = m.creer_barre([(0.03, 0.04), (0.16, 0)])
pivot = m.creer_liaison_en("pivot", 0, 0, "S0", manivelle.id)
m.creer_liaison_en("pivot", 0.03, 0.04, manivelle.id, bielle.id)
m.creer_liaison_en("ponctuelle", 0.16, 0, "S0", bielle.id)
m.creer_moteur(pivot.id, LoiMouvement("vitesse_constante", {"vitesse": 6.28}))

bilan = analyser_topologie(m)                 # bilan.mobilite == 1, bilan.hyperstatisme == 0
resultats = lancer_etude(m)                   # étude cinématique par défaut
print(resultats.valeurs("point/S2/P2/x"))     # abscisse de l'extrémité de la bielle
```

## 4. Langue

Tous les textes de l'interface sont dans `locales/fr.json`, rangés par rubriques. Le code
ne contient que des clés : `tr("action.ouvrir")`. Pour ajouter une langue, copier
`fr.json` sous un autre nom (par exemple `es.json`), traduire les valeurs et changer
`_meta.langue` : elle apparaît dans *Affichage → Langue* au prochain démarrage. Une clé
non traduite retombe sur le français. Un test vérifie que chaque langue est complète.

## 5. Tests

```powershell
pip install -r requirements-dev.txt
python -m pytest
```

La suite compare le moteur de calcul à des solutions connues (bielle-manivelle
analytique, périodes de pendule, échelle qui glisse, réactions de poutres, course d'un
piston), vérifie le PFS et le PFD solide par solide, soumet le lecteur de fichiers à des
milliers de documents altérés, ouvre de vrais projets de CRASKINE 1.1, et pilote
l'interface sans écran (outils, courbes, vue 3D, assistant, rapport PDF), y compris par
des suites d'actions aléatoires.

## 6. Distribution Windows

```powershell
packaging\build_windows.bat
```

fabrique `dist\CRASKINE\` (l'exécutable, ses bibliothèques, `locales\` et `resources\`), la
contrôle, puis en fait une archive. Chaque version publiée sur GitHub est fabriquée et
testée par l'intégration continue sur Windows. Le détail est dans
[docs/DISTRIBUTION_WINDOWS.md](docs/DISTRIBUTION_WINDOWS.md).

## 7. Limites de cette version

- Mécanismes **plans**. La vue 3D est une **représentation** du mouvement calculé en 2D :
  pas de solveur ni de dynamique spatiale.
- Les dimensions 3D proposées (épaisseurs, largeurs, diamètres) sont des valeurs
  courantes de bureau d'études, signalées *à confirmer* tant que l'utilisateur ne les a
  pas validées ; CRASKINE n'invente pas de géométrie absente du schéma.
- Les liaisons sont **parfaites et bilatérales** : pas de frottement sec, pas de jeu ; une
  ponctuelle ou un contact de came retient dans les deux sens (un changement de signe de
  l'effort normal est signalé comme un décollement). Seuls les engrenages peuvent avoir
  un rendement.
- Les cames sont **circulaires** (disque excentrique) ; pas de profil quelconque, pas de
  courroies ni de chaînes. Les engrenages sont droits, à denture droite.
- La détection des formes sur une photo est une **aide** : elle reconnaît bien un schéma
  net, moins bien un croquis à main levée ; le résultat se corrige à la main.
- Un mécanisme **hyperstatique** est calculé, mais la répartition des efforts entre
  liaisons surabondantes n'est pas unique sans modèle de déformation : CRASKINE donne la
  solution de norme minimale et le dit.

## 8. Documentation

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) : organisation du code, la fusion de CRASKINE 1.1 et de Sikax, comment l'étendre.
- [docs/THEORIE.md](docs/THEORIE.md) : équations utilisées par le moteur de calcul.
- [docs/FORMAT_FICHIER.md](docs/FORMAT_FICHIER.md) : format `.craskine` et règles du lecteur.
- [docs/DISTRIBUTION_WINDOWS.md](docs/DISTRIBUTION_WINDOWS.md) : fabrication de l'application Windows.

L'organisation du logiciel s'inspire du projet libre
[OpenMeca](https://gitlab.com/damien.andre/openmeca) de Damien André. Le moteur de
calcul est propre à CRASKINE.
