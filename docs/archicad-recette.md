# Essai du DXF et lecture Archicad · SMK 2.8

L’essai se fait dans **Organisation → Projets → Assistant plans** avec le compte de direction. Utiliser un projet fictif, une copie de travail et des fichiers sans données de client.

## Vérifier une esquisse sur le poste

1. Essayer le studio de 30 m². Contrôler le programme, la faisabilité et les surfaces. Confirmer une variante et la tracer. Télécharger les deux fichiers **PDF** et **DXF** de cette variante.
2. Dans **Archicad · Lire une maquette**, ouvrir **Tester le DXF sur le poste**. Sélectionner le DXF brut SMK de 2 Mo maximum. Le navigateur contrôle la déclaration du millimètre et compare les contours du modèle à l’esquisse affichée. Le fichier sélectionné reste local.
3. Dans Archicad, ouvrir le DXF séparément dans un document vierge. Choisir un traducteur réglé en millimètres, à l’échelle réelle du modèle. Éviter toute fusion avec un projet en cours. Si plusieurs présentations sont proposées, effectuer les mesures sur le modèle et hors du cadre papier.
4. Mesurer avec l’outil de mesure la distance entre les deux faces extérieures des murs. Refaire la mesure dans la direction perpendiculaire. Ignorer les annotations, les axes et le cartouche. Saisir les deux valeurs en millimètres et la version d’Archicad. Les deux dimensions doivent correspondre exactement.

| Programme d’essai | Largeur en mm | Profondeur en mm |
| --- | ---: | ---: |
| Studio 30 m² | 7 000 | 5 000 |
| T3 76 m² | 11 000 | 8 000 |
| T4 100 m² | 13 000 | 8 500 |
| Studio 32,70 m² | 7 300 | 5 200 |
| T3 80,50 m² | 11 400 | 8 200 |

5. Afficher le calque **SMK-SURFACES** masqué par défaut. Comparer au PDF les contours, les textes et accents, les cotes, le nord, le mobilier, les baies et les battements de portes. Cocher uniquement les points réellement constatés. Télécharger la **Fiche d’essai locale** avant de quitter la variante. Il s’agit d’un relevé déclaratif, sans validation automatique de la conception ou du BIM.
6. Fermer la copie sans enregistrer. Une autre variante exige un nouvel essai.

Si l’écart est d’un facteur 1 000, vérifier le réglage des unités dans le traducteur et l’unité d’affichage des mesures. Si les axes sont inversés, contrôler l’orientation lors de l’import. Si les contours diffèrent dès la sélection du DXF, repartir du fichier brut exporté pour cette variante. Le contrôle local vise le format texte SMK. Un réenregistrement dans un logiciel tiers peut modifier l’ordre des sommets ou des entités.

## Tester la passerelle Windows séparément

Le DXF 2D et les quantités d’une maquette BIM sont deux contrôles distincts. Les traits DXF ne définissent pas automatiquement les zones ou les murs natifs d’Archicad.

1. Télécharger le **Kit Windows** dans le même volet, puis extraire ses trois fichiers. Vérifier la présence de Python 3.10 ou ultérieur. Ouvrir une copie de maquette native dans une seule instance d’Archicad.
2. Dans un terminal ouvert dans le dossier extrait, lancer `py -3 -I SMK-Archicad.py --check`. Si le lanceur py est absent, utiliser `python -I SMK-Archicad.py --check`. Ce diagnostic envoie une seule demande locale de version et de numéro de compilation, sans consulter les éléments ni créer de rapport.
3. En cas d’échec, vérifier l’instance et le port. Le lecteur utilise uniquement la boucle locale 127.0.0.1 et le port 19723 par défaut. Si le port de l’instance est connu, l’indiquer explicitement avec `--port` comme décrit dans **Guide.txt**. Aucune recherche de service sur le réseau.
4. Pour le relevé de quantités, exécuter **Lire-la-maquette.cmd** puis comparer le JSON aux nomenclatures de la copie. Si une mesure est indisponible ou partielle, ne pas l’utiliser comme surface totale.
5. Le relevé JSON reste sur le poste. Pour un simple essai, ne pas cliquer sur **Rattacher au projet**. Ce bouton distinct enregistre le résumé dans SMK après confirmation. Le lecteur n’écrit aucune donnée dans Archicad.

Les contrôles automatisés utilisent des programmes fictifs, des exports du moteur et un serveur local de test. Ils ne prouvent pas l’ouverture du DXF dans Archicad ni la compatibilité du poste Windows. Les deux vérifications restent à effectuer sur le poste équipé.
