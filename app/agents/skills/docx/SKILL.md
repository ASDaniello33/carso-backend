---
name: docx
description: >
  Playbook du fichier Word (.docx) avec les outils CARSO : lire par éléments,
  créer par `generer_document_professionnel`, reprendre le modèle DOCX d'une
  organisation par copie puis édition. À charger dès qu'un document Word est
  demandé, lu ou corrigé.
license: Complete terms in LICENSE.txt
---

# DOCX : lecture, création, modèle

Adapté du skill Anthropic `docx` (licence Apache-2.0, copie dans
`LICENSE.txt`). Chaque étape ci-dessous est un appel à un outil réel de CARSO.

## 1. Lire un DOCX : la séquence

```text
lire_document(document_id)
  → get_document_structure(ancre, entity_id, document_id, niveau="resume")
  → chercher_dans_document(document_id, mot_cle=["total", "Toliara"])
  → read_document_range(document_id, from_index, to_index)
  → lire_element_document(document_id, element_id)
```

| Règle | Pourquoi |
|---|---|
| L'unité de lecture est l'**élément** (paragraphe ou tableau), pas la page | Word n'a pas de pages fixes : `get_document_structure` renvoie `elements` |
| Cinq à dix éléments par appel en lecture longue | une plage trop large noie le contexte et masque le passage utile |
| Un mot-clé par grande idée, en une liste | un appel de recherche remplace six |
| Relis `hit['relire']` avant de citer | un extrait de recherche est tronqué |
| `read_file` sur un document métier | ne trouve rien : il ne lit pas le stockage documentaire |

Un tableau d'un DOCX se lit comme **un** élément : `lire_element_document`
rend ses lignes ; cite la ligne, pas « le tableau ».

## 2. Créer un DOCX : la séquence

```text
1. plan       : h1/h2 du document, décidé avant d'écrire
2. HTML       : <style> + contenu, composants de `generation-document`
3. appel      : generer_document_professionnel(format="docx", titre=…,
                contenu_html=…, theme="corporate", auteur=…)
4. relecture  : lire `pages` et `avertissements` du retour
5. correction : changer le HTML et rappeler l'outil (nouvelle version)
```

Format court : 3 pages ou moins, `action` absente (un seul appel).

Format long : plus de 10 pages, `action="demarrer"` avec `plan`, puis
`action="section"` par partie, puis `action="finaliser"`. Voir
`generation-document` §2 bis pour les bornes de caractères.

Variables `:root` utiles dans `contenu_html` :

```html
<style>
  :root { --primary: #1a2332; --accent: #2d8b8b; --soft: #a8dadc;
          --fond: #f1faee; --texte: #1a2332;
          --police-titres: Georgia; --police-texte: Georgia; }
  @page { margin: 12mm 15mm; }
</style>
```

`<script>`, `<iframe>` et `<form>` sont retirés. Le CSS est nettoyé
(`@import`, `javascript:`, `url(file:)`).

## 3. Reprendre le modèle DOCX d'une organisation

La chaîne est une copie, jamais une reconstruction :

```text
1. chercher le modèle         (documents de type modèle, du client)
2. analyze_document_reference (styles, polices, marges du modèle)
3. get_document_structure     (element_id du modèle)
4. copier_modele_document     (copie dans l'objet métier : mission, session…)
5. édition sur la COPIE :
     remplacer_texte_modele(element_id, texte)      style du paragraphe gardé
     remplir_modele(element_id, html)               titre, liste, tableau, image
6. get_document_structure de la copie  (les element_id ont changé)
7. lot suivant
```

| Piège | Ce qu'il faut faire |
|---|---|
| Les `element_id` changent après chaque édition | relire la structure entre deux lots |
| Un tableau du modèle | se remplit par `remplir_modele`, jamais par remplacement de texte |
| Un modèle PDF | pas de copie possible : identité visuelle seule, voir `pdf` §3 |
| Une image du modèle | reste dans la copie ; ne la réinsère pas |
| Un logo recréé | jamais : il vit dans la copie |

## 4. Ce que l'outillage ne fait pas

- `.doc` ancien : pas de conversion. Demande un `.docx`.
- Commentaires Word, suivi des modifications : absents. Ne les promets pas.
- Rendu image de la page : absent. Tu ne vois pas le document, tu lis les
  avertissements.

## 5. Contrôle avant de présenter

1. `avertissements` vide, ou chacun expliqué.
2. Chaque chiffre du document vient d'une lecture ; sinon `(à compléter)`.
3. Un seul H1 par section, aucune section sans titre.
4. `pages` cohérent avec la longueur demandée.
5. `render_document` puis `proposer_telechargement_document` pour montrer le
   fichier.
