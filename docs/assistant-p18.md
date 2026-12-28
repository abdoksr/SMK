# P18 · Précontrôle résidentiel

La direction du studio reste responsable de la validation. Les trois outils figurent dans le parcours guidé de l’Assistant plans. Les études, renvois et retours de maquette sont temporaires.

## Réglementation marocaine

1. Identifier commune, zone, tranche, lot, usage, référence du plan approuvé et note de renseignements. Vérifier la version et le périmètre, par exemple avec le [géoportail de l’Agence urbaine de Marrakech](https://aum.docurbainonline.com/index.php?lang=fr). Le lien n’envoie aucune information du projet.
2. Dans « Lire un PDF réglementaire », ouvrir le règlement local et vérifier la page d’origine. Seules des phrases simples et explicites dans un texte natif, rattachées à un article sans avertissement, peuvent proposer « Comparer ce seuil à l’esquisse ». Un renvoi seul n’applique aucun seuil. Un PDF public identifié dans le catalogue, un guide reconnu ou une page OCR restent des sources de lecture. Une autre édition ou un extrait peut être inconnu du catalogue.
3. Relire le seuil sur le document original, saisir sa valeur et identifier le règlement avec l’année d’édition. Vérifier le champ d’application, les exceptions, la méthode, l’unité et le sens de la comparaison avant de lier le seuil. Les indications explicites de commune, zone, tranche ou lot d’une page peuvent écarter une association. Leur absence laisse cette vérification à l’architecte. Aucune recherche automatique du zonage, de l’homologation ou des mises à jour n’est effectuée.
4. Comparer chaque variante. Les maxima portent sur la hauteur cumulée des niveaux, volume de terrasse compris, et le pourcentage d’emprise au RDC avec murs, hors vide ouvert au sol. Les minima portent sur la surface ou le petit côté du vide rectangulaire de cour et sur les retraits depuis les quatre bords d’une parcelle rectangulaire, vus depuis la rue. Utiliser une comparaison seulement si la définition locale concorde. La hauteur ne décrit ni acrotère ni cote altimétrique réelle. Une définition différente exige un contrôle manuel.
5. Relire toute contradiction. Un écart sur une limite liée, un conflit entre seuils ou une mesure impossible sur le dessin suspend le tracé. Les autres points non documentés restent visibles en étude provisoire. Une comparaison réussie ne vaut que pour cette mesure. Elle ne valide jamais l’ensemble du dossier.

Le PDF est traité sur le serveur du studio. Une empreinte du fichier, un extrait, l’article, la page et la ligne suivent la mesure. Une preuve de lecture puis une attestation distincte sont protégées par le serveur, liées au projet et au compte. Le changement de parcelle impose une nouvelle liaison. Lire un deuxième PDF conserve les extraits déjà attachés pour détecter les désaccords. Le changement de révision du lecteur invalide les attestations précédentes. La limite est de douze liaisons par étude. La protection atteste l’origine logicielle de l’extrait, sans authentifier la valeur juridique du document fourni.

Cadre de vérification documentaire · [loi relative à l’urbanisme, article 19, copie de travail](https://www.amdie.gov.ma/wp-content/uploads/2024/01/Loi-12-90.pdf#page=5). Vérifier la version en vigueur et les pièces propres au terrain auprès de l’autorité compétente. Aucun seuil national générique n’est déduit de cette référence.

## Lumière et ventilation naturelle

Dans chaque variante, ouvrir « Lumière et aération naturelles ». La lecture distingue une pièce ouvrant sur deux expositions, une liaison par passage libre et un trajet nécessitant une ou plusieurs portes intérieures ouvertes. Les trajets ne traversent ni un autre logement ni une chambre voisine. Les châssis fixes déclarés ne participent pas. Les autres fenêtres sont supposées ouvrantes pour ce test. Il faut vérifier le type de baie, l’intimité et les obstacles extérieurs sur site.

Le moteur peut ouvrir une baie de palier de 90 cm sur la cour. Il vérifie la présence d’un mur extérieur et l’approche intérieure, sans déplacement des pièces. La géométrie de visibilité en plan échantillonne une grille de 7 par 7 et trois points par baie. Les masques de patio en coupe supposent un plan à 0,80 m et un linteau à 2,10 m. Ces indicateurs ignorent notamment la météo, les coefficients de transmission, la pression du vent et les pertes de charge. Une ouverture sur cour n’assure aucun débit donné. Les sanitaires aveugles restent à étudier.

## Reprise Archicad

Voir [le protocole de recette sur poste](archicad-recette.md). Le fichier DXF et le rapport de quantités sont comparés dans le navigateur. Un écart de géométrie, un changement de calque ou une réécriture incompatible impose une relecture. Des quantités identiques ne garantissent pas la position ni le type de chaque objet. L’essai avec une installation Graphisoft reste séparé du banc automatisé.

## Reproduire hors ligne

Utiliser les dépendances du projet et deux copies de travail, dont P17 au commit d175ed3. Les commandes suivantes utilisent des scénarios fictifs et la lecture figée des sources publiques. Les essais de documents réels demandent les PDF d’origine et leur index de pages, non intégrés au dépôt.

```sh
cd backend
python verify_local18.py
python verify_quality17.py --draw /chemin/P17/backend | gzip > /tmp/avant.jsonl.gz
python verify_quality17.py --draw . | gzip > /tmp/apres.jsonl.gz
python verify_climate18.py /tmp/avant.jsonl.gz /tmp/apres.jsonl.gz
PYTHONPATH=. python tests/test_regulation_clues18.py /chemin/pages /chemin/pdf
cd ..
python scripts/archicad_roundtrip.py --baseline /chemin/P17
```

Le contrôle des 24 repères est ciblé sur des erreurs connues. Les deux pages témoins de chaque référence sont distinctes du rejeu des 1 596 pages archivées. Le banc historique conserve sa définition de la cour du scénario I01. Ne pas compter une mesure climatique sur un tracé comme réussite de ce scénario.
