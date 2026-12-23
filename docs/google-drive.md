# Google Drive dans SMK Organisation V2.4

Khaoula peut déposer un plan volumineux depuis la fiche du projet, copier des pièces déjà enregistrées dans SMK ou télécharger un dossier ZIP. Les transferts vers Google utilisent le **Mon Drive privé du cabinet**. Ils sont réservés au compte de direction propriétaire du projet. SMK ne crée aucun partage et ne synchronise aucun dossier du PC.

**État de la vérification.** Les essais locaux utilisent des réponses Google simulées. La connexion au véritable compte du cabinet, les autorisations effectives et le transfert d’un fichier de 5 Gio restent à vérifier sur un projet fictif avant toute utilisation réelle.

## Choisir où garder le fichier

| Besoin | Chemin dans le projet | Où se trouve le contenu ? |
| --- | --- | --- |
| Déposer un plan, une maquette ou une autre pièce de 5 Gio maximum | **Documents → Déposer sur Drive** | Dans Drive. SMK enregistre une fiche avec le lien et les métadonnées. |
| Conserver une pièce de 12 Mo maximum dans SMK | **Documents → Nouveau document → Pièce jointe** | Dans la base Organisation, avec possibilité de copie vers Drive. |
| Référencer une pièce déjà hébergée ailleurs | **Documents → Nouveau document → Lien privé** | Chez l’hébergeur choisi. SMK enregistre le lien HTTPS. Vérifier les droits chez cet hébergeur. |
| Copier ou exporter les pièces enregistrées dans SMK | **Vue d’ensemble → Pièces du projet** | Copie privée sur Drive ou téléchargement ponctuel d’un ZIP. Les originaux restent dans SMK. |

## Première utilisation

1. Ouvrir **Organisation → Projets**, choisir un projet fictif et afficher **Vue d’ensemble**. Si le message « Non configuré pour ce compte » apparaît, vérifier le compte de direction et la configuration serveur décrite plus bas.
2. Cliquer sur **Connecter Google Drive** et sélectionner le compte professionnel prévu. La page revient au projet après autorisation.
3. Cliquer sur **Créer les dossiers du projet**. Quand le traitement se termine, choisir **Ouvrir le dossier du projet** et vérifier son emplacement et ses droits dans Drive.
4. Pour les projets antérieurs à la connexion, répéter la création des dossiers depuis leur fiche. Les nouveaux projets créés par la direction après connexion déclenchent cette création en arrière-plan. La copie automatique des fichiers s’active séparément pour chaque projet.

### Déposer et reprendre un fichier

1. Dans **Documents**, ouvrir le dossier voulu puis choisir **Déposer sur Drive**. Le dossier reste modifiable avant l’envoi.
2. Choisir le fichier, vérifier le titre et la catégorie, puis cliquer sur **Déposer**. La vérification locale lit le fichier par blocs pour calculer son empreinte SHA-256. Une deuxième progression indique les octets reçus et confirmés.
3. Pour interrompre l’envoi, choisir **Mettre en pause**. Après une coupure réseau, attendre le retour de la connexion puis choisir **Reprendre**. Si la fenêtre a été fermée, rouvrir **Déposer sur Drive**, sélectionner le dépôt inachevé et choisir à nouveau le fichier d’origine. Conserver le même nom et le même contenu. Une interruption pendant la vérification initiale, avant la création du transfert, demande de recommencer la sélection.
4. Après confirmation du serveur, retrouver le lien dans les documents du projet. La fiche est créée au statut **Brouillon**. Vérifier le titre et la catégorie avant le dépôt d’une nouvelle version. Une pièce plus récente de même titre, catégorie et dossier peut rendre la précédente obsolète dans SMK.

Le navigateur transmet les données à l’API SMK par blocs de **4 Mio**, sauf le dernier. Le navigateur lit le fichier par morceaux sans en conserver de copie persistante. À la reprise, le serveur interroge Drive pour reprendre à la position confirmée. Une session expirée peut nécessiter un nouvel envoi depuis le début. Un dépôt identique peut retrouver un transfert déjà terminé. Si le titre ou la catégorie diffèrent pour le même fichier dans le même dossier, vérifier la fiche existante avant de relancer.

Les deux types de dépôt acceptent les fichiers PDF, DOCX, XLSX, DWG, DXF, PLN Archicad 17 ou ultérieur, IFC, SKP, GLB, JPG, JPEG et PNG. Le nom est limité à 220 octets UTF-8. Le serveur contrôle la signature du format. Ce contrôle ne vérifie ni la validité du dessin ni l’absence de logiciel malveillant. La limite Drive est de 5 368 709 120 octets par fichier, sous réserve d’espace disponible et des limites du compte Google. La pièce jointe interne reste limitée à 12 000 000 octets.

### Copier les pièces existantes ou les télécharger

