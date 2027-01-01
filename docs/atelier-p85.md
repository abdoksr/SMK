# Atelier SMK · P76 à P85

## Présentation et modèle

Dans le studio 3D, la maquette montre un niveau meublé avec les murs coupés à 1,25 m. Les deux coupes de structure se déplacent le long des axes X et Y. Revenir aux repères du PDF pour comparer avec les sections A–A et B–B du fichier Profils.pdf dans le dossier technique. Les exports GLB de maquette et de coupe servent à la revue. Le carnet public /smk85/index.html montre des vues précalculées de la maison de démonstration.

Les scènes d'ambiance utilisent les scripts Blender de smk44 et smk55. Les plantations, les objets, les luminaires et les matières sont des propositions visuelles. Les vues de présentation ne modifient ni les pièces ni les quantités du projet.

## Essai de passage

La grille de 50 mm déplace un carré de 600, 750 ou 900 mm, en restant parallèle aux axes, au moyen de pas orthogonaux. La zone atteignable part de l'intérieur de l'entrée au RDC et du palier aux étages. Chaque niveau est testé séparément. Activer ou masquer la prise en compte du mobilier pour distinguer l'effet des meubles de celui de la structure. Les portes sont supposées ouvertes. Les tests utilisent les largeurs du modèle et des enveloppes simplifiées pour le mobilier.

La ligne rejoint une position près du repère de la pièce. Elle ne modélise ni la rotation, ni les mouvements d'ouverture, ni les franchissements entre étages. Un échec au gabarit exact peut dépendre de l'origine de la grille. Les résultats servent à comparer des variantes. Une vérification des passages utiles, des débattements et des contraintes du projet reste nécessaire.

## Exemple de variante indépendante

Sur la maison R+2 de tests/levels2.txt, à 900 mm, la simulation rejoint trois zones sur dix-neuf avec les portes intérieures de 800 mm. La variante de 950 mm rejoint dix-neuf zones sur dix-neuf. Au R+2, un déplacement de 230 mm vers l'est des ouvertures d3 et d8 ramène le recouvrement frontal calculé de 205 mm à zéro. Cette variante est fournie séparément dans le dossier de comparaison. Le modèle initial reste inchangé.
