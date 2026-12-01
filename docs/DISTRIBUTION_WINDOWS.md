# Fabriquer la distribution Windows

Objectif : un **dossier d'application** que l'on copie ou que l'on installe, et qui
fonctionne sur un poste sans Python.

```text
dist\CRASKINE\
├── CRASKINE.exe            le programme : icône et numéro de version intégrés
├── runtime\             ses dépendances
│   ├── python312.dll
│   ├── PySide6\         Qt6Core.dll, Qt6Gui.dll, Qt6Widgets.dll, plugins\…
│   ├── numpy\ …
│   └── *.pyd, base_library.zip
├── locales\
│   ├── fr.json
│   └── en.json
└── resources\
    ├── icons\           craskine.ico, craskine.png…
    ├── themes\          style.qss, clair.json, sombre.json
    └── exemples\        *.craskine
```

`locales\` et `resources\` sont de vrais dossiers, à côté de l'exécutable : on peut y
corriger une traduction, retoucher une palette ou déposer un exemple sans rien refaire.

## En une commande

Sur un poste Windows avec Python 3.9 ou plus récent :

```powershell
packaging\build_windows.bat
```

Le script `packaging\build_windows.ps1` :

1. crée un environnement isolé `.venv-build` et y installe `requirements-dev.txt` ;
2. lance la suite de tests ;
3. lance PyInstaller avec `packaging\craskine.spec` ;
4. **contrôle le résultat** en exécutant `dist\CRASKINE\CRASKINE.exe --autotest`, qui vérifie
   sans rien afficher que les langues, les thèmes et les exemples sont trouvés, que
   chaque exemple se calcule et que la fenêtre se construit ;
5. produit `dist\CRASKINE-<version>-windows.zip`.

Options : `-SansTests`, `-Installateur`, `-Python <chemin>`.

## À la main

```powershell
python -m venv .venv-build
.venv-build\Scripts\activate
pip install -r requirements-dev.txt
pyinstaller packaging\craskine.spec --noconfirm --clean
dist\CRASKINE\CRASKINE.exe
```

Toujours fabriquer depuis un environnement qui ne contient **que** les dépendances de
CRASKINE : PyInstaller embarque ce qu'il trouve, et un environnement chargé (matplotlib,
pandas, PyTorch…) donnerait une distribution de plusieurs centaines de mégaoctets.
Les dépendances comprennent SciPy (intégrateurs de la dynamique), openpyxl (export
Excel), OpenCV sans interface (`opencv-python-headless`, détection des formes d'une
photo) et PDFium (`pypdfium2`, schémas fournis en PDF). La recette recueille
explicitement la bibliothèque native de PDFium, et l'auto-contrôle de l'exécutable
importe un PDF et écrit un rapport PDF : une distribution où PDFium manquerait échoue
à l'étape 4.

## La recette `craskine.spec`

Un fichier `.spec` est un script Python lu par PyInstaller. Celui de CRASKINE fait quatre
choses.

**Mode dossier.** `EXE(..., exclude_binaries=True)` suivi de `COLLECT(...)` : les
bibliothèques restent des fichiers séparés. C'est l'équivalent de `--onedir`. À l'inverse
de `--onefile`, rien n'est décompressé dans un dossier temporaire à chaque lancement :
le démarrage est immédiat et les antivirus ne s'alarment pas.

**Application graphique.** `console=False` : pas de fenêtre de terminal.
`icon=resources/icons/craskine.ico` : l'icône de l'exécutable (16 à 256 pixels).
`version=...` : le bloc affiché dans *Propriétés → Détails*, généré depuis
`craskine.__version__`.

**Disposition.** La variable `DISPOSITION` en tête du fichier :

| Valeur | Résultat |
|---|---|
| `"rangee"` (par défaut) | les DLL et modules vont dans `runtime\` ; la racine ne contient que `CRASKINE.exe`, `locales\` et `resources\` |
| `"plate"` | les DLL et modules sont posés directement à côté de `CRASKINE.exe`, comme le faisaient les anciennes versions de PyInstaller |

**Données.** Après `COLLECT`, la recette copie `locales/` et `resources/` à côté de
l'exécutable. Ils ne sont pas passés par `datas=` pour rester visibles et modifiables.

La liste `EXCLUS` écarte les paquets étrangers à CRASKINE (tkinter, matplotlib, pandas…) au
cas où l'environnement de fabrication ne serait pas neuf. SciPy n'y figure plus ; ses
intégrateurs, choisis par leur nom à l'exécution, sont déclarés dans `hiddenimports`. Aucun module de PySide6 n'y
figure : pyqtgraph en importe plusieurs, qui varient selon sa version, et un seul module
manquant empêche l'application de démarrer.

### Comment le programme retrouve ses fichiers

`craskine/chemins.py` cherche `locales` et `resources` :

1. dans le dossier désigné par la variable d'environnement `CRASKINE_RESSOURCES`, si elle existe ;
2. à côté de l'exécutable (`sys.executable`) quand l'application est figée ;
3. dans le dossier interne de PyInstaller (`sys._MEIPASS`) ;
4. à la racine du projet, en développement.

Le même code fonctionne donc depuis VS Code et depuis `CRASKINE.exe`. Si le dossier des
thèmes manque, l'application démarre avec ses couleurs par défaut.

## Installateur (facultatif)

Avec [Inno Setup 6](https://jrsoftware.org/isinfo.php) installé :

```powershell
packaging\build_windows.bat -Installateur
```

produit `dist\CRASKINE-<version>-setup.exe` : installation dans *Program Files* ou dans le
profil de l'utilisateur, raccourcis, désinstallation, et association des fichiers
`.craskine` (un double-clic sur un projet l'ouvre dans CRASKINE). La recette est
`packaging\craskine.iss`.

## Sans poste Windows

`.github/workflows/windows.yml` fait la même fabrication sur une machine Windows de
GitHub à chaque envoi sur la branche `main` ; l'archive se télécharge depuis la page de
l'exécution (compte GitHub nécessaire).

Pour la rendre publique, poser une étiquette de version :

```powershell
git tag v1.0.1
git push origin v1.0.1
```

Si les tests et la fabrication réussissent, l'archive est publiée dans une *Release* :
elle se télécharge alors sans compte depuis la page des versions du dépôt.

## Ce qui a été vérifié, et ce qui ne l'a pas été

PyInstaller ne fabrique que pour le système sur lequel il tourne. La distribution Windows
est donc fabriquée par l'intégration continue de GitHub (`.github/workflows/windows.yml`,
machine `windows-latest`) : toute la suite de tests, puis `build_windows.ps1`, puis
l'auto-contrôle de `CRASKINE.exe` (calcul de chaque exemple, fenêtre construite, import
d'un PDF, vue 3D, rapport PDF). Une étiquette de version ne publie l'archive que si tout
cela réussit. Sur macOS, la suite de tests et l'auto-contrôle passent avec Python 3.9.

Ce qui n'est **pas** vérifié automatiquement : l'usage à la main sur un poste Windows
réel (affichage à 125 % ou 150 %, double écran, antivirus, avertissement SmartScreen).
C'est à faire au premier essai ; l'auto-contrôle (`CRASKINE.exe --autotest --rapport
autotest.txt`) aide à diagnostiquer un poste où l'application ne démarre pas.

La disposition `"plate"` est réservée à Windows. Sur un disque insensible à la casse où
l'exécutable s'appelle `CRASKINE` sans extension (macOS), il entre en conflit avec le paquet
Python `craskine` ; la recette refuse donc cette combinaison.

## En cas de problème

| Symptôme | Piste |
|---|---|
| Rien ne se passe au lancement | Dans `craskine.spec`, passer `console=True`, refabriquer et lancer depuis un terminal pour lire l'erreur. Le journal est aussi dans `%LOCALAPPDATA%\CRASKINE\craskine.log`. |
| « Qt platform plugin "windows" » introuvable | Le dossier `runtime\PySide6\plugins\platforms` manque : refabriquer avec `--clean` depuis un environnement neuf. |
| Interface en anglais ou sans style | `locales\` ou `resources\themes\` n'est pas à côté de `CRASKINE.exe`. |
| Distribution énorme | L'environnement de fabrication contient d'autres paquets : repartir de `.venv-build`. |
| Antivirus qui bloque l'exécutable | Fréquent pour un `.exe` non signé ; signer l'exécutable (`signtool`) règle le problème pour une diffusion large. |