Dans **Vue d’ensemble**, déplier **Pièces du projet · Export ZIP et Google Drive**. Vérifier le nom et la destination de chaque pièce avant de la sélectionner. Le bouton **Actualiser** recharge la liste.

- Cocher les pièces voulues, cliquer sur **Copier sur Drive** et confirmer. Laisser le panneau ouvert pendant la copie. Si une pièce affiche **Copie à reprendre**, la sélectionner puis relancer la copie. Le lien **Copie Drive** indique le dernier résultat enregistré. Il ne vérifie pas en permanence la présence du fichier dans Drive.
- Pour automatiser les prochaines copies, cocher **Copier sur Drive les nouvelles pièces de ce projet** et confirmer. Cette option est désactivée par défaut. Elle s’applique aux nouvelles pièces jointes, aux versions de contrats enregistrées et aux PV validés après activation. Les anciennes pièces restent à copier manuellement. Les projets archivés sont exclus du traitement automatique. En cas d’interruption du serveur, vérifier la liste et relancer les pièces manquantes. Désactiver l’option arrête les prochains traitements et conserve les copies existantes.
- Pour récupérer une copie locale, sélectionner de 1 à 500 pièces, dans la limite de **100 Mio** de contenu cumulé, puis cliquer sur **Télécharger le ZIP**. L’export reste disponible sans connexion Google. Le fichier `SMK-<identifiant du projet>.zip` reproduit les dossiers des pièces sélectionnées et ajoute un identifiant aux noms pour éviter les collisions. Il contient des documents potentiellement confidentiels. Le conserver dans un emplacement protégé.

Le panneau recense les pièces jointes internes finalisées et non archivées, les versions Word et PDF des contrats enregistrés et les PDF des PV validés. Les anciennes versions de documents peuvent encore y figurer. Vérifier la sélection. Les liens externes, y compris les fichiers déjà déposés directement sur Drive, les pièces en attente, les PV en brouillon et les données du portail Finance sont exclus. Les photos intégrées au PV restent dans le PDF.

## Classement dans Drive

Dans **Mon Drive → SMK – Projets**, SMK crée un dossier de catégorie, puis un dossier nommé d’après le projet avec un suffixe d’identification. Choisir la catégorie à la création. En mode automatique, les projets d’urbanisme et d’architecture intérieure utilisent leur catégorie dédiée. Les autres vont dans **Autres projets**. SMK ne fusionne pas les dossiers créés manuellement et ne répercute pas les renommages ou déplacements ultérieurs.

| Dossier | Contenu |
| --- | --- |
| 01 – Administratif | Client et CIN, foncier et plan cadastral, contrats d’architecte avec sous-dossiers initial, signé et légalisé, visé par l’Ordre |
| 02 – APS | Esquisses et plans DWG |
| 03 – Planche d’autorisation | Planches, permis et autorisations |
| 04 – Modélisation 3D et rendus | Maquettes et rendus |
| 05 – Exécution | Plans, coupes et détails |
| 06 – Suivi de chantier | Rapports et PV, photos |
| 07 – Facturation | Dossier créé sans transfert automatique des données Finance |

Le dossier choisi manuellement est prioritaire. Lorsque la catégorie correspond au dossier, le fichier rejoint son sous-dossier spécialisé s’il existe. Les pièces classées **Autres documents** vont à la racine du projet. Supprimer une fiche dans SMK ne supprime pas sa copie Drive. La suppression d’une fiche avec pièce jointe interne supprime également cette pièce interne.

## Configuration réservée à l’administrateur

