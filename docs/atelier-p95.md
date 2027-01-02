# Atelier SMK · P86 à P95

Dans **Niveaux**, choisir **Studio SMK · Préférences de conception** ou comparer les quatre variantes, puis vérifier le programme. Confirmer pour afficher la géométrie. Le profil est facultatif. Il ne modifie aucun dossier antérieur. L’exemple public est une maison fictive issue de backend/tests/levels2.txt, à consulter dans /smk95/index.html.

## Huit étapes de conception et de dessin

- **P86** lie la variante au visa du programme, à la sauvegarde et aux modifications. Elle vise les maisons rectangulaires R+1 et R+2 gérées par Niveaux. Les surfaces, la cage et les accès restent contrôlés.
- **P87** vise 1 200 mm pour les dégagements, conserve les largeurs supérieures et essaie une autre volée si nécessaire. Compare les vis-à-vis des portes et déplace les baies compatibles. Mesurer la perte de surface avant de confirmer.
- **P88** cherche un WC adossé latéralement et une ligne de vue vers la vasque depuis le seuil. Contrôler les évacuations, le choix des appareils et la position du miroir en situation.
- **P89** place une douche au fond, si possible sur toute la largeur, avec une cible de 1 200 × 900 mm au minimum. Les deux vitrages laissent 900 mm d’accès dans les configurations compatibles. Une pièce en L peut nécessiter un receveur plus court.
- **P90** compare les pivots intérieurs gauche et droit en tenant compte des obstacles, de la circulation, du mur et de la vue. Les gonds se lisent du côté poussant. L’hypothèse des 90 cm de chambre porte sur la baie, avec 80 cm libres sur le témoin. En espace réduit, vérifier manuellement les options coulissantes ou ouvrant sur le dégagement.
- **P91** adosse la tête de lit à un mur plein et essaie des rangements de 55 ou 60 cm. Écrire « Cuisine ouverte » ou « Cuisine fermée » dans le programme selon le choix du client.
- **P92** expose neuf contrôles dans la vue et dans Revue.pdf. Les arbitrages de surface, les vues, le jour et la lecture à l’échelle demandent une validation humaine. Les cotes vérifiées automatiquement sont celles de l’enveloppe et des baies.
- **P93** sépare Client.pdf et Technique.pdf, conserve les planches combinées, les élévations et les fichiers d’échange. Les empreintes et le contrôle de retour restent actifs.

## Deux étapes 3D

- **P94** reporte les battants de portes, meubles et appareils de la géométrie contrôlée dans la maquette. La simulation de passage reste un test sur grille par niveau.
- **P95** ajoute le point de vue du seuil dans les salles d’eau compatibles et aligne la vasque, le miroir et la douche. La salle en L reste consultable en maquette. Le carnet compare deux rendus Cycles à cadrage identique avec la vue du seuil appliquée à la géométrie P85 pour le témoin. Les matières sont indicatives.

## Vérification

Depuis backend, lancer `python -m pytest -q tests/test_studio95.py tests/test_fittings90.py tests/test_wet88.py` puis `python verify_audit55.py --studio --jobs 2` avec les dépendances de test, dont IfcOpenShell. Depuis frontend, lancer `CI=true npm test -- --watchAll=false --runInBand` et `npm run build`.

Sur 26 programmes synthétiques (20 courants et 6 réservés), les échanges sont relus sur 64 niveaux. Deux programmes ont des alertes de conception. Dans specified-core, le palier atteint 1 130 mm pour conserver le programme. Dans separate-wc, la cuvette est adossée au fond et le recouvrement des portes opposées atteint 544 mm. L’absence d’alerte automatique ne remplace ni la revue d’agence, ni une validation réglementaire ou d’exécution.
