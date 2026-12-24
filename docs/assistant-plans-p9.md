# Assistant plans P9 · les deux pièces d’eau

Dans Organisation, ouvrir le projet puis Assistant plans. Coller le programme, relire les pièces et choisir Standard ou Équilibré. Le changement de mode annule l’accord précédent. Lancer l’étude de faisabilité, comparer les accès et consulter les corrections avant de valider la variante. Chaque export reste une esquisse à soumettre à Khaoula.

## Dégagement transversal

La borne d’emprise de P8 concerne les appartements en deux bandes. Dans le T3 de 13 × 8 m, les murs extérieurs de 25 cm laissent 93,75 m². À +5 % sur chacune des neuf pièces, 85 m² demandés peuvent occuper au plus 89,25 m². Il faut donc justifier au minimum 4,50 m² hors surfaces utiles. Le passage par le séjour ne change rien à cette équation.

Si cette borne exclut les deux bandes, le moteur peut essayer une autre distribution. Dans `backend/service_gallery.py`, la largeur intérieure, les plages de surface, le passage demandé et les épaisseurs déterminent les intervalles de dimensions en millimètres. Le moteur recherche la profondeur de la façade de nuit, échantillonne les largeurs de cuisine et les profondeurs de dégagement, puis minimise le pire écart relatif, la somme des écarts et l’écart à un couloir de 1 m. Il permute les pièces de service et les accès. Le coordinateur conserve les contrôles communs et la sélection de variantes.

Le témoin atteint 89,0954 m² utiles. Cloisons, retours de douche, écrans de dressing et seuils expliquent les 4,6546 m² restants. Le mobilier est compris dans la surface des pièces. Un test contrôle le bilan par union des polygones et des seuils. On obtient une entrée directement sur le dégagement sans autoriser de détour par la cuisine ou le séjour.

Cette recherche est finie et non exhaustive. Elle suppose une cuisine fermée lorsque le programme la laisse libre. Elle ne ferme jamais une cuisine explicitement ouverte. Les entrées latérales, bureaux et salles d’eau avec WC intégré ne sont pas couverts par cette famille. Les autres familles gardent leurs propres possibilités. Les trois solutions du témoin partagent la façade de nuit et modifient la desserte et la position des pièces de service. Vérifier sur produits réels le passage net des portes pliantes, les réservations des coulissantes et les réseaux avant tout usage constructif.

## Déplacements simultanés

Si les réparations ordinaires échouent, le coordinateur réexamine les états où la recherche s’est arrêtée. Il peut déplacer une douche avec un lavabo ou un lit avec un placard dans la même pièce. Les deux symboles et leurs tracés CAO sont repérés sur le même état d’origine, puis décalés et tournés par quarts de tour sur une copie. L’un peut reprendre la place que libère l’autre. Aucun état intermédiaire n’est accepté. L’analyse vérifie la pièce, ses accès, l’ensemble du dessin, les éléments protégés et les exigences initiales avant de retenir la correction.

La recherche utilise une sélection finie de murs et d’angles. Elle examine au plus deux pièces pertinentes par anomalie et par état. Le filtre local considère jusqu’à 48 combinaisons dans une pièce humide et 240 dans une chambre. Au plus quatre propositions conjointes rejoignent le contrôle complet pour cette anomalie dans cet état. Les retraits et écrans de cloison sont exclus des surfaces disponibles. Les pièces qui contiennent plusieurs paires ambiguës, les géométries complexes non prises en charge et les objets ayant leur propre polygone d’approche sont écartés de ce mécanisme.

Une correction simultanée compte pour un essai et un niveau. Les deux recherches partagent le même budget par dessin, avec 16 essais, 4 niveaux et 10 secondes par défaut. Le délai est contrôlé entre les opérations. La dernière opération géométrique et la vérification finale peuvent se terminer après cette échéance. Une recherche interrompue conserve uniquement un état entièrement revérifié. Le journal signale les décisions conjointes par `method=JOINT` et `object_indices`. L’absence de solution dans ce périmètre ne démontre aucune impossibilité architecturale.

## Rejouer sur données synthétiques

Depuis la racine du dépôt avec les dépendances de test du backend installées, utiliser des dossiers de résultats distincts pour chaque révision.

```sh
python test_puissance_smk.py
python scripts/verify_housing.py /tmp/smk-p9-logements.csv
python -m unittest -v scripts.test_verify_housing scripts.test_verify_cad_p9
(cd backend && PYTHONPATH=tests python -m unittest -v test_service_gallery test_housing_brief test_joint_repairs test_architectural_coordinator test_repair_agents test_export_validator)
```

Le banc complémentaire signale un échec quand un programme reste sans plan, y compris lorsqu’un accord serait nécessaire. Aucun accord n’est fourni par le protocole. Voir [la méthode de comptage](corpus-p9.md) et [les contrôles des formats](echanges-cad-p9.md). Une relecture géométrique hors ligne ne garantit pas le rendu avec les traducteurs du studio.
