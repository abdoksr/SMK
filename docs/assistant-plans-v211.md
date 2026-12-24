# Essayer l’Assistant plans sur un projet de test

Ouvrir **Organisation → Projets → Assistant plans** dans un projet fictif. Pour observer une correction du moteur, générer une nouvelle proposition. Une esquisse déjà enregistrée garde son dessin initial.

## Vérifier qu’un meuble est utilisable

Lancer le [T3 de 76 m²](../backend/tests/appartement_76.txt) et prendre la première variante. Dans la chambre 2, on mesure 800 mm entre le lit et le placard, contre 585 mm précédemment. Le contrôle vérifie qu’on peut rejoindre une zone libre de 800 × 800 mm depuis l’entrée. Il distingue l’accès à la pièce de l’accès à ses équipements.

Comparer les variantes du [studio](../backend/tests/studio.txt) et du [T4](../backend/tests/appartement_b.txt). Le rangement haut de l’entrée coupe la vue vers la douche ou le WC sur la première proposition. Le diagnostic compare des axes de vue en plan, en supposant les portes ouvertes et les placards opaques. La hauteur réelle des meubles reste à vérifier. Le test de régression vérifie aussi 21 points répartis sur le seuil.

Lire les réserves avant de sélectionner un dessin. Sur le T4, la porte du petit WC empiète encore sur l’espace d’usage. La largeur disponible ne suffit pas au refoulement d’un vantail coulissant sur ce pan. Examiner aussi la ventilation du WC sans fenêtre et le passage par le séjour pour atteindre les chambres. L’alerte d’air et de lumière recense les ouvertures extérieures. Elle ne calcule ni éclairement ni débit de ventilation.

## Déplacer et comparer

1. Enregistrer la première variante équilibrée du T4. Choisir **Modifier cette esquisse → Déplacer sur le plan**.
2. Conserver les limites de surface initiales. Pour le test de façade, déverrouiller explicitement l’enveloppe et ne verrouiller aucune pièce.
3. Déplacer la cloison 6/5 de +20 mm, la porte 1 de +100 mm et la fenêtre 2 de −100 mm avec les poignées ou la saisie précise. Annuler puis rétablir le dernier déplacement.
4. Contrôler les surfaces et les cotes recalculées. Confirmer, enregistrer la proposition et ouvrir **Comparer deux études**. Superposer les tracés de départ et d’arrivée. Pour tester le refus, répéter depuis l’original en verrouillant la pièce 5.

Le moteur accepte jusqu’à quatre déplacements par révision sur un studio ou un appartement de plain-pied compatible. Il faut des limites communes orthogonales exploitables. Les portes coulissantes restent fixes. Si un déplacement est refusé, aucun des autres n’est appliqué. La comparaison utilise les coordonnées communes en millimètres. Elle ne recale pas deux repères de dessin différents.

## Vérifier les étages et les quantités

Utiliser la [maison R+2](../backend/tests/levels2.txt). Tourner la vue 3D, écarter les niveaux puis isoler le premier étage et examiner la coupe. Vérifier l’alignement de la trémie. Dans la coupe d’escalier, renseigner les épaisseurs verticales réelles et l’échappée recherchée pour chaque trajet. Sans ces données, l’échappée reste à renseigner. Sur le dernier trajet, tester un plafond à 1 900 puis 2 600 mm pour un objectif intermédiaire. Télécharger la coupe SVG et choisir **Enregistrer les niveaux et la coupe**. Rouvrir l’étude depuis l’historique et confirmer la réédition.

Le calcul suppose une trémie ouverte sur les volées et un plafond horizontal sans poutres ni réseaux. Le réglage de coupe ne modifie pas le modèle IFC. Celui-ci suppose des dalles de 200 mm et, en plain-pied, une hauteur d’étage de 3 m. Il contient des espaces, murs, baies, portes, fenêtres, dalles et, pour les niveaux superposés, escaliers et volées. Les quantités sont indicatives. Toiture, garde-corps et détails de structure restent à étudier. Sur un poste de contrôle équipé d’IfcOpenShell, lancer `python scripts/check_ifc.py fichier.ifc` pour vérifier les solides et leurs quantités.

## Reprendre un DXF sur une copie

Utiliser l’exemple DXF. Déplacer le bord est de la première zone de 100 mm, cocher le remplacement des cotes, puis contrôler et confirmer. Les deux surfaces passent de 15,60 m² chacune à 16,00 et 15,20 m². La copie contient quatre cotes de largeur et profondeur. Enregistrer la copie, rouvrir l’étude et vérifier à nouveau les surfaces. Conserver le fichier source séparément.

Le lecteur traite les DXF texte 2D jusqu’à 2 Mio en mm, cm ou m. Il reconstruit les entités reconnues, notamment les blocs simples, arcs, cercles et cotes linéaires. Examiner le relevé des exclusions. Les références externes ne sont jamais chargées. La modification de limites se restreint aux zones rectangulaires compatibles. Le serveur enregistre la géométrie retenue et les choix de l’étude, sans conserver les octets du DXF original. Le DWG reste hors périmètre.

Pour [l’essai sur le poste de Khaoula](archicad-recette.md), ouvrir une copie dans un document vierge, contrôler le T4 à 13 000 × 8 500 mm, les calques, accents, blocs, cotes et contours fermés. Ouvrir séparément l’IFC et contrôler les trois niveaux, 17 portes, 10 fenêtres, deux escaliers et quatre volées. Refaire le contrôle DXF dans AutoCAD. Consigner séparément logiciel, version, traducteur et écarts constatés. La passerelle Archicad reste en lecture seule. Les tests de fichiers ne permettent pas de conclure sur ces logiciels.

## Exploitation

Le diagnostic de préproduction utilise les exemples du dépôt sans enregistrer d’étude. Le parcours navigateur avec enregistrement utilise une base jetable isolée. Aucune migration ni réécriture des études existantes. Les nouveaux enregistrements de type `levels` et `dxf` restent dans `design_studies`. Pour revenir en arrière, rétablir les deux services ensemble et conserver toutes les données. Les anciens lecteurs peuvent nécessiter un filtre de compatibilité pour ces types. Préserver les exports et réactiver le lecteur actuel pour rouvrir ces études.
