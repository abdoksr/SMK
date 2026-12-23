# Dépenses et trésorerie de SMK V2.3

## Saisir une dépense

Dans **Finance → Dépenses**, choisissez le projet ou laissez la charge au niveau du cabinet. La date de la dépense correspond à son engagement. Pour une dépense payée, indiquez la date effective du règlement. À la création, laisser cette date vide signifie que le règlement a eu lieu le jour de la dépense. Une dépense impayée reste hors des sorties de trésorerie.

Une dépense engagée en décembre et réglée en janvier augmente les charges de décembre et les décaissements de janvier. La répartition s'applique aussi au changement d'année. Le modèle couvre un règlement intégral par dépense.

| Écran | Date et base de calcul |
| --- | --- |
| Dépenses et budget | Engagement par catégorie et par projet, montants HT et TTC indiqués séparément |
| Trésorerie | Encaissements clients à la date du paiement, sorties TTC à la date de règlement, cumul depuis janvier |
| Bilan et rapports, PDF | Nombre et total engagé sur la période, part des engagements encore impayés au moment de la consultation, décaissements TTC du mois, du trimestre ou de l'année |
| Direction et relevé du projet | Flux à la date effective du règlement, impayés à la date de la dépense |
| Résultat et marge de gestion | Produits et charges HT rattachés à leur période d'origine |

Les colonnes **Décaissé TTC** et **Impayé TTC** ne s'additionnent pas nécessairement au total engagé du mois. Un décaissement peut régler une dépense d'une période antérieure. Le solde impayé est calculé avec les statuts actuels. Il ne reconstitue pas un arrêté historique.

## Prévoir des dépenses récurrentes

1. Dans la ligne d'une dépense existante, choisissez **Prévoir**.
2. Choisissez une première échéance postérieure à cette dépense et de 1 à 24 mois. Vérifiez les dates affichées. Lorsqu'un mois est trop court, le calendrier utilise son dernier jour puis reprend le jour d'origine le mois suivant.
3. Enregistrez les échéances. Elles apparaissent dans **Dépenses à confirmer**, avec les filtres de projet et de catégorie. Elles n'ont aucun effet sur les soldes.
4. Pour chaque date, choisissez **Confirmer**, vérifiez le montant, la TVA, le mode et la date, puis précisez le statut. Le formulaire s'ouvre sur **Impayée**. Si vous sélectionnez **Payée**, renseignez la date de règlement.
5. Une échéance écartée disparaît de la liste sans créer de dépense. La suppression d'une dépense confirmée sans justificatif fait réapparaître son échéance. La série conserve les données de la dépense modèle telles qu'elles étaient lors de sa création.

La direction financière gère ces échéances. Aucun prélèvement et aucune écriture en arrière-plan ne sont lancés.

## Joindre un justificatif

Le compte administrateur Finance dispose de **Joindre** sur chaque ligne. Vérifiez le fichier avant de le sélectionner. Le choix déclenche immédiatement le dépôt d'un justificatif définitif au format PDF, JPEG ou PNG de 4 000 000 octets maximum. Une fois le fichier déposé, cliquez sur son nom pour le télécharger. Une dépense avec justificatif peut être corrigée, mais le fichier ne peut pas être remplacé et la dépense ne peut plus être supprimée dans l'application.

Les lecteurs ne reçoivent ni le fichier ni son nom. Le serveur vérifie le nom, la taille, la signature du format et la fin du fichier lors du dépôt, puis la taille et l'empreinte SHA-256 au téléchargement. Le fichier est servi en pièce jointe avec interdiction de cache. Ces contrôles ne constituent pas une analyse antivirus.

## Budget annuel

Les douze catégories proposées sont Cahiers de chantier, Rokhas, Taxes, Google Workspace, ChatGPT, Autres abonnements, Déplacements, Salaires, Fournisseurs, Logiciels, Marketing et Charges diverses. Les lignes personnalisées restent visibles et les valeurs existantes sont conservées. Ouvrir un ancien budget n'écrit rien en base.

Le chiffre d'affaires est comparé en HT et les dépenses engagées en TTC. La marge réelle HT soustrait les dépenses HT du chiffre d'affaires HT. Les montants antérieurs ne sont pas convertis. Vérifiez leur base de saisie avant comparaison.

## Stockage, sauvegarde et retour arrière

- Dans la base Finance, `depenses.date_reglement` contient une date ISO ou une valeur vide. Pour les anciennes écritures payées sans date distincte, les calculs utilisent la date de la dépense. Le bilan et son PDF signalent le nombre de dates déduites. Une lecture ne modifie jamais les pièces existantes.
- Le sous-document `depenses.justificatif` contient `name`, `size`, `sha256` et `content` en BSON binaire. Le téléchargement et le dépôt passent par `/api/depenses/{id}/justificatif` en GET et POST. Le POST reçoit le fichier brut et son nom encodé dans `X-File-Name`.
- La collection Finance `depense_series` conserve le modèle, les dates et les identifiants réservés. Les opérations passent par `/api/depense-series` puis `/{id}/confirmer` ou `/{id}/ignorer`. La clé UUID de demande permet de reprendre une création interrompue sans dupliquer la série. Chaque date possède un identifiant MongoDB réservé. Réessayer une confirmation identique retourne la même dépense, qui porte `serie_id` et `echeance_serie`.
- Aucune migration destructive ni modification des pièces historiques au démarrage. Effectuer une sauvegarde chiffrée avant bascule via `backend/backup.py`. Les fichiers et échéances sont inclus dans la sauvegarde BSON. Conserver la clé séparément.
- Pour revenir à la version antérieure, suspendre les écritures, sauvegarder l'état V2.3 et restaurer la sauvegarde précédant la bascule dans deux bases isolées. Vérifier la copie et rapprocher les nouvelles pièces avant de changer de cible. Conserver les bases V2.3 intactes. L'ancien backend ignore les dates de règlement et ne sait pas traiter les justificatifs binaires.

## Recette locale

Utiliser une instance MongoDB dédiée aux tests. Depuis `backend`, avec `SMK_TEST_MONGO_URL` configurée, exécuter `python -m unittest discover -v -s tests -p test_expense_v23.py`. La suite contrôle notamment le changement de mois et d'année, les fichiers privés, les opérations concurrentes et une restauration chiffrée dans des bases neuves. Lorsque `pdftotext` est présent, elle vérifie aussi le texte et les montants du PDF.

Depuis `frontend`, exécuter `CI=true npm test -- --watchAll=false --runInBand src/finance`. La recette complète `scripts/studio_browser.py` appelle `scripts/finance_expenses_browser.py` sur son environnement fictif local.
