# P6 · Comparer les variantes

La comparaison porte sur les esquisses de plain-pied générées pour une même demande. Elle ne modifie ni la demande, ni les études déjà enregistrées. Le mode standard ordonne les résultats retenus selon la fidélité aux surfaces et le mode équilibré selon la note multicritère. Les avertissements restent prioritaires. Avant le dessin, le panneau existant « Hypothèses et limites » indique en français ou en anglais la variante la plus proche et l’écart avec elle.

## Deux mesures distinctes

1. Pour identifier les doublons, comparer **tous les contours de pièces** sous les quatre orientations du même rectangle (identité, deux réflexions et demi-tour). Normaliser les sommets et l’ordre des polygones, conserver les usages. Les noms, les numéros de chambres, le mobilier et les cotes ne différencient pas deux distributions. La réflexion s’applique toujours au logement entier.
2. Pour repérer les solutions proches, mesurer les surfaces communes de même usage après chaque transformation. Diviser la plus grande somme commune par la plus grande des deux surfaces utiles, puis soustraire ce rapport de 1. Les chambres sont regroupées pour ce calcul, le patio extérieur est exclu. Les cloisons déplacées peuvent contribuer à l’écart. Les trois paires d’un trio sont comparées.

Le seuil de **10 %** sert au classement et à la mention « Distribution proche ». C’est une convention de comparaison. Une différence de 10 % peut correspondre à une cuisine déplacée sans changement du réseau de portes. Elle ne mesure ni le confort, ni la qualité architecturale. L’orientation réellement demandée et les contrôles géométriques restent obligatoires.

## Recherche et limites

Pour les appartements, examiner en premier les répartitions issues du solveur, puis réordonner des pièces entières sur la façade de pleine profondeur et explorer deux emplacements de cuisine ouverte sur quatre ou cinq modules de 60 cm lorsque le retour est disponible. Conserver la position de l’entrée et du dégagement. La géométrie dérivée est reconstruite avant les contrôles, y compris les fenêtres et les plans de travail. Les solutions avec passage par le séjour nécessitent toujours un accord séparé.

La présélection compare au plus cinq solutions de départ, ou dix si les cinq premières reprennent une seule distribution avec plusieurs pièces dans la bande nord du repère de calcul. Au plus une permutation par solution et deux cuisines supplémentaires sont explorées. La limite de cinq tentatives complètes avec mobilier et contrôles reste en vigueur. Aucune chambre ni aucun équipement exigé n’est retiré pour augmenter la diversité.

Les studios conservent leur format historique de deux propositions en mode standard et jusqu’à trois en mode équilibré. Les objectifs portent sur la forme de la salle d’eau et les dimensions de la cuisine. Une enveloppe restrictive peut donner moins de trois solutions uniques. Les études à plusieurs niveaux et les commandes de modification d’un plan existant sont hors de cette mesure.

## Contrôle reproductible

Depuis la racine avec les dépendances du backend installées, lancer séparément les deux commandes.

```sh
python test_puissance_smk.py
python scripts/verify_diversity.py
```

Le second script recalcule les intersections en fusionnant les polygones par usage, sans appeler le classement de l’application. Il accepte aussi un répertoire de sorties JSON brutes. Pour reproduire la référence, exécuter le même script dans une copie de la révision `8bbd5bf` à laquelle seul le fichier de mesure est ajouté. Le banc principal reste inchangé.

| Mesure | P5 standard | P6 standard | P5 équilibré | P6 équilibré |
|---|---:|---:|---:|---:|
| Banc principal | 15/16 | 15/16 | 15/16 | 15/16 |
| Trios sans doublon par réflexion | 12/12 | 12/12 | 1/12 | 12/12 |
| Trios avec trois écarts ≥ 10 % | 4/12 | 12/12 | 0/12 | 12/12 |
| Paires avec écart ≥ 10 % | 22/36 | 36/36 | 18/36 | 36/36 |

Chaque mode inclut douze programmes ayant produit trois variantes, trois refus attendus et un échec. Le T3 à deux salles d’eau de 13 × 8 m reste signalé à part, avec le bilan de surface P4. Le script de diversité renvoie donc 1 pour la série manquante même si tous les trios disponibles sont distincts. Il ne transforme jamais ce refus en réussite.

La sonde de préproduction vérifie sur les réponses de l’API les trois contours distincts et l’écart minimal du T2 et du T3 pour chaque mode. Elle vérifie aussi les circulations et le carré d’usage devant les WC. Elle ne journalise aucun plan. Le test historique de déplacement de cloison crée désormais explicitement le reflet de sa première esquisse et vérifie toujours le déplacement de 15 mm vers l’ouest. Il ne présume plus que la deuxième option est le reflet de la première.
