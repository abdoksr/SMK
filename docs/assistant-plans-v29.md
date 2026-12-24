# SMK V2.9 • Assistant plans

Dans **Organisation → Projets → ouvrir le projet → Assistant plans**, choisir un exemple ou saisir un programme. Les deux portails conservent leur authentification. Le numéro 2.8 du format enregistré est maintenu pour relire les études. Les nouveaux plans indiquent `engine_version=2.9`.

## Essai avec des données fictives

1. Choisir « Studio à compléter », analyser, puis répondre « Cloisons 10 cm ». Vérifier les surfaces et les corrections. La conversation est locale au moteur SMK, en français ou en anglais. Les réponses complètent le programme. Les corrections manuelles de la grille ont priorité. Une opération non comprise doit être reformulée.
2. Vérifier la faisabilité. Choisir une des variantes puis confirmer avant de tracer. Un changement du programme invalide la confirmation. Les variantes possibles sont limitées à trois et peuvent être moins nombreuses. Une recherche sans résultat ne prouve pas qu’aucun architecte ne pourrait trouver une solution.
3. Pour tester une révision complète, prendre le programme de 100 m² dans [appartement_b.txt](../backend/tests/appartement_b.txt). Choisir la troisième variante de cette version. Demander « Déplace la cuisine près de l’entrée, agrandis la chambre parentale de 3 m², ajoute un dressing et conserve le salon ainsi que les murs extérieurs. »
4. Garder le plafond de ±5 % pour constater le refus. Pour étudier un changement du programme, autoriser explicitement les écarts puis examiner les surfaces et accepter séparément les différences et le dessin. La chambre 2 cède environ 3 m². La cuisine a déjà un accès commun avec l’entrée. Le dressing est un placard coulissant. L’historique conserve l’étude de départ. Une surface minimale renseignée ou un verrou explicite restent prioritaires.
5. Télécharger les fichiers depuis l’étude choisie. Le DXF est en mm. Imprimer le PDF A3 à 100 % et vérifier l’échelle indiquée. Le PNG est un aperçu. Dans AutoCAD ou Archicad, contrôler une dimension hors tout, les polylignes, les textes accentués, les cotes et les ouvertures. L’audit informatique ne certifie pas cet import.

## Comparaison

Le moteur exclut les erreurs critiques avant le classement. Il mesure la différence d’affectation des surfaces entre deux variantes, avec un seuil de 2,5 %. Les coefficients de comparaison proposés sont de 40 % pour les surfaces, 20 % pour les fenêtres rapportées aux surfaces, 15 % pour l’intimité depuis l’entrée, 15 % pour les circulations et 10 % pour le linéaire de rangement. La diversité géométrique intervient aussi dans la sélection. Les indicateurs restent des aides à la décision. Les vérifications d’ensoleillement, d’implantation réelle, de style et de conformité restent à mener avec l’architecte.

## Périmètre

- Dessin de plain-pied. Les programmes R+1 et R+2 sont répartis par niveau. Aucun escalier ou plan superposé n’est produit.
- Villa, patio central ouvert compté à part des surfaces intérieures, cabinet professionnel, aménagement d’un plateau libre. L et U avec un seul retrait au nord mesuré. L’aménagement ne reprend pas un relevé de murs ou de poteaux existants.
- Sur ces nouvelles familles, les modifications locales couvrent les verrous et les placards. Pour redistribuer les pièces, modifier le programme et recalculer. Sur les logements compatibles, le moteur peut déplacer des cloisons droites, ajuster des surfaces et certaines ouvertures. Il vérifie la proximité de la cuisine et de l’entrée. Le transfert libre d’une cuisine reste à étudier.
- Traitement par règles locales. Le module `structured_brief.py` prépare et compare des données structurées en mémoire. Aucun fournisseur, aucune clé, aucun appel externe. Une esquisse requiert une validation architecturale.

## Vérification et retour arrière

Exécuter `python scripts/architecture_benchmark.py --baseline /chemin/vers/v28/backend` avec les dépendances backend. Les deux arbres doivent être distincts. Les 12 scénarios incluent un refus, une collision injectée et une révision. Le contrôle séparé `scripts/studio_browser.py` utilise exclusivement une copie locale compilée pour l’API de test et des comptes fictifs. Les exemples de préproduction sont regroupés dans `backend/tests/design29.json`. Le diagnostic SMK29 hérite des garde-fous de préproduction, utilise les routes authentifiées et ne sauvegarde aucun dessin.

Aucune migration des études existantes. Les propositions doivent être recalculées après mise à jour. Pour revenir à la version précédente, rétablir les deux services sur la même révision antérieure. Conserver les études V2.9 et leurs exports. Un ancien moteur peut ne pas savoir réviser ces nouvelles géométries.
