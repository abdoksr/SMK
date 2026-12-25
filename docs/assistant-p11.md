# Assistant plans · Lecture guidée et études avec cour

## Utilisation

Dans Organisation, ouvrir un projet puis Assistant plans. Décrire le terrain et le logement en une phrase, joindre si besoin un cahier PDF et choisir **Démarrer le dialogue**. Il est aussi possible de commencer par le PDF seul. L’ancienne analyse chiffrée, le mode Plusieurs niveaux et la reprise DXF restent disponibles.

SMK présente le terrain compris, demande le lot et propose de relire la ligne du tableau quand une image existe. Vérifier la tranche, la surface et le caractère commercial. Un numéro répété exige une vérification humaine. Une surface seule ne permet pas d’attribuer un lot. Les lignes sont des candidates issues de la lecture du document. Les codes incertains nécessitent la relecture du type.

Donner la façade sur rue. Confirmer une cote écrite avec une barre oblique et le côté de la cour vu depuis la rue. Sans plan d’impact, choisir **Non, étude provisoire**. Avec des mesures tirées du plan, comparer les cotes et le coin. Toute divergence bloque le dessin. Le programme détaillé et les hypothèses sont soumis à confirmation avant tout aperçu ou export. Le refus d’une hypothèse conserve les réponses précédentes pour permettre une correction.

## Ce que vérifie le moteur

- Le profil de lecture cible des cahiers de lotissement en français et des tableaux quadrillés droits. Les pages scannées ou hybrides sont lues sur le serveur par PDFium, Pillow, NumPy et Tesseract. La source et la page sont affichées à côté des règles reconnues. Un plan de situation ne permet pas de reconstituer les limites.
- Le générateur guidé traite une parcelle rectangulaire en R+2, une cour arrière gauche ou droite, une cage commune et une terrasse accessible. Le RDC peut accueillir un commerce indépendant. La cour commerciale commence au niveau extrait du cahier. Le modèle actuel accepte le départ commercial au premier étage.
- Les dimensions supposées sont présentées avant le dessin. Le calcul de coupe ajoute une épaisseur de dalle hypothétique à la hauteur sous plafond commerciale et inclut le volume de toiture dans le plafond global. Cette convention prudente et les hauteurs libres doivent être revues par l’architecte. La surface des pièces non imposées est calculée sur les polygones proposés.
- Les contrôles portent sur les accès, la cage, les pièces d’eau superposées, les dégagements, le mobilier et le contour du vide à chaque niveau. Un étage non résolu écarte la variante entière. Les fichiers sont produits par les exporteurs natifs SMK et portent la mention d’étude provisoire.
- La reconnaissance de texte libre est déterministe et limitée. Une contrainte non reprise dans le résumé doit être signalée avant validation. Les règlements rédigés autrement, les parcelles irrégulières, les programmes sur mesure hors de cette famille et les plaques illisibles nécessitent une étude séparée. Vérifier manuellement l’implantation exacte du plan d’impact, les hauteurs, les murs séparatifs, l’ordonnancement, le mitoyen, les saillies, l’échappée, la ventilation et la mezzanine. Saillies et mezzanine ne sont pas dessinées. Khaoula garde la validation finale.

## Traitement des fichiers

Les routes sous `/api/org/projects/{pid}/design/guide` exigent la direction et le droit sur le projet. L’import et le recadrage sont limités à 8 Mio et 60 pages. L’original reste dans l’onglet pour les recadrages. Un processus isolé sans les secrets de l’application décode la copie en mémoire sous limites de durée et de taille. Aucun stockage du PDF ou de l’étude en base. Le reçu chiffré et authentifié, limité à une heure, est lié à l’utilisateur et au projet. Recharger l’onglet efface le travail guidé. Télécharger les planches avant de le fermer.

La confirmation est liée aux réponses, au mode et à la géométrie vérifiée. L’API recalcule la sélection pour le SVG, le PDF A3 et le DXF en millimètres. L’affichage seul ne donne pas d’autorisation administrative de construire.

## Recette

Depuis backend avec les dépendances du conteneur et de test, exécuter `PYTHONPATH=tests python -m unittest test_guide test_guide_check test_guide_files test_lot_document test_stepped_levels`. Rejouer le banc de non-régression depuis la racine par `python scripts/verify_p10.py comparaison.csv`. La commande renvoie 1 si un cas reste en échec. Comparer cas par cas à entrées identiques.

Pour une vérification privée ponctuelle sur le service de préproduction, le mécanisme de recette existant peut armer le contrôle de guide_check sur la seule révision désignée. Il exige un jeton aléatoire et une empreinte indépendante de la totalité du paquet de test. Les deux empreintes sont transmises dans le sélecteur de recette. Une seule exécution durant dix minutes. Le compte rendu ne contient que des compteurs et des durées. Aucun accès aux comptes ou aux projets. Hors de cette configuration et de cet hôte, les deux routes de mesure sont absentes. Désarmer après vérification. Ne jamais ajouter le paquet privé, le jeton ou le PDF au dépôt.
