# Collaboration Emergent et Codex sur SMK V2

Base de départ `feature/smk-v2` au commit `1c96d8201249a7fbd8cf84677de216f91b2499c6`. La branche `collab/emergent-smk-v2` sert à préparer les changements dans Emergent et à les soumettre à Codex pour relecture. Importer cette branche dans un nouveau projet Emergent. Si l’import a échoué ou que le code ne correspond pas, signaler le blocage avant toute modification.

## Les deux espaces

| Espace | Code React | API FastAPI |
| --- | --- | --- |
| Finance | `frontend/src/finance/` | `backend/routes.py`, `backend/analytics.py`, `backend/auth.py` sous `/api` |
| Organisation | `frontend/src/org/` | `backend/org_routes.py` sous `/api/org` |

`frontend/src/App.js` choisit l’espace par l’URL. `backend/server.py` assemble les API. Conserver les bases MongoDB et les sessions séparées. Lire `backend/project_sync.py` et `backend/studio_finance.py` pour comprendre la liaison explicite entre projets et finances.

SMK V2 ajoute la gestion des tâches et responsables, le suivi de chantier et ses PV PDF avec photos, les contrats Word/PDF versionnés, les relevés de finance par projet, l’agenda avec rappels et le tableau de direction. Voir `docs/suivi-chantier.md` et `docs/exploitation-v2.md`. Garder le design actuel et les langues français et anglais. L’automatisation Google Drive reste hors périmètre de ce travail. Les checklists chantier restent en brouillon jusqu’à validation par Khaoula.

## Premier travail demandé à Emergent

1. Lire le code des deux espaces et préciser le dépôt, la branche et, si visible, le commit importé.
2. Confirmer les fonctionnalités V2 existantes à partir du code. Indiquer les fichiers concernés et les tests déjà présents. Comparer avec l’ancien projet uniquement si tu as accès à son code et vérifier l’utilité de chaque élément manquant avant de proposer de l’intégrer.
3. Repérer au plus trois écarts qui gênent le parcours devis, facture, paiement et bilan côté Finance, ou le parcours projet, responsable, visite, PV, contrat et planning côté Organisation. Indiquer pour chacun un scénario reproductible avec des données fictives, les fichiers à modifier et les tests correspondants. Signaler ce qui dépend d’un gabarit ou de l’avis métier.
4. Rendre ce diagnostic avant le premier changement applicatif. La priorité métier suivante sera choisie à partir de ce diagnostic.

## Revue et livraison

- Après choix d’un lot, limiter les changements à la branche de collaboration. Enregistrer sur cette branche via **Save to GitHub**. Préparer une pull request vers `feature/smk-v2` pour la revue.
- Tester les deux espaces et les droits d’accès. Le parcours local isolé est `bash scripts/docker-smoke.sh` depuis la racine avec Docker. Les tests backend sont documentés dans `docs/exploitation-v2.md`. Rapporter les tests réellement exécutés, les résultats et les blocages de l’environnement.
- Préserver les PV verrouillés, les pièces déjà produites et les données existantes. Toute migration proposée doit être réversible. Éviter les changements de structure ou de règle métier sans un cas d’usage vérifiable.
- Emergent ajoute sur la branche de collaboration `.gitconfig` et le dossier `.emergent/`, nécessaires à son fonctionnement. Les écarter de la fusion vers `feature/smk-v2`. Le contrôle `SMK platform files excluded` échoue tant qu'ils figurent dans la pull request. Sur une branche de fusion dédiée : `git rm -r --cached .gitconfig .emergent && git commit -m "Écarter les fichiers Emergent"`, sans les supprimer de la branche de collaboration.
- Utiliser des données fictives. Le dépôt est public. Exclure les fichiers d’environnement, les identifiants, les URL de connexion, les exports et les dossiers clients. Conserver l’ancien projet Emergent pour les vérifications de récupération en lecture seule.
- Le déploiement Render reste manuel. Un test en aperçu ne remplace pas la revue du diff et des tests avant l’intégration.
