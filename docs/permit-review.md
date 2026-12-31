# Revue du permis de construire au Maroc

Dans **Organisation → Projets → Assistant plans → Plusieurs niveaux**, validez le programme et affichez les niveaux. Ouvrez **Permis de construire · Maroc** sous les planches. La fiche de travail aide le cabinet à préparer sa revue. L’architecte reste responsable de vérifier les documents, leurs versions, les règles applicables au lot et les formalités auprès des services compétents.

## P29 · Comparer les mesures à des seuils documentés

1. Précisez la commune, le lot et la zone lus sur les documents en vigueur. Renseignez la surface du terrain en m², le statut foncier et les travaux. L’emprise seule ne détermine ni les limites de propriété ni les reculs.
2. Pour la hauteur, ajoutez en mètres la cote signée du RDC par rapport au repère prescrit et le supplément de toiture au-dessus de la pile des étages. Saisissez explicitement zéro si nécessaire. Vérifiez la coupe et la méthode locale de mesure avant de comparer.
3. Saisissez un seuil dans l’unité affichée. Sélectionnez **Document local** ou **Texte national**, indiquez le document, sa version, sa page ou son article. Relisez le périmètre, la définition de la grandeur et les exceptions sur la pièce originale avant de confirmer la ligne. Par exemple, un maximum de deux étages au-dessus du rez-de-chaussée ne se recopie pas comme deux niveaux en incluant le RDC.
4. Traitez les écarts. Un résultat favorable ne concerne que la comparaison numérique avec la valeur saisie. Un seuil absent ou une référence incomplète ne produit aucune conclusion. Les comparaisons portent sur une référence par ligne. Pour plusieurs prescriptions ou des définitions différentes, étudiez-les séparément. La grille ne résout pas la hiérarchie des textes.

### Reprise d’un extrait

**Relever des seuils dans un extrait français** reconnaît des lignes complètes et explicites du même article. Le cabinet peut saisir par exemple « Giron minimal = 28 cm » et « Largeur minimale de volée = 1 m ». Ces valeurs de démonstration sont converties en 280 mm et 1 000 mm. L’outil reconnaît également la hauteur maximale, la hauteur maximale de marche, le taux maximal d’emprise au sol en pourcentage et le nombre maximal de niveaux exprimé en entier. La saisie du rapport brut cumulé reste manuelle.

Le transfert des lignes est suspendu en cas de doublon, condition, unité incompatible ou formulation inconnue. La transcription traite un extrait de 1 400 caractères au maximum, sans envoi du texte au serveur. Elle n’analyse pas les clauses absentes de l’extrait. La page, la version et la portée doivent être renseignées avant transfert. Les confirmations antérieures des lignes remplacées sont retirées. L’extrait lui-même n’est ni conservé dans le brouillon ni imprimé.

### Hypothèses et unités

- L’emprise est le produit des dimensions extérieures du RDC rectangulaire. Le cumul brut multiplie cette emprise par le nombre de niveaux superposés. Les deux valeurs sont calculées sans déduction de trémie, d’escalier, de mur ou autre surface. Les ratios sont présentés en pourcentage pour l’emprise, et comme quotient pour le cumul des surfaces. Ils ne constituent pas automatiquement les coefficients réglementaires du lot.
- La hauteur comprend un intervalle complet par niveau, y compris au dernier, puis les deux corrections explicites. Une pile incohérente, un repère manquant ou un terrain inférieur à l’emprise suspendent les mesures concernées.
- Les escaliers sont évalués sur les volées montantes. Le contrôle utilise la largeur minimale, le giron minimal et le plus grand rapport entre hauteur d’étage et nombre de marches, en millimètres. Les mains courantes, les finitions, l’échappée et l’accessibilité demandent une vérification spécifique.
- Les calculs comparent des produits entiers avant arrondi à l’écran. Jusqu’à trois décimales sont acceptées avec un point ou une virgule. Une modification du site efface les confirmations. Une modification du seuil ou de sa référence annule la confirmation de cette ligne.

## P34 · Suivre les pièces

**Pièces du dossier** propose trois groupes de travail selon les informations saisies. Le statut foncier change la pièce de délimitation à examiner. En construction neuve, la ligne sur les autorisations antérieures disparaît. Pour chaque pièce relue, indiquez une référence interne. Motivez toute exclusion disponible. Les points sans justification restent ouverts. Le nombre de points traités ne mesure ni la conformité du projet ni la recevabilité du dossier.

- **Fiche imprimable** télécharge un document HTML autonome. Ouvrez-le dans un navigateur puis imprimez-le, ou choisissez une sortie PDF. Les mesures, hypothèses, seuils, références, écarts et points en attente sont réunis sur la fiche. La grille n’envoie rien à l’administration.
- **Brouillon JSON** conserve les saisies sur le poste dans un fichier en clair. Gardez-le en lieu sûr et évitez les données personnelles. Le bouton **Reprendre** accepte une fiche SMK de 64 Kio au plus pour ce même projet et cette même géométrie. Un décalage d’ouverture invalide le rapprochement. L’empreinte détecte les changements et ne prouve pas l’authenticité du fichier. Les notes sont reprises, mais les comparaisons et les pièces positives nécessitent une nouvelle confirmation.
- Les saisies restent indépendantes de la sauvegarde des niveaux. Enregistrez le brouillon avant de quitter l’étude. La fiche et le brouillon suivent l’autorisation d’export de l’étude. Les liens externes s’ouvrent uniquement à la demande.

### Références de travail

Le cabinet adapte la grille selon les textes et pièces en vigueur, la commune et la nature de l’opération. Le [guide des procédures 2025, § 3.5.1 et 3.5.2](https://www.auejsb.ma/sites/default/files/2026-09/Guide-Procedures-Relatives-Autorisations-Urbanisme-2025-Fr.pdf#page=38) sert de base documentaire à la liste indicative. Le contrôle des reculs et la rubrique des pièces locales complètent la revue interne. Consultez [Taamir](https://taamir.gov.ma/) pour la note de renseignements et [Rokhas](https://rokhas.ma/) pour la démarche et la liste du dossier concerné.

## Essai reproductible

Dans le dossier frontend, lancez `CI=true npm test -- --watchAll=false --runInBand PermitReview.test.js`. Sur le R+2 fictif de 10,60 × 8,80 m, l’emprise est de 93,28 m² et le cumul brut de 279,84 m². Sur 200 m² de terrain fictif, les ratios bruts sont de 46,64 % et 1,3992. À titre d’essai seulement, entrez une limite de 9 m, un décalage de 0 m et un supplément de 0,001 m. Après confirmation d’une référence de démonstration, l’écart affiché doit être de 0,001 m. Changez la page de référence puis vérifiez que la comparaison demande une nouvelle confirmation.
