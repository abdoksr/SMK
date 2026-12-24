# P10 · Retoucher une étude par dialogue

Dans Organisation, ouvrir le projet puis Assistant plans. Ouvrir une étude enregistrée ou confirmer et enregistrer la première esquisse. Choisir « Modifier cette esquisse ». L’original reste disponible à chaque étape.

## Choisir la pièce et préciser la mesure

Sur le T4 synthétique du fichier `backend/tests/appartement_b.txt`, prendre la première variante.

1. Saisir « Agrandis la chambre » puis demander la vérification.
2. Choisir « Chambre 2 ». Indiquer 0,05 m² et vérifier cette réponse.
3. Comparer les écarts, les pièces affectées et les options. On peut encore reprendre la dernière réponse.
4. Confirmer la variante avant de tracer un aperçu. Enregistrer crée une nouvelle version distincte de la source.

Une pièce ou un montant manquant bloque le dessin. L’outil redemande aussi le côté du jardin avant de déplacer la cuisine si cela n’a pas été précisé. Choisir une réponse ne vaut jamais accord sur un tracé ou ses écarts.

## Rendre explicite le transfert de surface

Sur le studio synthétique du fichier `backend/tests/studio.txt`, verrouiller la pièce 4. Saisir « Transfère 0,10 m² de la cuisine au séjour ». Le moteur mesure le gain du séjour et vérifie que la même surface vient de la cuisine. Une pièce tierce ne compense jamais ce transfert. L’ajustement sur une grille millimétrique accepte la marge existante de 0,005 m² sur le déplacement demandé. Chaque surface reste soumise aux autres contrôles. Sans solution vérifiée, le transfert est refusé.

Après enregistrement, ouvrir la nouvelle version. Dans l’éditeur, la pièce de référence indiquée est le séjour. Saisir « Agrandis-le encore de 0,05 m² ». La seconde demande part de la géométrie de la première version. La pièce donneuse est libre cette fois-ci parmi les voisins compatibles et déverrouillés. Pour la désigner, formuler un nouveau transfert explicite.

Il est également possible de demander « Ajoute-y un placard » ou « Verrouille-la » quand une pièce unique est référencée. Si plusieurs pièces ont été visées, une nouvelle question identifie la bonne pièce. En anglais, essayer « Transfer 0.10 sqm from the kitchen to the living room » puis « Increase it by 0.05 sqm ».

## Vérifications et limites

- Une protection de la source omise par le client reste active. Pour diminuer les minimums ou retirer les verrous, utiliser les contrôles puis autoriser explicitement la levée des protections affichées. Toute nouvelle saisie remet cette autorisation à zéro. Le déverrouillage textuel volontaire d’une pièce reste possible comme révision distincte.
- Les comparaisons à ±5 % utilisent les cibles initiales. Lorsqu’on désactive cette protection, tout écart supérieur demande une acceptation séparée de la proposition.
- Le serveur reconstruit les questions et les solutions depuis la version archivée. Les réponses sont des choix limités ou des quantités. La confirmation est liée au parent, aux réponses, aux autorisations et à la variante.
- Le dialogue utilise une grammaire française et anglaise déterministe. Il conserve le contexte d’une version enregistrée, sans historique invisible côté serveur. Une demande inconnue ou non réalisable n’est pas exécutée partiellement. Les limites de typologie, de précision, de nombre de modifications et de faisabilité des cloisons continuent de s’appliquer. Il ne convertit pas les esquisses en plans d’exécution.

## Tests ciblés

Depuis le dépôt, avec les dépendances installées localement, lancer les tests dans leurs dossiers respectifs.

```sh
(cd backend && PYTHONPATH=tests python -m unittest -v test_revision_dialogue test_plan_revision test_revision_chains test_revision_dimensions test_redistribution test_direct_edit test_dining_edits)
(cd frontend && CI=true ./node_modules/.bin/craco test --watchAll=false --runInBand --testPathPattern=PlanRevision.test.js)
```
