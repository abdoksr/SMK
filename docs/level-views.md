# Façades, coupes et volume 3D

Dans **Organisation → Projets → Assistant plans → Plusieurs niveaux**, ouvrir une étude R+1 ou R+2 validée, puis déplier **Façades, coupes et volume 3D**. Ces vues sont disponibles pour les bâtiments rectangulaires dont la maquette de volumes a pu être calculée. Les maquettes incomplètes ou incompatibles ne sont pas simplifiées en rectangles.

## Examiner les dessins

- **Nord, Sud, Est et Ouest** montrent chaque façade vue depuis l’extérieur. Sur la façade nord, l’est est donc à gauche. Les baies sont tirées des panneaux de la maquette. Une façade sans baie reste aveugle.
- **Coupe** propose deux plans de coupe verticaux. A–A traverse le bâtiment du nord au sud et regarde vers l’est. B–B traverse d’ouest en est et regarde vers le nord. Régler la position en millimètres depuis le nu ouest ou sud. Les flèches du clavier permettent d’affiner la position. **Escalier** replace la coupe au milieu de la première volée. Les traits foncés indiquent les éléments coupés et la teinte ocre distingue les marches coupées.
- La vignette du RDC repère la façade ou la position de la coupe. Les niveaux sont relatifs au sol du RDC. L’arase correspond au haut du dernier mur modélisé. La hauteur réglementaire, les volumes en toiture et le terrain réel sont à vérifier séparément.
- Depuis **Coupe**, sélectionner **3D** pour retrouver la même section dans l’espace. Le curseur déplace simultanément le plan de section des deux représentations. Le changement de vue conserve les positions A–A et B–B pendant la consultation du panneau.

### Repères pour la revue des plans

Depuis P46, le plan coté A3 affiche les longueurs brutes en mètres avec trois décimales. Les quantités de surface sont calculées sur les polygones d’origine avant arrondi à deux décimales. Les axes A et B indiquent les positions initiales des coupes. Le curseur de la vue interactive peut ensuite s’en écarter. Le cartouche indique la date d’export à Casablanca et un indice calculé à partir de la géométrie du niveau. Cet indice sert au rapprochement de deux planches. La révision complète du bâtiment figure dans le manifeste du ZIP.

Pour contrôler une porte, lire son numéro dans l’arc de débattement et lui ajouter le préfixe indiqué au cartouche. Par exemple, P01 au deuxième étage donne `N2-P01`. Chercher le même repère dans l’IFC et dans les données étendues SMK du DXF de cette révision. Aux très petites échelles, certains numéros sont omis pour préserver la lisibilité du dessin.

### Options d’usage et carnet des baies · P56 et P57

Au rez-de-chaussée, ouvrir **Accès, mobilier et gaines** puis **Simuler une cuisine semi-ouverte**. Cette option apparaît si un écran de 80 mm d’épaisseur côté séjour peut couper la ligne entre les centres du canapé et du plan de travail en vue de dessus. Le moteur vérifie l’emprise des meubles dessinés et les battants dans une zone de 900 × 1 100 mm au bout de l’écran. Sur la maison équilibrée de référence, un écran de 2 000 mm laisse une ouverture de 1 930 mm. Le choix reste local et réversible. L’intimité selon la hauteur, le parcours complet, les fixations et l’accessibilité demandent une étude complémentaire.

Pour un WC séparé sans baie ni gaine verticale, le schéma peut proposer une branche en plafond vers la gaine de la salle d’eau voisine. Le tracé direct de 2 m maximum occupe une bande de 200 mm et traverse une seule cloison de 100 mm. Ces valeurs sont des hypothèses de dessin. Vérifier la hauteur disponible, la structure, les traversées, les débits, les entrées d’air et les sorties en toiture. Un local sans tracé reste signalé.

