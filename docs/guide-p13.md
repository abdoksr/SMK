# P13 · Maison marocaine avec cour

Dans Organisation, ouvrir un projet, puis Assistant plans. Sur une nouvelle demande, le bouton **Maison marocaine R+2** remplit un exemple éditable. On peut aussi saisir directement une phrase.

> Maison familiale marocaine R+2 sur terrain 8 × 10 m, façade sur rue de 8 m, cour 3 × 4 m au fond à gauche, trois chambres, salon marocain et séjour familial, cuisine fermée avec accès direct à la cour, entrée préservant l’intimité.

Le guide demande les préférences manquantes, en français ou en anglais. Le profil est déclenché par la demande, jamais par l’identité du client. Les pièces et surfaces de cet exemple restent provisoires. Avec un document de lotissement, confirmer la ligne du lot et relire le plan d’impact avant de poursuivre.

## Lire la proposition

- Le salon marocain comprend deux banquettes perpendiculaires. La longueur affichée est mesurée sur le dessin, sans double comptage du coin. Un séjour familial séparé mobilise une pièce à l’étage.
- La cuisine peut être ouverte, semi-ouverte ou fermée. L’option sur cour exige une cuisine fermée et une porte dédiée au niveau de départ de la cour, en plus de l’accès depuis le palier.
- Le contrôle d’intimité porte sur la vue directe depuis le seuil sur rue. Il reste à examiner les vues obliques et les parcelles voisines.
- Avec une orientation cardinale déclarée, par exemple « façade sur rue orientée à l’ouest », les pièces ayant une fenêtre sur rue sont relevées sur chaque plan. L’orientation est indiquée sur les feuilles. L’ensoleillement, la surchauffe et le renouvellement d’air restent à étudier.
- Le modèle traite un logement familial, éventuellement au-dessus d’un commerce à entrée distincte. Un garage et des logements autonomes par étage nécessitent une autre étude. Quatre chambres avec salon marocain et séjour familial séparé dépassent la capacité de la distribution actuelle. Ces refus ne démontrent aucune impossibilité générale.
- La zone **Affiner la demande** accepte notamment « Je veux deux chambres et une cour de 3 × 4 m au fond à droite. » ou « Cuisine semi-ouverte ». La demande modifiée invalide l’accord précédent. Si une question reste en attente, l’interface la remet en évidence.
- Les contrôles géométriques ne valent pas visa réglementaire. Khaoula doit valider les cotes, les documents du lot, la sécurité, les vues, la ventilation et le parti architectural avant toute utilisation professionnelle.

## Vérification reproductible

Le même script et les mêmes demandes synthétiques s’exécutent sur les deux versions. Depuis la racine de la P13 avec les dépendances du serveur installées et un dossier de travail P12 voisin au commit `244bd5ef5645d06ff2c7f141b3fef054d8fc76d1`, choisir des sorties encore inexistantes.

```sh
python backend/verify_p13.py --backend ../p12/backend --output p12-ma.csv
python backend/verify_p13.py --backend backend --output p13-ma.csv
python scripts/verify_p10.py general.csv
```

| Banc local | P12 standard | P13 standard | P12 équilibré | P13 équilibré |
|---|---:|---:|---:|---:|
| Demandes avec géométrie attendue | 1/9 | 9/9 | 1/9 | 9/9 |
| Refus motivés attendus | 0/3 | 3/3 | 0/3 | 3/3 |
| Ensemble ciblé | 1/12 | 12/12 | 1/12 | 12/12 |
| Général historique | 59/60 | 59/60 | 59/60 | 59/60 |

Chaque demande de tracé réussie nécessite trois variantes de géométries distinctes sur quatre niveaux. Le banc contrôle les polygones, les ouvertures et les objets. Il ne prouve pas que les trois circulations diffèrent. Le cas général A4 reste en échec sur le dégagement du WC. Les résultats concernent ce corpus uniquement.

Pour une vérification ponctuelle sur le serveur de préproduction, la sélection existante exige la révision exacte, le nom d’hôte et les deux bases de préproduction. La suite `residential` utilise uniquement le service en mémoire. Elle vérifie aussi la révision, la nouvelle confirmation, les quatre aperçus SVG et les exports du rez-de-chaussée en PDF A3 et DXF millimétrique. Elle ne crée ni compte ni projet et n’expose aucune route. Les journaux portent le préfixe `SMK-P13`.
