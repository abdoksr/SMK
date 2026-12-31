# P28 et P30 · Comparer et ajuster une maison R+1 ou R+2

Dans **Organisation → Projets → Assistant plans → Plusieurs niveaux**, reprendre le programme de la maison de 10,60 × 8,80 m. La comparaison part des dimensions et des surfaces du texte. Les plans déjà enregistrés restent disponibles dans l’historique.

## Lire les variantes

**Standard** privilégie la proximité des surfaces demandées. **Compact** privilégie la faible largeur de dégagement parmi les distributions vérifiables. Ces deux possibilités existent depuis P26 ou avant.

**Équilibré** conserve la disposition et l’escalier de Standard. Le moteur recherche une réduction commune des dégagements au pas de 10 mm. Pour les pièces qui s’agrandissent, il vise un écart maximal de 2 % par rapport aux surfaces demandées. Si l’étude initiale dépasse déjà 2 %, le moteur conserve au plus son écart maximal. Les pièces automatiquement ajoutées sont exclues de ce calcul.

Le moteur rapproche ensuite certaines portes de l’accès au palier par pas de 50 mm. Il teste la réduction des vis-à-vis directs sans créer de nouvelle opposition ni allonger la somme des distances horizontales par niveau. Si les contrôles géométriques rejettent la proposition combinée, il essaie les deux améliorations séparément. Les trois modes peuvent donner des résultats identiques.

### Exemple reproductible

Résultat du programme de test `backend/tests/levels2.txt` sur trois niveaux, avant déplacement manuel.

| Indicateur | Standard | Équilibré | Compact |
| --- | ---: | ---: | ---: |
| Pièces hors dégagements, entrée comprise | 192,77 m² | 194,90 m² | 195,80 m² |
| Dégagements seuls | 33,66 m² | 31,52 m² | 30,60 m² |
| Largeur libre du palier | 1 100 mm | 1 030 mm | 1 000 mm |
| Écart maximal aux surfaces demandées hors cage | 0,31 % | 1,79 % | 2,56 % |
| Distance horizontale moyenne aux portes | 3,955 m | 3,848 m | 3,955 m |
| Largeur cumulée des passages qui se font face | 1 073 mm | 0 mm | 1 073 mm |

La surface utile exclut la cage et les trémies. Elle peut varier de quelques centièmes de mètre carré selon la longueur totale des cloisons. Les surfaces sont additionnées avant arrondi.

La distance horizontale mesure la séparation, le long de l’axe du dégagement, entre chaque porte desservie et le centre de la porte intérieure de l’entrée au RDC ou l’axe de la volée d’arrivée aux étages. Le trajet réel peut inclure des détours et des déplacements perpendiculaires.

Le vis-à-vis cumule, pour chaque paire de portes sur des côtés opposés du même dégagement, la largeur commune de leurs passages libres projetés sur cet axe. Les montants de 50 mm sont déduits de part et d’autre. Une mesure nulle laisse possibles des vues obliques. L’intimité et la praticabilité restent à apprécier sur le dessin et sur place.

## Déplacer un élément

1. Choisir la variante, contrôler les surfaces et confirmer le tracé. Ouvrir **Modifier le plan** sur le niveau concerné.
2. Sélectionner une porte, une fenêtre ou une cloison. Déplacer son repère ou entrer une valeur en millimètres. Un déplacement positif va vers l’est sur l’axe horizontal et vers le nord sur l’axe vertical.
3. Vérifier la proposition, lire les variations de surfaces puis confirmer le nouveau tracé. Par exemple, au RDC de l’étude ci-dessus, déplacer de 50 mm vers l’est la cloison du bureau contre la salle d’eau transfère 0,162 m² au bureau.
4. Enregistrer la nouvelle étude après vérification. Vérifier également l’aspect des façades et la position des seuils avant d’utiliser les sorties PDF, DXF ou IFC.

La cloison du dégagement se commande au RDC pour toute la pile. Elle déplace aussi les portes qu’elle porte et conserve le côté de l’escalier. Les poignées latérales des cloisons concernent des séparations rectilignes de pleine longueur entre deux pièces compatibles. Les portes et fenêtres se déplacent le long de leur support. La cage, les trémies, l’enveloppe et les séparations ouvertes restent fixes.

Le serveur reconstruit toujours la proposition à partir du programme. Une révision conserve au maximum 12 décalages cumulés sur des éléments distincts, chacun compris entre −1 000 et +1 000 mm. Les bornes affichées sur le plan courant filtrent les déplacements simples. La vérification contrôle aussi les effets cumulés sur les surfaces, les retours des ouvertures, les débattements de portes, le mobilier, l’accès horizontal et la superposition des pièces d’eau. Les seuils de 5 % pour les surfaces demandées et de 800 mm pour le parcours horizontal font partie des hypothèses internes de l’esquisse. Ils ne constituent pas une attestation réglementaire. Un échec bloque la révision complète.

## Tests locaux sans projet privé

Depuis `backend`, avec les dépendances du projet installées, exécuter `PYTHONPATH=.:tests python -m unittest test_level_edits30`. Les essais couvrent les surfaces mesurées directement dans les polygones, des façades inversées, les changements combinés, les refus et la relecture du dessin exporté. L’ouverture sur un poste Archicad reste une étape de recette distincte.
