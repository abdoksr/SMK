# P10 · Banc indépendant de 60 demandes

Ce banc mesure la capacité à produire des esquisses vérifiables pour un ensemble défini. Il ne prédit aucune conformité réglementaire, ni le confort thermique ou lumineux d’un bâtiment réalisé. Les textes sont entièrement synthétiques. Aucun exemple n’identifie un terrain ou un client du studio.

## Jeu et séparation des cas

Les 60 textes et leurs résultats attendus ont été figés avant les deux mesures. Il y a dix familles de six demandes.

| Groupe | Programme ou contrainte dominante | Attendu |
|---|---|---|
| A | Deux pièces, parcelles notamment étroites, formulation courante | Dessin |
| B | Trois pièces et différentes orientations | Dessin |
| C | Quatre pièces, programme familial | Dessin |
| D | Habitat en bande et en angle, façades sans ouverture | Dessin |
| E | Deux chambres et deux pièces d’eau | Dessin |
| F | Villa marocaine avec cour centrale à ciel ouvert | Dessin |
| G | Limite irrégulière, retrait en L ou en U | Dessin |
| H | Quatre ou six convives, cuisine parfois fermée | Dessin |
| I | Surface insuffisante ou cuisine demandée ouverte et fermée | Refus motivé |
| J | Relevé manquant, retrait impossible ou demande incomplète | Refus motivé |

Les douze cas de réserve représentent dix dessins et deux refus. Le choix est stratifié. Dans chaque famille, les textes sont classés par l’empreinte SHA-256 de la chaîne « SMK10/ » suivie du texte en UTF-8. Le premier est réservé ainsi que le deuxième dans les familles F et G. La série principale comporte donc 38 dessins et 10 refus. Les résultats et les textes de réserve sont séparés du développement du moteur jusqu’au gel de la révision à éprouver. Le choix est reproductible. Il ne s’agit pas d’une expertise tierce ou d’un secret après publication. Un nouveau test à l’aveugle exigera d’autres demandes.

Empreinte du manifeste avec les codes, textes, cibles, dimensions, motifs attendus et appartenances à la réserve, calculée par `corpus_p10.py` avant exécution.

```text
7d8734d61f28a40cfeb78a1dd02e7a6440000114b0d56555b90368c3e5e5f342
```

## Comptage

- Chaque demande compte une fois par mode. Les deux modes ne constituent pas 120 programmes indépendants. Un dessin attendu doit produire au moins une variante. Chacune des variantes rendues doit satisfaire tous les contrôles. Le nombre de plans et le nombre de trios distincts sont des mesures séparées. La réduction du nombre de variantes se voit dans ces colonnes.
- L’analyseur reçoit le texte complet. Le moteur utilise les surfaces et l’enveloppe extraites, sans substitution des valeurs attendues. Les comparaisons portent sur les intitulés, quantités et surfaces de toutes les pièces, les cotes et épaisseurs, le sens de l’entrée et de la fenêtre du séjour, les murs mitoyens, les équipements et les demandes spécifiques.
- Les contrôles P9 du programme, des polygones, des accès, du mobilier et du DXF sont conservés. La tolérance de surface de ±5 % est inclusive. Une alerte d’arrondi flottant est inscrite séparément uniquement si le calcul par aire en millimètres entiers confirme la limite. Les règles critiques de l’application complètent les mesures indépendantes. Le score de qualité calculé par le moteur ne sert pas de critère de succès.
- Le périmètre extérieur est reconstruit d’après la demande, y compris le côté et les dimensions du retrait. Le vérificateur impose la couverture exacte par les pièces, cloisons, murs, baies et seuils, sans vide ni double comptage. Il mesure aussi la continuité de l’anneau extérieur de 250 mm et, le cas échéant, celui de la cour. Une entrée sur le bord nord d’une découpe doit effectivement donner sur l’extérieur.
- Une porte doit avoir au moins 800 mm libres et son passage annoncé doit être compatible avec les 100 mm à déduire du tableau pour les huisseries. Les fenêtres du séjour et des chambres doivent réellement toucher les bonnes pièces. Une cuisine ouverte sur le séjour est exigée pour toutes les villas à patio et toutes les formes à retrait. Aucune autorisation de traverser le séjour n’est accordée.
- Seul un refus critique portant le motif attendu, un message et une suggestion, sans plan ni jeton de validation, rapporte un point de refus. Un refus prudent sur une demande de dessin reste un échec de couverture. Une exception est toujours un échec.
- `trio_distinct` exige trois esquisses vérifiées, trois distributions modulo miroir avec une distance minimale de 10 %, trois graphes de circulation et trois réseaux distincts même en ignorant le type du passage. Le pourcentage décrit une différence de répartition des surfaces par usage. Il ne décrit pas une différence d’ambiance ou de style.
- Les secondes du CSV couvrent l’interprétation du texte et l’évaluation, hors relecture indépendante des variantes. Elles dépendent de la charge locale. La mesure ne couvre ni la latence réseau ni l’import dans les logiciels métier.

