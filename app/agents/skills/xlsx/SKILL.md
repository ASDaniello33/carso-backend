---
name: xlsx
description: >
  Playbook du classeur (.xlsx, .csv) avec les outils CARSO : lecture ciblée par
  feuille et par plage, production par `generer_document_professionnel` avec
  formules `data-formule`, formats `data-format` et graphiques, aide `classeur`
  pour les scripts. À charger dès qu'un tableur est l'entrée ou la sortie d'une
  tâche.
license: Complete terms in LICENSE.txt
---

# XLSX : lire et produire un classeur

Adapté du skill Anthropic `xlsx` (licence Apache-2.0, copie dans
`LICENSE.txt`). Chaque étape est un appel à un outil réel de CARSO.

## 1. Lire un classeur : la séquence

```text
lire_document(document_id)
  → get_document_structure(ancre, entity_id, document_id)   feuilles, dimensions, en-têtes
  → chercher_dans_document(document_id, mot_cle=["bénéficiaire", "Toliara"])
  → read_document_range(document_id, sheet="Feuille 1", from_index=1, to_index=30)
  → lire_element_document(document_id, element_id)          une feuille entière
```

| Règle | Pourquoi |
|---|---|
| Jamais le classeur entier d'un coup | une feuille de mille lignes sature le contexte |
| Cibler par `sheet` et par plage | `from_index` / `to_index` sont des lignes |
| Lire les formules en valeurs mises en cache | tu ne recalcules rien toi-même |
| Relire l'en-tête avant de citer une colonne | une colonne décalée fausse tout le propos |
| Un tableur à agréger se traite par script | voir `scripts-python`, pas de lecture ligne à ligne |

## 2. Produire un classeur : la séquence

```text
1. plan      : feuilles, colonnes, lignes de total, graphiques
2. HTML      : <style> + un <table class="data"> par feuille
3. appel     : generer_document_professionnel(format="xlsx", titre=…,
               contenu_html=…, theme="corporate", auteur=…)
4. relecture : `avertissements` du retour (formule, format, graphique)
5. correction: HTML modifié, nouvel appel
```

Toute valeur calculée porte une formule : un total, un écart, un taux, une
moyenne. La cellule affiche la valeur d'aujourd'hui, la formule vit dans le
fichier.

```html
<tr class="total"><td>Total</td>
    <td data-formule="=SUM(B3:B4)" data-format="devise:MGA">3 250 000</td></tr>
<tr><td>Écart</td>
    <td data-formule="=B4-B3" data-format="devise:MGA">750 000</td></tr>
<tr><td>Part</td>
    <td data-formule="=B3/B4" data-format="pourcentage">77 %</td></tr>
```

## 3. Mise en forme : attributs exacts

| Besoin | Ce qu'on écrit |
|---|---|
| Montant | `class="num" data-format="devise:MGA"` |
| Entier, décimal | `data-format="entier"`, `data-format="decimal"` |
| Taux, part | `data-format="pourcentage"`, valeur écrite en fraction |
| Date | `data-format="date"`, au format `AAAA-MM-JJ` |
| Ligne de total | `class="total"` ou `class="sous-total"` |
| Valeur hors cible | `class="alerte"` sur la ligne |
| Cellule en avant | `data-gras`, `data-fond="primaire"` (ou `doux`, `ok`, `alerte`) |
| Largeur de colonne | `data-largeur="24"`, en caractères |
| Renvoi de note | `data-renvoi="1"` |
| Feuille et cellule visées | `data-feuille="Budget" data-cellule="F4"` |
| Fusion | `colspan` / `rowspan` |

Les couleurs viennent des rôles du thème, jamais d'un code hexadécimal.

## 4. Graphique : ancre et déclaration

```html
<table class="data">…</table>
<figure data-graphique="repartition"></figure>
```

```json
{"id": "repartition", "type": "pie", "titre": "Répartition du budget",
 "labels": ["Formation", "Logistique"], "valeurs": [2500000, 750000]}
```

`pie` pour une répartition (6 parts au plus), `donut` pour une répartition avec
un total, `bar` pour comparer, `line` pour une évolution. Une spécification
inutilisable produit un avertissement et aucun graphique.

## 5. Autres routes

| Besoin | Route |
|---|---|
| Classeur simple, données fournies | `generer_document(document_spec, format="xlsx")` |
| Reprendre un tableau existant | `importer_tableau_xlsx` |
| Classeur écrit par un script | aide `classeur` : `classeur.ecrire_classeur('x.xlsx', 'Feuille', lignes)` |

Import de bénéficiaires : structure, mapping, aperçu, puis accord humain.
Aucune écriture en base avant cet accord. `.xlsm` (macros) est refusé.

## 6. Pièges

| Piège | Ce qu'il faut faire |
|---|---|
| Total recopié à la main | écrire `data-formule`, et laisser le moteur calculer |
| Formule qui cite une ligne décalée | compter les lignes sur le HTML final, en-tête compris |
| `data-format` inventé (`money`, `€`) | rester sur `devise:MGA`, `pourcentage`, `date`, `entier`, `decimal` |
| Pourcentage écrit `77` | écrire la fraction `0.77` |
| Ancre `data-graphique` vide ou mal nommée | l'`id` doit correspondre exactement à celui de la déclaration |
| Feuille sans tableau | le moteur exige au moins un `<table>` |
| Fichier d'un script non déclaré dans `livrables` | il n'est pas enregistré : le déclarer |
| Macro `.xlsm` à conserver | impossible : demander un `.xlsx` |

Aucune bibliothèque de tableur à installer, aucun tableur de bureau, aucune
conversion de format.

## 7. Contrôle avant de présenter

1. `avertissements` vide, ou chacun expliqué.
2. Chaque total, écart et taux porte sa `data-formule`.
3. Chaque chiffre vient d'une lecture ou d'une saisie de l'utilisateur ;
   sinon `(à compléter)`.
4. Une seule feuille par sujet, un titre en tête de chaque tableau.
5. `render_document` puis `proposer_telechargement_document` pour montrer le
   fichier.
