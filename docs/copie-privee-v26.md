# SMK V2.6 · Conserver une copie chiffrée indépendante

## Depuis le tableau de bord

1. Dans **Organisation → Tableau de bord → Suivi du studio**, sélectionner **Conserver une copie hors site**. Seule la direction peut consulter les dates, les tailles et la dernière confirmation de copie Drive éventuelle.
2. Sélectionner une date déjà vérifiée. Si le compte Finance n’est pas connecté, ouvrir le lien **Finance** dans le même onglet, se connecter avec le compte administrateur du studio, utiliser **Changer d’espace** et revenir dans Organisation. Les deux sessions sont propres à cet onglet.
3. Vérifier la date et le support choisi. Confirmer le téléchargement avec le mot de passe actuel d’Organisation et, si la double authentification est active, un nouveau code de l’application ou un code de secours. Un code validé est consommé même si la lecture du fichier échoue.
4. Vérifier la présence de `SMK-AAAA-MM-JJ.smkbackup` sur le support privé prévu. Un téléchargement lancé par le navigateur ne confirme pas la conservation effective de la copie. Conserver les clés nécessaires à la restauration dans un coffre distinct et tester la restauration sur une instance isolée. Le fichier couvre les deux espaces, y compris les données d’authentification protégées. Les fichiers qui ne sont référencés que par leur lien doivent être sauvegardés chez leur hébergeur.

L’ouverture du panneau ne télécharge aucune archive. Cette action manuelle est indépendante de [la tâche de copie vers Drive](offsite-v26.md). Le statut Drive décrit l’option dans le processus courant et la dernière copie confirmée pour le propriétaire. Une tâche configurée dans un environnement distinct peut avoir un état différent.

## Protections

La consultation utilise uniquement GET `/api/org/studio/archives`. Le téléchargement POST `/api/org/studio/archives/{day}` contrôle les deux rôles et les deux sessions avant et après la lecture. Le serveur limite les tentatives de confirmation. Il relit le coffre vérifié, authentifie chaque enregistrement, contrôle le nombre de documents, la taille et l’empreinte du fichier chiffré. Le dossier privé temporaire est détruit avant la réponse. Aucune clé n’est exposée au navigateur ou enregistrée dans les journaux. Le téléchargement ne modifie pas le contenu du coffre.

La recette de préproduction ne consulte que les métadonnées. Les scénarios de téléchargement, de refus et d’intégrité utilisent des données fictives sur une instance locale dédiée.
