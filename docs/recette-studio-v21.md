# SMK V2.1 — essayer un projet du studio

Dans **Organisation → Tableau de bord**, choisir le projet dans **Accès par projet**. Les mêmes raccourcis figurent sur sa fiche. L’accès Finance dépend des droits. La saisie comptable garde une connexion dédiée.

## Un essai de bout en bout

1. Créer une villa fictive, renseigner le client et attribuer une tâche avec une échéance. Utiliser exclusivement des données fictives en préproduction.
2. Ouvrir **Contrats d’architecte** avec le compte de direction. Vérifier les données du projet, puis copier les balises indiquées dans le modèle Word du studio aux emplacements à remplacer. Importer le fichier DOCX (5 Mo maximum). L’import d’un nouveau modèle remplace le gabarit commun pour les prochaines générations. Ouvrir le Word et le PDF obtenus et comparer les champs au modèle. Modifier un champ, générer une seconde version et vérifier que la première est intacte. Les mentions signé, légalisé et visé permettent de tracer ces démarches. Joindre séparément les exemplaires correspondants.
3. Dans **Dossiers du projet**, classer une pièce administrative et un DWG dans l’APS. Télécharger les pièces, puis essayer de déplacer le plan vers Exécution. Les contrats générés et les rapports enregistrés se retrouvent automatiquement dans leurs dossiers respectifs. Les anciens documents sont classés à la lecture, sans modification de la base.
4. Ouvrir **Visites de chantier** sur mobile. Consulter les 11 checklists. Créer une visite, choisir une phase, ajouter une réserve, sa localisation, un responsable et une échéance. Importer une photo, l’annoter, enregistrer et vérifier le PDF brouillon. Les contrôles spécialisés restent **à valider par Khaoula**. Seul son compte de direction, identifié côté serveur par SMK_KHAOULA_USER_ID, peut valider une version de checklist. Aucune approbation automatique. Vérifier le verrouillage d’un PV de test complet avec les seuls contrôles généraux.
5. Dans **Finance**, choisir **Devis**. Si nécessaire, rattacher le client de facturation avec le crayon du projet puis sélectionner une fiche ou choisir de la créer. Vérifier le projet sur le devis, la facture, le paiement et la dépense. Ouvrir **Bilan mensuel**, choisir le mois et comparer les encaissements et les dépenses par catégorie au PDF. Les dépenses sont regroupées selon la date de dépense et le statut actuel. Une créance toutes dates ne représente pas les encaissements du mois.

## Stockage et retour arrière

Une pièce de 12 Mo maximum par version de document, dans la base Organisation, collection document_files. Les fichiers consomment le quota de la base. Pour un plan lourd, renseigner un lien privé vers le fichier déjà hébergé. Aucune configuration de Drive requise. Les contrôles de format et d’intégrité ne remplacent pas un antivirus.

Avant une mise à jour, sauvegarder les deux bases avec la procédure habituelle. Le format est additif. Pour revenir en arrière, redéployer les deux composants précédents, conserver les nouvelles collections et suspendre les modifications de documents par l’ancienne interface. Revenir aux deux composants V2.1 pour retrouver l’accès aux pièces. Aucune renumérotation ni réécriture des PV validés.

## Recette automatisée locale

Prévoir MongoDB, LibreOffice, un environnement Python avec les dépendances du serveur, python-docx, Pillow, Playwright et Chromium. Depuis la racine du dépôt, après installation des dépendances du frontend avec Yarn Classic, lancer les commandes suivantes.

```sh
(cd frontend && CI=true yarn test --watchAll=false --runInBand)
(cd frontend && REACT_APP_BACKEND_URL=http://127.0.0.1:8121 yarn build)
python scripts/studio_browser.py
```

Le script lance MongoDB, l’API et le serveur de fichiers sur la boucle locale uniquement. Il utilise des identifiants aléatoires, un gabarit de test sans clause et des fichiers fictifs. Les ports 27323, 8121 et 3121 doivent être libres. Les variables facultatives MONGOD, SMK_TEST_CHROMIUM et SMK_TEST_PYTHON indiquent les exécutables locaux. Ne jamais déployer cette compilation de test.

Exécuter les tests serveur depuis backend avec `python -m unittest discover -v -s tests` et SMK_TEST_MONGO_URL pointant uniquement sur un serveur MongoDB de test jetable. Vérifier qu’aucun test d’intégration n’est ignoré.
