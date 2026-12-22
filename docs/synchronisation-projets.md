# Projets partagés entre Organisation et Finance

## Activation

Les deux bases MongoDB doivent être distinctes. La connexion du serveur doit pouvoir créer les index uniques partiels (sparse) sur les champs org_project_key et source_org_project.

La synchronisation concerne uniquement les nouveaux projets du compte FOUNDER_EMAIL. Définir explicitement FOUNDER_EMAIL et ADMIN_EMAIL. Si ces adresses diffèrent, vérifier que les deux comptes sont ceux du même cabinet avant d'activer SMK_LINK_STUDIO_ACCOUNTS=true côté serveur. Les connexions restent séparées. Finance reste un espace commun à ses utilisateurs autorisés. Aucun document ni identifiant personnel du client n'est transféré en dehors du nom saisi.

## Utilisation

1. Créer le projet dans Organisation. Vérifier l'état de synchronisation dans la fiche du projet.
2. Actualiser Finance → Projets. Repérer la mention Organisation et cliquer sur le crayon.
3. Sélectionner un client existant ou choisir « Créer la fiche » si le nom est nouveau. En cas d'homonymie, créer une fiche distincte depuis Clients. Si aucun nom n'a été saisi, créer ou choisir un client dans Finance.
4. Renseigner le budget. L'émission d'un devis ou d'une facture liée exige le même client que le projet.
5. Modifier dans Organisation le nom du projet, le type, les dates et le statut. Le nom du client saisi dans Organisation reste indicatif. La fiche client confirmée et le budget restent gérés par Finance.
6. Archiver depuis Organisation pour conserver le dossier financier. En cas de panne, rouvrir le projet (y compris via le filtre des archives) puis choisir Réessayer. Les reprises sont manuelles.

Les anciens dossiers et les créations effectuées directement dans Finance restent indépendants. Aucune fusion automatique par nom. Ne pas recréer un projet partagé dans Finance.

## Vérification hors production

Depuis backend, installer les dépendances du serveur et mongomock-motor==0.0.36 dans un environnement de test. Exécuter `python -m unittest discover -s tests -p test_project_sync.py -v`. Vérifier ensuite avec deux bases de test réelles la création des index et la conservation du budget après archivage.
