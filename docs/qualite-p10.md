# P10 · Analyse de l’habitat

Dans Organisation, ouvrir le projet et choisir Assistant plans. Après la faisabilité, la rubrique « Intimité, lumière et aération » se trouve à côté de la comparaison des variantes. Le choix du plan appartient à l’architecte. Les anciens dessins sans étude complémentaire gardent leur présentation initiale.

## Mesures du moteur

- **Intimité.** Trois points du seuil extérieur et les centres des canapés et tables de repas sont reliés à trois points de chaque lit, douche et WC. Un seul rayon libre rend l’équipement visible dans l’étude. Les murs, cloisons, armoires et réfrigérateurs font écran. Les portes intérieures sont supposées ouvertes. Le mobilier et les baies sont lus dans la géométrie réelle. L’altimétrie et les regards depuis le voisinage ne sont pas modélisés.
- **Lumière.** Une grille de 5 × 5 points est découpée par le polygone de la pièce. Pour chaque point intérieur, au moins un des trois points d’une baie propre à la pièce doit être visible par un segment entièrement intérieur, sans écran. Si la grille ne touche aucune partie habitable, le moteur teste un point intérieur représentatif. Une baie sur patio peut contribuer. Le pourcentage mesure la visibilité en plan. Ni le soleil, ni la hauteur des linteaux, ni l’éclairement ne sont calculés.
- **Aération.** Le graphe cherche une paire de fenêtres extérieures opposées dans les pièces de vie et les chambres, reliées par des ouvertures nettes de 800 mm ou plus. Il privilégie les chemins sans porte à ouvrir. Les salles d’eau, chambres intermédiaires et patios sont exclus des raccourcis. Le résultat suppose des baies ouvrantes et ne prédit ni débits ni performance thermique.
- **Jour et nuit.** Une chambre est signalée si elle donne directement sur une pièce de jour ou si aucun parcours depuis l’entrée ne passe exclusivement par des espaces de distribution. Cette lecture fonctionnelle complète les contrôles géométriques après ameublement.

## Décisions et garde-fous

Les deux modes conservent les cinq critères P9 et leurs pondérations. En mode équilibré, entre des trios également admissibles et diversifiés, le choix tient compte, dans l’ordre, des sanitaires visibles, des lits visibles, des chambres non séparées, de la liaison entre façades et de la visibilité des baies. Le tableau de comparaison conserve le score pondéré antérieur.

Sur un appartement nouvellement dessiné, le coordinateur peut essayer jusqu’à huit décalages de porte battante intérieure, à 250 ou 500 mm dans les deux directions. Il conserve le premier gain strict d’intimité qui ne crée aucune nouvelle vue sensible, ne dégrade aucun autre indicateur et passe le contrôle global. Les murs extérieurs, surfaces, objets, largeurs et liaisons sont conservés. Le journal de la proposition porte les identifiants de révision, le déplacement, les vues avant/après et le contrôle final dans `coordination.privacy_adjustment`. Si le délai est atteint, la dernière solution vérifiée reste disponible. Les révisions, ouvertures protégées, coulissantes et portes pliantes sont exclues de cette optimisation.

Pour mesurer le gain, appliquer le même calcul aux géométries P9 et P10 issues du banc historique. Compter chaque équipement visible une fois par variante, quel que soit le nombre de rayons. Ces observations décrivent le banc synthétique et restent des hypothèses de pré-étude. Les fichiers techniques et la validation réglementaire exigent la revue de Khaoula.
