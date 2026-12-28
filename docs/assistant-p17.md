# P17 · Étude résidentielle et validation des esquisses

La fiche de comparaison concerne les propositions du guide en préproduction. Khaoula vérifie les limites, les règles applicables et la qualité d’usage avant de retenir une variante.

## Foncier

Exemple de saisie en français

> Maison marocaine R+2, terrain 12 × 13 m, cour de 3 × 4 m au fond à gauche, terrain trapézoïdal, limite latérale droite oblique, fond de 10 m, 3 chambres, séjour moderne, cuisine fermée.

La rue correspond à y = 0. Une seule limite latérale peut être oblique. Les autres restent perpendiculaires ou parallèles à la rue. Le fond est plus étroit que la façade. Un pan coupé ou un décroché avant peut remplacer la limite oblique. Préciser le coin et les deux cotes, par exemple « pan coupé avant droit de 2 × 3 m ». La première cote porte sur la largeur, la seconde sur la profondeur. Les cotes générales décrivent le rectangle englobant.

Le moteur conserve un noyau orthogonal et dessine une galerie latérale accessible depuis le palier pour la cour du côté opposé. Si la cour occupe le coin oblique du trapèze, la pièce en façade peut gagner une alcôve et un reliquat latéral reste libre. Le trait discontinu indique la limite du terrain. Le reliquat ne compte ni dans la cour demandée ni dans la surface utile. La couverture, les garde-corps, les vues sur les voisins et la structure exigent un contrôle du projet. Les combinaisons complexes, notamment avec commerce, patio ou plusieurs limites obliques, restent hors périmètre.

Le scénario I01 historique soustrait une cour fixée à la largeur sur rue sur toute la profondeur du trapèze. L’intersection de cette cour avec le terrain ne fait que 5,33 m². Le test P16 reste inchangé. Le contrôle séparé de P17 vérifie la cour intégrale dans le fond réel et l’absence de recouvrement à chaque niveau.

## Intimité, baies et circulation

Les portes des chambres peuvent être décalées avec leur mobilier. Le moteur réexécute les contrôles du plan et de la pile de niveaux et revient au tracé précédent si la nouvelle solution échoue. Le contrôle direct projette le passage net de la chambre face à l’escalier et vérifie la continuité du palier. Une autre mesure recherche des vues par des rayons témoins, portes ouvertes. Une pièce exposée compte une fois par niveau dans cette mesure. Des angles peuvent échapper à l’échantillonnage.

La largeur des baies rapportée à la surface des chambres et salons sert au classement. Elle ne modélise ni éclairement, ni occultations, ni hauteur de vitrage. La part de circulation exclut les surfaces extérieures. Le moteur propose un autre choix seulement s’il ne dégrade aucun critère mesuré par rapport au choix de référence sur les mêmes dessins.

## Lecture de documents

Conserver le PDF d’origine. L’index local s’appuie sur l’empreinte du fichier, la page physique et les extraits relevés. Confirmer chaque chiffre dans la page, avec ses unités, l’article voisin et son champ d’application. Les tableaux ambigus et l’OCR restent à vérifier. Aucun seuil détecté ne vaut validation automatique. Les pages sans texte exploitable nécessitent une relecture.

## Recette métier de dix dossiers

Préparer dix programmes anonymisés distincts avec le plan de référence et le temps manuel. Dans les deux modes, conserver la même base de temps et inclure la relecture et les corrections dans le temps assisté. Noter aussi les refus. Distinguer simulations et avis métier. Exporter le journal JSON avant de quitter le guide et le réimporter à la reprise. Celui-ci n’enregistre ni les plans, ni les textes des demandes. Le gain sur les esquisses retenues doit toujours être lu avec les refus et le nombre de paires complètes.

## Contrôles reproductibles

Depuis le dossier backend avec les dépendances installées et une copie du backend P16 dans la variable SMK_REFERENCE

```bash
PYTHONPATH=tests:. python -m unittest test_parcel17 test_quality17 test_regulation17
python verify_quality17.py --draw "$SMK_REFERENCE" | gzip > /tmp/smk-ref.jsonl.gz
python verify_quality17.py --draw . | python verify_quality17.py --compare /tmp/smk-ref.jsonl.gz
python -c 'import json, regulation_bench as b; [print(json.dumps(r)) for r in b.observed_housing()]'
```

Les 90 scénarios du banc comprennent 12 refus attendus dans chaque mode. Les 30 références publiques font chacune l’objet d’un contrôle de lecture sur deux pages consécutives dans chaque mode. La lecture complémentaire de toutes les pages doit être détaillée séparément avec les pages non lues et les réserves d’extraction.
