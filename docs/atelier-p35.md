# SMK • Atelier résidentiel P27 à P35

Dans **Organisation → Projets → Assistant plans → Plusieurs niveaux**, ouvrir le programme R+2. Comparer les trois modes, sélectionner Équilibré et contrôler les hypothèses avant de valider la génération. Une esquisse enregistrée reste dans l’historique.

| Étape | Action vérifiable |
|---|---|
| P27 | Lire les repères des pièces sur le plan meublé, les retrouver dans la liste des surfaces puis consulter le plan coté. |
| P28 | Comparer les surfaces, la largeur du palier et les portes opposées entre Standard, Équilibré et Compact. |
| P29 | Renseigner une règle locale avec sa référence et confirmer son interprétation avant de lire l’écart. |
| P30 | Déplacer une cloison ou une ouverture par glissement ou saisie en mm. Contrôler la proposition avant de la valider. |
| P31 | Déplacer les plans de coupe et imprimer les quatre façades et les deux coupes. |
| P32 | Isoler un étage en 3D, tourner la maquette, l’ouvrir ou écarter les niveaux puis enregistrer le cadrage en PNG. |
| P33 | Télécharger le ZIP de la révision. Contrôler le retour des DXF techniques de tous les niveaux. |
| P34 | Renseigner la liste de pièces du dossier, sauvegarder la fiche en JSON et imprimer la synthèse. |
| P35 | Relever le temps de préparation et de reprise, le nombre de corrections et l’avis du cabinet. Comparer les fiches locales de projets distincts. |

## Reproduire les essais

Avec les dépendances du projet installées, exécuter dans le dossier backend les commandes suivantes.

```sh
python -B verify_levels35.py > result.json
PYTHONPATH=tests:. python -m unittest test_atelier35 test_level_edits30
```

Dans le dossier frontend, lancer les tests puis vérifier la compilation.

```sh
CI=true npm test -- --watchAll=false --runInBand
npm run build
```

Le banc local du 31 décembre 2026 contient 12 programmes simulés R+1 et R+2, soit 29 niveaux par mode, et 6 entrées invalides. Les 3 modes traitent les 12 programmes et refusent les 6 entrées invalides. Le contrôle Équilibré porte aussi sur 58 pages A3 et 12 exports IFC. Les essais de navigation isolés couvrent un écran de 1 440 px et des largeurs mobiles émulées de 390 et 320 px.

| Moyenne par maison | Standard | Équilibré | Compact |
|---|---:|---:|---:|
| Pièces hors dégagements (m²) | 169,91 | 171,77 | 175,29 |
| Dégagements (m²) | 33,22 | 31,34 | 27,43 |
| Largeur cumulée des projections de portes opposées (mm) | 539 | 49 | 540 |
| Moyenne des écarts maximaux aux surfaces demandées | 0,62 % | 1,90 % | 3,86 % |

Sur la maison de 10,60 × 8,80 m, Équilibré redistribue 2,13 m² vers les pièces par rapport au mode Standard. Le palier passe de 1 100 à 1 030 mm. L’écart maximal aux surfaces passe de 0,31 % à 1,79 %. L’architecte reste décisionnaire pour ce compromis. L’indicateur de portes mesure le recouvrement des projections le long du dégagement. Il ne simule ni les regards ni toutes les conditions de circulation.

## Essai en cabinet

Conserver le ZIP source. Ouvrir les DXF techniques dans le logiciel cible, contrôler unités, calques, géométrie, textes et cotations, puis réexporter chaque niveau. Vérifier séparément la maquette IFC dans un logiciel BIM. Le contrôle interne de certains calques DXF ne garantit pas la fidélité de la reprise native.

Sur les mêmes livrables et le même programme, chronométrer la méthode habituelle puis la préparation avec SMK et toutes les reprises. Inscrire les durées en minutes. Conserver une fiche par projet. Le bilan écarte les démonstrations et refuse les doublons. Les durées et l’avis de l’architecte sont déclaratifs. Aucun gain de temps en cabinet n’est établi par les simulations.

Les vues sont des esquisses. Les règles et pièces sont à vérifier pour la parcelle auprès des autorités compétentes. La fiche ne dépose aucun dossier. Les études de structure et les plans d’exécution restent hors de ce périmètre.

Voir [les corrections par niveau](level-edits.md), [les vues](level-views.md) et [la revue des pièces](permit-review.md).
