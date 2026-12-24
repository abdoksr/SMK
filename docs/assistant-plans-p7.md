# Assistant plans P7 — Trois circulations à comparer

Dans Organisation, ouvrir le projet et son Assistant plans. Lire les accès
directs de chaque variante avant de confirmer le dessin. Par exemple, un
bureau accessible depuis l’entrée permet de recevoir sans passer par le
dégagement des chambres. Une salle de bain sur l’entrée soulève une question
d’intimité à examiner avec Khaoula.

## Ce qui change

- Le solveur conserve les surfaces, les orientations, les fenêtres, le
  chemin privé vers les chambres et la confirmation d’une éventuelle
  exception. La comparaison écarte les simples effets miroir.
- Quand une paroi commune le permet, une pièce d’eau ou un bureau peut
  donner sur l’entrée ou sur le dégagement. La porte, son débattement, les
  retours de cloison, le mobilier et les cotes sont dessinés ensemble.
- Une cuisine fermée peut donner sur l’entrée, le séjour ou les deux.
  Si le programme laisse la cuisine libre et que la première recherche manque
  de diversité, une disposition fermée peut compléter les choix ouverts.
  La préférence explicite du demandeur prime.
- La sélection compare les accès par usage des pièces. Une porte déplacée,
  une baie remplacée par une porte et une permutation des numéros de chambre
  ne créent aucune diversité à elles seules. À diversité égale, une chambre
  moins étroite donne davantage de latitude pour les modifications.
- Une liaison directe de 800 mm est vérifiée dans les deux pièces et le
  seuil, mobilier déduit, sans détour par une troisième pièce. L’audit des
  trajets depuis l’extérieur reste distinct. La géométrie des accès ne mesure
  ni l’intimité ni la qualité architecturale du projet.
- Les mêmes accès sont signalés s’ils se répètent. La recherche est bornée.
  Trois solutions distinctes ne sont pas garanties pour toutes les demandes.

## Mesures reproductibles

Depuis la racine, avec les dépendances du backend et sans compte utilisateur,
exécuter les commandes suivantes.

```sh
python test_puissance_smk.py
python scripts/verify_diversity.py
python scripts/verify_circulation.py
```

Les deux dernières commandes peuvent aussi recevoir le chemin des JSON
bruts de chaque version. Le contrôle indépendant compare les passages entre
pièces nommées puis les mêmes paires sans distinguer porte et ouverture.
Il renvoie 1 dès qu’un trio attendu manque ou répète une liaison à l’identique
sur tout le plan. La mesure de diversité porte uniquement sur les trios
complets. Conserver le dénominateur de 16 pour le banc général.

| Indicateur | Standard P6 → P7 | Équilibré P6 → P7 |
|---|---|---|
| Banc initial, dont trois refus attendus | 15/16 → 15/16 | 15/16 → 15/16 |
| Trois réseaux distincts, type de passage ignoré | 2/12 → 12/12 | 1/12 → 12/12 |
| Changement hors des seules liaisons de la zone jour | 0/12 → 8/12 | 0/12 → 8/12 |
| Paires conservant au moins 10 % de répartition différente, miroirs déduits | 36/36 → 36/36 | 36/36 → 36/36 |

Référence P6 `7b4daf5`. Dans les quatre autres trios, les parcours changent
autour de l’entrée, du séjour et de la cuisine. Le T3 de 13 × 8 m avec deux
pièces d’eau reste en échec. Il faut affecter au moins 4,50 m² aux séparations
et seuils. La famille de plans à deux bandes en absorbe au plus 3,9137 m²,
même avec une cuisine fermée. Cette limite concerne ce modèle de calcul.

## Recette de préproduction

Le diagnostic dédié nécessite le service et les bases de préproduction
autorisés, avec `SMK_PREVIEW_PROBE` égal au SHA exact de la révision et
`SMK_PREVIEW_SUITE=circulation`. Il vérifie les trois aperçus d’un T2
et d’un T3 via l’API dans les deux modes, contrôle un DXF par trio puis
relance directement le moteur sur les 16 entrées synthétiques dans chaque
mode. Le test de concordance rapproche le fichier de recette du banc
original. Les messages `SMK217` séparent les trios, refus et absences.
L’historique du projet doit rester identique. Après contrôle, désactiver
la sonde avec `SMK_PREVIEW_PROBE=disabled` et remettre `SMK_PREVIEW_SUITE=full`.
Aucune migration et aucune retouche des plans sauvegardés.
