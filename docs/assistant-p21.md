# P21 · L’escalier en L dans la maison

Dans Organisation, ouvrir le projet et son Assistant plans. Choisir la variante de la maison, lire les réserves et tracer le U. Sous l’aperçu, utiliser **Étudier un escalier en L**. Si des retombées de poutres sont connues, saisir les rectangles en millimètres depuis l’origine du plan et la profondeur totale mesurée depuis le dessus de la dalle haute, dalle comprise. Comparer les surfaces de la variante initiale avec chaque L. Le tracé en L exige une nouvelle confirmation. Le bouton de retour au U restitue l’étude d’origine tant que la demande n’a pas changé.

## Essai sans dossier client

> Maison marocaine R+2 à Marrakech sur terrain de 8 × 10 m, façade sur rue de 8 m, cour de 3 × 4 m au fond à droite, 3 chambres, salon moderne et cuisine ouverte.

Sélectionner l’usage familial, sans sas supplémentaire et les hauteurs provisoires. Refaire l’essai en standard puis en équilibré. La variante A équilibrée conserve le séjour et les trois chambres. La circulation entre arrivée et départ utilise davantage de surface. La terrasse passe de 40,50 à 34,92 m² et chaque salle d’eau de 6,83 à 4,08 m².

Le noyau accepte les maisons familiales rectangulaires R+2 et R+3 à cour arrière d’angle depuis le RDC, sous réserve d’un emplacement suffisant et de hauteurs d’étage identiques. L’atelier de détail reste indépendant pour les autres formes. Une cage verrouillée, un modèle incompatible, une poutre qui traverse la trémie ou un retour impraticable empêchent cette proposition. L’escalier en L ne se substitue jamais automatiquement à la solution initiale.

## Lecture de la coupe

La coupe développe la ligne de foulée en dépliant les deux volées à angle droit, avec les altitudes des paliers de repos. Lire le retour horizontal sur les plans. Le dernier numéro indique l’arrivée. La flèche donne la montée puis la descente sur le plan de la terrasse. Les hauteurs sont calculées avant arrondi. Les valeurs du contrôle vertical supposent une épaisseur verticale de 180 mm sous les marches et les dalles, avec un objectif interne de 2 100 mm de passage. La vérification est limitée à la cage et aux paliers. Les poutres saisies sont les seules connues. La structure, les appuis, les garde-corps, les finitions et les règles locales restent à vérifier par les professionnels du projet.

Le [contrôle des seuils du dossier](reglementation-p21.md) reste distinct du calcul de la géométrie. Le [protocole de reprise CAO](archicad-p21.md) décrit les limites de la comparaison du ZIP, le repère et les tests à faire sur poste.

## Recette reproductible

Exécuter depuis le dossier backend avec les dépendances du projet et les polices du conteneur.

```sh
python -B verify_building21.py
PYTHONPATH="$PWD:$PWD/tests" python -m unittest test_stair_building21 test_building_exchange21 test_regulation_context21
```

Le contrôle facultatif du build de préproduction utilise uniquement des cas fictifs. Chaque mode relit les trois variantes de la maison, génère le dossier complet de la première et vérifie des décalages simulés sur des copies des quatre niveaux. Le banc historique de 90 logements est indépendant. I01 garde son résultat historique, avec un diagnostic séparé. Les retours DXF simulés et la relecture interne du fichier IFC ne mesurent pas le comportement d’un logiciel tiers.