## Qualification du contrôle des passages

Une version de travail du vérificateur, retirée avant les deux campagnes comparées, classait chaque segment de frontière ouverte de moins de 800 mm comme une porte trop étroite. Sur 58 des 78 dessins archivés P9, une telle frontière partielle existe. Par exemple, entre l’entrée et le séjour d’un T2, un retour de 300 mm rejoint une limite de 1 906 mm. Le second tronçon donne accès au séjour. Les 78 dessins restent accessibles après exclusion des segments de moins de 800 mm du graphe. Le contrôle final écarte ces segments pour le calcul des liaisons et rejette toujours tout passage physique trop étroit. Le test `test_short_boundary_fragment_is_never_a_link` retire le segment large et vérifie que la pièce devient inaccessible. Les textes et le banc historique n’ont pas changé.

## Reproduction locale

Placer les deux révisions dans deux dossiers voisins P9 et P10. La référence P9 est le commit `900efa08b5e01b205481ab076c500a1877d32dea`. Utiliser le même interpréteur avec les dépendances du serveur. Les deux appels emploient le script P10 et importent le moteur depuis le dossier courant. Le script requiert un fichier de destination inexistant pour conserver les précédentes mesures.

```sh
cd P9
python ../P10/scripts/verify_p10.py ../p10-corpus-base.csv
cd ../P10
python -m unittest -v scripts.test_verify_p10
python scripts/verify_p10.py ../p10-corpus-new.csv
```

Chaque CSV contient 120 lignes de données, les 60 demandes en standard puis les 60 en équilibré. Le code de retour vaut 1 en présence d’au moins une demande échouée, même si le parcours est terminé. Vérifier le nombre de lignes, les empreintes de demande, l’absence de lignes en erreur et la ventilation des dessins et refus avant d’interpréter les totaux.

Empreintes SHA-256 des scripts de référence de la campagne.

```text
05bae516898558ea44200ba335882917329c9c288d9864f16ca5f3345bb9b069  scripts/housing_samples.py
d45e293aeabfd5248f861278cea34f937ba0d9d307b609f3c2ceea3bb0df6b15  scripts/corpus_p10.py
6523da7a3ae12e5fc074b1ed9a4eae2533e8f24358396560a88da1e97221e898  scripts/verify_p10.py
8fdab23b6717cb10a52b08737a5c11c270f7fec1b50a39803896576b273d1cc6  scripts/verify_housing.py
a6a4d7f63082aa4d81a5eda87713496a2ecc94b2d51344b7b798d91df0bc0e09  scripts/verify_diversity.py
9939ad42e80357e5296e0daf4baddbe09416ecb97b6284ca581d9b745da34f42  scripts/verify_circulation.py
b986f49ae598fb955842c9e94b848469947bf1f40fcde2ecf83d95a7e0f1320b  test_puissance_smk.py
```
