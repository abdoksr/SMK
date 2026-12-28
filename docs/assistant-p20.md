# Assistant plans P20 · Étudier une montée

Dans **Organisation → Projets → Assistant plans → Escaliers**, indiquer la largeur et la profondeur disponibles, la hauteur finie de sol à sol et la largeur de volée. Les cotes sont en millimètres. Déplier **Marches, paliers, trémie et garde-corps** pour préciser les hypothèses. Choisir le sens et le mode, puis comparer. Le classement privilégie le confort en Standard et donne davantage de poids à la compacité en Équilibré. Les mêmes contrôles géométriques s’appliquent.

## Lire l’exemple

**Exemple en L** reprend une étude fictive inspirée de la photo. La réservation mesure 3 960 × 3 960 et la hauteur 3 150. Avec 18 hauteurs de 175, un giron de 250 et une volée de 1 500, chaque bras occupe 8 × 250 + 1 500 = 3 500. Le numéro 09 correspond au palier à +1,575 m. Le numéro 18 repère l’arrivée à +3,150 m. Le développé horizontal atteint 5 500 le long de la ligne de foulée. Cette longueur inclut le passage par le palier. La pente de 35,0° est arrondie.

Choisir une forme retenue, vérifier ses réserves et confirmer pour exporter le PDF et le DXF. Après un changement de cote, relancer la comparaison. Un tracé refusé reste exclu de l’export. La confirmation autorise uniquement le téléchargement de cette étude.

## Reprendre un projet

Dans une esquisse guidée ou à plusieurs niveaux, sélectionner un niveau de départ puis **Étudier l’escalier de ce niveau**. L’atelier reprend les paramètres disponibles dans une étude séparée. Le plan, la trémie du bâtiment, les étages, l’historique et les exports du bâtiment restent inchangés. Étudier une montée à la fois. Une arrivée seule se consulte depuis le niveau inférieur. Vérifier le seuil et les cotes reprises avant de comparer. Pour le témoin D01, une bande de seuil de 100 dans la réservation de 2 100 × 4 000 laisse une emprise de 2 100 × 3 900.

## Portée du dessin

- Les cinq formes sont le droit, le L à palier, le U à palier, le quart tournant balancé et l’hélicoïdal de moins d’un tour. La place disponible peut en écarter certaines ou toutes. Les limites de recherche et de confort du moteur sont des hypothèses internes.
- L’échappée est évaluée pour la dalle renseignée avec une trémie centrée. Si aucune trémie n’est précisée, le calcul suppose que la projection de la montée est entièrement dégagée. Une trémie qui déborde exige un raccord d’arrivée à étudier. Les poutres, les superpositions d’étages, la structure, les collets, la fixation des garde-corps, les accès et les textes applicables demandent une vérification par l’architecte.
- Le plan numérote les hauteurs. L’élévation projette les marches et les garde-corps schématiques. La coupe déroule la ligne de foulée. Les altitudes sont exprimées en mètres. Le PDF A3 s’imprime à 100 % selon l’échelle indiquée pour chaque vue.
- Le DXF est en millimètres à taille réelle dans l’espace objet. Utiliser la présentation SMK-A3 et ses trois fenêtres verrouillées pour retrouver la composition. Contrôler les polices, le traducteur, les cotations et la sortie papier sur le poste de travail. Aucun objet escalier BIM natif n’est créé.

## Reproduire les tests

Depuis le dossier backend, avec ses dépendances installées, exécuter les commandes suivantes.

```sh
python -m unittest discover -s tests -p 'test_stair*.py'
python -B verify_stairs20.py --project
python -B verify_stairs20.py --all-exports
```

Le témoin de projet vérifie les exports R+2 précédents dans les deux modes. Le second banc contient 14 programmes synthétiques par mode. Chaque programme demande les cinq formes. Les assertions portent sur les acceptations et refus attendus, la géométrie et la relecture des fichiers de chaque forme retenue. Le nombre de programmes réussis ne mesure ni un taux de faisabilité de toutes les formes ni une conformité réglementaire. En préproduction, la valeur de construction facultative `SMK_P15_BENCH=stairs:<commit de 40 caractères>` ajoute le témoin et un export signé de l’exemple à la vérification complète sans accès à la base.
