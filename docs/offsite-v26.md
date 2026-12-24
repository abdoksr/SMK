# Copie chiffrée hors du cluster · SMK V2.6

Le coffre de préproduction reste sur le cluster Atlas. Le transfert vers le Drive professionnel est désactivé par défaut. Aucune tâche d’envoi n’est installée automatiquement. En préproduction, la commande refuse tout transfert, y compris avec des identifiants présents.

## Préparer une destination après autorisation du studio

1. Sur un environnement distinct et autorisé, suivre [la procédure Drive](google-drive.md) avec le seul compte Workspace privé du studio. Contrôler les droits, la capacité disponible et la politique de conservation. Vérifier que le compte de direction Organisation est actif. Le compte Google doit correspondre à SMK_DRIVE_EMAIL.
2. Préparer un processus dédié avec un compte MongoDB limité aux données utiles à l’export. Lui fournir dans son gestionnaire de secrets MONGO_URL, DB_NAME, DB_NAME_ORG, FOUNDER_EMAIL et SMK_BACKUP_KEY, ainsi que les réglages SMK_DRIVE_CLIENT_ID, SMK_DRIVE_CLIENT_SECRET, SMK_DRIVE_REDIRECT_URI, SMK_DRIVE_APP_URL, SMK_DRIVE_EMAIL et SMK_DRIVE_KEY. Conserver les clés nécessaires à la restauration dans un coffre distinct de Drive et d’Atlas.
3. Confirmer que la sauvegarde existe déjà à l’état `verified` dans `smk_vault.days` après [restauration isolée](sauvegardes-v25.md). Cette commande utilise exclusivement cette source. Elle ne produit aucune nouvelle sauvegarde.
4. Après accord explicite, définir `SMK_OFFSITE=drive` uniquement pour la tâche dédiée. Planifier `python offsite.py` depuis le dossier backend après la vérification du jour. La date par défaut est celle du Maroc. Pour reprendre une date précise, utiliser `python offsite.py AAAA-MM-JJ`. Un code de sortie non nul demande une vérification de l’opérateur. L’absence de sauvegarde vérifiée provoque un arrêt. Le mode de prévisualisation bloque toujours l’envoi.
5. Vérifier dans **Mon Drive → SMK – Sauvegardes chiffrées** la présence de `SMK-AAAA-MM-JJ.smkbackup`. Le fichier reste chiffré. Sa clé n’est jamais envoyée. Tester périodiquement une copie téléchargée du Drive sur un serveur local jetable, avec la procédure de restauration et les clés adéquates. Le contrôle de l’empreinte distante ne remplace pas cet exercice.

## Reprise et interruption

Un seul transfert par date est admis à la fois. Chaque session est chiffrée, séparée des données sauvegardées et liée à une identité Drive, à une archive et à un identifiant distant uniques. Après une interruption, attendre l’expiration du verrou de 15 minutes si nécessaire puis relancer avec la même date. L’application vérifie le propriétaire, le classement à la racine privée, les droits de partage, la taille et l’empreinte SHA-256 de l’objet distant. Un déplacement, un partage ou une modification inattendus bloquent la confirmation. Ne pas effacer les marqueurs pour contourner un échec.

Dans Organisation, la collection `smk_vault.offsite` utilise la date ISO comme identifiant. Lire uniquement les champs `status` et `verified_at`. Seul l’état `verified` confirme le dernier contrôle. Les contrôles locaux utilisent un serveur MongoDB jetable et des réponses HTTP Drive de test sans compte Google. Une recette sur le compte professionnel reste à faire après accord.

Pour suspendre les prochaines copies, désactiver la tâche et retirer SMK_OFFSITE du processus dédié. Les copies déjà présentes sont conservées. Le transfert n’installe aucune règle de suppression et ne libère pas de capacité sur Atlas.
