# Assistant plans 2.8 · Recette de préproduction

## Essai depuis le projet

Dans Organisation, ouvrir un projet puis **Assistant plans**. Choisir **Essayer le studio de 30 m²** ou saisir un programme. Cliquer sur **Analyser le programme**. Contrôler les pièces, les quantités, l’orientation et les éléments à préciser. Le moteur travaille sur un seul niveau. Les cotes saisies sans unité sont en mètres. Le formulaire accepte aussi cm et mm explicites. Les surfaces sont en m².

1. Laisser le moteur architectural activé. Le mode schéma de surfaces reste distinct pour les anciennes études.
2. Compléter largeur, profondeur, mur extérieur, cloison et passage libre. Vérifier la faisabilité. Une erreur bloquante exclut le tracé. Lire la suggestion et modifier le programme avant de relancer.
3. Comparer les variantes et leur écart par pièce. La fidélité affichée vaut 100 moins les écarts relatifs absolus maximal et moyen exprimés en points de pourcentage. Elle mesure uniquement les surfaces. Le classement privilégie les variantes sans avertissement.
4. Confirmer le programme et l’ajustement de la variante choisie puis tracer. Survoler ou sélectionner une ligne pour repérer la pièce. Afficher les cotes intérieures. Enregistrer si nécessaire ou télécharger le PDF A3, le DXF et le PNG.
5. Pour reprendre tout le programme, utiliser la correction de surface du formulaire. Pour repartir de la géométrie choisie, cliquer sur **Enregistrer et modifier cette esquisse**, ou **Modifier cette esquisse** depuis une étude 2.8 déjà enregistrée.
6. Cocher les pièces à préserver. L’enveloppe verrouillée conserve aussi les baies. Une consigne de verrouillage crée une version sans déplacer la géométrie. À la réouverture de cette version, les mêmes cases sont cochées. Les verrous sont des choix de conception modifiables par la direction.
7. Entrer une seule consigne en français ou en anglais. Comparer les résultats, y compris les compensations de surface et les avertissements. Sélectionner puis confirmer, examiner la vue avant/après et enregistrer la nouvelle version si elle convient. Le lien vers le parent permet de repartir d’une autre branche. Une consultation ou un téléchargement ne modifie ni la source ni les autres variantes.

## Révisions locales

- « Agrandis le salon de 2 m² sans modifier la surface totale » recherche un échange entre zones ouvertes. Les nouvelles cibles des pièces concernées sont affichées avant acceptation. La somme des emprises utiles est conservée au millimètre carré. Les ±5 % sont contrôlés par rapport aux cibles révisées. Pour refaire les cloisons d’une chambre, revenir au programme complet.
- « Ajoute une fenêtre dans la chambre 2 » nécessite de décocher le verrou de façade et de laisser la pièce libre. Les dimensions extérieures restent fixes. Un nom ambigu ou un pan sans place utilisable entraîne un refus.
- « Optimise les circulations sans supprimer de pièce » rapproche des portes du côté de l’entrée le long du dégagement. Le gain annoncé porte sur ce déplacement cumulé. Le contrôle du passage est répété. Ce calcul ne démontre pas que tous les trajets sont optimaux.
- « Propose trois variantes avec les mêmes contraintes » explore jusqu’à trois résultats acceptables. Les distributions sont limitées aux déplacements de portes et aux partages de surfaces ouvertes. Si la cuisine est déjà contiguë à l’entrée, le moteur le signale. Il ne déplace pas un bloc technique éloigné.
- Chaque demande est recalculée depuis le plan conservé côté serveur. L’accord est lié à la version source, aux verrous, à la commande et aux résultats vérifiés. La confirmation devient caduque si l’un de ces éléments change.

## Calcul et protection des données

- La V2.7 proposait une distribution paramétrique de studio et un diagramme pour les deux appartements de référence. La V2.8 conserve les anciens corps de requête et la lecture des études existantes. Aucun changement de schéma en base, de rôle, de mot de passe ou de PV.
- Le parseur local et Pydantic produisent un programme versionné. Le schéma de sortie structurée est disponible hors ligne. Aucun appel à un modèle hébergé, aucune clé et aucun transfert de programme à un tiers. Les préférences explicites sont distinguées des contraintes obligatoires. Relire les remarques et les passages que la grammaire n’a pas compris.
- Les studios utilisent une recherche paramétrique sur bloc humide, entrée et cuisine. Les logements avec chambres utilisent OR-Tools CP-SAT. Le moteur énumère des répartitions de façades et des profondeurs, puis optimise simultanément les portées, le dégagement et les surfaces du séjour, des chambres et des services en millimètres entiers. Le calcul retranche les cloisons et les seuils. Une zone ouverte peut avoir une frontière fonctionnelle en pointillés.
- Shapely vérifie les surfaces non arrondies à ±5 % par pièce, les épaisseurs, la couverture de l’enveloppe et les collisions entre volumes au sol, équipements et battements. Passage net de porte après deux huisseries de 50 mm. La circulation est testée par érosion de l’espace libre pour un disque de diamètre 800 mm depuis l’extérieur vers chaque zone. Une fenêtre sur façade est requise par chambre et à 2,50 m au plus du lit. Une douche au contact d’une fenêtre est bloquée. Ce sont des hypothèses de conception, sans validation réglementaire.
- Un candidat critique est écarté et le moteur essaie une autre distribution dans une limite de cinq candidats géométriques. Un contour déjà tenté arrête la boucle. Trois résultats distincts au maximum. Un échec de cette recherche bornée ne démontre pas l’impossibilité de toute architecture.
- L’API renvoie les mesures avant le dessin. Après validation, elle recalcule les géométries et compare l’empreinte du programme et des propositions au choix transmis. Les coordonnées du navigateur ne sont jamais acceptées. L’empreinte sert à détecter un changement et ne remplace pas les droits du projet. Seule l’action Enregistrer conserve le texte et la géométrie dans l’historique privé.
- Domaine couvert en priorité : studio ouvert à quatre zones, logement rectangulaire avec entrée, cuisine ouverte, séjour, salle d’eau, une à quatre chambres, dégagement et WC séparé facultatif. Entrée au nord ou au sud. Les salles d’eau sans fenêtre nécessitent une étude de ventilation. Aucune prise en charge générale des villas à patio, cabinets, étages, façades complexes ou murs porteurs. Orientation, mobilier et cheminements restent à contrôler par Khaoula. Aucun plan d’exécution.

