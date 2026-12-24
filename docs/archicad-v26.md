# Lecture d’une maquette Archicad dans SMK V2.6

## Essai sur le poste de Khaoula

1. Avec le compte de direction, ouvrir **Organisation → Projets → Assistant plans → Archicad · Lire une maquette**. Télécharger **Kit Windows** puis extraire tous ses fichiers dans un dossier privé accessible en écriture.
2. Vérifier que Python 3.10 ou ultérieur est installé. La passerelle utilise uniquement la bibliothèque standard. Ouvrir dans Archicad une copie de travail du projet fictif. Fermer les autres instances pour éviter toute erreur de maquette.
3. Lancer `Lire-la-maquette.cmd` et attendre la création du relevé JSON. Le port par défaut est 19723. Pour une autre instance dont le port est connu, voir le guide fourni dans le ZIP. Le lecteur ne recherche pas d’autres instances.
4. Comparer les décomptes avec la nomenclature Archicad. Le fichier contient la date UTC, la version et le numéro de compilation, les nombres de murs, portes, fenêtres, dalles, toitures, poteaux, poutres et zones. Il contient aussi le nombre de zones dont la surface calculée est disponible et la somme obtenue en m². Si certaines zones n’ont pas de mesure, la somme est partielle. Si aucune zone n’a de mesure, la surface reste inconnue.
5. Choisir ce JSON dans le bon projet. Seule la confirmation **Rattacher au projet** envoie ce résumé à SMK. Un deuxième import identique conserve un seul relevé. Les dix derniers sont consultables dans l’onglet. Vérifier l’heure du relevé et les quantités. Le JSON n’est pas signé et le lien avec le projet repose sur la confirmation de l’utilisatrice.
6. Pour examiner l’esquisse DXF générée dans SMK, l’importer manuellement dans une copie de travail avec l’unité millimètre. Contrôler une dimension connue, la position, les calques et les libellés. Le kit ne transforme pas un dessin en éléments BIM.

## Limites de la lecture

Le lecteur communique uniquement avec le service local via l’[interface JSON de Graphisoft](https://archicadapi.graphisoft.com/JSONInterfaceDocumentation/). Il emploie les commandes de lecture `GetProductInfo`, `GetElementsByType`, `GetPropertyIds` et `GetPropertyValuesOfElements`. La [propriété intégrée Zone_CalculatedArea](https://gdl.graphisoft.com/reference-guide/built-in-property-guide/) est recherchée à partir de la version 25. Aucun identifiant de maquette ou d’élément, aucun nom et aucun chemin de fichier ne sont exportés. Les métrés restent confidentiels. SMK ne modifie ni le PLN ni les données de surface utilisées par les contrats.

## Recette technique

- Depuis backend, lancer `python -m unittest discover -s tests -p test_archicad_bridge.py`. Le test exécute la copie extraite du ZIP dans un sous-processus et utilise un serveur HTTP de test sur la boucle locale. Les droits, les formats invalides, les doublons et les valeurs absentes sont vérifiés.
- Depuis frontend, lancer `CI=true yarn test --watchAll=false --runInBand --runTestsByPath src/org/components/ArchicadBridge.test.js`.
- Les onze requêtes d’un exemple avec zones ont été comparées aux requêtes du paquet Python Graphisoft 30.3000 sur le même serveur de test. L’installation Windows, la lecture sur Archicad réel et l’import réel du DXF restent à vérifier sur le poste du studio.

Les imports utilisent la collection distincte `archicad_reports` dans Organisation. Aucun document métier existant n’est modifié. Après retour à la version antérieure, conserver la collection et ses sauvegardes.
