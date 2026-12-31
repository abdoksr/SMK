# P44 • Intérieurs du studio

## Voir les changements

La page de comparaison à l’adresse `/smk44/comparatif.html` présente deux pièces d'une maison R+2 fictive de 10,60 × 8,80 m. Avant désigne le rendu WebGL P43. Après montre au choix l’aperçu WebGL P44 ou une image calculée dans Blender. Utiliser le curseur, les touches fléchées ou les boutons. Aucun visuel Instagram ni aucune image de synthèse générée par IA ne sert de fond aux vues.

| Vue | Caméra XYZ en mètres, au-dessus du sol de l’étage | Champ vertical | Calcul en démonstration |
| --- | --- | --- | --- |
| Séjour au RDC | 4,3918 · 3,81 · 1,40 | 62,51° | 1 536 × 960, 52 échantillons maximum |
| Chambre au R+1 | 0,52 · 2,494 · 1,40 | 67,68° | 1 280 × 800, 44 échantillons maximum |

Les angles et le plan restent fixes pour chaque paire de vues. Les réglages artistiques changent. L’azimut passe de 305° à 222° pour faire entrer le soleil par les fenêtres de cette maison. Le soleil reste réglable et illustratif. Les deux images WebGL sont exportées sur grand écran à 1 920 × 1 200, puis transcodées en WebP pour la galerie. La page publique de démonstration ne charge aucun plan client. Les images sur cette page sont pré-calculées.

## Présenter son projet

1. Depuis Organisation → Projets → Assistant plans → Plusieurs niveaux, confirmer les hypothèses puis ouvrir Rendu 3D. Dans le sélecteur de caméra, choisir un séjour avec canapé ou une chambre avec lit.
2. Choisir **Studio SMK** pour retrouver le noyer et les tissus ivoire et bordeaux. Ajuster la direction du soleil à la pièce. Le point de vue est calculé à partir du mobilier du plan. Utiliser les flèches et le zoom pour un cadrage plus serré. Vérifier que la niche et la coiffeuse disposent d’un mur dégagé. Elles disparaissent si leur support n’est pas suffisant.
3. Le bouton PNG produit l’aperçu du navigateur. Pour poursuivre sur ordinateur, utiliser **Scène Blender · ZIP**. Ce bouton prépare localement une archive de la vue courante, y compris sur téléphone. Le chargement initial des deux scripts se fait depuis le même site. Les données du projet restent dans le navigateur lors de cet export. Conserver l’archive de l’étage en privé.
4. Sur l’ordinateur, extraire le ZIP dans un dossier vide et lire LISEZ-MOI.txt. Utiliser une installation de Blender 4.3 avec Cycles. Un premier calcul léger est recommandé sur un processeur à deux cœurs. Le calcul utilise uniquement le CPU de l’ordinateur. La commande ci-dessous se lance dans le dossier extrait et dans un processus distinct. Exécuter uniquement les fichiers issus de sa propre application.

```sh
blender --background --factory-startup --python-exit-code 1 --python studio.py -- 640 12
```

Pour une présentation, remplacer les deux derniers nombres par 1536 52 ou, si les ressources le permettent, 1920 128. La scène éditable SMK.blend est créée avant le rendu SMK.png. Déplacer ces deux fichiers avant de recommencer. Le débruitage natif est employé si cette construction de Blender le prend en charge. Sinon le compositeur filtre l’image à l’aide des passes de réflectance et de normales. Les résultats des deux méthodes peuvent différer.

5. Dans l’atelier SMK, retrouver le cadrage de la même pièce puis choisir **Joindre le rendu PNG**. Conserver le PNG 16:10 d’origine. Limites de 32 Mo et de 320 à 4 096 pixels de largeur. Le curseur superpose le PNG et l'aperçu. Vérifier l’alignement des ouvertures, le dégagement des portes et la continuité des matières avant diffusion.
6. **Dossier client · HTML** conserve une copie JPEG aplatie des images sélectionnées. Les images importées sont identifiées comme telles. Le rattachement à la vue est manuel et ne constitue pas une vérification du projet. La largeur des images importées est plafonnée à 1 536 px sur petit écran et 2 560 px sur ordinateur. Enregistrer le dossier avant de quitter la page.

## Portée

Le modèle allégé contient les prismes de l’étage, les dalles du niveau suivant, les emprises utiles, la lumière et la caméra. Les noms de clients, intitulés de pièces et champs de texte libres sont exclus. Le modèle Blender privilégie l’aménagement de la pièce choisie et les plans de travail proches. Les rangements, textiles, luminaires et objets sont des interprétations. Le plafond du dernier niveau est illustratif. La sélection du sol, du bois, de la teinte du tissu, du mobilier, du soleil et de l’exposition est prise en compte. Le marbre est interprété en pierre claire, le zellige de sol en petits carreaux. Les fenêtres et le paysage reçoivent un traitement distinct de l’aperçu. La vue WebGL conserve un miroir approximatif et des ombres simplifiées. La qualité des détails visibles et la cohérence entre deux angles demandent une revue du cabinet.

Les autres vues, le jardin et les façades restent accessibles dans le navigateur et en GLB. Les planches techniques, les exports IFC et les métrés ne sont pas modifiés.

## Vérifications reproductibles

Depuis frontend, avec les dépendances verrouillées installées, lancer les tests et la compilation.

```sh
CI=true npm test -- --watchAll=false --runInBand
npm run build
```

Contrôler la galerie depuis le menu Rendu 3D et depuis l’adresse directe. Refaire le parcours sur petit écran tactile. Rouvrir chaque ZIP, comparer la liste des prismes avec l’étage sélectionné et les coordonnées de caméra au GLB. Ouvrir les scènes Blender en arrière-plan, contrôler les ouvertures à deux hauteurs et réimporter les PNG du séjour et de la chambre. Essayer aussi un mauvais ratio, l’annulation vidéo et une navigation sans WebGL.

## Option de postproduction

Le menu **Finition photo facultative** fournit une consigne texte liée au moment de la journée. Aucun service tiers ne reçoit les images depuis l’atelier. Avant de joindre une retouche faite hors du logiciel, cocher **Identifier le prochain PNG comme finition IA**. La mention suit le visuel dans le dossier client. Contrôler en particulier les dimensions des baies et la position des meubles. Une retouche peut déformer les projections, même si elle paraît fidèle à première vue.
