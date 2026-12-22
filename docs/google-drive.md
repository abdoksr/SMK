# Google Drive dans SMK Organisation

## Périmètre

Pour un cabinet avec un seul compte, le serveur crée dans Mon Drive un dossier privé « SMK – Projets », puis un dossier par catégorie et un dossier par projet portant un suffixe unique. Aucun droit de partage ajouté. Aucun fichier importé ou supprimé. L’intégration ne crée pas de Drive partagé et ne fusionne pas les arborescences préexistantes. Elle ne synchronise pas les fichiers du PC.

## Activation par l’administrateur

1. Déployer le frontend et l’API de la même branche. Installer les dépendances de backend/requirements.txt. Prévoir HTTPS et le renvoi des liens /org/projects/* vers l’application React. Configurer FRONTEND_URL et REACT_APP_BACKEND_URL comme pour SMK. Éviter les journaux contenant les paramètres de requête du callback OAuth dans le proxy et le serveur.
2. Dans [Google Cloud](https://console.cloud.google.com/), sélectionner un projet contrôlé par le cabinet, activer Google Drive API et configurer Google Auth Platform. Choisir une audience interne au cabinet si disponible. Demander uniquement https://www.googleapis.com/auth/drive.file. Créer un client OAuth de type Application Web. Ajouter l’URI de retour exacte du serveur indiquée plus bas.
3. Renseigner les variables ci-dessous dans le gestionnaire de secrets du backend. Aucun secret dans Git, React ou le chat. Utiliser des configurations distinctes en test et production.

| Variable | Valeur |
|---|---|
| FOUNDER_EMAIL | Adresse de connexion Organisation de la dirigeante, définie explicitement |
| SMK_DRIVE_EMAIL | Adresse principale du compte Google professionnel à autoriser |
| SMK_DRIVE_CLIENT_ID | Identifiant du client OAuth Web |
| SMK_DRIVE_CLIENT_SECRET | Secret OAuth Web |
| SMK_DRIVE_REDIRECT_URI | URL HTTPS publique de l’API suivie de /api/org/drive/callback |
| SMK_DRIVE_APP_URL | Origine HTTPS du frontend, sans /org |
| SMK_DRIVE_KEY | Clé Fernet dédiée, générée une fois et conservée séparément des sauvegardes MongoDB |

Générer la clé dans un terminal privé avec `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. La conserver lors des redéploiements. Limiter l’accès aux secrets et aux sauvegardes. Redémarrer le serveur.

4. Se connecter à Organisation en tant que fondatrice. Ouvrir la vue d’ensemble d’un projet, cliquer sur **Connecter Google Drive** et autoriser le compte attendu. Le retour ouvre la fiche projet. Pour ce premier projet, cliquer sur **Créer les dossiers du projet**. Vérifier en premier lieu avec un projet fictif et contrôler le partage dans Drive.
5. Les projets créés après connexion déclenchent automatiquement le traitement en arrière-plan. Actualiser la fiche si nécessaire. Vérifier qu’un second projet de même catégorie réutilise le dossier de catégorie. Les anciens projets restent manuels. Vérifier avant de lancer la création sur un ancien projet, car SMK ne reconnaît pas les dossiers créés en dehors de l’application.

## Classement

Choisir la catégorie à la création. En mode automatique, les types urbanisme et architecture intérieure ont leur propre catégorie, les autres types vont dans « Autres projets ». Le classement utilise la catégorie initiale. Renommer, déplacer ou archiver un projet dans SMK ne modifie pas les dossiers existants dans Drive.

Chaque dossier projet contient les sept rubriques suivantes.

1. Administratif avec Client et CIN, Foncier et plan cadastral, Contrats d’architecte (initial, signé et légalisé, visé par l’Ordre).
2. APS avec Esquisses et Plans DWG.
3. Planche d’autorisation.
4. Modélisation 3D et rendus.
5. Exécution.
6. Suivi de chantier avec Rapports et PV, Photos.
7. Facturation.

## Incidents et vérification

- Si la connexion est refusée, vérifier l’adresse Google principale et l’URI de retour exacte. Un consentement expiré ou déjà utilisé exige une nouvelle connexion.
- Après une interruption du serveur, attendre trois minutes puis reprendre avec **Réessayer**. Les identifiants Drive réservés avant création permettent de reprendre sans recréer les dossiers déjà validés. Le traitement est déclenché par FastAPI, sans file de tâches externe.
- Un parent partagé, déplacé ou mis à la corbeille peut interrompre la création. Vérifier les droits et rétablir l’emplacement d’origine avant de réessayer. Les contrôles sont effectués à la création, sans surveillance ultérieure.
- Conserver les collections drive_tokens, drive_jobs et drive_folders avec les sauvegardes de la base Organisation. Ne pas supprimer leurs correspondances. Pour retirer l’autorisation, révoquer l’accès SMK depuis le compte Google et désactiver les variables Drive côté serveur.
- Tests hors ligne depuis backend avec les dépendances du projet et mongomock-motor==0.0.36, puis `python -m unittest discover -s tests -v`. La validation en conditions réelles nécessite un compte Google autorisé.

[OAuth pour les applications Web](https://developers.google.com/identity/protocols/oauth2/web-server) · [Création et identifiants Drive](https://developers.google.com/workspace/drive/api/guides/create-file)
