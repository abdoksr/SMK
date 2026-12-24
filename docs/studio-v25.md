# SMK V2.5 · Guide de préproduction

## Contrats

Ouvrir un projet dans Organisation puis **Contrats d’architecte → Essayer sans gabarit**. La fiche Word montre dix champs dans un tableau, sans clause ni valeur financière. Le Word et le PDF portent la mention « ESSAI DE MISE EN PAGE · SANS VALEUR CONTRACTUELLE ». Cet essai ne crée aucune version, n’utilise aucune donnée du projet et ne peut pas être confirmé.

Pour contrôler un vrai modèle, choisir sa copie anonymisée au format DOCX puis **Tester la mise en page**. Vérifier les balises et les pages du PDF. Seules les balises sont remplacées. Le texte libre du fichier reste présent et la mention d’essai ajoute une ligne. La [prévisualisation habituelle](contrats-v24.md) permet de contrôler la pagination exacte avant tout enregistrement. Le gabarit de Khaoula reste à tester.

## Classement

Dans la vue d’ensemble du projet, déplier **Aperçu du classement et contrôle local Archicad**. La catégorie et les dossiers proviennent des mêmes règles que le transfert Drive. Pour un PLN, le navigateur contrôle l’en-tête de la famille Archicad 17+, la taille et l’empreinte SHA-256 par blocs. Il ne transmet aucun octet du fichier et ne vérifie ni la géométrie ni l’ouverture dans Archicad.

Les paramètres suivants restent à renseigner côté serveur, sur le compte professionnel uniquement. Conserver les secrets hors du dépôt et hors du navigateur.

| Paramètre | Valeur attendue en préproduction |
| --- | --- |
| SMK_DRIVE_APP_URL | https://smk-preprod-frontend.onrender.com |
| SMK_DRIVE_REDIRECT_URI | https://smk-preprod-backend.onrender.com/api/org/drive/callback |
| SMK_DRIVE_EMAIL | Adresse du compte Workspace du studio à autoriser |
| SMK_DRIVE_CLIENT_ID et SMK_DRIVE_CLIENT_SECRET | Client OAuth du studio avec cette URL de retour |
| SMK_DRIVE_KEY | Clé Fernet indépendante pour chiffrer les jetons Drive |

Voir [le guide Drive](google-drive.md) pour les droits et la recette à effectuer ensuite. Vérifier la confidentialité, l’arborescence et la reprise d’un vrai transfert avec un fichier fictif, puis comparer l’empreinte du fichier téléchargé.

## Rappels

Dans **Organisation → Tableau de bord → Suivi du studio**, la direction voit les rappels en attente avant application de l’horaire d’envoi. Les tâches, livraisons, visites, réserves et factures non soldées proviennent de l’agenda. Les factures nécessitent une liaison explicite entre les deux espaces. Les alertes lues et les occurrences déjà expédiées sont exclues. Le contrôle automatique stocke uniquement des compteurs par catégorie et l’heure du passage.

Les paramètres de préproduction sont `SMK_AUTOMATION=preview` et `SMK_MAIL_MODE=preview`. Le serveur ne lance aucun envoi. La commande de livraison est également bloquée si elle reconnaît le service ou l’une des deux bases de préproduction. Ne pas modifier ces protections pour essayer les réglages.

Pour une configuration ultérieure sur un environnement autorisé, définir `SMK_MAIL_FROM`, `SMK_MAIL_RECIPIENTS` (comptes Organisation explicitement autorisés, séparés par des virgules), `FRONTEND_URL` (origine HTTPS) et `SMK_MAIL_TIME` (08:00 par défaut, Casablanca). Choisir un seul transport.

- `SMK_MAIL_TRANSPORT=smtp` utilise les [paramètres SMTP sur TLS](studio-v23.md). Vérifier l’accès au port de sortie depuis le service d’envoi.
- `SMK_MAIL_TRANSPORT=gmail` utilise HTTPS et un client OAuth distinct. Renseigner `SMK_GMAIL_CLIENT_ID`, `SMK_GMAIL_CLIENT_SECRET` et `SMK_GMAIL_REFRESH_TOKEN` pour le compte d’envoi du studio avec la seule permission `https://www.googleapis.com/auth/gmail.send`. Aucune permission de lecture des messages n’est nécessaire. Les identifiants Drive ne servent jamais à l’envoi.

La commande `python reminders.py` calcule les comptes éligibles sans envoi. Le service de livraison séparé décrit dans le guide V2.3 reste à activer après autorisation. Prévoir un contrôle d’adresse et un essai réellement reçu avant usage. L’acceptation d’un message par le transport suivie d’une interruption avant l’enregistrement du reçu peut aboutir à une répétition.

## Sauvegarde et comptes

Le serveur exécute le contrôle à son démarrage puis toutes les cinq minutes tant qu’il est actif. Une [archive chiffrée](sauvegardes-v25.md) vérifiée par jour civil au Maroc suffit. Un réveil crée la sauvegarde du jour si elle manque. Aucune archive rétroactive n’est inventée pour un jour entier de suspension. Le tableau indique la dernière restauration vérifiée et toute erreur de vérification ou de quota. Le coffre de préproduction est limité à 48 Mio de contenu chiffré sur le même cluster. Conserver une copie hors site et les clés séparément avant usage réel.

La [sécurité du compte](securite-comptes-v25.md) est accessible dans chaque espace. Générer les codes de récupération puis activer soi-même la double authentification. Les codes de récupération du mot de passe et les codes de secours du second facteur ont deux usages distincts.

## Vérifications et retour arrière

- Les tests backend demandent MongoDB, LibreOffice et une instance locale pour les restaurations. Utiliser un jeu de réplicas jetable pour exercer les lectures instantanées. La recette navigateur V2.3 nécessite aussi pdftotext et cryptography.
- L’autocontrôle SMK25 exige le SHA exact dans `SMK_PREVIEW_PROBE`, l’hôte et les deux bases de préproduction. Il ne peut utiliser les comptes d’amorçage que si leurs titulaires n’ont pas encore modifié leurs accès. Il ne contourne jamais la double authentification. Les changements de mot de passe et la récupération ont lieu sur une instance locale éphémère avec des comptes distincts. Remettre le paramètre à `disabled` après vérification.
- Pour suspendre le cycle, retirer uniquement `SMK_AUTOMATION` et redémarrer. Garder les archives, les clés et le verrou d’envoi. Aucune migration des pièces métier ou des PV n’est requise. Avant tout retour à une version antérieure, suivre les précautions de sécurité des comptes. Ne jamais revenir à un serveur ignorant le second facteur ou la gestion individuelle des mots de passe après activation.
