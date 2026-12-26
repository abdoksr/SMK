# SMK P14 · Maison R+2 avec cour

## Examiner une variante

Dans le [parcours guidé](guide-p12.md), choisir une variante, confirmer les hypothèses et tracer l’esquisse 2D. Ouvrir **Voir la maquette 3D** sous le dessin. Le modèle reprend les contours, les baies et les emplacements de mobilier du plan confirmé. Le changement de variante ou de programme retire la maquette précédente.

- **RDC, R+1, R+2 et Terrasse** isolent un niveau. **Murs bas** limite les parois affichées à 1,22 m. Le mobilier, les marches et les garde-corps conservent leur hauteur indicative.
- **Ensemble** montre la façade sur rue et la toiture. Tourner le bâtiment pour examiner la cour.
- **Coupe** déplace un plan de coupe visuel parallèle à la rue. Le curseur indique une proportion de la profondeur. **Éclaté** écarte les étages de 2,45 m supplémentaires à l’écran.
- **Rotation**, le glissement, le pincement et la molette commandent la caméra. **Recentrer** la remet en position initiale. **Capture PNG** enregistre la vue courante.
- **Voir les volumes** retrouve la [P13](guide-p13-frameworks.md) et sa sélection par pièce. La P13 reste disponible si la variante ne permet pas de construire la nouvelle géométrie. Sans WebGL 2, le plan et les téléchargements JSON restent accessibles.

## Choisir son fichier

| Objectif | Commande | Contenu |
|---|---|---|
| Présenter ou retravailler le rendu dans Blender | **Bâtiment entier · GLB** | Quatre niveaux assemblés en mètres, toutes hauteurs, sans coupe. L’état du bouton Mobilier est respecté. |
| Contrôler les éléments dans un lecteur IFC | **Maquette · JSON pour IFC**, puis conversion locale ci-dessous | IFC4 en mm. Espaces sol à sol, fragments de murs, dalles, baies, escaliers, paliers, toiture et cour. Mobilier et réseaux exclus. |
| Comparer les volumes P13 | **Espaces · JSON pour IFC**, puis `export_ifc.py` | Espaces seuls, hors terrasse ouverte. |

La conversion IFC4 utilise l’environnement Python isolé de la P13. Depuis la racine, avec cet environnement actif et les dépendances de `tools/plan3d/requirements-ifc.txt` déjà installées, choisir un fichier de sortie neuf.

```sh
python tools/plan3d/export_construction.py ~/Downloads/smk-construction.json ~/Downloads/maison.ifc
```

La lecture du plan et le calcul des solides restent dans SMK. Le navigateur produit le GLB localement. Les exports ne nécessitent ni service d’IA, ni compte BIMSpeak, ni logiciel de CAO propriétaire.

## Hypothèses à examiner avec l’architecte

Les dalles et paliers sont représentés avec 200 mm d’épaisseur, les portes à 2 100 mm, les fenêtres à 1 200 mm sur allège de 900 mm et les acrotères à 1 000 mm. Ces choix, les profils de menuiserie, la hauteur du mobilier et les finitions sont indicatifs. L’IFC représente les murs par fragments nets et les menuiseries par panneaux distincts, sans relation d’hébergement BIM. L’échappée de l’escalier, les garde-corps, la structure, les réseaux et les exigences réglementaires restent à étudier. Ces documents sont destinés à l’esquisse.

## Vérifier la géométrie

Dans l’environnement backend, lancer les tests du guide. Dans l’environnement IFC, les tests vidéo nécessitent aussi FFmpeg et ffprobe.

```sh
(cd backend && python -m unittest tests.test_guide_construction tests.test_guide tests.test_p12_receipts tests.test_guide_files tests.test_guide_revision tests.test_stepped_levels)
(cd tools/plan3d && python -m unittest test_export_construction test_export_ifc test_encode_video)
(cd frontend && CI=true yarn test --watchAll=false --runInBand && yarn build)
```

Le cas synthétique A de `tests.test_guide.Guided.play()` sert de référence. Terrain de 8 × 10 m, cour arrière gauche de 3 × 4 m, 22 espaces hors terrasse ouverte, 12 portes, 9 fenêtres et 3 escaliers. Les tests comparent la coupe à 1,50 m au plan et vérifient les trémies, les ouvertures et la toiture. Pour contrôler l’export GLB dans Blender, vérifier les quatre groupes de niveaux et l’emprise de 8 × 10 m. Les altitudes vont de −0,20 m sous la dalle basse à +11,20 m au-dessus de la buanderie.
