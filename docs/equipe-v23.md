# SMK V2.3 — Affectations dans Organisation

## Confier une tâche

1. Depuis le compte de direction, ouvrir **Tâches → Nouvelle tâche** ou modifier une tâche du projet.
2. Dans **Responsable**, choisir une ligne **Compte** pour déléguer. Vérifier le nom et le rôle avant d’enregistrer. Une ligne **Contact** sert uniquement au suivi interne. Elle ne crée aucun compte et n’autorise aucun accès.
3. Le destinataire voit le titre, la description, la priorité, les dates, le rappel et le statut de cette seule tâche. Placer les consignes nécessaires dans la description. Les notes, les sous-tâches et le dossier du projet restent privés.
4. Le compte destinataire reçoit un rappel dans l’agenda de SMK. La rubrique **Tâches et missions reçues** permet de retrouver le travail transmis. Un collaborateur peut changer le statut de la tâche. Un lecteur peut uniquement la consulter.
5. Pour retirer l'accès, modifier le responsable et enregistrer. La réaffectation révoque l’accès serveur du précédent destinataire. La liste ouverte se rafraîchit toutes les 30 secondes, ou au retour sur la page. Les informations déjà consultées ne peuvent pas être retirées des copies réalisées par le destinataire.

Un filtre sur un compte dans **Tâches** affiche les tâches attribuées à ce compte. L’ajout rapide ouvre alors le formulaire de vérification avant tout partage.

## Désigner le chargé de mission

Dans **Projets → fiche du projet → Modifier**, choisir **Chargé de mission · Compte**. Le compte reçoit une alerte, le nom du projet et la date de livraison. Cette désignation ne lui donne accès à aucune tâche, pièce, donnée client ou donnée financière. Attribuer les tâches séparément. Revenir à **Nom libre, sans accès** pour revenir au suivi interne. Archiver le projet retire la mission de la liste reçue. Les tâches déléguées restent indépendantes, et doivent être réaffectées séparément si nécessaire.

## Comptes et confidentialité

Les comptes secondaires sont provisionnés par l’opérateur avec la procédure existante de `backend/accounts.py` pour le portail `org`. Aucune inscription publique ni invitation automatique. Le rôle `viewer` permet la lecture et `collaborator` autorise la mise à jour du statut des tâches reçues. Le compte de direction choisit parmi les comptes Organisation actifs. Désactiver un compte via la procédure existante invalide ses sessions. Aucun compte Finance n’est créé par l’attribution.

## Mise à jour et retour arrière

Les champs optionnels `assigned_user_id`, `assigned_at`, `mission_user_id`, `mission_assigned_at` sont enregistrés uniquement dans Organisation. Les tâches continuent à exposer `responsible_id` et le projet conserve le libellé `mission_lead`. Aucune correspondance automatique par nom, adresse e-mail ou identifiant de contact. Les index non uniques sur (assigned_user_id, owner_id, assigned_at) et (mission_user_id, owner_id, mission_assigned_at) sont créés au démarrage. Aucune réécriture des fiches historiques.

Avant un retour à la V2.2, sauvegarder les bases et suspendre les écritures. Si les modifications doivent reprendre en V2.2, retirer les affectations de comptes dans la V2.3 pour éviter de réactiver un partage obsolète lors de la remise à jour. Rétablir l’interface et l’API ensemble. Les champs additionnels et les index peuvent rester en place. Vérifier les titulaires avant toute reprise des alertes.

## Vérifications locales

Depuis `backend`, lancer `python -m unittest discover -s tests -p 'test_*assignments.py' -v`. Pour les essais réels du module équipe, définir `SMK_TEST_MONGO_URL` sur un MongoDB local jetable. La suite utilise une base aléatoire dédiée aux tests, supprimée après chaque scénario. En l’absence de serveur local configuré, elle utilise une base en mémoire. Depuis `frontend`, exécuter `CI=true yarn test --watchAll=false --runInBand AssignedWork.test.js`.

Le parcours navigateur de `scripts/studio_browser.py` ouvre deux sessions distinctes dans un environnement local jetable. La direction attribue le projet et une tâche. Le collaborateur ouvre les deux alertes depuis **Ma journée** sur un écran de 390 px, actualise le statut et vérifie que la fiche du projet lui est refusée. La direction vérifie ensuite le statut sur sa propre fiche.
