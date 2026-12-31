# Façades, coupes et volume 3D

Dans **Organisation → Projets → Assistant plans → Plusieurs niveaux**, ouvrir une étude R+1 ou R+2 validée, puis déplier **Façades, coupes et volume 3D**. Ces vues sont disponibles pour les bâtiments rectangulaires dont la maquette de volumes a pu être calculée. Les maquettes incomplètes ou incompatibles ne sont pas simplifiées en rectangles.

## Examiner les dessins

- **Nord, Sud, Est et Ouest** montrent chaque façade vue depuis l’extérieur. Sur la façade nord, l’est est donc à gauche. Les baies sont tirées des panneaux de la maquette. Une façade sans baie reste aveugle.
- **Coupe** propose deux plans de coupe verticaux. A–A traverse le bâtiment du nord au sud et regarde vers l’est. B–B traverse d’ouest en est et regarde vers le nord. Régler la position en millimètres depuis le nu ouest ou sud. Les flèches du clavier permettent d’affiner la position. **Escalier** replace la coupe au milieu de la première volée. Les traits foncés indiquent les éléments coupés et la teinte ocre distingue les marches coupées.
- La vignette du RDC repère la façade ou la position de la coupe. Les niveaux sont relatifs au sol du RDC. L’arase correspond au haut du dernier mur modélisé. La hauteur réglementaire, les volumes en toiture et le terrain réel sont à vérifier séparément.
- Depuis **Coupe**, sélectionner **3D** pour retrouver la même section dans l’espace. Le curseur déplace simultanément le plan de section des deux représentations. Le changement de vue conserve les positions A–A et B–B pendant la consultation du panneau.

## Parcourir la maquette

Glisser pour pivoter. Sur écran tactile, utiliser deux doigts pour zoomer et déplacer la vue. À la souris, activer **Déplacer** ou maintenir Maj. Au clavier, donner le focus au dessin puis utiliser les flèches, Maj + flèches, +, − ou Début. Le bouton de recentrage retrouve la caméra initiale.

**Volume** et **Coupe 3D** permettent d’isoler un étage. Le mode **Murs à 1,25 m** montre un niveau en coupant les volumes à cette hauteur et en masquant les panneaux de portes et fenêtres. Le mode **Éclaté** ajoute 2,10 m visuels entre niveaux successifs pour en faciliter la lecture.

La géométrie des murs, des baies, des escaliers et des dalles provient des solides utilisés pour l’IFC. L’équipe doit examiner les hypothèses du modèle, notamment les dalles de 200 mm, les portes de 2 100 mm et les fenêtres de 1 200 mm sur allège de 900 mm. Le remplissage des baies et le relief de certains meubles sont indicatifs. L’ombrage à direction fixe facilite la lecture des volumes et ne mesure pas l’ensoleillement. Toiture, structure, réseaux et garde-corps restent à étudier.

## Exporter

Les exports locaux demandent la même autorisation d’export que la version consultée.

- **SVG · A3** télécharge la façade ou la coupe active en format vectoriel.
- **6 planches à imprimer** télécharge un fichier HTML autonome avec les quatre façades et les deux positions de coupe choisies. L’ouvrir dans le navigateur, imprimer ou enregistrer en PDF au format A3 paysage à 100 %, sans marges ni en-têtes. Contrôler la barre graphique de 4 m avant de mesurer sur papier.
- **PNG** télécharge le point de vue 3D en 1 680 × 1 188 pixels, sans échelle. Le format fixe de la sortie peut changer le cadrage par rapport à l’écran.

Ces réglages locaux ne modifient ni les plans approuvés ni le contenu de l’IFC ou les quantités. Ils ne sont pas enregistrés avec l’étude. Les dessins restent des esquisses hors exécution.

## Recette reproductible

Dans `frontend`, exécuter `CI=true npm test -- --watchAll=false --runInBand LevelViews.test.js`. Vérifier ensuite l’exemple R+2 en navigateur. Au nord, la porte de 1 m du RDC doit apparaître à droite de la fenêtre. La coupe A–A initiale passe à 700 mm du nu ouest. Les dalles supérieures conservent leur trémie. Sur les six vues, l’arase est à +8,80 m et l’échelle vaut 1/50. Le fichier imprimable doit fournir six pages. Refaire la visite sur écran tactile, déplacer la coupe et contrôler les vues exportées avant tout partage.
