# Assistant plans · Essais de préproduction

Dans **Organisation → Projets → Assistant plans**, utiliser un projet fictif et lancer une nouvelle étude. Une esquisse sauvegardée conserve sa géométrie. À chaque révision, comparer la demande initiale, les consignes de modification, puis les surfaces avant d’enregistrer la copie.

## Vérifier les anciens refus

Les [exemples](../backend/tests/bench212.json) contiennent une demande par entrée. Copier le premier champ de chaque programme ou utiliser les fichiers texte du dossier d’essai. Choisir la répartition équilibrée, vérifier l’interprétation, puis confirmer.

- A04 à A07 couvrent quatre T2 peu profonds. A12 change la façade d’entrée du T3. A13, A14 et A15 testent séparément une cuisine fermée, un bureau et deux pièces d’eau.
- Pour tester une impossibilité, saisir 5 m de profondeur sur le [T3](../backend/tests/appartement_76.txt) de 11 m de largeur. Le message compare la place disponible au minimum demandé. Si une solution a effectivement été trouvée avec d’autres dimensions, **Reporter ces dimensions dans le formulaire** permet une nouvelle vérification. L’emprise initiale ne change pas automatiquement. Vérifier d’abord la parcelle.
- Une consigne obligatoire non comprise doit être précisée avant dessin. Une contrainte facultative non satisfaite doit rester visible. Un échec de recherche ne démontre pas une impossibilité physique.

Depuis le dossier backend, exécuter `python plan_trials.py` avec les dépendances de l’application. A regroupe 15 reconstitutions à partir des dimensions publiées dans l’audit, dont les saisies exactes étaient absentes. B ajoute 20 programmes fixés avant les corrections. P évalue séparément 30 consignes dans un même programme complet. Les 30 vérifications de compréhension ne sont pas des plans supplémentaires.

Le contrôle des plans vérifie toutes les variantes retournées, les surfaces pièce par pièce à ±5 %, l’emprise, la façade d’entrée, les consignes obligatoires et l’absence d’erreur géométrique critique. Les avis de confort restent à lire. Le diagnostic facultatif de préproduction relance ces contrôles sur le serveur, sans enregistrer de projet. Il est limité au nom d’hôte de préproduction, aux bases de test et au commit explicitement désigné.

## Vérifier la qualité du dessin

- Sur le [T4](../backend/tests/appartement_b.txt), première proposition équilibrée, repérer le réfrigérateur, la table et quatre chaises. La porte pliante du WC réserve deux emprises de 50 mm dans une baie de 900 mm, soit 800 mm libres. Chaque côté suppose un profil de 12 mm, deux panneaux de 16 mm et 6 mm de jeu. Vérifier le produit réel et l’extraction mécanique envisagée pour le WC aveugle. Ces deux hypothèses nécessitent l’avis de Khaoula.
- Sur la [maison R+2](../backend/tests/levels2.txt), comparer le calcul usuel et **Réduire les dégagements**. Les paliers alignés passent de 1,10 m à 1,00 m dans cet exemple. Le dégagement passe de 11,22 à 10,20 m² par niveau. Les 3,06 m² sur trois niveaux sont redistribués dans l’emprise existante. Le changement d’option requiert une nouvelle confirmation.
- Comparer les PDF et DXF du même dessin. Les petites pièces peuvent avoir un renvoi vers le nom et la surface. Contrôler aussi les cotes natives et les textes à l’échelle d’impression.

## Essais sur le poste de Khaoula

1. Ouvrir séparément une copie du DXF dans AutoCAD et Archicad, en mm. Mesurer les faces externes du T4 (13 000 × 8 500 mm), un passage et le contour fermé de chaque pièce. Contrôler les accents et les calques. Noter la version, le traducteur, les valeurs et les écarts avec la planche.
2. Réexporter une copie DXF 2D sans déplacer l’origine. Sélectionner les deux fichiers dans la comparaison locale. Si des entités ne sont plus mesurables, conserver le signalement et contrôler le dessin dans le logiciel.
3. Ouvrir l’IFC de la maison dans un fichier Archicad vierge. Contrôler les niveaux, portes, fenêtres, murs, dalles et zones. Utiliser le lecteur Windows en lecture seule, puis **Comparer l’IFC à un relevé Archicad**. La comparaison locale du JSON ne prouve pas l’origine du fichier. Si certaines zones n’ont pas de surface mesurée, le total reste non vérifié.
4. Sur un programme anonymisé choisi par Khaoula, consigner le temps de préparation, les corrections nécessaires et le temps de reprise. Aucune conformité réglementaire, structurelle ou technique n’est déduite de ces essais.
