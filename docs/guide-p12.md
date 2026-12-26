# Assistant plans — P12

## Parcours d'étude R+2

1. Importer le cahier des charges (facultatif) et, indépendamment, le plan d'impact PDF / PNG / JPEG (8 Mio, 4 pages maximum pour le plan d'impact). Les fichiers sont lus localement dans un processus borné, sans API externe ni conservation sur disque.
2. Confirmer la ligne de lot et les hypothèses. La lecture du plan d'impact extrait les cotes **explicitement légendées** avec leur numéro de page et la source (texte/OCR). Elle ne reconstitue pas les limites cadastrales à partir des traits. Une incohérence bloque la proposition ; une lecture partielle est déclarée. Seul l'architecte peut valider l'original.
3. Une fois les questions traitées, comparer A/B/C par niveau : circulation, surfaces humides, rangement, fenêtres donnant sur la cour. La recherche essaie les distributions compactes et ne conserve que des plans passant les contrôles géométriques existants.
4. Avant ou après le tracé, modifier la demande dans le champ de correction : « 2 chambres », « terrain 8 × 10 m », « cour au fond à droite », « cour 3 × 4 m », « façade sur rue de 8 m » ; plusieurs clauses peuvent être reliées par « et ». Seules les réponses encore applicables sont reprises. Toute modification oblige à confirmer les hypothèses et le plan à nouveau. Un texte non reconnu est signalé.
5. Tracer puis télécharger PDF ou DXF de chaque niveau. Le diagramme des niveaux indique les hauteurs sol à sol, le départ du vide de cour et les altitudes. Ce n'est pas une coupe constructive.

## Limites

- Le plan d'impact réel, les cotes et le visa restent indispensables. Aucune conformité réglementaire, déduction de parcelle sur image muette, ventilation réglementaire, échappée d'escalier, structure, mezzanine ou saillie n'est certifiée.
- Les modifications conversationnelles guidées concernent la famille R+2 avec cour ; utiliser le programme détaillé pour les autres familles.
- Les variantes peuvent encore partager le noyau vertical. Une disposition différente n'est pas garantie si les contraintes l'interdisent.
- Les contrôles DXF sont automatiques (unités, géométrie, calques) ; l'aller-retour dans Archicad et AutoCAD doit être effectué sur un poste équipé.
- Le banc P10 (60 demandes × deux modes) reste gelé. La distribution de villas à patio explore désormais une occupation différente de la tolérance **existante** de galerie lorsque la répartition proportionnelle échoue.
- La déduplication OCR se limite aux pixels identiques des chiffres sur une page ; aucun numéro de lot n'est déduit de sa séquence. Si la lecture demeure douteuse, vérifier la source, sans inventer une ligne.

## Recette hors ligne (données synthétiques)

Depuis la racine, `python scripts/verify_p10.py /tmp/smk-p12.csv` (nouveau fichier).
Depuis backend, `python -m unittest tests.test_impact_document tests.test_guide_revision tests.test_p12_receipts tests.test_stepped_levels tests.test_guide_files tests.test_extended_layout tests.test_lot_document`.
L'analyse du cahier des charges privé se fait séparément et ne commite aucun fichier client.