Dans le ZIP, **Usages.pdf** rassemble une planche vectorielle A3 par niveau avec les options disponibles et le carnet des baies. L’écran apparaît sur la planche d’étude dès qu’il est proposé, indépendamment de la case de prévisualisation. Les options restent hors IFC et métrés. Les plans de **Planches.pdf** portent aussi les repères F en vert près des fenêtres quand la place le permet. Le carnet donne tous les identifiants complets, la largeur brute de la baie, le passage de la porte, son sens IFC et l’allège de la fenêtre en millimètres depuis le sol du niveau.

### Pièces d’eau en plan et en élévation · P74

Dans le ZIP d’une étude à plusieurs niveaux, ouvrir **Interieurs.pdf**. Chaque pièce d’eau dispose d’une feuille A3 vectorielle. Sur la maison de référence, le plan est au 1/25 et les deux élévations partielles au 1/20. Les échelles sont ajustées à la place disponible et indiquées sur la feuille. Pour les conserver, imprimer à 100 % sur du papier A3.

Dans le plan, le nord est en haut. La flèche A indique le mur de la vasque, la flèche B celui de la douche. La distance d’axe indiquée au-dessus de chaque vue se mesure depuis l’angle gauche du mur complet, en regardant le mur depuis la pièce. Les axes et les emprises reprennent la géométrie de l’étude. Le contour suit les décrochements de la pièce, notamment si les WC sont séparés. Si une baie coupe l’appui du meuble, la vue est remplacée par une mention de contrôle.

L’intervalle entre les emprises de la vasque et des WC est dessiné quand elles se font face dans le sens est-ouest et que ni un objet dessiné ni un battant ne traversent la bande commune. Sur le R+2 témoin, il mesure 1 234 mm avant finitions. Cette mesure ponctuelle ne certifie pas l’accessibilité de la pièce.

Les finitions forêt et grenat permettent de comparer deux intentions. Les hauteurs des équipements reprennent les hypothèses graphiques de la scène, depuis le sol du niveau. Le dessin des joints est illustratif. Vérifier les supports, le calepinage, les réseaux et l’étanchéité avant toute exécution. Le mobilier et ces finitions restent hors IFC et quantités.

### Coupes et façades dans le ZIP · P84

Ouvrir **Profils.pdf** pour comparer les quatre planches A3 vectorielles à la maquette. La révision imprimée reprend les huit premiers caractères de la révision du manifeste. L’échelle de la vue principale figure près de la barre de 4 m. La vignette de repérage du RDC a sa propre échelle. Imprimer à 100 % et vérifier la barre avant toute mesure sur papier.

- **A–A** regarde vers l’est, au milieu de la première volée. Sur le R+2 témoin, la coupe est à 700 mm du nu ouest. Les marches en coupe apparaissent en ocre foncé et la volée située derrière en ocre clair. Les paliers intermédiaires sont à +1 500 et +4 500 mm. Les 2 800 mm mesurés entre le sol et la sous-face de la dalle de la pièce principale ne mesurent pas l’échappée de l’escalier.
- **B–B** regarde vers le nord à mi-profondeur, à 4 400 mm du nu sud sur le témoin. Les portes vues de face et entièrement visibles peuvent porter leur repère complet. Les numéros de pièces renvoient à **Planches.pdf**. Les deux positions du ZIP restent celles des flèches A et B des plans, même après déplacement des curseurs dans le navigateur. Si B–B longe une cloison sans traverser de pièce au RDC, la légende indique une position Y à essayer dans la vue 3D pour examiner le dégagement.
- **Nord et Sud** présentent les baies du modèle. La cote inscrite dans le panneau indique la largeur brute de la baie. La chaîne inférieure rejoint les axes du RDC. Dans le tableau de chaque façade, les axes se mesurent depuis le bord gauche de la vue, donc depuis l’est au nord et l’ouest au sud. La dernière colonne indique la hauteur du seuil ou de l’allège depuis le sol du niveau concerné. Sur le témoin, la porte nord N0-P03 est à 7 600 mm du bord gauche, soit 3 000 mm du nu ouest. Vérifier la largeur de passage dans **Usages.pdf**.

