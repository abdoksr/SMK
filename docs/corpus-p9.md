# Essais complémentaires de logements P9

Ce corpus complète le banc historique de 16 cas. Il est synthétique, sans géolocalisation ni donnée de client. Les lots étroits, les limites mitoyennes, la réception familiale et la cour intérieure sont des situations de projet possibles au Maroc. Leurs cotes sont des hypothèses de dessin. Elles n’établissent aucune conformité réglementaire.

## Périmètre figé

Les textes, surfaces et attentes figurent dans `scripts/housing_samples.py`. Son empreinte SHA-256, enregistrée avant les essais, est `05bae516898558ea44200ba335882917329c9c288d9864f16ca5f3345bb9b069`. Chaque ligne du CSV porte aussi l’empreinte de la demande fournie au moteur. Les programmes restent les mêmes pour les deux versions et les deux modes.

| Cas | Question vérifiée |
| --- | --- |
| MA01 à MA03 | Un T2 étroit, quatre convives et une demande en français courant peuvent-ils être dessinés sans contourner l’accès privé ? |
| MA04 et MA05 | Les portes et les fenêtres évitent-elles les façades explicitement interdites, y compris avec une entrée latérale ? |
| MA06 | La cuisine reste-t-elle fermée avec six places dans le séjour ? |
| MA07 à MA09 | Une seconde pièce d’eau reste-t-elle desservie et équipée si on change l’exposition, la largeur ou les surfaces ? |
| MA10 et MA11 | Un T4 permet-il de recevoir six personnes ou d’entrer par l’ouest selon la demande ? |
| MA12 | La cour centrale est-elle accessible et comptée dehors, avec cuisine ouverte et pièces meublées ? |
| MA13 à MA16 | Le refus porte-t-il sur la capacité, une contradiction, une structure existante ou un programme incomplet, selon le cas ? |

Les programmes étaient nouveaux lors de la première mesure P8. Les résultats ont ensuite aidé à corriger l’interprétation des murs mitoyens et de la villa à patio, ainsi que l’équipement de la villa. Il faut désormais considérer ces textes comme des essais de régression. Une évaluation à l’aveugle exigera une autre sélection tenue à l’écart.

## Mesure

Le moteur reçoit le texte et les seules pièces et cotes qu’il en extrait. Aucun nombre de référence ne remplace une donnée mal lue. La durée couvre la lecture et la génération, avec les éventuels essais de redimensionnement du moteur. Elle exclut les contrôles indépendants et les exports effectués ensuite.

- Les 12 demandes de dessin réussissent si au moins un plan est produit et si **toutes** les variantes retournées passent les contrôles. Le banc vérifie le programme et les épaisseurs, les surfaces, l’emprise des murs, les accès et les orientations. Il reprend aussi les contrôles géométriques et DXF de `test_puissance_smk.py`, le contrôle des cheminements privés et les vérifications propres aux demandes. Un refus prudent reste un échec de couverture.
- Les 4 refus attendus exigent une erreur critique du type annoncé, un message et une suggestion sans plan, variante ou jeton d’accord. Une exception ne rapporte aucun point.
- Le champ `trio_distinct` est plus exigeant que la réussite du programme. Il exige trois variantes contrôlées, trois répartitions distinctes même après réflexion et trois graphes d’accès distincts, y compris en ignorant le type des portes. Une villa peut offrir trois géométries et une seule organisation des accès.
- Le script ne modifie pas le banc historique. Pour son propre score, il vérifie la tolérance inclusive de 5 % par le double de l’aire des polygones en millimètres entiers. La condition exacte est `20 × |aire − cible| ≤ cible`. Seules les alertes dont la comparaison exacte démontre un arrondi sont isolées dans `arrondi_historique`. Un dépassement réel entraîne un échec.

### Référence P8

Le commit `5fabc61996623a9ca0e68fb86db5d9c81b9df939` obtient **10/16 dans chaque mode** en comparaison exacte. Six programmes sont dessinés et quatre refus sont justifiés. Cinq programmes présentent trois géométries et trois graphes distincts par mode.

La première mesure avec le calcul flottant historique donnait 10/16 en mode standard et 9/16 en mode équilibré. Dans la deuxième variante équilibrée de MA10, le dégagement mesure 8 400 000 mm² pour 8 000 000 mm² visés. Le calcul en mètres carrés produit `0.050000000000000044`. Le contrôle entier confirme exactement +5 %. La série entière a été relancée avec le même contrôle entier sur la référence, sans changement de seuil.

## Reproduction hors ligne

Employer le même interpréteur et les dépendances du backend. Lancer le script de P9 depuis la racine de chaque version. La sortie doit être un fichier inexistant. Le code de sortie vaut 1 dès qu’un cas échoue. Le CSV comporte 32 lignes de données. Les tests du banc se lancent depuis P9.

```sh
cd /chemin/smk-p9
python -m unittest scripts.test_verify_housing
python scripts/verify_housing.py ../corpus-p9.csv
cd /chemin/smk-p8
python /chemin/smk-p9/scripts/verify_housing.py ../corpus-p8.csv
```

## Limites d’interprétation

Le moteur contrôle une façade rectangulaire explicitement demandée sans ouverture, par exemple « Façades est et ouest mitoyennes sans ouverture ». La seule mention de mitoyenneté, un côté inconnu ou une exception ambiguë nécessitent une clarification. Les formes en retrait demandent une vérification de limite. Une ouverture sur une cour intérieure reste distincte d’une baie donnant sur la limite extérieure.

Pour les villas à patio, l’équipement du séjour comporte quatre places par défaut, ou six sur demande explicite. Le moteur vérifie le réfrigérateur, les dégagements autour de la table, les cheminements et le carré d’usage des WC. Le style, la ventilation, l’intimité et l’implantation sur le terrain restent à vérifier avec Khaoula.
