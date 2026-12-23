# Visites de chantier SMK V2

## Préparer puis clôturer une visite

1. Dans les visites de chantier, sélectionner le projet, la date et le lieu. Ouvrir la fiche et indiquer les présents et le lot.
2. Dans **Contrôles par phase**, cocher un ou plusieurs lots. Les 11 listes comportent chacune cinq points en français et en anglais. Elles complètent les 12 contrôles communs. Toute nouvelle version est un **brouillon à valider par Khaoula**.
3. Renseigner les résultats avant, pendant et après la visite. Décrire chaque écart ou contrôle non vérifié. Indiquer le responsable et la date de reprise de chaque réserve.
4. Sous le contrôle ou la réserve, choisir **Prendre une photo** ou **Importer**. Ajouter un cadre, un cercle ou un trait par glissement, puis la légende. Le tracé est annulable. Renseigner aussi l’observation du point photographié.
5. Utiliser **Aller au premier** en bas de fiche pour ouvrir le premier contrôle incomplet. Enregistrer avant de quitter la fiche. Une alerte de fermeture dépend du navigateur et ne sauvegarde pas les réponses. Vérifier le PDF français et son annexe numérotée. Le PDF de travail porte une mention de brouillon sur chaque page. Le serveur vérifie la génération du PDF avec ses annexes avant le verrouillage définitif. En cas d’échec, le brouillon enregistré reste modifiable. Les visas restent à recueillir.
6. À la visite suivante, documenter chaque réserve ouverte du même projet. Joindre les photos de reprise et cocher la levée si elle est constatée. Les pièces déjà saisies dans un brouillon sont conservées si une autre visite clôt la réserve.

## Habilitation de Khaoula

Utiliser son compte individuel Organisation. Côté serveur, définir SMK_KHAOULA_USER_ID avec son identifiant id retourné par GET /api/org/auth/me sous sa session. Vérifier les variables existantes FOUNDER_EMAIL et FOUNDER_PASSWORD dans les secrets du serveur. Le démarrage synchronise le mot de passe de ce compte, conserver le secret existant sécurisé. Ne jamais les placer dans le frontend.

Dans **Voir les contrôles**, relire puis valider explicitement chaque liste concernée. Enregistrer de nouveau les brouillons concernés avant de valider les PV. La validation est liée au compte et à la version exacte des libellés. Le serveur refuse la finalisation si une seule liste sélectionnée attend une validation. Si une liste a changé, conserver d’abord une copie du brouillon et les originaux des photos avant de retirer la phase et de ressaisir les contrôles concernés.

## Stockage et retour arrière

La prise de vue dépend du navigateur mobile. Import JPEG, PNG ou WebP, HEIC si le navigateur sait le décoder. Maximum 24 Mo par fichier source, 12 photos par visite et 30 tracés par photo. Les copies sont réduites à 1 500 pixels au plus sur le grand côté, réencodées en JPEG sans EXIF et stockées avec la révision MongoDB. Conserver les originaux séparément si nécessaire. Aucun transfert vers Drive. Prévoir la capacité de la base et de ses sauvegardes.

Aucune migration des données historiques. Les champs site.specialties et site.photos sont facultatifs. Les approbations sont ajoutées dans site_approvals. Pour revenir à la version précédente, sauvegarder la base, suspendre les écritures de visites et rétablir ensemble les deux applications. Conserver ces champs et la collection en place. Ne pas éditer ni exporter les nouvelles fiches avec une ancienne version qui ignore les annexes. Réactiver le module compatible pour retrouver les pièces.

## Vérification

Depuis backend avec les dépendances de test installées, exécuter `python -m unittest discover -s tests`. Pour le contrôle mobile, sur une base de test isolée, créer une visite, sélectionner Finitions, ajouter une réserve et une photo annotée puis enregistrer. Vérifier le blocage de la validation et la mention de brouillon. Après approbation avec le compte de test habilité, enregistrer, valider, rouvrir et vérifier la légende, le tracé et le verrouillage.
