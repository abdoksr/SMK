# Interpréter un programme architectural

Écrire une pièce par ligne ou séparer les pièces par des virgules. Préciser les unités et la surface **par pièce**.

> Salon 24 m², cuisine 12 m², 2 chambres de 14 m² chacune, salle de bains 6 m². Prévoir un accès au jardin.

Cet exemple donne quatre lignes, cinq pièces et 70 m² demandés. L’accès au jardin reste à vérifier. Les dimensions explicites comme « 3,5 × 4 m » donnent une surface de 14 m². Elles restent dans les consignes pour vérifier les proportions du dessin. La surface du terrain, les totaux et les fragments non reconnus restent en relecture. Une quantité ambiguë, une surface approximative ou une fourchette exigent une vérification.

## Fonctionnement

Le moteur Python traite le texte en français ou en anglais dans SMK sans appeler de service externe. Il lit les nombres par des règles explicites. Le classement des libellés utilise un modèle supervisé du plus proche voisin appris au démarrage sur les exemples bilingues inclus dans brief_interpreter.py. Il compare les mots et les groupes de trois caractères par similarité cosinus pondérée TF-IDF. Une faible similarité suspend la proposition. Les groupes trop proches donnent « autre ». Les programmes du cabinet ne servent jamais à entraîner le modèle.

## Limites

- 4 000 caractères, 30 espaces au total et des noms limités à 64 caractères. Les surfaces exactes vont de 0,01 à 10 000 m² par espace au centième près.
- Le classement reste indicatif. Les noms rares, abréviations, formulations complexes et pièces composées peuvent produire des erreurs ou des omissions. Relire le programme initial, les quantités et les surfaces avant de dessiner.
- L’orientation, les accès, les niveaux, les voisinages et les dimensions imposées nécessitent une vérification manuelle. Aucun contrôle réglementaire, structurel ou de constructibilité n’est fourni.
