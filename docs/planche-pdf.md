# Reprendre une planche vectorielle pour préparer une autorisation

Dans **Organisation → Projets → Assistant plans → Coter un plan PDF**, choisir un PDF vectoriel d’une seule page. Le traitement reprend le dessin existant. Il ne régénère ni les locaux, ni le fond du plan. Il reste indépendant des modes de recherche Standard et Équilibré.

## Parcours de travail

1. Exporter uniquement les calques utiles, sur une page, à échelle homogène. Garder les murs dessinés en vecteurs, les titres et les cotes au format texte. La taille limite est de 8 Mio. Les scans et images aplaties ne fournissent pas de géométrie mesurable par ce lecteur.
2. Lancer l’analyse. Vérifier chaque vue identifiée et la comparaison entre le RDC, les étages, la toiture, les fondations, la coupe et la façade. L’étendue indiquée est une projection des traits, qui peut inclure les débords. Un arc indique un vantail probable et les cadres sont repérés graphiquement. Les nombres ne constituent pas une nomenclature des menuiseries.
3. Mesurer sur l’original deux longueurs connues dans des directions différentes **sur chaque vue**. La détection cherche des cotes décimales en mètres ou entières en centimètres proches d’une ligne de cote. Elle exige trois correspondances dont deux longueurs différentes. Une échelle manuelle est possible si les indices manquent. Une contradiction avec le résultat automatique ou plusieurs échelles reconnues empêchent la cotation.
4. Confirmer l’échelle pour obtenir la copie de travail. Les cotes SMK sont en bleu, en mètres, arrondies au centimètre, sur un calque PDF indépendant. Masquer ce calque pour retrouver le fond. Pour recommencer, reprendre le fichier d’origine. Le PDF contient encore le cartouche d’origine et doit rester dans le circuit privé du projet.
5. Imprimer à 100 % pour conserver l’échelle du fichier. Si le tirage est réduit, privilégier un nouvel export à l’échelle souhaitée depuis le logiciel de dessin. Lire la **Fiche de contrôle**, disponible aussi si la cotation est suspendue. Reporter les décisions de l’architecte dans le fichier source.

## Ce que l’architecte doit vérifier

Le lecteur reconnaît notamment les titres français placés sous les vues, des contours orthogonaux sur les calques de murs, des arcs et des cadres. Il recherche des portées entre faces, des alignements extérieurs et des horizontales répétées en coupe. Il laisse des intervalles sans cote quand il ne trouve pas de placement ou de face exploitable. Les cotes restent des annotations PDF, sans association à un objet BIM.

Les écarts de largeur projetée supérieurs à 10 cm, les différences de repères supérieures à 5 cm et les niveaux successifs incohérents sont des motifs de relecture. Les seuils servent au tri du studio. Les écarts peuvent être volontaires ou venir du point de mesure. Les cas complexes, les calques masqués, les symboles imbriqués, les titres atypiques et les vues à échelles multiples nécessitent une reprise du document source. La présence d’une mention ou d’une vue ne démontre aucune conformité. L’architecte contrôle notamment le terrain, les prescriptions locales, l’altimétrie, les surfaces, les accès, la structure et les pièces à joindre.

## Traitement et vérification

Les trois actions POST du guide, `sheet/review`, `sheet/checklist` et `sheet/pdf`, utilisent un corps PDF et les mêmes contrôles d’accès au projet. Chaque appel relit la feuille dans un processus séparé sans les variables de connexion du serveur. Les réponses sont marquées `no-store`. Ce parcours ne sauvegarde aucun fichier dans le projet et ne sollicite aucun service d’IA. Le traitement est éphémère sur le serveur SMK. Les fichiers restent à télécharger avant de quitter le panneau.

Depuis `backend`, avec les dépendances du service installées, les plans synthétiques se contrôlent sans dépôt de documents privés.

```sh
PYTHONPATH=.:tests python -m unittest test_sheet_analysis test_sheet_checklist test_sheet_routes
```

Le test de réversibilité masque le calque ajouté et compare les rendus des deux PDF. Un second test relit les traits et les valeurs du PDF écrit. Ces contrôles mesurent la cohérence du fichier. Pour vérifier les échanges avec le logiciel de l’architecte, suivre [la procédure de reprise Archicad](archicad-recette.md).
