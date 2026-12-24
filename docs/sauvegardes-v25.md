# Sauvegardes et exercices de restauration · SMK V2.5

## Préproduction

Le planificateur de préproduction appelle explicitement `archive_cycle.daily(day)` avec une date au format `AAAA-MM-JJ`. L’import du module ne déclenche aucune opération. La fonction synchrone peut être appelée avec `asyncio.to_thread`. Il faut que le service fonctionne au moment du déclenchement. Un service suspendu doit rattraper la vérification au réveil.

Les deux portails doivent appartenir au même déploiement MongoDB prenant en charge les lectures instantanées. Configurer `MONGO_URL`, `DB_NAME`, `DB_NAME_ORG` et `SMK_BACKUP_KEY` via les secrets du service. Les deux noms de base doivent être différents. Le compte a besoin des lectures sur les deux bases et de la gestion du coffre GridFS dans Organisation. Utiliser une clé Fernet dédiée et conserver chaque clé hors du cluster aussi longtemps que les archives associées. Les clés MFA, Drive et de session restent séparées.

1. Le service lit Finance et Organisation au même instant et conserve les documents BSON et les index applicatifs. Chaque enregistrement est chiffré et authentifié. La séquence et la fin de l’archive sont contrôlées à la lecture.
2. Seule l’archive chiffrée est envoyée par blocs dans `smk_vault.files` et `smk_vault.chunks` de la base Organisation. Le coffre reste disponible après le redémarrage du service. Une perte du cluster affecterait à la fois les données et ce coffre. Exporter les copies importantes sur un autre support.
3. Le service relit le fichier depuis GridFS dans un second fichier privé et compare la taille et l’empreinte SHA-256. Il restaure les deux bases sur un nouveau serveur MongoDB local authentifié, contrôle chaque document restauré et compare les index. Une réussite exige la fin de ces contrôles.
4. Le serveur temporaire n’écoute que sur `127.0.0.1`. Ses données et ses fichiers locaux sont supprimés à la fermeture. Son processus ne reçoit ni l’URI de la source ni les clés du service. L’image copie uniquement `mongod` depuis [l’image officielle MongoDB 7.0 Jammy](https://hub.docker.com/_/mongo/tags?name=7.0-jammy). Le cache WiredTiger est limité à 256 Mio. Le processus, les documents et l’API consomment de la mémoire supplémentaire. Sur une instance de 512 Mio, éviter les conversions lourdes en parallèle et surveiller la mémoire.

## Contrôles et relances

La collection `smk_vault.days` contient un document par date. Utiliser le filtre `{"status": "verified"}` et le tri décroissant sur `_id` pour lire le dernier succès. N’afficher que la date, `verified_at` en UTC, `count` et `bytes`. Les téléchargements d’archives se font uniquement en ligne de commande.

| État | Signification et action |
| --- | --- |
| `verified` | Une restauration a abouti. Un nouvel appel pour cette date renvoie le même résultat. |
| `busy` | Un autre processus possède le verrou du coffre. Réessayer plus tard. Cette réponse ne certifie aucune restauration. |
| `running` | Traitement commencé. Un verrou laissé par une interruption peut être repris après 15 minutes. |
| `failed`, erreur `verification` | Contrôler les accès, la clé, la disponibilité de MongoDB, la mémoire et l’intégrité. Une relance réutilise le fichier complet déjà stocké pour cette date. |
| `failed`, erreur `capacity` | Suspendre les nouveaux dépôts, exporter les archives vérifiées et prévoir un autre support. Le service signale l’exception `ArchiveFull`. |

Le plafond global est de **48 Mio de données chiffrées**, hors index et métadonnées MongoDB. Une réservation atomique précède chaque envoi. Les réservations interrompues et les blocs orphelins comptent dans le plafond. Si le transfert n’était pas complet, une relance peut réserver un autre fichier. Aucun ancien fichier ni bloc distant n’est supprimé automatiquement. Le coffre n’a aucune politique de purge implicite. Une intervention sur une réservation abandonnée exige un contrôle humain du stockage réel.

Les sauvegardes des deux portails excluent toutes les collections `smk_vault.*`, `smk_jobs`, `smk_notifications`, `mfa_enrollments`, les sessions, les compteurs de connexion, les états OAuth et les verrous temporaires. Les baux de transfert Drive sont retirés. Les empreintes de mots de passe et codes de secours, les facteurs MFA déjà chiffrés et les jetons Drive déjà chiffrés sont conservés pour restaurer les protections existantes. Les clés de déchiffrement restent dans le gestionnaire de secrets. Après restauration, réinjecter les bonnes clés et contrôler les accès avant toute réouverture des comptes.

## Export et nouvelle vérification hors site

Depuis `backend`, sur un poste d’administration, fournir par un gestionnaire de secrets l’URI MongoDB en lecture seule, `DB_NAME_ORG` et la clé de sauvegarde de la date choisie. Le dossier de destination doit être absolu, privé, appartenir à l’opérateur et se trouver hors du dépôt. La commande refuse d’écraser une archive existante et vérifie chaque enregistrement avant de publier le fichier chiffré en mode 0600.

```sh
install -d -m 0700 "$HOME/smk-archives"
python archive_cycle.py download 2026-12-23 "$HOME/smk-archives/2026-12-23.smkbackup"
python maintenance.py --verify "$HOME/smk-archives/2026-12-23.smkbackup"
```

La deuxième commande utilise la clé et un exécutable local `mongod`, sélectionnable par `MONGOD`. Elle ne contacte aucune base source. Pour restaurer durablement, utiliser exclusivement une cible isolée avec `SMK_RESTORE_URL` et suivre [la procédure de restauration](exploitation-v2.md). Contrôler ensuite les accès des deux portails, les justificatifs, les contrats et les PV verrouillés.

## Production et tests

En production, conserver [la procédure sur volume permanent distinct](studio-v23.md) avec `SMK_BACKUP_DIR`, `maintenance.py` et un compte source en lecture seule. Garder les clés et les copies hors site séparées. Aucun basculement vers le coffre de préproduction n’est automatique.

Les tests exigent un replica set MongoDB de test isolé, `SMK_TEST_MONGO_URL` et un `mongod` local. Les bases de test portent des noms aléatoires et sont détruites en fin de test. Les scénarios comprennent le verrou concurrent, la reprise après interruption, la corruption contrôlée d’une copie de test, le respect du plafond, l’export et la restauration réelle.

```sh
python -m unittest discover -v -s tests -p 'test_archive_cycle.py'
python -m unittest discover -v -s tests -p 'test_maintenance.py'
```
