# Plans meublés et plans cotés

Dans **Organisation → Projets → Assistant plans → Plusieurs niveaux**, vérifiez le programme, confirmez-le, puis choisissez **Tracer tous les niveaux**. Une étude rouverte affiche aussi le sélecteur. Pour la télécharger, cochez l’autorisation d’export de la version enregistrée.

- **Présentation** affiche le mobilier, les revêtements indicatifs et les dimensions générales.
- **Technique** place les cotes à l’extérieur du plan et atténue le mobilier. Les projections strictement identiques sont regroupées sur la feuille. Les dimensions natives restent distinctes dans le DXF.
- **Classique** garde les repères et l’affichage interactif d’origine.

Sélectionnez l’étage, puis le style. **Agrandir la planche** permet de parcourir le dessin sur un petit écran. Les boutons PDF, PNG et DXF utilisent la vue active. **PDF · Tous les niveaux** produit un dossier A3 avec tous les plans meublés, puis tous les plans cotés. Le dossier comprend quatre pages pour un R+1 et six pour un R+2. L’IFC conserve le modèle d’étude.

Pour chaque paire, les deux vues gardent le même cadrage et la même échelle. Imprimez en A3 à 100 % et vérifiez l’échelle indiquée. Une enveloppe plus grande peut nécessiter une autre échelle. Pour l’exemple de 10,60 × 8,80 m, les six vues sont au 1/50. Le mobilier de présentation est indicatif, y compris le coin repas ajouté lorsque son implantation est possible. Ces dessins sont des esquisses à vérifier avant tout usage en exécution.

## Compatibilité

Les plans d’architecture, révisions et studios disposant de contours et de symboles vérifiables partagent le même moteur graphique. Les plans avec cour ou contraintes de hauteur conservent leur cartouche spécialisé. Les anciens modèles sans données suffisantes gardent leur affichage classique. Les diagrammes de surfaces et les plans importés suivent leurs propres parcours.

Les aperçus SVG sont produits uniquement pour une géométrie validée et ne sont pas stockés en base. Les routes d’export gardent le mode classique lorsqu’aucun paramètre n’est fourni. Le paramètre de requête `sheet_style` accepte `presentation`, `technique` et `classic`. La valeur `both` est réservée au PDF de plusieurs niveaux. Une vue demandée qui ne peut pas être vérifiée bloque l’export. La lecture d’une étude enregistrée reste soumise aux autorisations et au contrôle d’intégrité.

## Vérifications locales

Dans `backend`, avec les dépendances du service et des tests installées, exécuter `PYTHONPATH=.:tests python -m unittest test_plan_sheets26 test_plan_sheet_routes26`. Dans `frontend`, exécuter `CI=true npm test -- --watchAll=false --runInBand` puis `npm run build`.
