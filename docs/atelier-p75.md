# Maison R+2 · Carnet P75

Dans l’atelier 3D, ouvrir le carnet de démonstration ou accéder à `/smk75/index.html`. Il présente une **maison fictive** sur trois niveaux. Les vues illustrent les possibilités de la maquette. Les photos de référence et les fichiers de projet de l’agence ne font pas partie du carnet.

## Comparer deux versions

Sur les huit vues disposant d’un précédent, choisir **Comparer** et faire glisser la séparation. P75 occupe la partie gauche. Les boutons P65 et P75 affichent chaque version en entier. Les flèches du clavier déplacent le curseur. Le lien **Plein format** ouvre la version choisie ou P75 pendant la comparaison. Le crépuscule et la planche A3 disposent uniquement d’une vue P75.

- **P66 à P68** · Blender Cycles. Émail et appliques en laiton, vasque en pierre et douche grenat, puis implantation des luminaires et du tableau dans la salle à manger.
- **P69 et P70** · Façades et jardin. Enduit, vitrage, palmes et ombres à l’entrée. Margelles, eau et lumière du soir côté jardin. Les arcs en relief ne créent aucune ouverture.
- **P71 et P72** · Aperçu WebGL. Reflet de la scène dans le miroir et le bassin à l’arrêt sur les appareils compatibles. Le déplacement et la vue légère réduisent le coût du dessin. Les implantations du tapis et du tableau de la salle à manger dépendent des portes et du support disponible.
- **P73** · Export de plusieurs vues pour calcul local.
- **P74** · Plan et élévations vectoriels des pièces d’eau dans Interieurs.pdf. Consulter [la notice des plans](level-views.md).
- **P75** · Relecture bilingue sur écran large et sur téléphone. Les vues portant la mention WebGL sont calculées dans le navigateur. Les six autres perspectives proviennent de Blender.

## Calculer une série

1. Retenir jusqu’à six vues dans l’atelier. Dans **Présentation client**, déplier **Calculer une série dans Blender** et vérifier la liste. Une photographie importée, une image retouchée ou un intérieur non pris en charge ne sera pas recalculé. Conserver une copie des vues souhaitées avant de fermer la session.
2. Choisir la qualité et télécharger le ZIP. Commencer par une épreuve pour vérifier le cadrage sur un ordinateur à deux cœurs. Placer l’archive dans un dossier privé. Elle contient la géométrie de l’étude. Décompresser chaque nouvelle série dans un dossier vide.
3. Depuis ce dossier, avec Blender 4.3 accessible dans le terminal, lancer uniquement les scripts issus de son propre export.

```sh
blender -b --factory-startup --threads 2 --python-exit-code 1 --python serie.py
```

| Qualité | Image | Échantillons | Répertoire |
| --- | --- | --- | --- |
| Épreuve | 640 × 400 | 8 | SMK-proof |
| Présentation | 1 280 × 800 | 36 | SMK-review |
| Haute définition | 1 920 × 1 200 | 80 | SMK-print |

Le calcul se fait sur l’ordinateur, à raison d’une scène à la fois. Ouvrir index.html dans le répertoire de résultats. Le journal de chaque image est numéroté comme son PNG et sa scène Blender. Une deuxième exécution réutilise les paires PNG et BLEND existantes après un contrôle sommaire de format et de taille. Déplacer les deux fichiers pour refaire une vue. Ne pas mélanger deux séries ni modifier les réglages au milieu d’une reprise.

## Limites de l’étude

Le modèle de référence mesure 194,90 m² de pièces cumulées. Les variantes vert et grenat montrent deux finitions alternatives. Les hauteurs intérieures, le mobilier, l’eau et le jardin relèvent de l’esquisse. Les échanges techniques ne comprennent pas ces éléments décoratifs. Le plan du site, les ouvertures, les altimétries et les réseaux nécessitent une vérification par l’architecte. Les rendus Cycles et WebGL emploient des matériaux et des éclairages différents.
