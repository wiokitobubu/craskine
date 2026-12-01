# Format des fichiers `.craskine`

Un projet CRASKINE est un document **JSON** encodé en **UTF-8**. Toutes les grandeurs sont en
unités **SI** (m, rad, kg, s, N, N·m) ; le bloc `unites` ne décrit que l'affichage choisi.
Le fichier se lit et se corrige dans n'importe quel éditeur de texte.

## Exemple

```json
{
  "format": "craskine",
  "version": 3,
  "dimension": 2,
  "meta": { "titre": "Pendule simple", "auteur": "", "description": "" },
  "unites": { "longueur": "mm", "angle": "deg" },
  "solides": [
    {
      "id": "S0", "nom": "Bâti", "bati": true, "couleur": "#7C8696",
      "pose": { "x": 0.0, "y": 0.0, "angle": 0.0 },
      "points": [ { "id": "P1", "nom": "A", "x": 0.0, "y": 0.0 } ],
      "segments": [],
      "inertie": { "masse": 0.0, "g": [0.0, 0.0], "jz": 0.0 }
    },
    {
      "id": "S1", "nom": "Pendule", "bati": false, "couleur": "#3B82F6",
      "pose": { "x": 0.0, "y": 0.0, "angle": 0.0 },
      "points": [
        { "id": "P1", "nom": "A", "x": 0.0, "y": 0.0 },
        { "id": "P2", "nom": "B", "x": 0.433, "y": -0.25 }
      ],
      "segments": [ ["P1", "P2"] ],
      "inertie": { "masse": 1.0, "g": [0.2165, -0.125], "jz": 0.0208 }
    }
  ],
  "liaisons": [
    {
      "id": "L1", "nom": "Pivot A", "type": "pivot",
      "solide_a": "S0", "point_a": "P1",
      "solide_b": "S1", "point_b": "P1",
      "modele_spatial": "pivot_z",
      "amortissement": 0.0, "vitesse_initiale": 0.0
    }
  ],
  "actions": [],
  "moteurs": [],
  "etude": {
    "type": "dynamique", "duree": 3.0, "pas": 0.005,
    "pesanteur": true, "gravite": [0.0, -9.81],
    "inertie": true, "tolerance": 1e-10, "precision": 1e-08, "methode": "Radau"
  },
  "affichage": { "grille": true, "pas_grille": 0.01, "aimantation": true }
}
```

## Sections

### `solides`

