# SMK Architecture Engine · Volumes 3D d’une esquisse R+2

Dans [l’assistant de plans P12](guide-p12.md), choisir une variante R+2 avec cour et terrasse, confirmer le programme puis cliquer sur **Tracer l’esquisse 2D**. Le bouton **Voir les volumes en 3D** apparaît sous le plan lorsque les quatre niveaux disposent d’une coupe altimétrique.

| Vue éclatée des quatre niveaux | Séjour sélectionné au rez-de-chaussée |
| --- | --- |
| ![RDC, R+1, R+2 et locaux de terrasse](plan3d/niveaux.png) | ![Le séjour apparaît en orange au RDC](plan3d/sejour.png) |

Captures du visualiseur sur une esquisse de test de 8 × 10 m avec cour de 3 × 4 m. Les 22 espaces reprennent les contours et hauteurs du modèle de test. Les couleurs distinguent les usages. Une pièce sélectionnée apparaît en orange.

## Lire le projet

- Faire glisser le modèle pour le tourner, utiliser la molette ou pincer pour zoomer. **Recentrer** rétablit le cadrage.
- Choisir un étage dans **Tous les niveaux** puis toucher une pièce pour lire son nom et sa hauteur de plancher à plancher.
- Décocher **Vue éclatée** pour retrouver les altitudes de l’esquisse. L’écart ajouté à l’écran entre les étages ne modifie jamais les données exportées.
- Cliquer sur **Capture PNG** pour enregistrer la vue courante. Le compteur repart à 0001 à chaque ouverture du visualiseur.
- Toute modification qui invalide l’esquisse retire aussi la vue 3D jusqu’à la nouvelle confirmation.

La terrasse ouverte est exclue. Les locaux couverts à ce niveau sont inclus. Les volumes d’étude ne représentent ni les murs, ni les baies, ni les réseaux. Ils restent à valider par l’architecte avant toute utilisation technique.

## Intégration locale

Dans `frontend`, lancer `yarn install --frozen-lockfile` avec Yarn 1 puis démarrer le projet comme pour P12. Le navigateur charge Three.js, React Three Fiber, les contrôles de Drei et la sélection de pièces avec three-mesh-bvh à l’ouverture de la 3D. Sans WebGL 2, les plans et l’export JSON restent disponibles.

Les deux conversions ci-dessous s’exécutent sur le poste de travail. Elles ne nécessitent aucun service distant au moment de la conversion. Les fichiers de sortie doivent être nouveaux. Conserver les projets et exports clients en dehors du dépôt.

### Maquette IFC4 des espaces

Télécharger **Espaces · JSON pour IFC**. Le fichier contient les noms de pièces, les usages, les polygones, les niveaux et les hauteurs en millimètres. L’export reprend toute la variante, quel que soit le niveau affiché. Depuis la racine du dépôt, avec Python 3.12 et un environnement virtuel dédié sous Linux ou macOS, exécuter les commandes suivantes en adaptant les chemins.

```sh
python3 -m venv ~/smk-ifc
~/smk-ifc/bin/python -m pip install -r tools/plan3d/requirements-ifc.txt
~/smk-ifc/bin/python tools/plan3d/export_ifc.py ~/Downloads/smk-espaces.json ~/Downloads/esquisse.ifc
```

Sous Windows, utiliser `py -3.12 -m venv "$HOME/smk-ifc"` dans PowerShell puis `& "$HOME/smk-ifc/Scripts/python.exe"` à la place de `~/smk-ifc/bin/python`. IfcOpenShell crée un bâtiment avec des niveaux et des volumes IfcSpace. Vérifier l’import dans le logiciel métier de destination.

### Diaporama MP4

Installer FFmpeg avec l’encodeur libx264 sur le poste et vérifier que `ffmpeg` est accessible dans le terminal. Regrouper les images d’une même série dans un dossier, sous les noms `frame-0001.png`, `frame-0002.png`, etc., sans interruption. L’exemple crée un diaporama silencieux de trois secondes par vue, en 1920 × 1080 à 24 images par seconde. La caméra reste fixe entre les changements de vue.

```sh
python3 tools/plan3d/encode_video.py ~/Downloads/captures ~/Downloads/vues.mp4 --seconds 3
```

## Contrôles reproductibles

Utiliser l’environnement Python du serveur pour les tests du guide et celui d’IfcOpenShell pour les conversions. Les tests vidéo nécessitent également ffprobe.

```sh
(cd backend && python -m unittest tests.test_guide tests.test_p12_receipts tests.test_guide_files tests.test_guide_revision tests.test_stepped_levels)
(cd frontend && CI=true yarn test --watchAll=false --runInBand && yarn build)
(cd tools/plan3d && ~/smk-ifc/bin/python -m unittest test_export_ifc test_encode_video)
```
