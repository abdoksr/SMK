# Assistant plans • V2.10

Dans **Organisation → Projets → ouvrir un projet → Assistant plans**, utiliser des données fictives pour la recette. Le moteur fonctionne par règles locales. Les quatre parcours conservent les sessions et les autorisations du projet. Les dessins restent des esquisses à examiner avec Khaoula.

## 1. Réviser un logement

Prendre [l’appartement de 100 m²](../backend/tests/appartement_b.txt), choisir la première variante équilibrée, la confirmer et l’enregistrer. Demander « Déplace la cuisine près du jardin au sud, agrandis le salon de 4 m², transforme la chambre 3 en bureau et conserve les murs extérieurs. »

Garder les limites initiales pour contrôler le refus du transfert de surface. Pour étudier une révision du programme, lever explicitement la protection des surfaces de départ. Le séjour passe de 27,16 à 31,16 m² en prenant 4 m² sur la cuisine. Celle-ci reste ouverte, sans fenêtre dédiée dans cette proposition. Examiner les écarts et les ouvertures avant de confirmer. Un ordre de déplacement qui ne précise pas la façade du jardin doit être complété. Un verrou ou un minimum explicite reste prioritaire.

Les déplacements utilisent des cloisons et des zones compatibles. Ils peuvent échouer même si une autre distribution serait possible. Les révisions enregistrées restent séparées du dessin de départ. Rouvrir la version d’origine depuis l’historique pour repartir de celle-ci.

## 2. Superposer des niveaux

Utiliser [la maison R+1](../backend/tests/levels1.txt) puis [la maison R+2](../backend/tests/levels2.txt). Lire les hypothèses et les surfaces par étage avant confirmation. Vérifier le départ au rez-de-chaussée, l’arrivée sur le palier, l’escalier à deux volées, les trémies et la superposition des pièces d’eau. La surface utile exclut l’escalier. Le contrôle exige une emprise rectangulaire constante et une disposition compatible avec le noyau proposé. Un niveau incompatible empêche le dessin de l’ensemble.

Télécharger un DXF, PDF ou PNG par étage et un IFC pour l’ensemble. Ces études sont calculées sur demande. Conserver localement le programme et les téléchargements avant de quitter la page. La structure, les réseaux, l’échappée, la conformité et la faisabilité de construction restent à vérifier.

## 3. Étudier une copie DXF

Choisir l’exemple de deux pièces. Décaler la limite est de la première pièce de +100 mm. Les surfaces obtenues doivent être de 16,00 et 15,20 m². Verrouiller la seconde pièce pour constater le refus, puis la déverrouiller et confirmer la copie. Relire le DXF téléchargé et vérifier que les deux pièces de la source font encore 15,60 m².

DXF texte de 2 Mio maximum avec unités déclarées en mm, cm ou m. Le lecteur utilise l’espace objet et des polylignes légères fermées sur les calques de surfaces reconnus. Les murs, cloisons, portes et fenêtres reconnus sont repris sous forme de tracés. Les déplacements se limitent aux séparations droites compatibles entre rectangles. Vérifier les limites affichées avant de télécharger la copie filtrée en mm. Des arcs sont discrétisés. Les blocs, mises en page, cotes, meubles et calques non reconnus ne sont pas restitués. Aucun DWG natif. Le calcul utilise le serveur SMK sans enregistrer le fichier ni modifier l’original.

## 4. Vérifier les échanges

Pour le [contrôle sur le poste](archicad-recette.md), ouvrir une copie dans un document vierge, choisir le logiciel dans SMK, comparer les mesures hors tout aux valeurs attendues et vérifier textes accentués, calques, portes, fenêtres et cotes. Refaire séparément dans l’autre logiciel. Le contrôle local du DXF et la fiche de mesures ne prouvent pas une ouverture dans le logiciel. La passerelle Archicad reste en lecture seule.

L’IFC4 contient les étages, les volumes des espaces intérieurs et les surfaces utiles. Il exclut l’escalier et le patio. La hauteur de plain-pied est supposée à 3 m. Sur plusieurs niveaux le moteur utilise la hauteur d’étage. Aucun élément constructif BIM n’est créé. Le contrôle hors ligne facultatif avec IfcOpenShell (testé en 0.8.3.post2) se lance par `python scripts/check_ifc.py fichier.ifc`. Il vérifie schéma, unités, appartenance aux niveaux, altitudes et volumes par rapport aux surfaces déclarées. Aucune dépendance IFC supplémentaire sur le serveur.

## Vérification et réversibilité

Les tests ciblés couvrent la redistribution, les niveaux, les copies DXF et les exports spatiaux. Les contrôles navigateur utilisent la base de test isolée. Le diagnostic de préproduction SMK210 utilise les exemples du dépôt et ne sauvegarde aucune étude. Aucun appel à une API de génération. Aucune migration de données. Si nécessaire, rétablir ensemble les deux services sur la révision précédente et conserver les études V2.10 et leurs téléchargements. Un ancien moteur peut ne pas relire les nouvelles révisions.
