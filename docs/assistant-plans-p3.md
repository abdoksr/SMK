# Assistant plans · P3 · Mobilier du séjour

Dans Organisation, ouvrir un projet puis **Assistant plans**. Dans les contraintes du programme, écrire sur une ligne « Table à manger de 6 places obligatoire. » ou « Table de quatre places. ». En anglais, « Dining table for 6. » convient aussi. Un appartement sans précision reçoit quatre places. Le studio avec coin nuit garde son aménagement spécifique par défaut.

La capacité est une contrainte géométrique. Deux demandes incompatibles ou une capacité non prise en charge doivent être clarifiées. Une nouvelle réponse explicite peut rectifier la capacité du programme avant confirmation.

## Placement et contrôle

- Les plateaux mesurent 1 200 × 750 mm pour quatre ou 1 800 × 750 mm pour six. Les chaises de 430 × 430 mm sont réparties en deux rangées, avec un entraxe de 600 mm.
- Le moteur essaie deux orientations et plusieurs positions au contact des limites de la pièce et du mobilier. Il peut déplacer le canapé et la table basse ensemble en conservant leurs dimensions. Il ne déplace aucune cloison pour installer une table.
- La recherche privilégie 600 mm de recul supplémentaire derrière chaque chaise. Le minimum conservé est 450 mm, avec 800 mm libres aux deux extrémités du plateau. Le contrôle vérifie les débattements de portes, l'accès à une extrémité depuis l'entrée et les parcours vers les pièces avec les assises en place.
- Le contrôle relit les polygones et la capacité après chaque modification. Il respecte les pièces verrouillées. Une implantation qui échoue est écartée. Si toutes échouent, lire le motif de refus avant de modifier le programme. Une exploration limitée ne démontre pas une impossibilité architecturale.
- Les fichiers enregistrés restent consultables sans recalcul. Une ancienne étude correctement équipée de quatre places conserve cette capacité sur sa copie de travail.

Ces dimensions sont des hypothèses d'esquisse. Les contrôles ne certifient ni l'utilisation simultanée par tous les convives ni la conformité réglementaire.

## Vérification reproductible

Depuis la racine avec les dépendances serveur installées, exécuter `python test_puissance_smk.py` dans un répertoire de travail isolé contenant le dépôt. Le fichier CSV produit rassemble les deux modes. Pour les nouvelles vérifications dans `backend`, lancer `python -m unittest discover -s tests -p 'test_dining_*.py'`.

| Banc de 16 demandes | P2 · 6a5248e | P3 |
|---|---:|---:|
| Standard | 13/16 | 15/16 |
| Équilibré | 13/16 | 15/16 |

Chaque mode produit trois propositions pour 12 des 13 demandes de dessin et traite correctement les trois refus attendus. Le T2 de 9 × 7,2 m et sa formulation libre comptent séparément. Le T3 de 13 × 8 m avec deux salles d’eau reste en échec. Aucune dérogation pour traverser le séjour n'a été activée.

En préproduction, le contrôle `verify_dining` utilise les routes de l’application avec un T2 fictif. Il confirme les trois variantes pour chaque combinaison de mode et de capacité, puis contrôle le DXF et le PDF de la troisième. Il n'enregistre aucune étude et journalise un marqueur `SMK213` par combinaison.
