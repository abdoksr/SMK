# Studio SMK · P96 à P105

Le périmètre est celui de l’application et de son atelier de plans. La référence est P95, commit b787d34ff60a9e6f5fbd69cb0e7fde2e8c3ab482. Les exemples sont fictifs. L’atelier conserve ses modes et la géométrie des études antérieures.

## Huit évolutions 2D

- **P96**. La revue relit les portées cotées sur le contour des pièces, y compris les pièces en L. La surface suit le polygone. Les deux portées ne suffisent pas à calculer la surface d’une pièce irrégulière.
- **P97**. Vérification des enveloppes, des baies, des jambages, des axes de mesure et de la cage d’escalier. Les plans réfléchis et les cotes manquantes ou surnuméraires sont testés.
- **P98**. Les dossiers Studio incohérents sont refusés à la reprise et à l’export contrôlé. La suite de défauts synthétiques inclut des collisions entre objets, une pièce mal affectée et un débattement obstrué.
- **P99**. Dans Niveaux, activer Studio SMK et confirmer le programme pour voir les plans. Le carnet des portes permet de choisir le repère à étudier, du côté poussant. Les positions incompatibles avec les obstacles sont écartées.
- **P100**. Tester l’autre pivot, lire les avertissements puis confirmer ou annuler. Le choix reste associé à la validation et à la sauvegarde. Le mode automatique peut être rétabli. Un pivot réalisable peut encore masquer la vasque.
- **P101**. Les copies DXF présentes dans Presentation/ sont désormais comparées séparément. Les DXF techniques de la racine restent nécessaires et peuvent être retournés seuls. Seuls les calques comparés sont couverts. Les IFC et PDF renvoyés ne sont pas interprétés.
- **P102**. Cotes.pdf, inclus dans le ZIP, contient une feuille de repérage A3 par niveau avec les surfaces demandées, mesurées et les écarts. Utiliser Technique.pdf pour les impressions à l’échelle. Le tableau est aussi disponible dans l’application.
- **P103**. Chaque plan PDF est généré une seule fois par export ZIP puis assemblé dans les deux séries et dans le dossier complet. Il n’existe aucun cache partagé entre projets.

## Deux évolutions 3D

- **P104**. Contrôle de la hauteur des panneaux de portes et fenêtres en complément de l’altitude, de l’orientation et du repère. Si la comparaison échoue pour une étude Studio, le serveur suspend la vue 3D. Les dimensions de hauteur retenues sont des hypothèses de modélisation.
- **P105**. La coupe perspective complète la vue depuis le seuil. La caméra est reculée et le mur d’entrée est coupé dans cette vue uniquement. Les revêtements WebGL sont allégés. La pièce en L reste consultable en maquette.

## Conventions de l’agence

Le couloir vise 1 200 mm si le programme le permet. Le WC doit être adossé de préférence latéralement, la vasque visible, la douche au fond sur toute la largeur possible. Conserver la tête du lit contre une paroi pleine, les placards de 550 ou 600 mm et le choix de cuisine du client. L’hypothèse des 900 mm de baie de chambre pour 800 mm libres sur le témoin reste à confirmer. Les ouvrants vers le couloir et les coulissants nécessitent une étude manuelle. L’atelier n’établit ni conformité réglementaire ni bon pour exécution.

Sur le cas specified-core, le palier de 1 130 mm doit être arbitré avec l’objectif de 11 m². Sur separate-wc, une relecture du WC au fond et du vis-à-vis de 544 mm est nécessaire. Le témoin R+2 conserve le pivot droit de N1-P06, qui laisse la vue sur la vasque.

## Gestion et limites

Une facture ou un devis créé depuis le même formulaire conserve l’identifiant de demande après une coupure. Une version différente sur le même identifiant est refusée. La confirmation d’un contrat reste explicite. Après perte de réponse, le client contrôle le reçu et la version par une relecture. Le mécanisme couvre l’onglet resté ouvert. Les PV finalisés restent immuables et un brouillon obsolète doit être rouvert et enregistré. L’agenda suit la date de Casablanca et conserve les événements disponibles quand le flux des tâches est interrompu. Aucune migration de données.

## Reproduire les tests

Utiliser des bases jetables locales, des comptes fictifs, les dépendances de test, MongoDB, LibreOffice et IfcOpenShell. Ne fournir aucun identifiant de client. Depuis backend, lancer les commandes suivantes.

```sh
python verify_studio105.py
python verify_audit55.py --studio --jobs 2
python -m pytest -q tests/test_studio105.py tests/test_studio95.py tests/test_fittings90.py tests/test_wet88.py
python -m pytest -q tests/test_billing.py tests/test_contracts_v24.py tests/test_numbering.py tests/test_project_sync.py tests/test_billing_pdf.py
python -m pytest -q tests/test_agenda105.py tests/test_site_v23.py tests/test_site_evidence.py tests/test_site_visits.py tests/test_daily.py tests/test_team_assignments.py tests/test_reminders_smtp.py tests/test_studio.py
```

Depuis frontend, exécuter les suites et la compilation.

```sh
CI=true npm test -- --watchAll=false --runInBand --testTimeout=90000
CI=true GENERATE_SOURCEMAP=false npm run build
```

Pour la mesure comparative, exécuter les mêmes tests de gestion dans deux copies isolées avec les sources P95 et P105. Conserver les tests de P105 sur les deux copies. Les groupes frontend sont BillingDocuments et Contracts, puis MonthCalendar, Documents de l’organisation, Planning, SiteDraft, Today et MeetingDetail.

## Lecture du score

L’indice compare des taux de réussite sur un périmètre technique. Il ne remplace pas l’appréciation esthétique ou professionnelle de l’agence. L’architecture pèse 60 points, dont 48 en 2D et 12 en 3D. La gestion pèse 40 points. Chaque taux est multiplié par son poids, avant arrondi de la somme.

| Mesure | Poids | P95 | P105 |
|---|---:|---:|---:|
| Programmes sans alerte automatique | 24 | 24/26 | 24/26 |
| Anomalies 2D et retours DXF bloqués | 24 | 6/15 | 15/15 |
| Écarts sur les panneaux 3D bloqués | 6 | 4/6 | 6/6 |
| Pièces d’eau avec cadrage complet disponible | 6 | 0/64 | 63/64 |
| Finance et contrats | 20 | 46/57 | 57/57 |
| Chantier et agenda | 20 | 57/68 | 68/68 |

Pour le cadrage, 28 points sont projetés pour chaque salle compatible. Une salle en L reste hors couverture et compte dans le dénominateur. La projection ne mesure ni les occultations ni le réalisme. Les scénarios ciblent les faiblesses observées. Les résultats ne prédisent ni un taux de réussite sur des plans réels ni une disponibilité en production.
