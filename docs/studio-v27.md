# SMK V2.7 · Esquisse automatique du studio

Dans **Organisation → Projets → Assistant plans**, coller le [programme de référence](../backend/tests/studio.txt), puis cliquer sur **Analyser le programme**. Vérifier les quatre lignes et les épaisseurs. Le champ « avec » conserve ici le coin nuit et le WC dans leurs pièces respectives.

## Essai de référence

1. Vérifier que la case du studio est cochée et cliquer sur **Tracer l’esquisse 2D**. La largeur de 7 m et la profondeur de 5 m sont les deux dimensions extérieures. Le nord est en haut.
2. Cliquer sur chaque ligne du tableau pour retrouver sa zone sur le dessin. Le plateau intérieur mesure 6,60 × 4,60 m, soit 30,36 m². Les cloisons occupent 0,32 m². La baie de la porte intérieure représente 0,09 m² de seuil exclu. La surface restante de 29,95 m² comprend 3 m² d’entrée, 17,95 m² de séjour, 5 m² de cuisine et 4 m² de salle d’eau.
3. Si cette proposition convient, accepter la surface utile proposée, puis exporter le PDF ou le DXF. L’export seul ne crée aucune étude dans l’historique. Une modification ou une réouverture demande de nouveau l’accord en cas d’écart. L’enregistrement est volontaire et propre au projet.
4. Ouvrir le DXF sur une copie de travail dans le logiciel cible. Contrôler une longueur horizontale de 7 000 mm, une verticale de 5 000 mm, les accents et les ouvertures. Activer le calque **SMK-SURFACES** pour afficher quatre contours fermés. Les aires géométriques sont en mm². Diviser par un million pour lire des m². Vérifier la lecture des cotations natives, puis conserver la version du logiciel et les résultats de l’essai.
5. Imprimer à 100 % sur A3. Pour l’exemple au 1/25, mesurer 280 × 200 mm sur la feuille. Les variantes de plus de 7 m de large ou de 5 m de profondeur passent au 1/50.

## Fonctionnement et limites

Le mode studio nécessite quatre espaces uniques identifiables, les deux dimensions extérieures, les murs et les cloisons. Le calcul travaille en millimètres entiers. Il cherche une salle d’eau compacte et ajuste le partage de la bande nord pour loger la cuisine ouverte et l’entrée. Le séjour occupe le reste du sol. Le tableau est arrondi au centième. Les contours et les données étendues DXF conservent les mesures géométriques.

La configuration proposée conserve l’entrée au nord, la salle d’eau au nord-est, la cuisine au nord-ouest et la pièce à vivre au sud. Le mobilier de principe comporte un lit de 140 × 190 cm, un rangement, une cuisine et des sanitaires. Deux fenêtres hautes au nord et la porte coulissante de la salle d’eau sont des hypothèses de conception. L’implantation, les passages après pose des menuiseries, la structure et la ventilation restent à étudier avec Khaoula.

Le calcul refuse les cas qu’il ne sait pas loger dans cette disposition. Un refus ne démontre pas l’impossibilité du projet. Relire les consignes complémentaires, dont l’interprétation reste partielle. Les programmes hors de ce mode conservent le schéma de surfaces V2.6. Le passage explicite au schéma désactive les contraintes d’enveloppe et le dessin des parois.

## Vérification technique

Le serveur recalcule chaque tracé et n’accepte aucun polygone fourni par le client. Les trois rendus utilisent les mêmes coordonnées. Le DXF R2013 déclare les millimètres et sépare les calques SMK-MURS, SMK-CLOISONS, SMK-PORTES, SMK-FENETRES, SMK-LIMITES, SMK-MOBILIER, SMK-SANITAIRES, SMK-SURFACES, SMK-COTES et SMK-TEXTES.

Les suites test_studio_brief, test_studio_geometry, test_studio_dxf, test_space_program et DesignStudy couvrent le texte original, les variantes, les erreurs, la confirmation et les exports. Le contrôle de préproduction relit le DXF émis par l’API sur le projet fictif existant. La vérification par bibliothèque DXF laisse l’ouverture dans les applications de bureau à tester.
