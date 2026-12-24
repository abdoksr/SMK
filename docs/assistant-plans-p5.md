# Assistant plans · Zone d’usage du WC séparé

## Ce que vérifie le moteur

Sur les nouvelles esquisses d’appartement de plain-pied à WC séparé, le carré de 800 × 800 mm est centré sur la face avant de la cuvette de 390 × 655 mm. Il reste dans la pièce, sans empiètement d’équipement ni de débattement. Son centre doit être accessible depuis l’entrée avec le passage de 800 mm. Le contrôle utilise les polygones en millimètres. Il ne déplace jamais le carré pour faire passer une porte.

La vérification est bloquante dès la recherche des variantes et reste active sur les révisions des nouvelles études. La clé de modèle `wc_clearance_mm` distingue ces études des plans anciens. Une ancienne esquisse conserve son dessin et ses avertissements à la réouverture. Pour obtenir un nouveau calcul, relancer la faisabilité. Les sanitaires intégrés dans une salle de bain et les autres familles de plans conservent leurs contrôles existants.

## Choix géométriques

Le moteur conserve une porte libre de conflit lorsque c’est possible. Pour remplacer un battant intérieur qui empiète sur l’usage, il essaie deux systèmes pliants guidés avec 50 mm de marge entre le mouvement et le carré.

| Par côté | Pliante courante | Pliante compacte |
|---|---:|---:|
| Panneaux | 2 × 16 mm | 4 × 8 mm |
| Profil et jeux | 12 + 6 mm | 12 + 6 mm |
| Empilement total | 50 mm | 50 mm |
| Passage net pour 900 mm de réservation | 800 mm | 800 mm |

Le moteur contrôle toute la course. Sur une baie de 900 mm, les huit panneaux de la version compacte mesurent chacun 109,5 mm de largeur théorique. La course majorée vaut 128 mm, épaisseur et jeu inclus. Dans une cloison de 100 mm, le rail utilise 90 mm du tableau, à 10 mm du dégagement. La projection dans la pièce vaut donc 38 mm. Aucune partie du mouvement ne déborde dans la circulation.

Le T2 initial avait une profondeur de WC de 1 500 mm. Même avec la pliante compacte, il ne resterait que 7 mm de marge. Le solveur réserve donc 655 + 800 + 50 + 38 = 1 543 mm, arrondis vers le haut au pas de 5 mm. Il recalcule la largeur et les pièces adjacentes sous les contraintes d’origine. À 1 545 mm, la marge est de 52 mm. La profondeur résulte des dimensions de porte et de cloison de chaque projet.

Ces hypothèses d’esquisse restent à confirmer par l’architecte et le fabricant, notamment pour le rail, les charnières, les jeux et le passage effectif. Elles ne valent ni vérification réglementaire ni prescription de quincaillerie.

## Comparaison avec la référence 5ce7085

| Mesure | Standard avant | Standard après | Équilibré avant | Équilibré après |
|---|---:|---:|---:|---:|
| Banc original, inchangé | 15/16 | 15/16 | 15/16 | 15/16 |
| Variantes avec zone WC libre | 21/36 | 36/36 | 24/36 | 36/36 |
| Séries de trois variantes sans empiètement | 5/12 | 12/12 | 8/12 | 12/12 |

Sur les 13 demandes de plan de chaque mode, 12 donnent chacune trois variantes. Le T3 de 13 × 8 m à deux salles d’eau reste bloqué par le [bilan de surface](assistant-plans-p4.md). Il compte comme échec dans les deux modes et ne fournit aucune géométrie à mesurer. Les trois refus attendus restent corrects. Les variantes en miroir sont contrôlées individuellement.

## Reproduire les mesures hors ligne

Depuis la racine, avec les dépendances du serveur installées, lancer ces commandes séparément.

```sh
python test_puissance_smk.py
PYTHONPATH=.:backend:backend/tests python scripts/verify_wc.py
(cd backend && PYTHONPATH=tests python -m unittest test_wc_clearance test_wc_gate)
```

Le deuxième contrôle réutilise les demandes du banc. Il signale séparément les séries incomplètes et termine avec le code 1 tant qu’une série manque, même si les 72 zones mesurées sont libres. Les tests couvrent aussi les inversions, les changements d’orientation, l’obstacle de 1 mm, le battant antérieur, le passage de 799 mm, le débattement tronqué et les exports DXF et IFC. Aucune ouverture dans un logiciel de CAO tiers n’est supposée.

La sonde de préproduction mesure les trois variantes des T2 et T3 de référence dans chacun des deux modes, via les routes de faisabilité, d’aperçu et d’export. Elle n’enregistre pas d’étude.
