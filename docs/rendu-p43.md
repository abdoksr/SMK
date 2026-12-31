# P36 à P43 • Rendu 3D résidentiel

## Depuis un projet

Dans Organisation → Projets, ouvrir l’Assistant plans, choisir Plusieurs niveaux, contrôler le programme R+1 ou R+2 et confirmer les hypothèses. Une fois la proposition affichée, ouvrir **Rendu 3D · Intérieurs, jardin et visite**. Les façades techniques, les coupes, le volume de travail et les fichiers IFC restent dans leurs rubriques habituelles.

1. Choisir la rue, l’entrée, l’arrière, la vue aérienne ou une pièce meublée. Glisser pour tourner, pincer pour zoomer. Les flèches du clavier, +, − et la touche Début agissent également sur la caméra. Le mode léger réduit certains détails et désactive les ombres de contact calculées à l’écran.
2. Essayer Marrakech, Atlas ou Médina. Régler ensuite les matériaux et textures (P36), les ambiances de lumière et l’azimut (P37), les façades (P38), les pièces (P39) et le paysage (P40). L’éclairage et les reliefs voisins sont fictifs. L’azimut est une direction artistique mesurée depuis le nord du modèle. Il ne représente ni l’ensoleillement d’une parcelle, ni la date ou l’heure légale.
3. Dans les commandes locales (P41), essayer « ivoire, noyer, zellige, crépuscule ». Relire la liste des choix reconnus avant d’appliquer. Ce vocabulaire limité fonctionne en français et en anglais, sans appel à un service d’IA. Les commandes ne déplacent aucune baie et ne changent aucune dimension. Annuler revient au réglage précédent.
4. Retenir la vue, choisir une autre ambiance et faire glisser le séparateur de comparaison. Un clic sur la miniature rétablit les choix de la vue. Pour retrouver ces paramètres après un rechargement, enregistrer le cadrage en JSON. Le fichier ne contient ni adresse ni géométrie. Les positions intérieures sont recalculées sur le numéro de pièce et le niveau. Après une révision, contrôler que la pièce correspond toujours.
5. Pour la visite (P42), choisir le point de vue puis lancer **WebM · 5 s**. La caméra effectue une rotation douce, en extérieur autour du bâtiment ou en intérieur depuis le point choisi. Le calcul produit 75 images à 15 images/s. La durée du calcul dépend de l’appareil. Le navigateur doit pouvoir encoder du WebP avec perte. Il est possible d’interrompre le calcul.
6. Pour le dossier client (P43), retenir jusqu’à six vues et saisir un titre. Télécharger le document HTML autonome avant de quitter l’étude. Il ne contient que les images aplaties, les légendes, le titre et la mise en page. L’ouvrir hors connexion, utiliser les flèches de navigation ou imprimer en PDF A4 paysage, sans en-tête du navigateur. Les miniatures ne sont pas sauvegardées sur le serveur.

## Rendu, export et confidentialité

Le module WebGL 2 se charge à l’ouverture. Le moteur utilise les prismes des études à niveaux, génère les textures sur l’appareil et regroupe les surfaces par matériau. Les rendus ne quittent pas le navigateur pendant le calcul. Les appels existants d’étude et d’enregistrement à l’API SMK restent nécessaires. Le mode de travail 3D classique reste accessible lorsque WebGL 2 est indisponible.

L’export PNG atteint 1 920 × 1 200 sur un grand écran, 1 280 × 800 en dessous de 740 px. Le GLB exporte les objets de la scène affichée, y compris les matériaux procéduraux, le jardin et la caméra. Pour inclure le mobilier, exporter depuis une pièce de l’étage concerné. Dans Blender, importer comme glTF 2.0, sélectionner la caméra SMK et régler le ciel et l’énergie des lumières. Le décentrement de la caméra est approché par une inclinaison dans le GLB. Les ombres de contact, les reliefs fins et l’environnement lumineux du navigateur ne sont pas inclus. Le fichier expose de la géométrie et doit rester privé pour un dossier client.

Le rendu est une perspective d’intention. Toiture, menuiseries, décor, mobilier et voisinage illustrent une hypothèse visuelle. Les pièces techniques et les métrés proviennent du modèle d’étude, sous le contrôle de l’architecte.

## Vérification de la version

Depuis frontend, après installation des dépendances verrouillées, exécuter les commandes suivantes.

```sh
CI=true npm test -- --watchAll=false --runInBand
npm run build
```

Dans la maison R+2 de démonstration, vérifier la façade nord et l’accès, les vues du séjour et de la chambre, la comparaison, le rétablissement du cadrage, le passage en mode léger, l’enregistrement PNG, la vidéo, le dossier hors ligne et le GLB. L’essai inclut le repli sur la maquette classique avec WebGL désactivé. Les contrôles internes ne remplacent ni les essais sur appareils physiques ni la revue des matériaux et éclairages par le cabinet.
Voir aussi [les intérieurs et le calcul local de P44](rendu-p44.md).
