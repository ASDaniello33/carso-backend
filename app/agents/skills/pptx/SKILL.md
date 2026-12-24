---
name: pptx
description: >
  Playbook du diaporama (.pptx) avec les outils CARSO : une section HTML
  `class="slide"` par diapositive, notes en `aside.notes`, thème par variables,
  transitions et animations par attributs `data-*`, puis appel unique à
  `generer_document_professionnel`. À charger dès qu'une présentation, un
  diaporama ou un deck est demandé.
license: Complete terms in LICENSE.txt
---

# PPTX : construire une présentation

Adapté du skill Anthropic `pptx` (licence Apache-2.0, copie dans
`LICENSE.txt`). Chaque étape est un appel à un outil réel de CARSO : la
présentation se décrit en HTML, sans bibliothèque à installer.

## 1. La séquence

```text
1. plan       : liste des diapositives, une idée par diapositive
2. HTML       : <style> avec les variables :root, puis une <section class="slide"> par diapositive
3. appel      : generer_document_professionnel(format="pptx", titre=…,
                contenu_html=…, theme="corporate", auteur=…)
4. relecture  : lire `avertissements` et le nombre de diapositives du retour
5. correction : HTML modifié, nouvel appel
```

## 2. Anatomie d'une diapositive

```html
<section class="slide" style="background-color:#1a2332; color:#f1faee;
         font-family:Georgia">
  <h1>Le titre de la diapositive</h1>
  <p>Une phrase qui dit ce que la diapositive démontre.</p>
  <div style="display:grid; grid-template-columns:1fr 1fr; gap:24px">
    <div>Colonne de gauche</div>
    <div>Colonne de droite</div>
  </div>
  <aside class="notes">Ce que tu dis à l'oral, pas ce qui est écrit.</aside>
</section>
```

| Règle | Valeur |
|---|---|
| Une section = une diapositive | pas de diapositive sans titre `h1` ou `h2` |
| Puces par diapositive | 6 au plus, 180 caractères chacune |
| Chiffres clés par diapositive | 4 au plus |
| Tableau | 6 colonnes et 10 lignes au plus |
| Commentaire oral | dans `aside.notes`, jamais dans une zone affichée |
| Mise en colonnes | un `div` stylé devient une boîte native, sans image |

## 3. Transitions et animations : attributs exacts

Ces attributs se posent sur la `<section>` et sont lus par le moteur :

| Attribut | Valeurs acceptées |
|---|---|
| `data-transition` | `fade`, `push`, `wipe`, `cover`, `split`, `zoom`, `dissolve`, `cut` |
| `data-transition-speed` | `slow`, `med`, `fast` |
| `data-animation` | `fade`, `wipe`, `rise`, `zoom`, `appear` |
| `data-animation-trigger` | `auto`, `click` |
| `data-animation-duration` | millisecondes, `500` par défaut |
| `data-animation-delay` | millisecondes, `0` par défaut |
| `data-animation-stagger` | millisecondes entre deux éléments, `150` par défaut |

Une transition par section. Une animation pour l'élément qui doit attirer
l'œil. Trois effets qui se disputent valent moins qu'aucun.

## 4. Thème et ambiance

- thème moteur : `corporate` (institutionnel), `moderne` (tech, création),
  `nature` (agriculture, santé, environnement). Aucun autre nom n'est accepté.
- variables `:root` (`--primary`, `--accent`, `--soft`, `--fond`, `--texte`,
  `--police-titres`, `--police-texte`) : elles règlent toutes les diapositives.
- un `style="…"` sur une section change cette seule diapositive, pour un
  contraste voulu au milieu du deck.

Les palettes prêtes sont dans `theme-factory`, la méthode de composition dans
`design-anthropic`.

## 5. Pièges

| Piège | Ce qu'il faut faire |
|---|---|
| Diapositive sans titre | le moteur ne peut pas la nommer : donne un `h1` ou un `h2` |
| Contenu d'une section hors `<section class="slide">` | il n'entre dans aucune diapositive : tout mettre dans une section |
| Commentaire oral écrit à l'écran | le déplacer dans `aside.notes` |
| Transition sur chaque section | en garder une seule, la même pour tout le deck |
| Nom de palette passé à `theme` | refus du moteur : garder `corporate`, `moderne` ou `nature` |
| Plus de 6 puces | couper la diapositive en deux |
| Police distante (`@import`, CDN) | elle ne se charge pas : rester sur une police du système |
| Promettre un rendu | tu ne vois pas les diapositives : ne dis jamais que tu les as regardées |

## 6. Lire une présentation existante

La lecture d'un `.pptx` n'est **pas** supportée : `structure_document` (ou
`get_document_structure`) répond « Inspection non supportée pour .pptx ». Dis-le
à l'utilisateur au lieu d'appeler l'outil et de présenter un contenu inventé.
Ce qui reste possible : partir du modèle de l'organisation, et du contenu que
l'utilisateur donne dans la conversation.

## 7. Contrôle avant de présenter

1. `avertissements` vide, ou chacun expliqué.
2. Chaque diapositive porte un titre.
3. Chaque chiffre vient d'une lecture ; sinon `(à compléter)`.
4. Une seule palette, un seul accent dans tout le deck.
5. `render_document` puis `proposer_telechargement_document` pour montrer le
   fichier.
