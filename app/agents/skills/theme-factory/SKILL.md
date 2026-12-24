---
name: theme-factory
description: >
  Playbook des dix palettes CARSO : choisir la palette selon le sujet, choisir
  la route (variables du moteur pour un document, accent `--carso-*` pour un
  artefact, CSS libre pour une affiche), appliquer, vérifier le contraste. À
  charger quand il faut choisir ou imposer une palette cohérente.
license: Complete terms in LICENSE.txt
---

# Palettes : choisir et appliquer

Adapté du skill Anthropic `theme-factory` (licence Apache-2.0, copie dans
`LICENSE.txt`). Les palettes sont conservées ; l'application est réécrite pour
les outils CARSO. Le résumé est aussi dans `design-anthropic` §5.

## 1. La séquence

```text
1. sujet     : secteur, public, support (affiche, document, présentation, artefact)
2. palette   : choisir dans le tableau §2, ou en construire une (§5)
3. route     : document → variables :root de contenu_html
               artefact → accent sur --carso-accent seulement
               affiche  → CSS libre dans le HTML de generer_affiche
4. application: écrire le bloc <style>, garder le thème moteur le plus proche
5. appel     : l'outil du support (generer_document_professionnel,
               render_artefact, generer_affiche)
6. contrôle  : contraste, un seul accent, cohérence avec les autres livrables
```

## 2. Les dix palettes

| Palette | Encre | Accent | Secondaire | Fond | Pour |
|---|---|---|---|---|---|
| Ocean Depths | `#1a2332` | `#2d8b8b` | `#a8dadc` | `#f1faee` | rapports, conseil, confiance |
| Sunset Boulevard | `#264653` | `#e76f51` | `#f4a261` | `#e9c46a` | événement, création |
| Forest Canopy | `#2d4a2b` | `#7d8471` | `#a4ac86` | `#faf9f6` | environnement, RSE |
| Modern Minimalist | `#36454f` | `#708090` | `#d3d3d3` | `#ffffff` | tech, architecture, données |
| Golden Hour | `#4a403a` | `#f4a900` | `#c1666b` | `#d4b896` | hôtellerie, artisanat |
| Arctic Frost | `#4a6fa5` | `#4a6fa5` | `#c0c0c0` | `#d4e4f7` | santé, tech propre |
| Desert Rose | `#5d2e46` | `#d4a5a5` | `#b87d6d` | `#e8d5c4` | mode, intérieur |
| Tech Innovation | `#ffffff` | `#0066ff` | `#00ffff` | `#1e1e1e` | lancement, numérique |
| Botanical Garden | `#4a7c59` | `#f9a620` | `#b7472a` | `#f5f3ed` | agriculture, alimentation |
| Midnight Galaxy | `#e6e6fa` | `#a490c2` | `#4a4e8f` | `#2b1e3e` | soirée, prestige |

Les polices d'origine ne sont pas reprises : seules les polices du système sont
disponibles. Une famille pour les titres, une pour le texte, ou une seule
famille en gras pour les titres.

## 3. Appliquer à un document ou une présentation

Le moteur professionnel accepte **trois** thèmes et rien d'autre : `corporate`
(bleu), `moderne` (violet), `nature` (vert). Ne passe jamais le nom d'une
palette à `theme` : le moteur refuse la valeur.

```html
<style>
  :root { --primary: #1a2332; --accent: #2d8b8b; --soft: #a8dadc;
          --fond: #f1faee; --texte: #1a2332;
          --police-titres: Georgia; --police-texte: Georgia; }
</style>
```

Ces variables s'appliquent aux quatre formats (PDF, DOCX, PPTX, XLSX). Garde le
`theme` le plus proche comme base, puis impose la palette.

Contraste : un fond clair appelle une encre foncée, et inversement. Palettes
claires : Arctic Frost, Modern Minimalist, Ocean Depths, Forest Canopy, Golden
Hour, Desert Rose, Botanical Garden. Palettes sombres : Tech Innovation et
Midnight Galaxy.

## 4. Appliquer à un artefact ou à une affiche

Un artefact du chat suit le thème clair ou sombre et les variables `--carso-*`.

- garde `--carso-fond`, `--carso-surface`, `--carso-texte` et `--carso-bord`
  du thème : le mode sombre reste lisible ;
- reporte seulement l'**accent** de la palette sur `--carso-accent` et
  `--carso-accent-texte` ;
- n'écris aucune couleur de fond en dur.

Une affiche est une image, pas un thème de l'application : la palette s'y écrit
librement en CSS, dans le HTML de `generer_affiche`.

## 5. Construire une palette pour un sujet précis

Si aucune palette ne convient :

1. choisir la famille d'intention (terre, eau, minéral, chaleur, nuit) ;
2. un fond, une encre, un accent, éventuellement un secondaire ;
3. vérifier le contraste en niveaux de gris ;
4. garder l'accent pour un seul rôle (titre, chiffre, bouton) ;
5. appliquer comme en §3 ou §4, puis relire le résultat.

## 6. Pièges

| Piège | Ce qu'il faut faire |
|---|---|
| Nom de palette passé à `theme` | garder `corporate`, `moderne` ou `nature` ; la palette va dans `:root` |
| Fond sombre avec encre sombre | inverser l'encre, vérifier en niveaux de gris |
| Deux accents qui se disputent | un seul accent par livrable |
| Palette recopiée d'une marque existante | en construire une (§5) |
| Couleur de fond en dur dans un artefact | laisser `--carso-fond` |
| Palette différente entre deux livrables du même dossier | réutiliser la même palette |
| `--soft` oublié | un bloc secondaire perd son fond propre |
| Police distante en complément | elle ne se charge pas : polices du système seulement |

## 7. Contrôle avant de présenter

1. La palette est nommée dans ta réponse.
2. Le `theme` de l'appel est `corporate`, `moderne` ou `nature`.
3. Un seul accent ; l'encre reste lisible sur le fond.
4. Aucune couleur d'interface en dur dans un artefact.
5. `avertissements` de l'outil vide, ou chacun expliqué.
