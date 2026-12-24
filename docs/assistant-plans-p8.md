# Assistant plans P8 — coordination 2D

La référence P7 est `ffc5d2839434403ff6e6971a86e314bb2256f73c`. Le parcours se trouve dans Organisation, sur le projet, dans Assistant plans. Ouvrir **Analyse et corrections automatiques** pour examiner la variante active. Les essais écartés ont leur propre rubrique. La décision architecturale appartient à Khaoula. L’esquisse ne constitue ni une validation réglementaire ni un plan d’exécution.

## Répartition du travail

| Responsabilité | Implémentation |
| --- | --- |
| Distribution et surfaces | `plan_solver` et `partition_bounds` vérifient les bornes et cherchent des configurations avec CP-SAT. |
| Circulation | `plan_quality.private_route` contrôle le chemin privé. `plan_circulation.walkable` vérifie chaque seuil après ameublement, y compris deux portes reliant les mêmes usages. |
| Ouvertures | `repair_agents` réemploie les mécanismes de `direct_edit` pour replacer une porte intérieure. |
| Mobilier | `furnishing`, `dining`, `redistribution` et `repair_agents` coordonnent les symboles, reculs et volumes d’usage. |
| Sanitaires | `wc_clearance` et `coordination_checks` réservent le carré libre de 800 mm, contrôlent le débattement et les baies. La quincaillerie reste à confirmer. |
| Qualité | `comfort` et `plan_comparison` évaluent lumière, vues, accès et autres préférences. |
| Diversité | `plan_diversity` et `plan_circulation` comparent les allocations sans miroir et les réseaux de portes par usage. |
| Géométrie | `plan_quality.audit`, `coordination_checks` et `symbol_coverage` relisent la géométrie avec Shapely et les tracés du modèle. |
| Exports | `export_validator` contrôle les octets DXF et PDF. Une erreur bloque l’export avec un ticket. |
| Arbitrage | `architectural_coordinator` est seul à retenir une révision corrigée. Les propositions sont privées et ne modifient jamais le parent. |

## Décision et vérification

Une révision est identifiée par l’empreinte du modèle en millimètres. L’enveloppe, les cibles, les cellules, les liaisons, les passages nets, les éléments verrouillés et l’inventaire des équipements sont contrôlés séparément. Une nouvelle distribution CP-SAT repart d’une autre hypothèse. Une réparation locale ne déplace pas de cloison pour réussir son contrôle.

Le coordinateur donne priorité à la cause physique. Les tickets reçoivent un identifiant local à leur analyse, un propriétaire, une localisation, un niveau et un historique. Une collision peut produire plusieurs symptômes. Le nombre d’actions retenues se lit dans `auto_corrections`, celui de tickets critiques levés dans `coordination.resolved_tickets`. L’ancien champ `corrections` compte les essais écartés pour compatibilité. Les indications de confort sont séparées des blocages.

Les candidats doivent réduire strictement les conflits critiques sans en introduire. Chaque tentative repart d’une copie, puis le moteur refait les contrôles globaux. Les états déjà vus sont ignorés. Une impasse restitue le parent et permet d’essayer une autre décision. Parmi les branches complètes, le classement privilégie les usages, le nombre de constats, le nombre d’actions, les composants touchés puis le déplacement. Le gagnant est contrôlé à nouveau avant clôture. Aucun résultat incomplet n’est transmis comme plan valide. Les révisions manuelles sont contrôlées sans déplacer silencieusement l’élément choisi et sans recopier l’historique de la variante parente.

Les limites sont locales à chaque dessin. Le plafond par défaut est de 16 essais, 4 niveaux et 10 secondes, vérifiées entre opérations atomiques. Les variables facultatives sont `SMK_REPAIR_ATTEMPTS` (0 à 128), `SMK_REPAIR_DEPTH` (0 à 8) et `SMK_REPAIR_SECONDS` (0 à 120). Elles ne modifient pas le budget déterministe propre au solveur spatial ni la limite de cinq distributions. La dernière opération et le contrôle final peuvent dépasser l’échéance. Une interruption conserve uniquement une solution entièrement revérifiée.

| Diagnostic | Portée |
| --- | --- |
| INFEASIBLE | Contradiction démontrée ou capacité intérieure insuffisante. |
| MODEL_LIMIT | Borne de la famille à deux bandes. Pour le T3 de 13 × 8 m, il faut absorber 4,50 m², contre au plus 3,9137 m² même avec cuisine fermée. |
| SEARCH_EXHAUSTED | Aucune des distributions ou réparations explorées ne convient. |
| BUDGET_EXHAUSTED | Recherche interrompue sans solution vérifiée. |
| UNSUPPORTED | Configuration hors du domaine couvert. |
| REVIEW_REQUIRED | Données, accord ou arbitrage nécessaires. |

Pour le T3 à neuf pièces, deux études séparées sont possibles, avec une profondeur de 7,80 m ou des cloisons de 16 cm. Elles exigent une nouvelle demande explicite. Le cas initial reste un échec au banc principal. L’accès par le séjour exige un accord distinct et n’est jamais suggéré pour résoudre ce bilan de surface.

## Reproduction hors ligne

Depuis la racine avec les dépendances backend déjà installées, fournir un dossier de destination inexistant. Le script de preuve utilise les mêmes fonctions que l’application. Il produit un diagnostic PNG avant correction, les fichiers corrigés et le journal des deux modes. Le test du WC part d’un dessin avant réparation. Le second scénario déplace volontairement deux meubles sur un dessin synthétique généré, puis appelle le coordinateur sans lui fournir la position finale.

```sh
python test_puissance_smk.py
python scripts/verify_circulation.py
python scripts/verify_diversity.py
python scripts/verify_coordination.py /tmp/smk-replay
cd backend
PYTHONPATH=tests python -m unittest -v test_architectural_coordinator test_repair_agents test_export_validator
```

Le banc et les contrôles indépendants de diversité conservent la série absente dans le décompte. Les deux scripts de diversité sortent avec le code 1 si un trio est absent. Les tests sur bases nécessitent un replica set jetable distinct. En préproduction, la sonde optionnelle `coordination` est restreinte par hôte, bases et révision. Elle lit le corpus synthétique, refait l’essai de retour arrière dans les deux modes et contrôle les deux formats du premier trio de chaque mode, sans se connecter à un compte métier. Ne pas laisser la sonde active.

## Limites et suite

La réparation automatique concerne les appartements de plain-pied. Les studios et formes étendues conservent leurs parcours spécifiques. Les archives ne sont pas réécrites. Les empreintes de réservations comportent un niveau et des limites verticales optionnelles, sans déduire une hauteur inconnue. Une discipline ultérieure devra publier ses réservations et proposer des copies vérifiables. Aucun réseau technique, calcul 3D ou pilotage BIM n’est ajouté.

Pour P9, ajouter une famille de distribution à décrochements et noyau humide, vérifier les transitions qui exigent plusieurs changements simultanés et compléter le corpus inédit avec Khaoula. La relecture des fichiers ne remplace pas un essai d’ouverture dans les logiciels métiers.
