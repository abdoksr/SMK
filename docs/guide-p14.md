# P14 · Habiter et recevoir dans un R+2

Dans **Organisation → Projets → Assistant plans**, partir d’une nouvelle demande. Choisir **Maison marocaine R+2**, **Maison avec garage** ou **Commerce et logements** pour obtenir une phrase modifiable. Seul **Démarrer le dialogue** lance l’étude. Les cotes, les pièces et les niveaux proposés restent à confirmer. Le changement de variante ou de programme retire l’accord de tracé précédent.

## Parcours à vérifier avec Khaoula

1. **Invités et service.** Saisir « Maison marocaine R+2 sur terrain 8 × 10 m, cour 3 × 4 m au fond à droite, 2 chambres, salon marocain, cuisine fermée avec accès direct à la cour. » Choisir la façade de 8 m et l’habitation. Comparer les accès du RDC. Sur cet exemple, A dessert le salon depuis le palier, B ajoute une liaison de service depuis la cuisine, C reçoit depuis l’entrée avec retour de cloison. Le contrôle des vues porte sur l’axe d’entrée. Vérifier les angles obliques.
2. **Stationnement.** Préciser « garage simple », « garage double » ou « sans garage » dans la demande ou dans **Affiner la demande**. Le volume de stationnement occupe le RDC. La cour débute au R+1. Le modèle familial propose une ou deux chambres au R+2. Le calcul porte sur une voiture de 1,80 × 4,20 m par place, une approche droite depuis le portail et une zone d’accès latérale de 80 × 80 cm par véhicule. Vérifier la manœuvre depuis la voie, la pente, les hauteurs, la ventilation et les véhicules du projet.
3. **Logements indépendants.** Le guide accepte un appartement d’une chambre par niveau habité, y compris au-dessus d’un garage ou d’un commerce. Autre possibilité, un appartement au RDC et un duplex aux deux étages avec escalier privé. Le sas, les accès et les pièces desservies sont vérifiés par logement. À épaisseurs de 20 et 10 cm, cette famille de distributions demande au moins 10,70 m de façade. Cette limite vient du modèle, toute autre distribution reste à étudier. Le cumul commerce et garage au RDC, le sous-sol et les garages en tandem restent hors périmètre.
4. **Site.** Ajouter « à Marrakech, façade sur rue orientée ouest », puis ouvrir **Soleil, cour et règles du lot**. La largeur de baie cumulée diffère d’une surface vitrée. Les ombres sont estimées sur sol horizontal à midi solaire aux solstices. Le calcul exclut les volumes voisins et les superstructures. Les fenêtres sur deux faces sont un indice à confronter à l’aération réelle. Vérifier l’orientation, les vues, les documents et les articles applicables au lot.

Les surfaces des pièces sans objectif chiffré sont mesurées sur les propositions. Sur les grands terrains, la nouvelle répartition remplace une partie des salles d’eau surdimensionnées par une lingerie, un dressing ou un rangement accessible. Le choix de cet usage, les circulations, le dimensionnement des escaliers, les protections solaires, la conformité et la validation du plan relèvent de l’architecte.

## Protocole de comparaison

Le commit `8c152d2` apporte les cas et leur vérificateur au moteur P13 `5848348`. Le moteur P14 est introduit par `98dd129`. Les valeurs ci-dessous proviennent des essais locaux sur le même corpus. Aucun compte, appel externe, PDF client ou accès à une base n’est nécessaire.

| Critère | P13 standard | P14 standard | P13 équilibré | P14 équilibré |
|---|---:|---:|---:|---:|
| Distribution | 11/12 | 12/12 | 11/12 | 12/12 |
| Garage | 0/12 | 12/12 | 0/12 | 12/12 |
| Logements | 0/12 | 12/12 | 0/12 | 12/12 |
| Étude du site | 0/12 | 12/12 | 0/12 | 12/12 |
| Refus motivés | 8/12 | 12/12 | 8/12 | 12/12 |
| Ensemble | 19/60 | 60/60 | 19/60 | 60/60 |
| Trois réseaux de RDC sur les maisons de référence | 0/9 | 9/9 | 0/9 | 9/9 |
| Banc général historique distinct | 59/60 | 59/60 | 59/60 | 59/60 |

- Les 48 programmes dessinables couvrent 17 formats de terrain. Chaque réussite exige trois géométries différentes et quatre niveaux par variante, terrasse comprise. P13 dessinait déjà les 12 cas du site sans produire l’analyse attendue. Les 12 cas de refus exigent un arrêt expliqué et aucun plan. Les trois essais avec cahier utilisent des données de lecture simulées et l’extracteur de règles du serveur. L’OCR de fichiers réels reste à évaluer séparément.
- Les liaisons directes relient deux fonctions du RDC par porte ou ouverture. Rue et cour sont distinctes. Ni un miroir, ni le déplacement d’une porte entre les mêmes fonctions ne créent une nouvelle liaison. En P14, sur 48 séries, 23 présentent trois réseaux différents, 4 en présentent deux et 21 en présentent un seul. Les accès des garages ou commerces sont souvent fixes.
- Le cas A4 du banc général conserve son refus lié à la zone du WC. Les scores décrivent ces scénarios synthétiques. Ils ne mesurent ni la conformité réglementaire ni l’adéquation à toute parcelle.
- Le DXF d’un niveau aveugle peut avoir un calque fenêtres vide. L’ancien contrôle générique des appartements exige une entité par calque. Le test du guide vérifie la correspondance avec les fenêtres du niveau. Un essai AutoCAD et Archicad reste à réaliser au studio.

Depuis la racine P14, avec les dépendances du serveur installées, utiliser des chemins de sortie encore libres.

```sh
git worktree add --detach ../smk-p13 584834861ef8d7a8e7d1f0de51945fd11e12c3bd
python backend/verify_p14.py --backend ../smk-p13/backend --output avant.csv
python backend/verify_p14.py --backend backend --output apres.csv
python backend/verify_p13.py --backend backend --output maisons.csv
python scripts/verify_p10.py general.csv
(cd backend && PYTHONPATH=tests python -m unittest tests.test_housing_guide tests.test_residential_paths tests.test_residential_climate tests.test_mixed_residential)
```

Le contrôle distant réutilise le même script dans le serveur de préproduction. Sa sélection exige le nom d’hôte et les deux noms de base de préproduction ainsi que le commit exact. La suite habitat n’utilise aucun compte et n’inscrit que les identifiants synthétiques, le résultat, le nombre de variantes et les réseaux distincts au journal.
