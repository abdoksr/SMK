# Contrats d’architecte · V2.4

## Parcours de la direction

1. Dans Organisation, ouvrez le projet puis **Contrats d’architecte**. Complétez la fiche et vérifiez les données affichées.
2. Travaillez sur une copie du gabarit Word du studio. Utilisez les balises du tableau dans le texte, les tableaux, les en-têtes ou les pieds de page. SMK ne rédige aucune clause.
3. Importez la copie au format DOCX (5 Mo maximum) ou conservez le gabarit déjà enregistré. Cliquez sur **Analyser et prévisualiser**.
4. Corrigez les balises inconnues, vides ou incomplètes et les champs utilisés sans valeur. Un fichier sans balise reconnue est bloqué. La liste des balises absentes sert de rappel. Elle ne rend aucun champ obligatoire si le gabarit ne l’utilise pas.
5. Relisez les valeurs, téléchargez l’aperçu Word et vérifiez le PDF. Si le navigateur ne l’affiche pas, téléchargez-le. **Fermer sans enregistrer** abandonne cet aperçu. Les copies téléchargées restent sur le poste.
6. Cochez la confirmation de la version indiquée, puis cliquez sur **Créer la version**. Si un fichier a été importé, la confirmation couvre aussi l’enregistrement ou le remplacement du gabarit commun à tous les projets du studio. Les versions antérieures et leurs statuts restent inchangés.
7. Après une erreur réseau, actualisez les versions avant de recommencer. Si le projet, la version ou le gabarit a changé, repartez d’un nouvel aperçu. Toute signature, légalisation ou transmission à l’Ordre reste une opération distincte.

| Balise | Valeur du projet |
| --- | --- |
| `{{client}}` | Nom du client |
| `{{adresse_client}}` | Adresse du client |
| `{{adresse_projet}}` | Adresse du terrain |
| `{{titre_foncier}}` | Titre foncier |
| `{{superficie_terrain}}` | Surface du terrain en m² |
| `{{superficie_projet}}` | Texte des superficies du projet |
| `{{honoraires}}` | Honoraires en MAD |
| `{{projet}}` | Nom du projet |
| `{{reference}}` | Référence |
| `{{ville}}` | Ville |

Une balise doit tenir dans un seul paragraphe, même si Word découpe son texte entre plusieurs styles. Retirez les révisions, les liens externes, les objets intégrés et les champs dynamiques. La conversion PDF utilise LibreOffice dans un répertoire temporaire privé supprimé après conversion. Le rendu dépend des polices disponibles. Le gabarit réel de Khaoula reste à contrôler sur son poste.

## API et concurrence

Les chemins suivants ont pour préfixe `/api/org/projects/{pid}/contracts`. Ils nécessitent une session Organisation de direction et le projet du compte.

- `POST /preview` reçoit le DOCX brut ou un corps vide pour le gabarit courant. Le diagnostic comprend `used`, `unused`, `missing_values`, `unknown`, `malformed` et `ready`. En cas de blocage fonctionnel, `ready=false` sans fichiers. Si tout est prêt, la réponse inclut les données fusionnées, la prochaine version, les octets DOCX et PDF en base64 et un ticket signé valable 15 minutes. La réponse utilise `private, no-store`. Aucun contrat, gabarit ou brouillon n’est écrit en base à ce stade.
- `POST /confirm` reçoit le JSON avec `confirmed=true`, `version`, `ticket`, `docx`, `pdf` et `source` (DOCX d’origine en base64, vide pour un gabarit existant). Les fichiers sont identiques à ceux de l’aperçu, sans nouvelle conversion. Le total DOCX + PDF est limité à 14 Mo. Le corps JSON est limité à 25 400 000 octets pour inclure la source et le codage. Ne journalisez ni le corps ni le ticket.
- Le ticket est lié au projet, au compte, aux valeurs, à la dernière révision du gabarit, à la version visée et aux empreintes des fichiers. Une modification ou une expiration impose une nouvelle lecture. Une confirmation concurrente ou répétée renvoie 409. Le verrou MongoDB `contract_writers` est commun aux projets du propriétaire, libéré après enregistrement et récupérable après 120 secondes en cas de panne.
- L’ancien `POST` sur le préfixe seul reste disponible pour les clients V2.3 et crée directement une version. Il partage les contrôles du gabarit et le verrou. Le nouveau client n’utilise que les deux étapes explicites. Les téléchargements et le suivi des statuts restent disponibles.
- Sur Atlas et les jeux de réplicas MongoDB, une transaction enregistre ensemble la version et le gabarit. Une erreur sur le second enregistrement annule le premier. Sur MongoDB autonome sans transaction, la création de la version précède la mise à jour du gabarit commun. En cas de panne entre ces opérations, vérifiez la version créée et le gabarit de l’aperçu suivant. Une version déjà créée n’est jamais supprimée automatiquement.

Aucune migration des versions n’est requise. Les anciens modèles sans champ `revision` restent lisibles. Un retour au client antérieur rétablit sa création directe.

## Recette locale

Les tests de `backend/tests/test_contracts_v24.py` emploient des DOCX fictifs et LibreOffice. Définir `SMK_TEST_MONGO_URL` vers une instance de test isolée active la concurrence sur MongoDB réel. Le scénario `scripts/contracts_browser.py`, appelé par `scripts/studio_browser.py`, vérifie le diagnostic, la confirmation et l’égalité des fichiers avant et après création pour les deux premières versions.