1. Préparer une instance de test avec le client et l’API V2.4, les dépendances et les deux bases distinctes selon [le guide d’exploitation](exploitation-v2.md). Prévoir HTTPS, le renvoi de `/org/projects/*` vers React, `FRONTEND_URL` côté serveur et `REACT_APP_BACKEND_URL` côté client. Prévoir un proxy qui autorise les requêtes PUT binaires de 4 Mio, les pièces internes de 12 Mo et les requêtes de confirmation de contrat jusqu’à 25 400 000 octets. Réserver un espace temporaire privé sur le serveur pour la création des ZIP.
2. Dans [Google Cloud](https://console.cloud.google.com/), utiliser un projet contrôlé par le cabinet, activer Google Drive API et configurer le consentement OAuth. Choisir une audience interne si disponible. Créer un client OAuth de type application Web. Enregistrer exactement l’URI de retour du serveur. SMK demande uniquement `https://www.googleapis.com/auth/drive.file` et un accès hors ligne pour les copies autorisées. L’intégration n’explore pas le contenu général de Mon Drive.
3. Renseigner les paramètres suivants dans la configuration privée du backend. Utiliser des comptes, clés et clients OAuth distincts pour les essais et la production. Aucun secret dans React, Git ou les échanges de support.

| Variable | Valeur attendue |
| --- | --- |
| `FOUNDER_EMAIL` | Adresse explicite du compte de direction Organisation propriétaire des projets |
| `SMK_DRIVE_EMAIL` | Adresse principale du compte Google du cabinet à autoriser |
| `SMK_DRIVE_CLIENT_ID` | Identifiant du client OAuth Web |
| `SMK_DRIVE_CLIENT_SECRET` | Secret du client OAuth Web |
| `SMK_DRIVE_REDIRECT_URI` | Origine HTTPS publique de l’API suivie de `/api/org/drive/callback` |
| `SMK_DRIVE_APP_URL` | Origine HTTPS du frontend, sans `/org` |
| `SMK_DRIVE_KEY` | Clé Fernet dédiée, distincte de `SMK_BACKUP_KEY` |

Générer la clé une fois dans un terminal privé avec `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. La conserver dans un gestionnaire de secrets séparé des sauvegardes. Redémarrer l’API après configuration.

Les jetons de renouvellement et les sessions de transfert Google sont chiffrés côté serveur. Le navigateur reçoit les informations d’avancement et les liens de consultation, sans jeton Google ni adresse de session de dépôt. Exclure des journaux les paramètres de retour OAuth, les en-têtes d’autorisation, les adresses de session et le contenu des fichiers. Le serveur contrôle le compte Google attendu, la propriété et le caractère privé du chemin, puis la taille et l’empreinte du fichier final. Les Drives partagés sont exclus. Revoir périodiquement les droits dans Google Drive, car SMK ne surveille pas les modifications effectuées en dehors de l’application.

## Incidents et reprise

| Symptôme | Vérification |
| --- | --- |
| Connexion refusée | Vérifier l’adresse principale Google et l’URI exacte. Recommencer après expiration du consentement à usage unique de dix minutes. |
| Création interrompue ou transfert signalé en cours | Après un arrêt du serveur, attendre l’expiration du verrou de trois minutes puis réessayer. Éviter les envois simultanés du même fichier. |
| Accès au dossier refusé | Contrôler l’emplacement, le propriétaire, la corbeille et l’absence de partage sur chaque dossier parent. Rétablir la situation d’origine avant de relancer. |
| Fichier refusé ou progression non confirmée | Vérifier le format, la taille, le nom et le fichier d’origine. Reprendre depuis la fiche du projet. Ne pas supprimer les correspondances MongoDB. |
| Pièce indisponible ou ZIP trop volumineux | Actualiser la liste, vérifier les versions et répartir la sélection en plusieurs archives. |

## Sauvegarde et retour arrière

**Une sauvegarde MongoDB ne contient pas les fichiers conservés uniquement dans Google Drive ou chez un autre hébergeur.** Prévoir une sauvegarde indépendante de ces fichiers et tester sa restauration. L’archive ZIP d’un projet couvre uniquement la sélection locale.

1. Avant une mise à jour, terminer ou suspendre les transferts et suivre [la procédure de sauvegarde et restauration](exploitation-v2.md#sauvegarde-et-restauration). Conserver les collections Organisation `drive_tokens`, `drive_jobs`, `drive_folders`, `drive_preferences` et `drive_transfers`. L’archive chiffrée contient les correspondances, les liens et les jetons de renouvellement chiffrés. Elle exclut les états temporaires OAuth et les sessions et verrous de transfert. Conserver les deux clés séparément.
2. Pour un retour arrière, suspendre les écritures, désactiver la copie automatique par projet et sauvegarder l’état courant. Restaurer l’archive voulue dans deux bases neuves et isolées. Laisser les paramètres Drive désactivés sur la copie de test pour éviter tout envoi vers le compte du cabinet.
3. Vérifier les fiches, pièces internes, PV, contrats et correspondances avant de rétablir ensemble le client et le serveur compatibles. Conserver les bases d’origine intactes et rapprocher les changements intervenus depuis l’archive. Une restauration de SMK ne ramène pas Drive à une date antérieure.
4. En cas d’arrêt de l’intégration, désactiver la configuration Drive du serveur et révoquer l’accès de SMK depuis le compte Google. Les fichiers déjà déposés demeurent dans Drive.

## Recette

Utiliser les dépendances de test et renseigner `SMK_TEST_MONGO_URL` avec une instance MongoDB locale jetable sur `127.0.0.1`. Sans cette configuration, les essais d’intégration des transferts sont ignorés. Depuis la racine du dépôt, lancer les contrôles suivants.

```sh
cd backend
python -m unittest discover -s tests -p 'test_drive*.py' -v
python -m unittest discover -s tests -p 'test_project_files.py' -v
cd ../frontend
CI=true corepack yarn test --watchAll=false --runInBand DriveUpload ProjectFiles Documents.test
```

Pour la recette réelle, utiliser un compte et un projet fictifs dédiés. Vérifier la création des dossiers privés, interrompre puis reprendre un dépôt de plus de 4 Mio, contrôler dans Drive l’unicité et les droits du fichier, puis vérifier la copie manuelle, le ZIP et l’activation sur un seul projet. Tester la désactivation avant de passer à des données du cabinet.
