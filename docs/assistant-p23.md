# P23 · Maison à cour et coupe vérifiable

## Utilisation dans Organisation

Dans **Assistant plans**, joindre le cahier, contrôler la ligne du lot et son usage, puis confirmer les hypothèses de l’étude. Vérifier les mesures de la cour et la rue sur le plan d’impact. La mention « plafond non vérifié » reste visible quand le dossier ne fournit pas de plafond exploitable. Choisir le mode et l’option, puis étudier l’escalier en L. Le changement de mode repart de l’étude en U.

Les **cotes du plan approuvé** acceptent une surélévation du sol fini du RDC en millimètres. La valeur vide est une hypothèse de zéro, différente d’un zéro saisi. La cote doit être rapportée au repère prescrit par la pièce applicable. Un niveau sous ce repère demande une étude séparée. En présence d’un plafond extrait du cahier, le solveur retranche la surélévation du budget vertical avant d’affecter des hauteurs sol à sol, en arrondissant au centimètre inférieur. Le contrôle tient compte des volumes de toiture. Un plafond saisi et confirmé manuellement reste un contrôle bloquant, sans changement automatique du programme.

Le modèle garde son origine au sol du RDC. La hauteur comparée inclut la surélévation. L’aperçu, les planches de présentation et de cotation et la coupe en L distinguent hauteur mesurée, seuil et marge. Le manifeste conserve les niveaux, la source, le mode et la variante. Une différence d’un millimètre peut bloquer la comparaison. Modifier le repère impose de revoir l’étude. Une mesure favorable ne garantit ni la hauteur libre habitable, ni l’échappée réelle, ni la conformité du projet.

## Choix d’aménagement

En L, pour une réception moderne et une cuisine ouverte, le mode Équilibré explore aussi les liaisons entre la rue, la cuisine et un séjour donnant sur la cour, et différentes répartitions des volées. Le modèle antérieur reste disponible si les liaisons ne sont pas praticables. La demande d’intimité est prioritaire. Un salon de surface imposée garde son solveur dédié. Le nombre de circulations distinctes est mesuré sur les accès directs praticables du RDC, en ignorant les noms et les miroirs.

Les chevets et les tables basses sont ajoutés sur les planches lorsque l’espace le permet, après contrôle des ouvertures, des places à table et des accès. Les couches de référence et l’IFC ne reçoivent pas ces accessoires décoratifs. Le filaire du vide de cour et les deux sens de circulation des étages intermédiaires complètent les vues en L. Les lignes de cotation restent hors emprise sans déplacer leurs points de mesure.

## Recette reproductible

Depuis le dossier backend avec les dépendances du projet, sans base ni compte.

```sh
python verify_sheets23.py
PYTHONPATH=.:tests python -m unittest test_section_height23 test_studio_annotations23 test_studio_accessories23 test_residential_diversity23
```

Pour la recette de construction en préproduction, utiliser le paramètre temporaire SMK_P15_BENCH avec le préfixe plates suivi de deux-points et du SHA complet. Le cas synthétique charge un PDF de deux pages via le lecteur habituel. Les deux modes doivent produire trois variantes, six réseaux RDC au total et trois répartitions des volées. La variante A de chaque mode passe par les deux aperçus, les neuf pages A3, les neuf DXF et la relecture des quatre DXF techniques. Le nombre de cotes dépend des ouvertures. Le contrôle exige toujours le décompte exact du plan et au moins les 90 cotes de référence.

Conserver les cahiers réels et les fichiers de sortie hors du dépôt. Le dossier individuel se relit dans SMK avec une vue de studio active. Pour comparer plusieurs variantes, extraire d’abord le dossier de la variante choisie. Les logiciels CAO du cabinet requièrent un contrôle séparé.
