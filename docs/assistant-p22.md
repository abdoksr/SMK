# P22 · Planches de présentation et de cotation

Dans Organisation, ouvrir un projet puis **Assistant plans**. Après avoir tracé l’esquisse guidée, choisir un niveau et sa planche. Ce choix est indépendant du mode de recherche Standard ou Équilibré. Changer de planche conserve le niveau, la variante, la validation et le modèle.

- **Présentation** affiche les sols, les symboles détaillés du mobilier existant, les surfaces et les cotes principales à l’extérieur.
- **Technique** conserve les points de mesure de toutes les cotes. Leurs lignes sont disposées à l’extérieur. Le mobilier est en trait léger.
- **Classique** donne accès au rendu antérieur. Il reste utilisé pour les parcelles irrégulières, les niveaux de plus de 14 cellules ou les plans sans les données de dessin nécessaires.

Le PDF ou DXF individuel suit le choix affiché. Pour une étude guidée en L, le dossier des deux nouvelles vues réunit les planches par paires, puis la coupe développée. Les DXF techniques se trouvent à la racine, les vues meublées dans `Presentation/`. Pour une impression sur papier, choisir A3 à taille réelle et contrôler la barre graphique. Le modèle DXF est en millimètres. Les valeurs du tableau des surfaces sont en m².

## Fidélité au modèle

La géométrie validée fournit aussi bien les traits du SVG que ceux des exports. Les motifs de sols et les plantations sont graphiques. Un nom sans emplacement libre reste au tableau avec un avertissement. La surface de l’escalier est indiquée à part. Le nombre de hauteurs et les dimensions du palier viennent du modèle, jamais de la référence graphique. La coupe et la maquette IFC restent celles de P21.

Le DXF conserve les couches historiques masquées et les contours visibles SMK-P22. Pour contrôler un retour CAO, utiliser le dossier technique avec une vue P22 active. Le contrôle relit les géométries de référence et les contours visibles sélectionnés, sans interpréter les hachures, le papier, la coupe ou les copies meublées. Conserver l’origine, les calques et les unités. Un retour réussi ne valide ni la conformité architecturale ni la compatibilité avec un poste CAO donné.

## Recette sans réseau

Depuis `backend` avec les dépendances du projet, exécuter `python verify_sheets22.py`. Le scénario synthétique P21 utilise un R+2 avec cour et escalier en L. Les deux modes passent par la validation du programme, les deux aperçus, les exports et le contrôle du dossier. Les tests de dessin couvrent aussi une cour inversée, un usage mixte, la cohérence des noms et surfaces, les cotes natives et le déplacement d’un mur visible malgré une référence inchangée.

```sh
python -m unittest discover -s tests -p 'test_studio_*22.py'
```

En préproduction uniquement, le paramètre de construction `SMK_P15_BENCH=sheets:<commit>` active cette recette et écrit une ligne SMK-P22 par mode. Les données sont synthétiques. Le contrôle final de l’esquisse et l’essai dans les logiciels du studio restent à réaliser par le cabinet.
