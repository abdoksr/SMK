# Essai du DXF et lecture Archicad · SMK P25

## Essai de Khaoula en cinq étapes

1. Dans **Organisation → Projets → Assistant plans**, utiliser une étude fictive. Afficher un niveau, noter sa référence et télécharger son PDF et son DXF. Ouvrir **Tester le DXF sur le poste**. Sélectionner le fichier SMK original.
2. Ouvrir ce dessin dans un document vierge d’Archicad avec un traducteur en millimètres. Mesurer largeur et profondeur entre les faces extérieures dans le modèle. Saisir les deux mesures et la version. Pour l’essai D01, variante A au R+1 en mode équilibré, vérifier 8 000 × 10 000 mm, six contours et la baie de 900 mm du palier sur cour.
3. Afficher **SMK-SURFACES**. Réexporter le même niveau dans **un deuxième DXF texte** de 2 Mo au maximum, sans modifier le repère. Conserver les calques SMK et les contours fermés. Charger le deuxième fichier dans **Comparer une copie DXF réexportée**.
4. Déplier **Contrôle des tracés et des textes**. Vérifier les écarts. Si la comparaison aboutit, indiquer le traducteur ou le profil utilisé, sans nom de client, et confirmer la réexportation seulement si elle a été réalisée. Comparer visuellement au PDF les ouvertures, les cotes, les accents, le mobilier, l’orientation et la trémie.
5. Télécharger la **Fiche d’essai locale** avant de changer de niveau. Pour documenter l’essai, la fiche doit mentionner un retour distinct comparé, la référence du niveau, les deux empreintes SHA-256, le profil et les mesures. Garder les deux DXF avec la fiche sur le poste du studio.

En cas d’écart géométrique, de déplacement de texte ou d’unité incorrecte, le téléchargement reste bloqué jusqu’à une nouvelle vérification. Une copie identique, même renommée ou avec d’autres fins de ligne, ne documente aucun aller-retour. Une vérification sans retour, sans référence, sans empreintes ou sans attestation conserve une simple fiche déclarative. L’empreinte relie la fiche à un fichier précis. Elle ne prouve ni l’identité du logiciel ni l’auteur de l’essai.

Le contrôle compare les objets TEXT des calques SMK-TEXTES et SMK-COUR entre les fichiers choisis. Il tient compte du contenu, des accents, du nombre d’occurrences, de l’alignement, de la rotation et de l’ancrage au micromètre. L’architecte contrôle la présentation et le contenu de l’original à partir du PDF. Les objets MTEXT ou en blocs exigent une reprise du traducteur. Les traits ouverts des portes, fenêtres et limites peuvent être découpés en lignes si chaque portion est retrouvée au même endroit et autant de fois. Un polygone fermé peut acquérir des points colinéaires intermédiaires en conservant son contour et sa fermeture explicite. Aucune transformation pour faire coïncider les plans n’est appliquée.

Pour la maquette native, vérifier séparément que le relevé correspond à la variante complète. Une référence répétée, un étage incohérent ou un ordre d’altitudes incorrect bloque la comparaison. La sélection du bon bâtiment et de la bonne version reste déclarative.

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

## Vérification par niveau du parcours guidé

Après confirmation et tracé dans **Assistant plans**, ouvrir **Tester le DXF sur le poste** sous les exports du niveau affiché. Changer de variante ou d’étage efface les contrôles de la vue précédente. Utiliser exclusivement une étude fictive pour la recette.

1. Télécharger le PDF et le DXF du même niveau. Choisir le DXF brut dans le premier champ. Le navigateur compare le dessin au modèle géométrique qui a servi à produire l’aperçu, indépendamment du nom du fichier.
2. Sur une copie vierge dans Archicad, contrôler les dimensions hors tout du dessin en mm. Sur une parcelle trapézoïdale, prendre la largeur maximale de la façade et la profondeur perpendiculaire. La longueur oblique donne une autre mesure. Comparer l’étage, la cote de niveau et la trémie au PDF. Les mesures et la version du logiciel restent déclaratives.
3. Activer le calque **SMK-SURFACES**, masqué à l’export. Réexporter en conservant le repère, les calques, les lignes et les polylignes 2D dans le modèle. Choisir ce deuxième fichier dans **Comparer une copie DXF réexportée**. Un second chargement de l’original ne démontre aucun import. Le contrôle accepte du DXF texte de 2 Mo maximum.
4. Lire les écarts par calque. SMK vérifie aussi les tracés des portes, fenêtres, limites et cour présents dans la référence. Une porte peut avoir plusieurs tracés. L’absence d’un contour attendu signale la pièce du côté SMK. Une somme de surfaces identique peut cacher un déplacement, les sommets sont donc comparés individuellement.
5. Si une translation ou un quart de tour commun explique tous les tracés, SMK montre la rotation et les décalages en mm. Le contrôle reste en échec. Corriger le repère dans la copie, réexporter et refaire la comparaison. SMK ne transforme jamais les fichiers à la place de l’architecte.
6. Vérifier visuellement les cotes, le mobilier, les textes et les débattements. Télécharger la fiche locale avant de passer à l’étage suivant. Sans retour DXF la fiche mentionne explicitement ce contrôle manquant.

Le contrôle de retour accepte les changements d’ordre, les parcours inversés et un premier sommet différent sur les contours fermés. Il arrondit les coordonnées au micromètre. Toute conversion en blocs, arcs, contours fermés éclatés, hachures seules ou entités 3D peut rendre un tracé non comparable. Il ne vérifie ni le mobilier en blocs ni l’identité du logiciel, ni les attributs BIM. Des étages de géométrie identique restent indiscernables à partir des seuls traits.

