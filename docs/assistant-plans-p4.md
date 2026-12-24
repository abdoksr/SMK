# Assistant plans · Bilan de surface avant recherche

Le contrôle porte sur les appartements distribués en deux bandes. Dans cette famille, le séjour reçoit le solde de surface, y compris ses renfoncements. Chaque millimètre carré intérieur est attribué à une pièce, une cloison ou un seuil. Le moteur ne peut laisser un vide, doubler une cloison ou inventer un local pour absorber un excédent.

## T3 avec deux salles d’eau

Sur une enveloppe de 13 × 8 m avec des murs de 25 cm, la surface intérieure vaut 12,50 × 7,50 = 93,75 m². Les neuf pièces demandent 85 m². Même si chacune atteint sa limite haute de +5 %, elles occupent au plus 89,25 m². Les cloisons de 10 cm et les seuils devraient donc occuper **au moins 4,50 m²**.

| Élément | Cible en m² | Largeur et profondeur minimales en mm | Plafond de cloisonnement en m² |
|---|---:|---:|---:|
| Chambre 1 | 13 | 2 550 × 2 850 | 0,8002 |
| Chambre 2 | 12 | 2 550 × 2 850 | 0,7591 |
| Salle de bain | 6 | 1 480 × 1 650 | 0,5836 |
| Salle d’eau | 4 | 1 480 × 1 650 | 0,4417 |
| WC, retour compris | 2 | 975 × 1 500 | 0,4500 |
| Cuisine si fermée | 10 | 1 800 × 1 450 | 0,8791 |

L’entrée, le dégagement et le séjour sont des zones sans cloison supplémentaire dans ce modèle. Les seuils sont déjà inclus dans les bandes de cloison. La somme des plafonds atteint **3,0346 m²** avec cuisine ouverte et **3,9137 m²** avec cuisine fermée. Il resterait respectivement au moins **1,4654 m²** ou **0,5863 m²** sans affectation. Autoriser une traversée du séjour ne change pas ce bilan. Une autre distribution architecturale pourrait avoir une emprise différente.

## Calcul et domaine de validité

Pour une pièce de dimensions intérieures x et y et des cloisons d’épaisseur t, le solveur déduit au plus `t(kx + ly + klt)`. En général k et l valent 1. Pour le WC, on majore le retour en prenant k = 2. Si l’entrée latérale permet un WC entouré sur quatre côtés, l vaut aussi 2. Les minima sont ceux de la recherche pour la largeur libre de porte demandée. La famille historique de salles de bain bénéficie de sa propre largeur minimale.

Avec une surface autorisée au plus égale à A et les minima w et h, on a `w ≤ x ≤ A/h` et `y ≤ A/x`. La fonction `kx + lA/x` est convexe sur cet intervalle positif. Son maximum se trouve à une extrémité. Les longueurs sont entières en mm, donc la partie entière de cette borne reste une borne supérieure. Additionner les maxima indépendants surestime ou égale l’emprise réellement atteignable. Le moteur émet `PARTITION_EXCESS` seulement si le besoin dépasse strictement le plafond. Une égalité ou un calcul non applicable laisse la recherche se poursuivre.

La preuve précède CP-SAT et ne dépend ni de sa durée ni du classement. Si une famille de plans est ajoutée, il faut la couvrir par une borne démontrée ou la laisser explorer ses possibilités avant de refuser. Près de la limite haute, le petit modèle adaptatif de largeurs est résolu sans simplification préalable pour éviter le coût des égalités presque saturées. Les contraintes et les contrôles géométriques sont conservés.

## Deux études séparées, soumises à validation

Le formulaire propose des estimations dérivées de la longueur nominale des cloisons. Un clic change un seul champ. Il faut relancer la vérification, choisir une variante et la confirmer avant dessin. Les pistes restent à vérifier pour tout autre programme.

| Étude | Enveloppe | Cloisons | Standard | Équilibré |
|---|---|---|---:|---:|
| Initiale | 13 × 8 m | 10 cm | refus motivé | refus motivé |
| Épaisseur seule | 13 × 8 m | 16 cm | 3 | 3 |
| Profondeur seule | 13 × 7,80 m | 10 cm | 3 | 3 |

Les deux essais conservent les neuf cibles, les murs extérieurs et la liaison directe entre l’entrée et le dégagement. Le classement équilibré peut conserver une paire en miroir. Les épaisseurs et la modification de l’enveloppe demandent une décision du studio. Aucune option ne remplace le cas initial dans le banc.

## Reproduction

Depuis la racine, lancer `python test_puissance_smk.py` avec les dépendances du backend. Sur le banc inchangé, la révision 5e1d912 et cette révision obtiennent 15/16 dans les deux modes. Le seul échec reste le T3 initial. Le diagnostic précédent demandait à tort d’autoriser la traversée du séjour.

Depuis backend, lancer `PYTHONPATH=tests python -m unittest test_partition_bounds test_area_budget`. Les tests contrôlent notamment l’égalité à la limite, les familles exclues, les deux modes, les surfaces par polygone, la couverture exacte du sol, les équipements, les accès et l’invalidation d’une confirmation après changement de dimensions. Le contrôle de préproduction vérifie séparément les réponses API des deux modes sur un projet fictif, sans enregistrer d’étude.
