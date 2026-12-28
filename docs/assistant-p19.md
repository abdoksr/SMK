# Assistant plans P19 · Contrôle d’une règle par zone

Dans **Organisation → Projets → Assistant plans**, déplier **Réglementation marocaine**. Les comparaisons sont provisoires. La décision sur les textes retenus et sur le tracé revient à l’architecte.

Depuis la P21, les renvois et contradictions du PDF complet peuvent suspendre la liaison. La démonstration P19 groupée contient trois cas incompatibles. Consulter la [procédure P21](reglementation-p21.md) avant de reprendre les essais.

## Relire le dossier

1. Renseigner la commune, la zone, la tranche, le lot, le type, la référence du plan approuvé et celle de la note de renseignements.
2. Dans **Vérifier le plan et la note du lot**, choisir la fiche correspondant au plan consulté ou **Autre plan documenté**. Relire le numéro, la date d’approbation, le lot et la zone sur les pièces originales. Indiquer les dates de délivrance, de vérification et, si elle figure sur la note, de fin de validité.
3. Vérifier auprès de l’agence le périmètre, la version, les modifications, les renvois et les exceptions avant de confirmer. Les dates et le numéro de lot ne sont pas une preuve d’authenticité. Une incohérence de dates demande une vérification documentaire. SMK ne déduit aucune péremption générique.
4. Ouvrir **Lire un PDF réglementaire**, lire la page et contrôler l’en-tête et la ligne sur l’original. Dans le tableau, seules les cellules correspondant exactement au code de zone du dossier peuvent être liées. Choisir chaque seuil séparément, renseigner l’édition avec son année et recopier la valeur. Vérifier le sens et l’unité avant de lier. Actualiser l’analyse.
5. Examiner la mesure sur chaque variante. Une cellule liée possède son empreinte de fichier, son article, sa page, sa ligne, sa colonne, le titre d’origine et la déclaration de vérification. Un changement du dossier impose de retirer les liens et de relire les dispositions. Une nouvelle demande efface l’étude.

## Sources et limites

Le [répertoire de l’Agence urbaine de Marrakech](https://aum.docurbainonline.com/documents.php) a été consulté le 28 décembre 2026. Six fiches de repérage sont conservées hors ligne. Chaque entrée renvoie à sa propre carte, sans coordonnées du projet.

| Secteur | Acte | Approbation |
|---|---|---|
| [Marrakech Ouest et M’Hamid Sud](https://aum.docurbainonline.com/consultation.php?document=77) | 2.26.155 | 24/03/2026 |
| [Guéliz Est](https://aum.docurbainonline.com/consultation.php?document=65) | 2.24.184 | 03/04/2024 |
| [Ancien quartier industriel](https://aum.docurbainonline.com/consultation.php?document=55) | 2.23.266 | 19/04/2023 |
| [Médina et Méchouar intra-muros](https://aum.docurbainonline.com/consultation.php?document=64) | 2.22.1014 | 05/01/2023 |
| [Sidi Youssef Ben Ali](https://aum.docurbainonline.com/consultation.php?document=52) | 2.21.998 | 17/12/2021 |
| [Méchouar Kasbah extra-muros](https://aum.docurbainonline.com/consultation.php?document=59) | 2.22.1015 | 05/01/2023 |

Le répertoire est indicatif. La commune ne permet pas de déduire la zone. Il n’y a ni actualisation automatique ni détermination de l’opposabilité. Les autres plans reposent sur la saisie contrôlée du studio. Pour actualiser la liste, recouper les actes, dates et périmètres sur les pièces de l’agence, adapter le répertoire et incrémenter la révision documentaire afin de rendre les justificatifs antérieurs inutilisables.

Le lecteur traite une grille avec séparateurs explicites sur une page de texte natif, jusqu’à 40 cellules chiffrées. Hauteur maximale, emprise maximale, surface et petit côté minimaux de la cour demandent des titres et unités explicites. Un scan, des colonnes fusionnées ou perdues, une exception ou un renvoi détecté imposent la lecture manuelle. Une page isolée ne permet pas d’écarter des exceptions ailleurs dans le document. Les clauses simples de P18 conservent leur circuit de relecture. Les seuils de test sont fictifs.

## Reproduire les contrôles

Depuis le backend, avec les dépendances SMK et les données synthétiques du dépôt, lancer ces commandes.

```sh
python verify_zoning19.py
python verify_zoning_flow19.py
python -m unittest discover -s tests -p 'test_regulation*.py'
```

Le premier banc a été figé avant sa confrontation au lecteur. Il injecte du texte et mesure le rattachement exact ou l’abstention sur 60 cas. Pour reproduire P18, copier le vérificateur et sa fixture dans une copie de 5fa7ceb, puis lancer `python verify_zoning19.py P18`. Le second banc utilise de vrais octets PDF synthétiques et contrôle la chaîne jusqu’au droit de tracer dans les deux modes de recherche.

La [procédure de retour Archicad](archicad-recette.md) distingue l’essai de fichiers et le passage par le poste de l’architecte. Les preuves restent locales.