### Vérifier les cotes du niveau

Garder les cotes linéaires natives en millimètres sur `SMK-COTES`, sans les éclater. Le navigateur compare les deux points d’attache et l’axe avec la référence du niveau, à la fois sur l’original et sur la copie réexportée. Un déplacement de la ligne de cote sur la feuille reste permis. L’ordre des entités et le sens de lecture des deux attaches sont indifférents.

Le contrôle signale une cote manquante, dupliquée ou déplacée, un texte imposé ou masqué, un facteur de conversion différent de 1 ou un style non vérifiable. Le détail affiche jusqu’à trois cotes à revoir, leur longueur et le repère X ou Y des attaches. Un écart bloque la fiche. Si le modèle ancien ne fournit aucune référence de cote, seul le rapprochement avec l’original reste possible. En l’absence de cotes dans les deux fichiers, la fiche le signale.

La comparaison porte sur les entités 2D de l’espace objet. Il reste à vérifier visuellement les blocs d’affichage, les arrondis, les calques imprimés, la lisibilité et l’échelle de la feuille. Un retour DXF réussi ne garantit ni l’origine du fichier ni la conservation d’objets BIM natifs dans Archicad.

### Rapprocher une maquette native complète

Avec le compte de direction, ouvrir **Archicad · Comparer les quantités du bâtiment**. Utiliser le JSON extrait par le kit Windows sur une copie native isolée, réservée à cette variante et à tous ses niveaux. Le fichier est limité à 4 Kio. Vérifier la date et le périmètre avant de cocher la confirmation. La comparaison ne déclenche aucun envoi et ne rattache aucun relevé au projet.

La colonne Δ donne le relevé Archicad moins la référence SMK. Les quantités sont celles des ouvertures du modèle, indépendamment des traits DXF. Une circulation libre est exclue du nombre de portes. Le calcul des zones suppose un contour par espace dessiné, y compris escaliers et terrasses. Si le nombre de zones diffère ou si une mesure manque, la comparaison des surfaces reste indisponible. Même à nombre égal, vérifier sur le poste les conventions de mesure et l’affectation des zones. Deux sommes identiques ne démontrent pas une correspondance pièce par pièce.

### Rejouer les contrôles hors ligne

Depuis la racine, avec les dépendances du backend et Node installées, lancer les commandes suivantes. Le dossier de référence indiqué doit contenir une copie de confiance de la P18 au commit `5fa7ceb9e2ed7aa05f68692efecc55ca673a2ed9`. Omettre l’option `--baseline` pour tester uniquement le lecteur courant.

```sh
python scripts/archicad_roundtrip.py --baseline ../base19
(cd backend && python -m unittest discover -s tests -p 'test_archicad*.py')
(cd frontend && CI=true npm test -- --watchAll=false --runInBand Archicad PlanGuide)
```

Le banc génère les séries I01 et I02, les deux modes, trois variantes et quatre niveaux. La sélection de I01 ne vaut pas validation architecturale de sa cour. Pour chaque niveau, le banc produit une réécriture ordinaire, un sommet colinéaire supplémentaire et un tracé de porte ouvert converti en lignes. Il modifie ensuite séparément les calques, l’unité, le repère, la fermeture d’une pièce, les segments de porte et les textes.

En P25, le banc ajoute quatre copies par niveau avec un libellé forcé, des attaches déplacées de 25 mm, un facteur de mesure de 0,1 ou une cote supprimée. Pour mesurer la différence, passer le dossier de la P24 (`b2405d9`) à `--baseline`. Les deux lecteurs traitent alors 48 originaux et 1 140 copies. Seul le lecteur JavaScript de référence provient de la version précédente. Les fichiers sont synthétiques et aucun logiciel de CAO n’est lancé.

| Contrôle sur les séries I01 et I02 | P24 standard | P25 standard | P24 équilibré | P25 équilibré |
| --- | ---: | ---: | ---: | ---: |
| Originaux et transformations fidèles acceptés | 96/96 | 96/96 | 96/96 | 96/96 |
| Défauts de cotation rejetés | 0/96 | 96/96 | 0/96 | 96/96 |
| Autres défauts rejetés | 402/402 | 402/402 | 402/402 | 402/402 |
| Total des verdicts attendus | 498/594 | 594/594 | 498/594 | 594/594 |

Ce taux mesure la classification des fichiers du banc. La qualité d’une maquette importée dans Archicad reste à mesurer sur un poste équipé.

### Historique des contrôles P19

| Mesure sur les deux modes | P18 | P19 |
| --- | ---: | ---: |
| Originaux et réécritures ordinaires acceptés | 96/96 | 96/96 |
| Sommets colinéaires ou découpage sans écart acceptés | 0/96 | 96/96 |
| Déplacements, unités et repères erronés rejetés | 468/468 | 468/468 |
| Contours ouverts et défauts de segments rejetés | 240/240 | 240/240 |
| Textes modifiés ou décalés rejetés | 0/96 | 96/96 |

Dans chacun des modes, 96 fichiers géométriquement conservés et 402 fichiers dégradés sont contrôlés. Ces essais hors ligne utilisent des retours synthétiques produits par ezdxf. L’ouverture et les mesures dans Archicad restent à vérifier sur le poste équipé.
