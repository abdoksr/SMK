# P15 · Réglementation marocaine

Dans Organisation, ouvrir le projet et l’Assistant plans. Déplier **Réglementation marocaine**. Le guide conserve les variantes et les deux modes P14. Les vérifications sont indicatives. Khaoula garde la validation architecturale.

1. Ouvrir la bibliothèque, choisir les références à relire et vérifier l’autorité, le champ territorial, le type d’usage, l’article, les annexes et la date applicable. Le [catalogue du Conseil régional du Centre](https://ordrearchicentre.org/lois-et-reglementation/) a été recoupé le 28 décembre 2026. Chaque fiche de `backend/regulations_ma.json` distingue la référence, la portée, la date de repérage et, quand elle est établie, une édition. Les 36 liens comprennent cinq relais institutionnels et une copie identique (11 et 13). Actualisation manuelle. Les liens externes ne s’ouvrent que sur action de l’utilisateur.
2. Pour consulter un texte, sélectionner un PDF de 16 Mio maximum, indiquer la première page puis lire par tranches de trois pages au maximum. Un scan rend la main après une page OCR. Sélectionner sa langue pour une lecture plus rapide et poursuivre avec le bouton de continuation. Le serveur traite les pages demandées en mémoire avec PDFium et Tesseract français/arabe. Le numéro est celui du fichier PDF, parfois différent du folio imprimé. Les repères et les citations restent à confronter à l’original, particulièrement pour les scans, colonnes et tableaux. Une empreinte identique permet de retrouver la fiche. Aucune dimension du catalogue ou d’un extrait OCR ne s’applique automatiquement à un terrain.
3. Utiliser l’import habituel pour le cahier du lotissement et le plan d’impact. Leurs circuits de preuve restent distincts. Préciser la commune, la zone, la tranche, le lot, le type, la note urbanistique et la référence du plan avec la page. Transcrire et confirmer les mesures seulement après relecture. La sélection d’une source du catalogue rappelle un contrôle. Elle ne vaut ni validation de l’applicabilité ni approbation du dossier.
4. Ouvrir les contrôles de chaque variante. Un contrôle comparé porte sur la mesure indiquée. Les pièces manquantes laissent une étude provisoire. Une contradiction bloquante retire le jeton de tracé et empêche l’export, jusqu’à résolution et nouvelle confirmation. Les dimensions sont rapprochées de la coupe R+2 et du vide sur cour. Le départ de cour commerciale, les limites de saillie et la largeur de voie restent soumis à la preuve locale. Les étages hors modèle, le calcul structurel, l’incendie, l’accessibilité et la thermique nécessitent encore une vérification métier.

## Recette

Installer les dépendances du serveur et les modèles Tesseract fra et ara. Le contrôle habitat réemploie les cas, la géométrie et les critères intacts de verify_p14, en contrôlant aussi l’exclusion d’une règle municipale étrangère au projet. Le cas de révision réemploie la méthode P14. Les PDF publics restent hors dépôt. Le banc requiert leurs empreintes exactes.

```sh
python backend/verify_p15.py --housing
python backend/verify_p15.py --pdf /chemin/vers/les/fichiers --before
(cd backend && PYTHONPATH=tests python -m unittest discover -s tests -p 'test_regulation*.py')
```

Les fichiers portent les numéros du registre de 01.pdf à 36.pdf, hors relais et doublon. P14 tente une lecture intégrale, commune aux deux modes. P15 reçoit chaque fichier complet dans chaque mode puis vérifie la page témoin annoncée dans PAGES. Distinguer format et taille, texte de cette page, présence d’un mot attendu, repères retrouvables et contrôle territorial. Cette mesure ne donne aucun taux de précision juridique. Les résultats de ce banc ne garantissent pas l’extraction exhaustive d’un document.

La recette distante est réservée à la préproduction épinglée au commit, à ses deux bases et à son hôte. Son accès requiert un jeton temporaire, expire après 45 minutes et n’accepte qu’une fois chaque fichier public reconnu. Le diagnostic ne lit aucun compte et n’écrit en base aucune donnée de projet. Après les essais, désactiver les variables de recette.

Sur Render, la variable optionnelle SMK_P15_BENCH reçoit uniquement le SHA public du commit testé, le temps de la recette sur le service de préproduction. Le constructeur exécute les deux modes sur le banc figé. Il ne lit que les PDF publics du catalogue dont les empreintes correspondent. Seules les métriques entrent dans cette image temporaire. Les fichiers non récupérés et les contre-essais passent ensuite par le service en ligne, une fois le calcul des logements terminé. Distinguer ces deux environnements pour les temps de réponse. Vider la variable et les paramètres de diagnostic après la recette.
