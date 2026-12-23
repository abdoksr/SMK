# SMK V2.3 — visites de chantier et plans Archicad

## Visites de chantier

Dans **Organisation → Projets → Visites de chantier**, commencer une visite ou rouvrir son brouillon. Le formulaire enregistre les changements après 900 ms sans nouvelle saisie. Le bouton **Enregistrer le brouillon** reste disponible. Une sauvegarde en cours laisse la saisie active. La fermeture de la fiche attend la fin de l’enregistrement, y compris pour les modifications faites pendant la première requête.

- Surveillez la mention **Brouillon enregistré**. En cas d’échec, gardez la fenêtre ouverte et choisissez **Réessayer l’enregistrement**. Fermer après une erreur nécessite de confirmer l’abandon des modifications locales.
- En cas de conflit avec un autre onglet, le formulaire conserve les saisies à l’écran et bloque les écritures. Copiez les corrections à garder avant de choisir **Relire la version du serveur**. La fiche rechargée reste verrouillée si le PV a été validé entre-temps.
- Les changements en attente résident en mémoire dans l’onglet. La sortie de la page déclenche un avertissement lorsque le navigateur le permet. Sur mobile, le passage en arrière-plan tente un enregistrement. Une fermeture forcée ou une interruption prolongée peut faire perdre des changements encore en attente.
- Les brouillons techniques restent **à valider par Khaoula**. L’enregistrement automatique ne valide aucune checklist et ne transforme jamais un brouillon en PV définitif. La validation du PV reste une action distincte avec confirmation.

## Retrouver une réserve et vérifier sa reprise

1. À l’ouverture d’une réserve, préciser l’observation, le responsable et l’échéance. Ajouter les photos et les annotations utiles.
2. Après validation du PV, sélectionner le projet dans **Visites de chantier**. Dans **Suivi des réserves**, ouvrir la ligne concernée pour retrouver la date, la remarque, son auteur, le nombre de photos et le lien vers chaque PV.
3. Lors d’une visite ultérieure, lire la dernière remarque sous la réserve puis consigner la vérification, avec photo si nécessaire. Laisser la case **Réserve levée** décochée si la reprise reste à suivre. La cocher après constat de la correction.
4. Une fois le nouveau PV validé, le registre affiche la reprise ou la levée. Le premier PV garde son contenu initial. Une nouvelle réserve sur le même contrôle dans un autre PV a son propre historique.

## Plans et fichiers volumineux

Dans **Documents → Nouveau document**, sélectionner le projet et le dossier souhaité. Un fichier Archicad au format **.pln** de 12 000 000 octets au plus peut être joint comme un DWG. Le téléchargement restitue la pièce déposée. SMK ne modifie pas la maquette et ne l’ouvre pas dans un éditeur.

Le serveur vérifie l’extension et la signature de famille Archicad 17+ à l’octet zéro, selon le [registre PRONOM des Archives nationales britanniques, fmt/1913](https://www.nationalarchives.gov.uk/PRONOM/Format/proFormatSearch.aspx?id=2771&status=detailReport&strPageToDisplay=signatures). Le contrôle de signature ne certifie ni l’intégrité géométrique du plan ni sa compatibilité avec une version spécifique d’Archicad. Vérifier l’ouverture du fichier dans le logiciel métier.

Pour un fichier plus lourd ou une version plus ancienne, réserver l’accès au fichier aux personnes habilitées sur le stockage privé du cabinet. Coller ensuite le lien HTTPS dans **Lien privé**. Ne pas saisir de mot de passe ou d’identifiant de connexion dans l’adresse. Vérifier les autorisations sur le stockage d’origine. SMK conserve la référence, sans lire le fichier distant ni configurer Google Drive. Les sauvegardes SMK incluent le lien, tandis que le fichier distant reste à sauvegarder chez son hébergeur.

## Exploitation et retour arrière

- Chaque sauvegarde réussie incrémente la révision du brouillon. Le serveur compare la révision et l’horodatage et refuse d’écrire sur un PV final. La requête peut inclure un `save_id` aléatoire de 32 caractères hexadécimaux. Après une réponse perdue, la fiche relit la visite et rapproche cet identifiant de la révision attendue avant de réémettre une écriture. Cet identifiant ne donne aucun droit d’accès.
- `PUT /api/org/meetings/{id}/site?compact=true` omet dans la réponse les octets des images déjà détenues par le navigateur. La fiche et le PDF conservent les photographies. `GET /api/org/meetings/{id}/site/pdf?revision=N` renvoie 409 si une autre révision a été enregistrée.
- `GET /api/org/projects/{id}/site-reserves` reconstitue le registre à partir des seuls PV validés du projet appartenant au compte. La clé associe l’identifiant de la visite d’origine et celui du contrôle. La réponse exclut les données binaires des photos. Un brouillon postérieur conserve les preuves d’une réserve déjà levée ailleurs.
- Aucune migration de base. Les anciens instantanés restent intacts. Pour revenir à la version précédente, rétablir ensemble l’interface et l’API après sauvegarde. Les champs complémentaires des brouillons sont facultatifs. Les pièces PLN déjà déposées restent téléchargeables, tandis que le dépôt d’un nouveau PLN requiert la V2.3.

## Vérification

Utiliser exclusivement une base de test isolée pour `SMK_TEST_MONGO_URL`. Depuis le dossier `backend`, lancer les deux commandes suivantes.

```sh
python -m unittest discover -v -s tests -p 'test_site*.py'
python -m unittest discover -v -s tests -p 'test_document*.py'
```

Depuis `frontend`, contrôler le formulaire, le registre et la sélection du fichier.

```sh
CI=true npm test -- --runInBand --watchAll=false --runTestsByPath src/org/components/SiteDraft.test.js src/org/components/StudioWorkflows.test.js
```

Les tests automatisés de signature PLN emploient un en-tête synthétique. Compléter la recette avec une maquette non confidentielle enregistrée depuis le poste de l’architecte.
