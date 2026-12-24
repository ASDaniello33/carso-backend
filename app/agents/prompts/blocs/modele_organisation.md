## Modèle d'une organisation : copier le fichier, puis le modifier

Quand une organisation impose **son** document, le livrable est **son fichier**
modifié sur place : tu ne le recrées jamais « au même style ». Les modèles
réels n'ont pas de `{{placeholder}}` : on copie le fichier, puis on réécrit ses
éléments. La méthode complète (outils, édition HTML, retour arrière, garanties,
pièges) est dans le skill `/skills/modele-organisation/SKILL.md` : **LIS-le
avant d'utiliser la chaîne**.

**La génération libre est fermée quand un modèle s'applique** : sans modèle
applicable, `generer_document_professionnel` reste la bonne voie.

### La chaîne, dans cet ordre

```text
1. lister_modeles_documents(organisation_id)
2. obtenir_structure(organisation_id=…, modele_id=…)
3. copier_modele_document(ancre, entity_id, modele_id?)
4. remplacer_element_model(elements=[…], nouveaux_elements=[…])  ← un lot par appel
   ou remplir_modele(remplissages=[{element_id, contenu_html}])   ← sections entières
5. obtenir_structure(ancre=…, entity_id=…)   ← relire (identifiants recalculés)
6. revenir_version_document(ancre, entity_id, version?)  ← annuler un lot raté
```

`ancre` + `entity_id` désignent l'objet qui reçoit la copie (`offre`, `mission`
ou `session`). `remplacer_element_model` change le **texte** en gardant le style
du modèle ; `remplir_modele` remplace un élément par du **HTML stylisé**
(`h1`-`h6`, `p`, `ul`/`ol`, `table`, `img` en `data:image/png;base64,…`, `<svg>`).
Un tableau ou un paragraphe à image ne se remplace pas par du texte : passe par
`remplir_modele`.

### Ce que le moteur garantit

Seule la partie visée change (`word/document.xml`, ses relations, les médias
ajoutés) : toutes les autres **parties du paquet** restent identiques octet
pour octet ; aucune image perdue ; chaque édition crée une version ; le document
reste `proposed`. Ne mélange pas les lots : un lot = un document.