## Contrôle des fichiers

Le PDF indique le format et l’échelle à imprimer à 100 %. Le PNG est un aperçu sans échelle. Le DXF R2013 déclare le millimètre, avec contours fermés sur le calque SMK-SURFACES masqué par défaut et cotes natives. Le tableau peut différer de la somme des surfaces affichées de quelques centièmes par arrondi.

Le modèle DXF reste à taille réelle. La présentation **SMK-A3** contient une vue à échelle verrouillée, un cartouche éditable et le tableau des surfaces. Vérifier aussi les axes, les hachures et les blocs de mobilier. Le moteur rouvre chaque DXF en mémoire et refuse les erreurs, les corrections automatiques ou un écart entre les éléments contrôlés du modèle et ceux de la variante choisie. Le PNG reste destiné à l’écran.

Suivre la [fiche d’essai Archicad](archicad-recette.md). Sur une copie vierge du poste de test, ouvrir le DXF en millimètres dans AutoCAD ou utiliser le traducteur DWG/DXF d’Archicad. Vérifier que le studio mesure 7 000 × 5 000 mm, le T3 11 000 × 8 000 mm et le T4 13 000 × 8 500 mm. Activer le calque des surfaces et contrôler les accents, aires, calques et cotes. Comparer les ouvertures et le nord avec le PDF. Relever version du logiciel, traducteur, écart et capture. La passerelle Archicad de SMK reste en lecture seule. Un audit DXF ne démontre pas que le fichier s’ouvre dans un logiciel donné.

## Reproduire les mesures

Depuis la racine, dans l’environnement de test Python du backend avec les dépendances installées, lancer `python scripts/architecture_benchmark.py --baseline /chemin/vers/v27/backend` avec une copie propre du backend à la révision `4fe78d65`. Le test s’exécute hors ligne. Les JSON avant et après consignent le texte, les mesures, les empreintes et les critères. Les temps varient avec la machine. Le résultat V2.7 sur la reconnaissance structurée est limité par l’absence du schéma dans cette version.

Le premier passage du scénario 09 ajoutait au cabinet les contraintes du logement concernant l’entrée, le séjour et la cuisine, absentes de la grille attendue. L’analyseur les avait reconnues. La deuxième série limite le texte du cabinet à l’accueil au nord et garde les autres entrées et tous les critères inchangés. Les scores d’interprétation de ces deux séries ne traduisent donc pas un changement de moteur. La capacité à dessiner est mesurée séparément.

Le test sur MongoDB utilise uniquement un replica set jetable. Le navigateur local utilise le build pointant vers le serveur de boucle locale et le script `scripts/studio_browser.py`. Le contrôle Render vérifie le nom de service, les bases et le commit exact. Il utilise le parcours authentifié pour relire les cinq programmes fictifs, sans enregistrement de projet ou d’étude. Les journaux contiennent des résultats agrégés. Ne pas activer les envois ni les intégrations externes pour ces contrôles.

Les dépendances ajoutées sont OR-Tools 9.14.6206 (Apache 2.0) et Shapely 2.1.2 (BSD 3 clauses, avec GEOS sous LGPL). ezdxf 1.4.5 et Pydantic sont déjà utilisés (MIT). Conserver les avis de licence distribués avec les paquets.


## Référence CAO

La revue du [kit de Santiago](https://github.com/santmun/autocad-claude-skills) a porté sur les conventions de calques, les blocs et le contrôle du dessin. Licence MIT, Copyright (c) 2026 Santiago. SMK reprend ces principes avec sa géométrie millimétrique et ses contrôles propres dans `architecture_cad.py`. Aucun fichier ou extrait du kit n'est redistribué. Conserver le texte complet de la licence si des composants du kit sont repris ultérieurement.
