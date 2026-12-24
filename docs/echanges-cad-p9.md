# SMK P9 · Échanges DXF et IFC

L’essai porte sur des esquisses synthétiques d’appartements de plain-pied. Chaque dossier associe les fichiers d’une même variante. Les fichiers servent à la pré-étude. Khaoula conserve la validation architecturale finale.

## Trois niveaux de preuve

| Essai | Résultat observable | Limite |
| --- | --- | --- |
| Relecture locale | Les coupes IFC correspondent aux contours DXF et au modèle source. | Aucun logiciel métier n’est ouvert. |
| Réécriture locale | Les deux lecteurs réenregistrent chacun leur modèle en mémoire. Les mêmes contrôles sont répétés sur cette deuxième lecture. | ezdxf et IfcOpenShell ne reproduisent pas les traducteurs des logiciels métiers. |
| Import et retour sur poste | L’opérateur relève le logiciel, sa version, les mesures, les écarts et les fichiers réexportés dans un projet vide. | Sans cet essai réel, la compatibilité native reste à confirmer. |

## Reproduire la campagne sans réseau

Utiliser l’environnement de test du backend et IfcOpenShell. Les versions de recette sont ezdxf 1.4.5 et IfcOpenShell 0.8.3.post2. Cette dernière dépendance est réservée au poste de test. Il n’y a ni migration de base, ni identifiant à saisir, ni modification des services déployés.

À la racine du dépôt, choisir un dossier de sortie qui n’existe pas encore.

```sh
python -m unittest -v scripts.test_verify_cad_p9
python scripts/verify_cad_p9.py run recette-cad
python scripts/verify_cad_p9.py run recette-t3 --case 11 --express
```

La première commande exécute les tests de régression. La seconde reprend les treize demandes de dessin de `test_puissance_smk.py` dans les deux modes, avec trois variantes attendues par demande. Les trois refus attendus du banc principal restent hors du décompte des exports. La troisième commande isole le T3 à deux salles d’eau et ajoute le contrôle IFC approfondi de `scripts/check_ifc.py`, incluant les règles EXPRESS. Le contrôle approfondi est optionnel et doit être signalé séparément.

Pour contrôler des sorties brutes synthétiques déjà générées par le banc, ajouter `--plans dossier-des-plans`. Cette option exige les fichiers JSON complets du moteur, avec les noms du banc de diversité. Les fichiers manquants ne sont jamais régénérés. Un plan manquant ou une incohérence entraîne un code de sortie non nul. `--mode standard` ou `--mode balanced` limite la campagne à un mode.

Le fichier `cad.csv` donne les mesures et l’état de chaque paire. Une ligne `MISSING` signale l’absence d’une variante source. Une ligne `FAILED` précise la première anomalie bloquante rencontrée. N’utiliser que les fichiers des lignes `OK` pour la recette sur poste. Les noms suivent la forme `11s1` pour le cas 11, mode standard, variante 1 et `11b1` pour son correspondant en mode équilibré. Chaque racine de nom identifie quatre fichiers associés.

- Le DXF contient les contours et les cotes.
- L’IFC4 contient les espaces et les éléments de construction schématiques.
- Le PDF donne la référence visuelle du dessin.
- Le JSON conserve la géométrie source nécessaire à la comparaison locale.

## Ce qui est mesuré

- DXF en millimètres, audit sans réparation, contours de pièces fermés en coordonnées mondiales, surfaces calculées depuis ces contours et comparées aux métadonnées, noms accentués des salles, tableau A3, murs, cloisons, traits de portes et fenêtres, cotes natives.
- IFC4 en millimètres. Une coupe horizontale à 1,50 m est reconstruite à partir des triangles 3D en coordonnées mondiales. Les zones et les murs réellement percés sont comparés aux géométries DXF. Une seconde coupe dans la dalle à −0,10 m contrôle l’emprise totale.
- Pour chaque porte et fenêtre, contrôle du mur hôte, de la réservation, du remplissage centré, du type, des dimensions et des hauteurs d’esquisse. Le passage déclaré de chaque porte doit correspondre à celui du plan et atteindre au moins 800 mm. Dans la distribution à dégagement transversal, le contrôle lit la flèche du galandage dans le DXF et mesure le refoulement dans la cloison, avec 50 mm de réserve. Le mécanisme n’est pas détaillé en IFC. La quincaillerie reste à vérifier par l’architecte.
- Vérification de la couverture complète de l’emprise par les pièces, les murs et les réservations. Les aires superposées sont rejetées. Ces contrôles visent les appartements rectangulaires du banc, sans patio ni étage.

## Essai réel sur le poste du studio

1. Choisir une paire standard et une paire équilibrée portant le même numéro de programme. Conserver les originaux. Préparer un dossier séparé pour les retours. Ouvrir les PDF et relever dans `cad.csv` les dimensions, le nombre de pièces, les portes, les fenêtres, la surface totale et le passage minimal.
2. Dans AutoCAD, ouvrir une copie DXF en millimètres. Mesurer les faces extérieures dans l’espace objet. Pour le cas 11, retrouver **13 000 × 8 000 mm**. Les cotes extérieures et le cartouche ne font pas partie des murs. Afficher `SMK-SURFACES`, masqué par défaut. Vérifier les neuf polylignes fermées du cas 11 et leurs aires. Comparer les accents, les portes, les baies et les cotes modifiables au PDF. Conserver une copie DXF de retour sans éditer le dessin.
3. Dans Archicad, tester le DXF seul dans un document vide, modèle à l’échelle réelle, puis relever les mesures selon [la fiche d’essai locale](archicad-recette.md). Dans un second projet vide, ouvrir l’IFC4 de la même variante et noter le traducteur. Contrôler les zones, les allèges et les ouvertures dans les murs hôtes à 1,50 m de hauteur. Vérifier la dalle et le sens des axes. Un symbole DXF n’est pas une menuiserie BIM. Exporter une copie IFC4 sans déplacer l’origine du projet.
4. Comparer les retours en lecture seule. Ne pas écraser les fichiers SMK ni importer de dossier client. Exemple pour la première variante du cas 11, si elle a été obtenue.

```sh
python scripts/verify_cad_p9.py compare recette-t3/11s1.json retours/11s1.dxf retours/11s1.ifc
```

Cette comparaison stricte exige que les calques et métadonnées SMK, les unités, les polylignes, les propriétés IFC et les cotes natives soient préservés. Une conversion de bloc, un changement de nom de calque ou une suppression des données étendues peut empêcher la comparaison malgré un rendu visuel semblable. Consigner chaque écart et revoir le traducteur. Un résultat positif ne prouve ni le logiciel utilisé ni une conformité réglementaire.

### Relevé à compléter séparément pour chaque variante

| Élément | Constat sur le poste |
| --- | --- |
| Variante, opératrice, date | À renseigner |
| Version et paramètres AutoCAD | À renseigner |
| Version et traducteurs Archicad | À renseigner |
| Emprise mesurée dans les deux logiciels | Non mesurée |
| Nombre de zones et total utile | Non mesurés |
| Baies, passage minimal et hauteurs | Non mesurés |
| Accents, calques, cotes, orientation | Non vérifiés |
| Résultat du retour de fichiers et écarts | Non vérifié |
| Décision de Khaoula | En attente |
