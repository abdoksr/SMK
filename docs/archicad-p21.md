# P21 · Essai de superposition de l’escalier en L

Utiliser un projet de démonstration sans données client. Prévoir un dossier vierge
par variante et par mode. Relever la version de SMK, la variante, le mode,
la version d’Archicad et les réglages des traducteurs DXF et IFC. Garder
les originaux à part et travailler sur des copies.

## Contrôle de référence

1. Dans Organisation, ouvrir le projet puis **Assistant plans**. Étudier un R+2
   avec escalier en L, valider les hypothèses d’esquisse après lecture et choisir
   **Télécharger le dossier ZIP**. Refaire l’essai en mode standard et équilibré.
2. Dans **Comparer un retour DXF complet**, sélectionner l’archive d’origine
   puis **Comparer**. Le contrôle doit retrouver quatre niveaux. Le ZIP est
   envoyé au serveur du studio à cette étape. Le contrôle local par étage reste
   disponible séparément selon la [procédure de recette](archicad-recette.md).
3. Extraire l’archive. Comparer les niveaux de `Planches.pdf`, imprimé à 100 %,
   avec la coupe développée. Relever les hauteurs, le sens des volées et le
   dernier numéro à chaque arrivée. Le DXF de coupe a son propre repère.

## Essai dans un fichier Archicad vierge

1. Créer les quatre niveaux aux altitudes de `Manifeste.json`. Placer chaque
   plan sur son étage en espace objet, en millimètres. Conserver l’origine XY
   commune et l’orientation. Appliquer chaque altitude une seule fois.
2. Pour le cas de démonstration de 8 × 10 m avec cour de 3 × 4 m, mesurer
   8 000 × 10 000 mm et 3 000 × 4 000 mm au nu extérieur. Contrôler le côté de la
   cour depuis la rue. Superposer le tracé des marches de chaque niveau à
   la trémie du niveau supérieur. Vérifier les deux volées, le palier intermédiaire,
   les garde-corps dessinés et la liaison entre le dernier nez et le palier.
   La représentation sur la terrasse rappelle l’escalier qui y arrive.
3. Réexporter les plans seuls en DXF texte UTF-8, en mm, avec les calques SMK,
   textes simples, cotes natives et polylignes fermées conservés. Garder les noms
   `01-RDC.dxf`, `02-R1.dxf`, `03-R2.dxf` et `04-Terrasse.dxf`. Placer uniquement
   ces quatre fichiers dans un ZIP de 4 Mio maximum, avec au plus 2 000 000
   octets par DXF. Répéter la comparaison sur la même variante. Consigner
   chaque niveau et calque signalé. Une entité convertie en bloc ou en arc
   peut rendre le retour non comparable.
4. Sur une seconde copie, déplacer un seul nez de marche de 20 mm en X au R+1.
   Réexporter puis recomparer. Si le retour initial était identique, seul
   le calque `SMK-MARCHES` du R+1 doit présenter un écart.
5. Ouvrir `Maquette.ifc` dans un fichier séparé. Examiner en coupe les trois
   escaliers, les six volées, les trois paliers intermédiaires et les trois
   trémies. Comparer les altitudes de marche et les dalles de 180 mm à la coupe
   PDF. Contrôler le sens de rotation et le raccord au sol de chaque palier.

## Limites du constat

Un retour identique atteste la concordance des tracés 2D comparés. Le contrôle
ignore la coupe jointe au ZIP, les mises en page, les styles, le mobilier en
blocs et l’IFC de retour. Il ne peut identifier le logiciel utilisé ni distinguer
deux étages au dessin identique. Vérifier visuellement les cotations et les textes.

La maquette d’étude IFC4 comporte des baies schématiques. Elle exclut notamment
les garde-corps, les acrotères de terrasse, la couverture et les réseaux. La
conversion en objets natifs, la structure, les échappées réelles, la conformité et
la validation architecturale restent à examiner avant tout usage en exécution.

Le contrôle automatisé hors ligne se rejoue depuis `backend` avec
`python -m unittest discover -s tests -p 'test_building_exchange21.py'`.
Il relit les représentations produites par SMK sans lancer Archicad.
