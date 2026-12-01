## CRASKINE 2.0 : Create, Analyze and Simulate a Kinematic Diagram

CRASKINE 2.0 réunit CRASKINE 1.1 (application web) et Sikax (application de bureau) en
une seule application Windows.

- **L'identité de CRASKINE.** Démarrage animé, page d'accueil (projets récents,
  exemples, prise en main), couleurs de CRASKINE, nouveau logo dans la barre
  supérieure, l'icône du programme et la barre des tâches.
- **Courbes par type d'étude.** *Cinématique*, *Statique*, *Dynamique* : objet,
  grandeur, axe horizontal (temps, angle ou toute grandeur), plusieurs courbes, couleurs,
  curseur synchronisé avec l'animation, export PNG et CSV. Uniquement des résultats
  calculés.
- **Transformer en 3D.** Le mécanisme en volume : rotation, zoom, vue éclatée,
  isolement d'une pièce, dimensions proposées à confirmer, retour au 2D.
- **Assistant de correction.** Ce qui empêche le calcul, expliqué, avec des corrections
  vérifiées avant d'être proposées.
- **Esquisse.** Rectangle, polygone régulier, arc ; **cotations de contrôle** qui suivent
  le mouvement et donnent la course.
- **Trajectoires.** La trajectoire de n'importe quel point d'un solide, en direct.
- **Rapport PDF.** Schéma, solides, liaisons, mobilité, torseurs, courbes, 3D,
  diagnostic, en un clic.
- **Schémas en PDF.** Un schéma fourni en PDF s'importe comme une photo, hors ligne.
- Et tout Sikax : liaisons (pivot, glissière, encastrement, ponctuelle, engrenages,
  cames), validation de l'isostatisme dans le plan et dans l'espace, études statique,
  cinématique et dynamique, export Excel, tutoriel et fiches de cours.

Les projets de CRASKINE 1.1 (`.craskine`, `.solve`) et de Sikax (`.sikax`) s'ouvrent tels
quels.

## Installer

1. Téléchargez `CRASKINE-…-windows.zip` ci-dessous.
2. Décompressez l'archive (clic droit → *Extraire tout*).
3. Ouvrez le dossier `CRASKINE` et lancez `CRASKINE.exe`.

Il n'y a rien à installer : Python et les bibliothèques sont dans le dossier `runtime`.
Gardez le dossier entier : `CRASKINE.exe` a besoin de `runtime`, `locales` et `resources` à côté de lui.

Au premier lancement, Windows peut afficher « Windows a protégé votre ordinateur », car
le programme n'est pas signé. Cliquez sur *Informations complémentaires*, puis sur
*Exécuter quand même*.

Pour commencer : sur la page d'accueil, choisissez l'exemple *Bielle-manivelle*, puis `F5`.