Les coupes utilisent les solides de la scène, y compris les trémies et les dalles. Les couleurs, les cadres de menuiserie et le schéma des marches sont indicatifs. Le décor de présentation, le mobilier et la pente proposée en toiture sont absents de ces profils. Les altitudes partent du sol du RDC. Structure, terrain, enveloppe, garde-corps et échappée définitive restent à étudier.

Pour contrôler l’export dans `backend`, exécuter `python -m unittest discover -s tests -p test_profiles84.py`. Avec les lecteurs locaux décrits dans `verify_audit55.py`, la commande `python -B verify_audit55.py --jobs 2` vérifie également les contours imprimés des panneaux de façade et des paliers, les identifiants, les formats et les chevauchements de texte sur les jeux d’essai.

### Toiture et escalier

Depuis P50, le ZIP des études rectangulaires R+1 et R+2 comprend **Toiture.pdf**. L’IFC et la vue en volume utilisent la même dalle de toiture et quatre acrotères de 150 × 450 mm. Deux sorties de 220 × 150 mm sont réservées à l’ouest. Sur la maison de référence, l’arase du dernier mur est à +8,80 m, le dessus de la dalle à +9,00 m et le haut de l’acrotère à +9,45 m. Les 93,28 m² de toiture sont comptés séparément des dalles de plancher. Une vue historique sans ces objets conserve son ancienne géométrie.

Le plan propose une pente de 1,5 % vers l’ouest, également visible en pointillé sur la coupe B–B de la visionneuse. La forme de pente, l’étanchéité, les descentes, les protections et les finitions restent à concevoir. Les points de collecte proposés doivent être compatibles avec la parcelle, la mitoyenneté et le dimensionnement hydraulique. L’acrotère est prévu pour une toiture non accessible.

La planche mesure le jeu vertical brut au-dessus des surfaces des marches et paliers, jusqu’à la première dalle ou marche modélisée en surplomb. Pour la maison R+2 témoin, la valeur minimale est de 2,80 m sur 34 surfaces. La rampe pointillée de 1 m est une hypothèse graphique. La structure, les poutres, les finitions, l’échappée définitive et les garde-corps demandent une vérification professionnelle.

### Façades

Le bouton **Décor rose** applique ou retire un parement de façade sur les vues et les exports A3. Les arcs des baies avancent de 380 mm. Sur les trumeaux libres au nord et les murs latéraux, les arcades pleines proposées avancent de 620 à 860 mm. Elles conservent le mur opaque et laissent les sorties de toiture dégagées. Ces éléments de présentation hors IFC exigent une vérification des retraits, de la mitoyenneté et du mode de fixation. La largeur des tableaux tient compte des trumeaux voisins. La mesure des ouvertures reste celle des baies rectangulaires. La maison témoin comporte quatre baies au nord, sept au sud et aucune à l’est ni à l’ouest. Les deux sorties de toiture à l’ouest sont comptées séparément. Le terrain à −0,20 m est une hypothèse de dessin.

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

Dans `backend`, exécuter `python -m unittest discover -s tests -p test_roof50.py`. Dans `frontend`, exécuter `CI=true npm test -- --watchAll=false --runInBand LevelViews.test.js`. Vérifier ensuite l’exemple R+2 en navigateur. Au nord, la porte de 1 m du RDC doit apparaître à droite de la fenêtre. La coupe A–A initiale passe à 700 mm du nu ouest. Les dalles supérieures conservent leur trémie. Sur les six vues, l’arase est à +8,80 m et l’échelle vaut 1/50. Le fichier imprimable doit fournir six pages. Refaire la visite sur écran tactile, déplacer la coupe et contrôler les vues exportées avant tout partage.

## Comparer la table au plan et vérifier une retouche

