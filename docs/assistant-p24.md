# P24 · Maison à cour et escalier en L

## Relire la hauteur avant de dessiner

Dans Organisation, vérifier la ligne du lot et le repère de hauteur dans les pièces approuvées. Saisir la surélévation, la dalle, les finitions et la hauteur libre recherchée en millimètres. Une hypothèse de calcul ne valide aucune prescription locale.

Le moteur calcule chaque hauteur libre en déduisant de la hauteur d’étage la plus grande épaisseur rencontrée (dalle ou profondeur de poutre, mesurée depuis la même face supérieure), puis les finitions. Il contrôle séparément l’escalier et la hauteur totale avec toiture. Un objectif manquant laisse la hauteur habitable à examiner. Un déficit bloque la proposition et indique la pièce et les millimètres manquants. Une absence de données sur les poutres ou les finitions nécessite une vérification sur le projet réel.

## Comparer les options

Pour les configurations compatibles, l’accès à la cour peut être déplacé sur le retour du palier. Comparer le trajet plus long et la surface libérée dans les pièces de jour. Le placard peut être inclus dans le palier. Sa surface ne doit pas être comptée une deuxième fois. Le contrôle du trapèze utilise le contour réel, y compris son côté oblique. Une cote de cour positionnée hors du terrain ne constitue pas une référence valide.

Les options se comparent sur les accès des invités, la protection de l’entrée, les pièces donnant sur une baie, le potentiel de ventilation entre façades et le recouvrement en plan des pièces humides. Une liaison par une porte suppose celle-ci ouverte. Aucune simulation photométrique, aéraulique ou de réseaux ne résulte de ces indicateurs.

## Contrôler les dessins

La façade sur rue et la coupe longitudinale passent par les mêmes solides que la maquette IFC. Avec une étude en L compatible, le dossier ZIP ajoute une planche A3 et un DXF en millimètres à la coupe de l’escalier et aux deux vues par niveau. Pour les appels API, sélectionner le style presentation et activer building_views. Le contrôle de retour des plans de niveau ne certifie ni le modèle dans Archicad ni la reprise de la façade après modification. Vérifier sur le poste de dessin les calques, les unités, les niveaux, les baies et la trémie.

## Reproduire les essais hors ligne

Depuis le dossier backend, dépendances installées et sans identifiants réels, exécuter les commandes suivantes.

```sh
PYTHONPATH=.:tests python -m unittest test_clearance24 test_household24 test_compact_l24 test_building_views24 test_parcel24
OMP_THREAD_LIMIT=1 OPENBLAS_NUM_THREADS=1 python -B verify_studio24.py
```

Le deuxième contrôle part d’un PDF synthétique. Il vérifie les trois options de chaque mode, les deux styles d’aperçu, le dossier de l’option A, la relecture des quatre plans et un refus à un millimètre près. Ce contrôle est distinct des scénarios historiques de logement. Aucun fichier de client ne fait partie de ces essais.
