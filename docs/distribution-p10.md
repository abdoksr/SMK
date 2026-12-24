# P10 · Distributions, patios et limites mitoyennes

## Dans l’Assistant plans

Indiquer la largeur et la profondeur de l’enveloppe hors tout. Donner les épaisseurs de mur et de cloison, puis les surfaces utiles de toutes les pièces, y compris le dégagement. Inscrire la surface à ciel ouvert du patio sur une ligne distincte. Pour interdire les ouvertures, préciser les côtés concernés. La seule mention d’une mitoyenneté demande encore une confirmation.

Trois formulations prises en charge illustrent la démarche.

- « Forme en L. Retrait sud-ouest de 3 × 2 m. »
- « Forme en U. Retrait central sud de 3 × 2 m. »
- « Façades est et ouest mitoyennes sans ouverture. »

Les deux premières formes demandent des programmes séparés. Pour le L, indiquer un coin lorsque le retrait est au sud. Pour le U, le retrait est centré. Le premier nombre mesure toujours la largeur est-ouest et le second la profondeur nord-sud. Les anciens programmes sans côté explicite conservent l’hypothèse nord-est pour le L, nord pour le U. L’emplacement retenu est indiqué dans les motifs de la variante.

## Exemple synthétique de villa à patio

```text
Villa marocaine avec patio, de plain-pied.
Enveloppe extérieure : 12 m x 12 m.
Murs extérieurs : 25 cm. Cloisons : 10 cm.
Pièces :
- Entrée : 5 m²
- Séjour : 30 m²
- Cuisine : 13 m²
- Chambre parentale : 22 m²
- Chambre 2 : 19 m²
- Salle de bain : 8 m²
- WC : 3 m²
- Dégagement : 12 m²
- Patio : 16 m²
Contraintes : entrée au nord. Séjour au sud. Cuisine ouverte sur le séjour.
Chaque chambre a un accès par le dégagement. Patio central à ciel ouvert. Style marocain.
- Façades est et ouest mitoyennes sans ouverture.
```

Sur cet exemple, chaque chambre prend jour en bout d’aile, au nord ou au sud. La cuisine reçoit une fenêtre sur le patio. Les variantes desservent le patio par le séjour, la galerie ou les deux. La galerie donne un accès intérieur aux chambres, même lorsque le patio est fermé. Le style et la compatibilité des baies avec le voisinage restent à apprécier par Khaoula.

## Modèle et limites

Le moteur explore un nombre limité de dispositions en millimètres. Il calcule les deux bandes à partir de la surface disponible dans chaque tranche du décroché. Il évalue les parois, les seuils et les pièces par rapport à l’emprise réellement bâtie. Les cotes de la découpe sont reportées sur les arêtes du plan et dans le DXF. Lorsque le sens de l’entrée impose une symétrie, l’emprise retrouve le côté du retrait demandé avant vérification.

Pour un plan en retrait, le contrôle de mur aveugle couvre aussi les portions décalées de la façade orientées du même côté. Cette interprétation prudente peut éliminer des solutions en l’absence d’un relevé de parcelle. Les contraintes d’orientation explicites restent contrôlées sur la façade principale. La lumière d’un patio ne remplace pas une fenêtre sur rue demandée explicitement.

La sélection compare l’affectation des surfaces après neutralisation des miroirs et les accès directs utilisables après ameublement. Les deux modes peuvent retenir les mêmes dessins. Trois distributions géométriques peuvent partager des liaisons, notamment sur un U dont le dégagement traverse toute la largeur. Les essais de patio cherchent aussi plusieurs rapports largeur/profondeur et plusieurs positions de pièces de service.

Les formes étudiées restent orthogonales avec un seul décroché mesuré ou une cour centrale. La recherche ne couvre ni les polygones de parcelle libres ou obliques, ni les retraits multiples, ni leur combinaison avec une cour. Une aile de trois chambres entre deux façades latérales aveugles peut rester sans solution si la chambre centrale ne peut recevoir de lumière extérieure. Un refus de cette famille ne démontre aucune impossibilité générale. Les contrôles ne valent pas validation des règles locales, du climat, de la structure ni des menuiseries réelles.

## Rejouer les contrôles

Depuis le dossier backend, avec les dépendances de test installées et sans réseau, lancer la commande suivante.

```sh
PYTHONPATH=tests python -m unittest -v test_extended_distribution test_extended_layout test_housing_brief test_plan_diversity test_service_gallery
```
