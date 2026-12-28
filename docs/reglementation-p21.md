# P21 · Relecture du règlement local et de l’escalier

## Pour Khaoula

Dans **Organisation → Projets → Assistant plans → Réglementation marocaine**, ouvrez le PDF original complet. Vérifiez le lot et son zonage comme dans la [procédure P19](assistant-p19.md). Les liens de seuil créés avant P21 doivent être retirés puis confirmés après une nouvelle lecture du PDF.

Le lecteur affiche toujours jusqu’à trois pages à la fois. Avant de proposer un seuil local, il cherche également des conditions, renvois et incompatibilités dans les autres pages du même PDF, y compris celles qui précèdent la page demandée. Les numéros indiqués correspondent à l’ordre des pages du fichier.

- **Seuil suspendu** — relisez les pages signalées sur le document original. Un renvoi décelé ne prouve ni une dérogation applicable ni une interdiction de construire. Ne découpez pas le dossier pour faire réapparaître le bouton de liaison.
- **Comparer ce seuil à l’esquisse** — vérifiez le texte, sa version, le champ d’application, la définition de la mesure et l’unité. Après confirmation de chaque valeur, actualisez l’analyse. Une alerte sur un seuil lié suspend le tracé.
- **Mesure indisponible** — contrôlez les pièces manuellement. Si aucun seuil n’a été lié, SMK n’a pas vérifié ce point sur l’esquisse.

Le contrôle croisé de documents locaux se limite à 24 pages et 96 000 caractères natifs cumulés, avec un plafond par page de 32 000 caractères. La lecture d’un extrait reste possible au-delà de cette limite. Une page vide, un scan, une image détectée, une annotation ou une lecture partielle peuvent suspendre la liaison. Ce choix prudent peut aussi affecter un PDF avec un logo. Les pages supplémentaires servent uniquement au contrôle en mémoire. Leurs extraits ne sont ni renvoyés dans la réponse ni associés à un nouveau seuil. Les références du catalogue restent réservées à la relecture.

Un en-tête explicite de zone distincte peut écarter un renvoi local si le reste de la page ne laisse pas présumer plusieurs zones. Une mention de B20 ne désigne pas B2. Les contrôles sont fondés sur des motifs de texte limités en français et en arabe. Les renvois implicites, les graphiques, les versions externes et les notes d’autres documents nécessitent une vérification humaine. SMK ne certifie ni l’authenticité du PDF ni la conformité du projet.

## Seuils spécifiques

Quatre formulations françaises strictes peuvent être liées à un lot. Chaque libellé doit occuper sa propre ligne sous un article, avec une valeur explicite en m, cm ou mm. Aucun seuil n’est présumé. La valeur affichée est celle du niveau le plus contraignant pour la variante.

| Libellé reconnu | Comparaison |
|---|---|
| Largeur minimale de volée | Plus petite largeur de volée modélisée dans les niveaux montants |
| Giron minimal | Plus petit giron modélisé dans ces mêmes niveaux |
| Hauteur maximale de marche | Plus grand quotient exact entre hauteur à franchir et nombre de contremarches, comparé avant arrondi |
| Largeur brute minimale de baie de fenêtre | Plus petite largeur brute des fenêtres du tracé, sans inférer la surface vitrée, l’éclairement ou la ventilation |

Les escaliers en U et en L ont le même protocole de mesure. Les finitions, les mains courantes et l’échappée réelle restent à vérifier sur coupe. Une valeur d’échappée arrondie ne sert pas de preuve de seuil.

## Reproduire les essais locaux

Depuis le dossier `backend`, dépendances installées, sans base de données ni appel externe.

```sh
python verify_rules21.py
python -c 'from verify_rules21 import details; print([details(mode, strict=s) for mode in (False, True) for s in (False, True)])'
python verify_zoning19.py
python -m unittest discover -s tests -p 'test_regulation*.py'
```

Pour la référence, copier uniquement `verify_rules21.py` dans le dossier `backend` d’une copie du commit P20 `40b120b5983a`. La première commande affiche les résultats puis renvoie le code 1 si certains scénarios échouent. Les 16 scénarios synthétiques ont une empreinte figée dans le test. Ce banc documentaire est indépendant du mode de recherche géométrique.

| Mesure sur les mêmes PDF synthétiques | P20 | P21 |
|---|---:|---:|
| Liens légitimes conservés et confirmés | 6/6 | 6/6 |
| Suspensions attendues, accompagnées d’un motif | 1/10 | 10/10 |
| Total | 7/16 | 16/16 |

Le banc historique de zonage est conservé avec ses 60 pages, dont 30 exclusions attendues. La démonstration P19 réunissait dans un seul fichier trois situations pédagogiques contradictoires. P21 suspend donc les liaisons dans le fichier groupé. Le test vérifie aussi les trois situations simulées comme dossiers indépendants, avec respectivement 3, 3 et 0 liens proposés en B2. Cette séparation concerne exclusivement les exemples inventés.

Pour l’escalier en L, deux PDF de test indépendants portent des limites fictives de 166,667 mm et 166,666 mm. La hauteur calculée vaut 3 000/18 mm. Les deux modes proposent chacun trois variantes dans le premier essai et suspendent les trois dans le second. Chaque essai compare quatre seuils sur trois variantes. Les valeurs de ce test ne décrivent aucune prescription locale.

## Diagnostic distinct du cas I01

Le banc historique conserve son échec I01. Il positionne la cour de 3 × 4 m en prenant les 11 m de la façade sur rue, alors que le fond du trapèze mesure 9 m. Seuls 5,3333 m² de cette cour de référence restent dans la parcelle.

Le diagnostic indépendant contrôle, pour chaque mode, trois variantes de quatre niveaux. La cour dessinée sur le bord de fond reste dans le trapèze et mesure 12 m². Sur les 120 m² de parcelle, les polygones contrôlés occupent 102,12 m² et laissent 5,88 m² ouverts en plus de la cour. Le diagnostic vérifie les limites et les recouvrements de ces polygones. Cette mesure ne change ni le protocole historique ni le score du banc de logements.