La vue **Repas · RDC** reprend une implantation de la table et de ses chaises lorsque le plan meublé en autorise une et que le séjour offre un point de vue dégagé. Les emprises proviennent du même calcul que les deux planches A3. Sur la maison témoin équilibrée, la table de 1 800 × 750 mm est centrée en X 1 900 et Y 1 650 mm. Les six chaises se répartissent en deux rangées de trois. Ces accessoires de présentation restent hors des quantités IFC. Les dimensions et les matériaux de la vaisselle sont illustratifs.

Dans l’atelier, conserver la vue rendue avant d’importer une finition IA en PNG au format 16/10. Les deux vues doivent garder le même cadrage. L’outil compare les contours sur 320 × 200 pixels. Il bloque une image peu lisible, une perte supérieure à 20 % ou un ajout supérieur à 24 %. Ces seuils ne mesurent pas la fidélité géométrique. Examiner à la main les baies, les meubles, les perspectives et les détails fixes avant d’accepter la paire. La planche imprimée doit conserver le renvoi à la page d’origine.

### Rendu et références du studio · P58 à P65

Dans l’atelier 3D, choisir une vue et les finitions. La finition rose habille les arcades pleines de lames de bois, avec appui, joints et appliques d’entrée. L’enveloppe et les percements proviennent toujours du modèle. La vue de façade représente ces habillages à titre indicatif. En mitoyenneté déclarée, les reliefs restent exclus. L’option de bassin de 6 × 2,8 m reste désactivée au départ. Elle requiert un jardin, une profondeur bâtie de 7 m et, si la parcelle est renseignée, 6,15 m de marge disponible à l’est après le contrôle conservateur des retraits. Sans parcelle, le terrain est fictif. Confirmer l’implantation, la structure, les réseaux et la sécurité indépendamment. Ces options de présentation restent hors IFC et quantités.

Les vues interactives utilisent WebGL. Les fichiers de caméra antérieurs restent lisibles. Un ZIP de rendu contient le cadrage et les scripts à utiliser dans une session Blender 4.3 locale et vierge. Pour l’extérieur, conserver le GLB à côté du JSON. Cycles enrichit le site, adapte les matériaux et remplace les végétaux simplifiés. Le rendu peut être long sur un petit poste. Les vues des pièces d’eau et du repas utilisent la géométrie des équipements fournis par l’étude. Les objets de décoration restent illustratifs. Le mode léger allège l’aperçu.

**Références et palettes du studio** analyse les couleurs d’une image locale sur un canevas de 72 × 72 pixels. Le regroupement des couleurs propose des choix parmi les matériaux disponibles. Les appliquer explicitement. Les huit palettes facultatives mémorisées dans ce navigateur sont partagées entre ses utilisateurs. Les données se limitent à six identifiants de finitions. Le JSON SMK-FINITIONS-65 transfère ces choix sur un autre appareil. L’application ne transmet ni photo ni nuancier à un prestataire.

Pour une retouche externe, retenir le brut ou charger le PNG source, puis cocher l’option IA avant le second PNG. Le contrôle compare les contours à 320 × 200 sur la paire au même cadrage. Dans chacun des deux sens, un pixel marqué recherche un contour voisin à deux pixels. Le contrôle signale une perte globale supérieure à 20 %, un ajout supérieur à 24 % ou une différence supérieure à 66 % du poids des contours d’une zone parmi 40, avec au moins 68 points de référence dans le sens examiné. Il bloque aussi les vues trop uniformes. Les couleurs, matériaux et végétaux peuvent provoquer des alertes. Un résultat favorable nécessite encore une vérification visuelle et une confirmation explicite. Le classement IA est déclaratif. Ne jamais présenter une retouche comme un original. La génération n’est pas intégrée au serveur.

Le comparatif autonome dans /smk65/index.html utilise uniquement la maison fictive. Pour la variante IA sur la source P55, une alerte locale en bas à gauche a entraîné le rejet. La variante reste dans la démonstration de contrôle, en dehors du dossier client. Aucun fichier natif de projet externe n’est inclus.
