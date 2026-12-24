---
name: canvas-design
description: >
  Playbook de l'affiche et du visuel CARSO : intention en deux mots, palette,
  typographie système, HTML et SVG inline, images réelles par `data-image`,
  rendu par `generer_affiche`, affichage par `afficher_image`. À charger avant
  une affiche, un logo, un visuel, un bandeau.
license: Complete terms in LICENSE.txt
---

# Affiche et visuel : produire une image

Adapté du skill Anthropic `canvas-design` (licence Apache-2.0, copie dans
`LICENSE.txt`). L'outil réel rend du HTML et du CSS en PNG : aucun générateur
d'images, aucun fichier local.

## 1. La séquence

```text
1. intention : un nom en deux mots, ce qui est grand, ce qui est rare
2. contenu   : le mot principal, une phrase courte, une information utile
3. palette   : theme-factory, ou 3 à 5 couleurs dont un seul accent
4. HTML      : <style> puis un corps de largeur fixe, marges franches
5. images    : data-image="photo" dans le HTML, à déclarer dans `images`
6. appel     : generer_affiche(html=…, width=1080, scale=2,
               images=[{id: "photo", document_id: "…"}],
               nom_fichier=…, ancre=…, entity_id=…)
7. relecture : lire `avertissements` — image retirée, réduction, débordement
8. affichage : afficher_image avec le document_id du retour
9. correction: HTML modifié, nouvel appel
```

## 2. Contrat de `generer_affiche`

| Paramètre | Règle |
|---|---|
| `html` | page complète : `<style>` puis le contenu. Obligatoire |
| `width` | largeur en pixels, **obligatoire** (par exemple 1080) |
| `height` | **omis** : la hauteur suit le contenu |
| `scale` | `2` pour un export net |
| `images` | chaque `data-image="id"` du HTML a son entrée `{id, document_id}`, `document_id` venant de `lire_image` |
| `nom_fichier`, `ancre`, `entity_id` | comme pour tout livrable déposé |

Le retour porte le `document_id` réel de l'image : c'est lui que
`afficher_image` affiche dans le fil.

## 3. Construire le HTML

- `<style>` en tête, `body { margin: 0 }`, un bloc de largeur fixe en pixels ;
- flexbox, grid, dégradés, ombres et coins arrondis sont permis : tout le CSS
  est rendu ;
- palette : 3 à 5 couleurs, une seule d'accent (`theme-factory`) ;
- typographie : polices du système uniquement, échelle franche ;
- marges franches sur les quatre côtés : aucun texte ne touche le bord ;
- SVG inline : `viewBox` obligatoire, `<title>`, couleurs explicites,
  primitives `rect`, `circle`, `path`, `line`, `text`. Pas de `<script>`, pas de
  `<foreignObject>`, aucune ressource distante ;
- image réelle : `data-image` plus le paramètre `images`, jamais un chemin
  local, jamais une URL distante, jamais un base64 recopié à la main.

Une affiche est un objet visuel : environ 90 % de design, 10 % de texte. Un très
grand mot, une phrase courte, une information utile. Jamais un paragraphe.

## 4. Autres visuels

| Visuel | Contrat |
|---|---|
| Bandeau, vignette, visuel de diapositive | même contrat, `width` adaptée |
| Tableau de bord illustré | une question par écran, hiérarchie tuile, graphique, tableau, sources visibles |
| Logo | formes simples en SVG, testé en petit ; aucune copie d'un logo existant |

## 5. Pièges

| Piège | Ce qu'il faut faire |
|---|---|
| `width` absent | appel refusé : la largeur est obligatoire |
| `height` imposée | le contenu est rogné : laisser la hauteur suivre |
| `data-image` sans entrée dans `images` | l'image est retirée, un avertissement le signale |
| Chemin local ou URL d'image | refusé : les images passent par le stockage CARSO |
| Base64 recopié à la main | illisible et fragile : utiliser `lire_image` puis `document_id` |
| `<script>` ou `<foreignObject>` dans le SVG | non rendu : le retirer |
| Texte qui touche le bord | augmenter la marge, réduire le texte |
| Police distante | elle ne se charge pas : polices du système seulement |
| Affiche chargée en paragraphes | couper : un grand mot, une phrase, un chiffre |
| Chiffre inventé | valeur lue, ou `(à compléter)` |

Aucun modèle d'image génératif : l'image est un rendu de ton HTML et de ton CSS.
Ne promets pas un dessin ou une photo que tu ne produis pas.

## 6. Contrôle avant de présenter

1. `avertissements` vide, ou chacun expliqué (image retirée, réduction).
2. `width` présent, `height` absente, `scale="2"`.
3. Chaque `data-image` a son entrée dans `images`.
4. Un seul point focal, un seul accent, rien ne touche le bord.
5. Chaque mot est utile ; chaque chiffre est lu ou `(à compléter)`.
6. `afficher_image` avec le `document_id` du retour. Tu n'as pas vu le PNG :
   dis que le fichier est déposé, jamais qu'il « rend bien ».
