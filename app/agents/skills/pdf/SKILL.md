---
name: pdf
description: >
  Playbook du fichier PDF avec les outils CARSO : lire page par page,
  chercher, produire un PDF neuf, reprendre l'identité visuelle d'un modèle
  PDF. À charger dès qu'un fichier PDF est lu, résumé ou produit.
license: Complete terms in LICENSE.txt
---

# PDF : lecture et production

Adapté du skill Anthropic `pdf` (licence Apache-2.0, copie dans `LICENSE.txt`),
réécrit pour les outils réels de CARSO.

## 1. Lire un PDF : la séquence

```text
lire_document(document_id)
  → get_document_structure(...)   nombre de pages, unité = page
  → read_document_range(document_id, from_index=1, to_index=8)
  → chercher_dans_document(document_id, mot_cle=["montant", "échéance"])
```

| Règle | Pourquoi |
|---|---|
| L'unité est la **page**, à partir de 1 | un PDF a une pagination fixe |
| 5 à 10 pages par appel | une lecture pleine page sature le contexte |
| Note ce que chaque bloc apporte | un résumé de 40 pages se construit bloc par bloc |
| Vérifie les montants et dates sur le texte exact | l'ordre d'extraction trompe sur deux colonnes |

Cas réels :

| Cas | Ce que tu observes | Que faire |
|---|---|---|
| PDF scanné | pages vides à la lecture | dis-le, demande une version texte ; aucun OCR |
| PDF chiffré | refus de lecture | dis-le tel quel, ne tente pas de contourner |
| Tableaux larges | colonnes mélangées | cite la fiche documentaire pour les valeurs sensibles |

## 2. Produire un PDF : la séquence

```text
1. plan        : sections du document
2. HTML        : <style> + contenu, composants de `generation-document`
3. appel       : generer_document_professionnel(format="pdf", titre=…,
                 contenu_html=…, theme="corporate"|"moderne"|"nature",
                 orientation="portrait"|"paysage", auteur=…)
4. relecture   : `avertissements` du retour
5. correction  : HTML modifié, nouvel appel
```

Le PDF accepte tout le CSS courant : grilles, dégradés, `@page`, images.
Choisis `orientation="paysage"` dès qu'un tableau dépasse six colonnes.
Seules les polices du système sont disponibles : `@import` et CDN ne chargent
rien.

## 3. Un modèle PDF d'organisation

```text
1. analyze_document_reference(modele_document_id)   polices, couleurs, marges
2. generer_document_professionnel(modele=<référence>, …)
```

La sortie reprend l'ambiance, pas la structure : couverture, en-têtes, pieds et
numérotation du modèle ne sont pas reproduits. Dis-le avant de générer. Si le
client exige l'identique, demande son modèle DOCX et suis `modele-organisation`.

## 4. Ce que l'outillage ne fait pas

Fusion, découpage, rotation, filigrane, extraction d'images, remplissage
AcroForm, chiffrement, OCR, rendu image des pages. Si l'utilisateur demande un
de ces gestes : dis qu'il n'est pas disponible, propose une lecture ciblée ou un
nouveau document.

## 5. Contrôle avant de présenter

1. `avertissements` vide, ou chacun expliqué.
2. Chaque valeur citée vient d'une page lue, pas d'une impression.
3. Aucun « copie exacte » annoncé pour un modèle PDF.
4. `render_document` et `proposer_telechargement_document` pour montrer le
   fichier.
