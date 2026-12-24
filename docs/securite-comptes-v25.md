# Sécurité des comptes SMK V2.5

## Utilisation

Chaque espace possède sa propre connexion. Pour protéger les deux espaces, procéder séparément dans Organisation et Finance. Un lecteur peut gérer ses propres accès sans pouvoir modifier les données du cabinet.

1. Se connecter et ouvrir la sécurité du compte. Générer les quatre codes de récupération du mot de passe avec le mot de passe actuel. Les conserver hors ligne, séparément des codes de secours de la double authentification.
2. Pour activer le second facteur, ajouter le compte affiché dans une application d’authentification compatible TOTP. La configuration en attente expire après dix minutes et dépend de la session d’origine. Elle ne modifie la connexion qu’après confirmation par un code à six chiffres.
3. Conserver les huit codes de secours fournis à la confirmation. Un code de secours peut remplacer une fois le code du téléphone. Chaque code TOTP ne peut être utilisé qu’une fois. Si deux actions se suivent, attendre le code suivant. L’intervalle est de trente secondes.
4. Après perte du mot de passe, saisir l’adresse, un code de récupération et le nouveau mot de passe dans le bon espace. Lorsque le second facteur est activé, ajouter un code de l’application ou un code de secours distinct. Cette procédure ne désactive jamais le second facteur. Aucun e-mail ne part.
5. Le changement ou la récupération du mot de passe invalide les quatre codes de récupération. En créer de nouveaux après connexion. Le renouvellement d’un jeu annule le jeu précédent. Les codes ne sont affichés qu’à leur création.

Le mot de passe de remplacement doit être différent de l’actuel, avec 12 à 72 octets UTF-8. Les modifications de sécurité ferment les autres sessions. La récupération hors connexion ferme toutes les sessions. En cas de perte de tous les moyens de récupération, il faut recourir à l’exploitant après vérification de l’identité. Aucun mécanisme de contournement automatique n’est fourni.

## Exploitation

Définir `SMK_MFA_KEY` dans le gestionnaire de secrets du service, en utilisant une clé Fernet générée indépendamment de toutes les autres clés. La conserver séparément des sauvegardes et du dépôt. L’activation utilise la bibliothèque `cryptography` déjà installée. Une absence de clé n’empêche pas les connexions sans second facteur ni la préparation des codes de récupération. Une clé manquante ou erronée ne permet jamais de valider un code de téléphone. Les codes de secours encore disponibles restent utilisables. Synchroniser l’horloge du serveur et des téléphones.

La graine TOTP est chiffrée et liée à l’espace et à l’identifiant utilisateur. Seules les empreintes des codes aléatoires de 128 bits sont enregistrées. Les opérations concurrentes comparent la révision du compte avant toute écriture. Les sessions sont contrôlées sur chaque requête, y compris si la suppression différée des sessions inactives prend du retard. Les tentatives de connexion, de gestion sensible et de récupération sont limitées séparément à dix par compte et par tranche de cinq minutes, avec une limite commune de cent par adresse source.

Après le premier changement individuel, `password_managed` empêche la réinitialisation au démarrage. Pour les comptes principaux, `bootstrap_guard` conserve l’empreinte bcrypt de la configuration initiale uniquement pour le contrôle de démarrage de `SMK_PROTECT_EXISTING_ACCOUNTS`. La connexion vérifie exclusivement le mot de passe courant. Maintenir les identifiants d’amorçage du service dans son gestionnaire de secrets. Les contrôles utilisant encore ces mots de passe ne pourront plus ouvrir une session après un changement individuel.

## Sauvegarde et retour arrière

Sauvegarder les bases avant la mise à jour. Les champs sont additionnels sur `users`, créés lors de l’utilisation des fonctionnalités. L’index TTL sur `mfa_enrollments.expires` ne concerne que les configurations en attente. Ne pas restaurer les sessions, les tentatives ni les inscriptions temporaires. Conserver les comptes et la clé Fernet dans leurs emplacements sécurisés distincts. Lors d’une restauration d’un ancien instantané, renouveler les codes et les mots de passe concernés avant de rouvrir les accès, car l’instantané peut contenir des codes consommés depuis.

Garder le backend V2.5 lors d’un retour arrière du frontend. Un ancien backend ignore la double authentification, risque d’exposer des champs internes et peut rétablir les mots de passe initiaux. Pour un retour arrière complet, fermer les accès, restaurer une copie antérieure dans deux bases neuves isolées, vérifier les données et réconcilier les modifications ultérieures avec le responsable avant toute bascule. Ne jamais remettre en service un backend incompatible sur une base contenant des comptes V2.5 actifs.

## Recette isolée

Depuis `backend`, exécuter `python -m unittest discover -s tests -p test_account_security.py -v`. Le test crée deux bases aléatoires et les supprime sur le MongoDB local de `SMK_TEST_MONGO_URL` ou travaille en mémoire. Le script `account_probe.py` s’exécute uniquement en processus indépendant sur le serveur temporaire dédié de `maintenance.isolated_mongo`. Il exige `SMK_ISOLATED_QA=yes` et l’URI authentifiée de cette instance locale. Il génère lui-même les paramètres de test et s’arrête en cas de configuration inattendue. Il n’expose aucune route publique.