| Champ | Sens |
|---|---|
| `id` | identifiant unique. Le bâti est `S0`. |
| `bati` | `true` pour le bâti (un seul). |
| `pose` | position de l'origine du repère du solide et `angle`, dans le repère global. |
| `points` | points du solide, dans **son** repère : `id`, `nom`, `x`, `y` ; (version 3) `"auxiliaire": true` pour un point de construction (sommet intermédiaire d'un arc), dessiné sans pastille ni nom. |
| `segments` | paires de points reliées par un trait (le « squelette » dessiné). |
| `cercles` | (version 2) cercles du solide : `id`, `centre` (un point du solide), `rayon` (m). Un disque, une came excentrique, le cercle primitif d'une roue dentée. |
| `inertie` | `masse`, centre de gravité `g` dans le repère du solide, moment d'inertie `jz` en G. |

```json
"cercles": [ { "id": "C1", "centre": "P1", "rayon": 0.03 } ]
```

### `liaisons`

Champs communs : `id`, `nom`, `type`, `solide_a`, `point_a`, `solide_b`, `point_b`,
`modele_spatial`. Le torseur calculé est celui de l'action de A sur B.

| `type` | Champs propres | Modèles spatiaux |
|---|---|---|
| `pivot` | `amortissement` (N·m·s/rad), `vitesse_initiale` (rad/s) | `pivot_z`, `pivot_glissant_z`, `rotule`, `lineaire_annulaire_z` |
| `glissiere` | `angle_axe`, `angle_relatif`, `amortissement` (N·s/m), `vitesse_initiale` (m/s) | `glissiere_x`, `pivot_glissant_x`, `appui_plan_y` |
| `encastrement` | `angle_relatif` | `encastrement` |
| `ponctuelle` | `angle_axe` | `ponctuelle_y`, `lineaire_annulaire_x`, `lineaire_rectiligne_y` |
| `engrenage` | `nature`, `z_a`, `z_b`, `module` (m), `angle_pression` (rad), `rendement` | `lineaire_rectiligne_y` |
| `came` | `nature`, `cercle`, `rayon_galet` (m), `angle_axe` | `ponctuelle_y`, `lineaire_rectiligne_y` |

`angle_axe` est la direction de l'axe **dans le repère du solide A**. `angle_relatif` est
l'orientation constante de B par rapport à A.

**Engrenage** (version 2). Les deux roues A et B sont articulées par des pivots ;
`point_a` et `point_b` sont leurs centres. `nature` vaut `exterieur` (sens de rotation
inversé), `interieur` (couronne à denture intérieure, même sens) ou `cremaillere` (B est
la crémaillère : `point_b` est un point de sa ligne primitive et `z_b` n'est pas utilisé).
Diamètres primitifs `d = module × z`. `angle_pression` vaut 20° (0,349 rad) par défaut,
`rendement` 1 (sans perte) ; un rendement inférieur à 1 retire la part de puissance
perdue à chaque engrènement.

```json
{ "id": "L4", "nom": "Étage 1", "type": "engrenage",
  "solide_a": "S1", "point_a": "P1", "solide_b": "S2", "point_b": "P1",
  "nature": "exterieur", "z_a": 15, "z_b": 45, "module": 0.002,
  "angle_pression": 0.3490658503988659, "rendement": 0.98 }
```

**Came** (version 2). A porte la came, désignée par son `cercle` ; `point_b` est la pointe
du poussoir B. `nature` vaut `pointe` (le point glisse sur le cercle), `galet` (un galet
de rayon `rayon_galet` roule sur le cercle) ou `plat` (poussoir à plateau : la face plane,
de direction `angle_axe` dans le repère de B, reste tangente au cercle). Le contact est
bilatéral ; un changement de signe de l'effort normal est signalé comme un décollement.

```json
{ "id": "L3", "nom": "Contact came-galet", "type": "came",
  "solide_a": "S1", "point_a": "P1", "solide_b": "S2", "point_b": "P1",
  "nature": "galet", "cercle": "C1", "rayon_galet": 0.006 }
```

### `actions`

| `type` | Champs |
|---|---|
| `force` | `solide`, `point`, `fx`, `fy`, `repere` (`global` ou `local`) |
| `couple` | `solide`, `mz` |
| `ressort` | `solide_a`, `point_a`, `solide_b`, `point_b`, `raideur`, `amortissement`, `longueur_libre` |

`fx`, `fy` et `mz` acceptent un nombre ou une expression du temps entre guillemets :
`"100*sin(2*pi*t)"`. Tous ont un champ `actif`.

### `moteurs`

`id`, `nom`, `liaison` (une pivot ou une glissière), `relatif`, `actif`, et `loi` :

| `loi.type` | `loi.parametres` |
|---|---|
| `vitesse_constante` | `vitesse`, `position_initiale` |
| `uniformement_accelere` | `acceleration`, `vitesse_initiale`, `position_initiale` |
| `sinusoidale` | `amplitude`, `frequence` (Hz), `phase`, `decalage` |
| `trapeze` | `course`, `vitesse_max`, `acceleration`, `depart` |
| `blocage` | `position` |
| `expression` | `expression` |

### `etude`

`type` (`statique`, `cinematique`, `dynamique`), `duree` et `pas` (s), `pesanteur`,
`gravite` (m/s²), `inertie` (prise en compte de M·q'' en cinématique), `tolerance`
(fermeture des liaisons, m) et `precision` (tolérance relative de l'intégrateur). Depuis
la version 2, `methode` choisit l'intégrateur de l'étude dynamique : `Radau` (par
défaut), `BDF`, `LSODA`, `DOP853` ou `RK45`. Depuis la version 3, `balayage` (`true`)
fait d'une étude statique un balayage : le PFS est résolu à chaque position imposée par
les moteurs, comme les courbes statiques de CRASKINE 1.1.

### `fond`

(version 2, facultatif) Photo d'un schéma affichée sous le mécanisme, **enregistrée dans
le projet** : un fichier envoyé à quelqu'un d'autre garde sa photo.

| Champ | Sens |
|---|---|
| `image` | contenu du fichier PNG ou JPEG, codé en base64 |
| `format` | `png` ou `jpeg` |
| `largeur_px`, `hauteur_px` | taille de l'image en pixels |
| `x`, `y`, `largeur`, `angle` | coin inférieur gauche (m), largeur dans le modèle (m) et rotation (rad) : l'échelle vient de l'étalonnage |
| `opacite`, `visible`, `nom` | affichage |

Une photo illisible (base64 invalide, image d'un autre format, valeur hors bornes) est
écartée avec un avertissement : le reste du projet s'ouvre normalement. Un schéma importé
d'un PDF y est enregistré comme une image PNG de sa première page.

### `points_suivis`

(version 3, facultatif) Points dont la trajectoire est tracée (outil *Tracer*) : `id`,
`solide` (pas le bâti), `x`, `y` dans le repère du solide (m), `nom`, `couleur`
(`#RRGGBB`). Leurs positions, vitesses et accélérations ne sont pas enregistrées : elles
se déduisent exactement des résultats du calcul.

```json
"points_suivis": [ { "id": "T1", "solide": "S2", "x": 0.075, "y": 0.0, "nom": "Milieu", "couleur": "#35D4FF" } ]
```

### `cotations`

(version 3, facultatif) Cotations de contrôle : une distance mesurée, jamais imposée.
Chaque extrémité (`a`, `b`) est fixée dans le repère d'un `solide` (le bâti pour un point
du plan) ; `decalage` place la ligne de cote (m, 0 : automatique).

```json
"cotations": [
  { "id": "D1", "nom": "Course", "a": { "solide": "S0", "x": 0.0, "y": 0.0 },
    "b": { "solide": "S3", "x": 0.0, "y": 0.0 }, "decalage": 0.0 }
]
```

### `representation_3d`

(version 3, facultatif) Dimensions de la vue 3D (« Transformer en 3D »). Les longueurs
viennent du schéma ; seules les dimensions hors du plan sont enregistrées, avec leur
statut : une valeur proposée par CRASKINE reste `"confirme": false` tant que
l'utilisateur ne l'a pas validée.

| Champ | Sens |
|---|---|
| `jeu` | jeu entre deux couches voisines (m) |
| `solides` | par solide : `forme` (`barre`, `plaque`, `disque`, `bloc` ; pour le bâti `supports` ou `masque`), `epaisseur`, `largeur` (m), `couche` (entier), `confirme` |
| `liaisons` | par pivot : `diametre` de l'axe (m), `confirme` |

Un élément invalide (solide inconnu, valeur négative) est écarté avec un avertissement ;
une section illisible est ignorée sans empêcher l'ouverture du projet.

## Ce que fait le lecteur

Le code est dans `craskine/fichiers/lecture.py`. Ses principes :

**Tout signaler.** Le lecteur parcourt le document en entier et consigne chaque anomalie
avec son emplacement, par exemple :

```text
✕ liaisons[1] (L2) : type de liaison inconnu « cardan ». Types reconnus : pivot, glissiere, encastrement, ponctuelle, engrenage, came.
✕ liaisons[2] (L3) : « point_b » : le point « P42 » n'existe pas dans le solide « S3 ».
⚠ solides[1] (S1) : couleur invalide « rouge » ; couleur par défaut utilisée.
```

**Deux modes.** En mode strict (par défaut), la moindre erreur empêche l'ouverture :
rien n'est chargé à moitié. L'interface montre alors le compte rendu et propose le mode
tolérant, qui ouvre le projet en écartant les éléments en erreur.

**Souple sur la forme.** Sont acceptés et signalés comme simples informations :

| Écriture | Exemple |
|---|---|
| majuscules et accents dans les clés | `"Liaisons"`, `"Bâti"`, `"Étude"` |
| synonymes des types | `"articulation"`, `"revolute"` → pivot ; `"prismatique"`, `"slider"` → glissière ; `"appui simple"` → ponctuelle ; `"gear"`, `"roue_dentee"` → engrenage ; `"cam"`, `"came_poussoir"` → came |
| synonymes des clés | `"joints"` → `liaisons`, `"body_a"` → `solide_a`, `"name"` → `nom`, `"circles"` → `cercles`, `"photo"` → `fond`, `"solver"` → `methode` |
| nombres écrits en texte | `"1,5"`, `" 0.3 "` |
| angles en degrés | `"angle_axe_deg": 45` au lieu de `"angle_axe"` |
| référence par le nom | `"solide_a": "Manivelle"` au lieu de `"S1"` |
| identifiants entiers | `"solide_a": 1` pour `"S1"` |
| liaison donnée par sa position | `"position": [0.2, 0.0]` au lieu de `point_a` et `point_b` |
| sections en dictionnaire | `"liaisons": { "L1": { … } }` |
| commentaires | toute clé commençant par `_` est ignorée |

**Strict sur le sens.** Sont des erreurs : type de liaison inconnu, solide ou point
introuvable, liaison d'un solide avec lui-même, identifiant en double, nombre illisible,
non fini ou démesuré (au-delà de 10¹⁵), valeur négative là où elle n'a pas de sens,
expression invalide, moteur sur une liaison qui ne se motorise pas, bâti absent.

**Contrôle de la géométrie.** Après lecture, la fermeture de chaque liaison est vérifiée.
Si la configuration enregistrée n'est pas assemblée (fichier modifié à la main, par
exemple), l'écart est signalé liaison par liaison et le mécanisme est refermé.

**Fichiers abîmés.** Fichier vide, binaire, tronqué, JSON invalide (la ligne et la colonne
sont indiquées), `NaN`, encodage inattendu (UTF-8 avec ou sans BOM, UTF-16, sinon
Windows-1252 avec un avertissement), taille déraisonnable : chaque cas a son message.
Les tests soumettent le lecteur à plusieurs milliers de documents altérés au hasard ; il
répond toujours par un projet cohérent ou par une erreur expliquée.

## Écriture

L'enregistrement est **atomique** : le texte est écrit dans un fichier temporaire du même
dossier, synchronisé sur le disque, puis substitué à l'ancien en une opération. Une
coupure pendant l'écriture ne peut pas laisser un projet tronqué. La version précédente
est gardée sous `<nom>.craskine.bak`. Un projet contenant une valeur non finie est refusé
avant toute écriture.

Les nombres sont écrits avec tous leurs chiffres significatifs : un projet relu est
exactement égal au projet enregistré, sans perte d'arrondi.

## Versions du format

`version` augmente à chaque changement incompatible. `craskine/fichiers/migrations.py`
contient une fonction par passage de version ; elles s'enchaînent à la lecture. Un
fichier plus récent que l'application est lu au mieux, avec un avertissement.

| Version | Application | Changements |
|---|---|---|
| 1 | Sikax 1.0 | format initial (`"format": "sikax"`, extension `.sikax`) |
| 2 | Sikax 2.0 | `cercles` des solides, liaisons `engrenage` et `came`, `etude.methode`, `fond` |
| 3 | CRASKINE 2.0 | `"format": "craskine"` (extension `.craskine`), `points_suivis`, `cotations`, `representation_3d`, `etude.balayage`, points `auxiliaire` |

Chaque version n'ajoute que des éléments facultatifs : un projet de Sikax (versions 1 et 2)
s'ouvre tel quel dans CRASKINE 2.0 et s'enregistre ensuite en version 3.

## Projets de CRASKINE 1.1

CRASKINE 1.1 (application web) enregistrait ses projets dans un JSON d'une autre forme
(`{ "v": 1, "M": { "bodies", "joints", "forces", "dims" }, "BG", "mode", "gv" }`, ou le
modèle seul dans un `.solve`). `craskine/fichiers/import_web.py` le reconnaît et le
convertit à l'ouverture ; le compte rendu de lecture dit ce qui a été adapté.

| CRASKINE 1.1 | CRASKINE 2.0 |
|---|---|
| corps `bodies` et leurs formes (`line`, `rect`, `poly`, `pline`, `point`, `circle`) | solides : points, segments, cercles ; masse `m`, inertie `J`, centre de gravité `g` repris |
| forme `arc` | contour de l'arc, sommets intermédiaires en points de construction |
| liaisons `rev`, `pri`, `fix`, `pg` | pivot, glissière, encastrement, ponctuelle |
| contact linéaire `cl` | glissière réalisée en appui plan (même mobilité dans le plan) |
| moteur d'un pivot (`q`, `w`, `al`) | moteur à vitesse constante ou uniformément accéléré |
| `forces` (`fx`, `fy`, couple `c`) | forces et couples |
| cotations `dims` | cotations de contrôle sur le bâti |
| fond `BG` (image, position, opacité) | photo de fond, même placement |
| `mode` statique, pesanteur `gv` | étude sans effets d'inertie, pesanteur |

L'enregistrement se fait ensuite au format `.craskine` version 3 décrit plus haut.
