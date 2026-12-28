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

## P18 · Vérification par niveau du parcours guidé

Après confirmation et tracé dans **Assistant plans**, ouvrir **Tester le DXF sur le poste** sous les exports du niveau affiché. Changer de variante ou d’étage efface les contrôles de la vue précédente. Utiliser exclusivement une étude fictive pour la recette.

1. Télécharger le PDF et le DXF du même niveau. Choisir le DXF brut dans le premier champ. Le navigateur compare le dessin au modèle géométrique qui a servi à produire l’aperçu, indépendamment du nom du fichier.
2. Sur une copie vierge dans Archicad, contrôler les dimensions hors tout du dessin en mm. Sur une parcelle trapézoïdale, prendre la largeur maximale de la façade et la profondeur perpendiculaire. La longueur oblique donne une autre mesure. Comparer l’étage, la cote de niveau et la trémie au PDF. Les mesures et la version du logiciel restent déclaratives.
3. Activer le calque **SMK-SURFACES**, masqué à l’export. Réexporter en conservant le repère, les calques, les lignes et les polylignes 2D dans le modèle. Choisir ce deuxième fichier dans **Comparer une copie DXF réexportée**. Un second chargement de l’original ne démontre aucun import. Le contrôle accepte du DXF texte de 2 Mo maximum.
4. Lire les écarts par calque. SMK vérifie aussi les tracés des portes, fenêtres, limites et cour présents dans la référence. Une porte peut avoir plusieurs tracés. L’absence d’un contour attendu signale la pièce du côté SMK. Une somme de surfaces identique peut cacher un déplacement, les sommets sont donc comparés individuellement.
5. Si une translation ou un quart de tour commun explique tous les tracés, SMK montre la rotation et les décalages en mm. Le contrôle reste en échec. Corriger le repère dans la copie, réexporter et refaire la comparaison. SMK ne transforme jamais les fichiers à la place de l’architecte.
6. Vérifier visuellement les cotes, le mobilier, les textes et les débattements. Télécharger la fiche locale avant de passer à l’étage suivant. Sans retour DXF la fiche mentionne explicitement ce contrôle manquant.

Le contrôle de retour accepte les changements d’ordre, les parcours inversés et un premier sommet différent sur les contours fermés. Il arrondit les coordonnées au micromètre. Toute conversion en blocs, arcs, lignes éclatées, hachures seules ou entités 3D peut rendre un tracé non comparable. Il ne vérifie ni le mobilier en blocs ni l’identité du logiciel, ni les attributs BIM. Des étages de géométrie identique restent indiscernables à partir des seuls traits.

### Rapprocher une maquette native complète

Avec le compte de direction, ouvrir **Archicad · Comparer les quantités du bâtiment**. Utiliser le JSON extrait par le kit Windows sur une copie native isolée, réservée à cette variante et à tous ses niveaux. Le fichier est limité à 4 Kio. Vérifier la date et le périmètre avant de cocher la confirmation. La comparaison ne déclenche aucun envoi et ne rattache aucun relevé au projet.

La colonne Δ donne le relevé Archicad moins la référence SMK. Les quantités sont celles des ouvertures du modèle, indépendamment des traits DXF. Une circulation libre est exclue du nombre de portes. Le calcul des zones suppose un contour par espace dessiné, y compris escaliers et terrasses. Si le nombre de zones diffère ou si une mesure manque, la comparaison des surfaces reste indisponible. Même à nombre égal, vérifier sur le poste les conventions de mesure et l’affectation des zones. Deux sommes identiques ne démontrent pas une correspondance pièce par pièce.

### Rejouer les contrôles hors ligne

Depuis la racine, avec les dépendances du backend et Node installées, lancer les commandes suivantes. Le dossier P17 indiqué doit contenir une copie de confiance du commit `d175ed3705b8306fa362cf2b55ed57e133dfa8b9`. Omettre l’option `--baseline` pour tester uniquement le lecteur courant.

```sh
python scripts/archicad_roundtrip.py --baseline ../base18
(cd backend && python -m unittest discover -s tests -p 'test_archicad*.py')
(cd frontend && CI=true npm test -- --watchAll=false --runInBand Archicad PlanGuide)
```

Le banc génère les cas I01 et I02, les deux modes, trois variantes et quatre niveaux. Chaque lecteur traite les mêmes 48 originaux, 48 réécritures par ezdxf et 468 copies volontairement altérées. Par mode, 18 niveaux sur 24 comportent des fenêtres. Un trait par calque présent est déplacé de 17 mm, de façon indépendante. Les essais suivants modifient séparément la déclaration d’unité, l’origine ou le repère. Pour le lecteur P18, le banc exige également la rotation et les décalages exacts.

| Mesure par mode | P17 | P18 |
| --- | ---: | ---: |
| Originaux et réécritures acceptés | 48/48 | 48/48 |
| Déplacements détectés sur murs, cloisons et surfaces | 72/72 | 72/72 |
| Déplacements détectés sur portes, fenêtres, cour et limites | 0/90 | 90/90 |
| Unités et changements de repère rejetés | 72/72 | 72/72 |
| Ensemble des copies altérées rejetées | 144/234 | 234/234 |

Résultats identiques en Standard et Équilibré. La référence P17 représente son lecteur testé directement sur les fichiers, même si son interface guidée ne proposait pas ce contrôle. Ce banc vérifie les lecteurs avec des exports SMK. La recette sur un poste doté d’Archicad et la comparaison des nomenclatures avec Khaoula restent à faire.
