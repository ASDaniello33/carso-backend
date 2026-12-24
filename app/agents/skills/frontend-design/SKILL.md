---
name: frontend-design
description: >
  Playbook de direction visuelle d'une interface CARSO (artefact interactif du
  chat, page HTML, tableau de bord) : séquence de `render_artefact` et
  `corriger_artefact`, variables `--carso-*`, typographie, hiérarchie, pièges
  du rendu étroit, contrôle avant de présenter. À charger avant d'écrire le
  HTML et le CSS d'une interface.
license: Complete terms in LICENSE.txt
---

# Interface : direction visuelle et rendu

Adapté du skill Anthropic `frontend-design` (licence Apache-2.0, copie dans
`LICENSE.txt`). Texte, HTML et CSS purs, hors ligne, sans bibliothèque
d'interface. Le contrat technique (largeur, interactions, diagnostic) est dans
`artefact-interactif` ; la méthode complète des livrables dans
`design-anthropic`.

## 1. La séquence

```text
1. lecture   : read_file /skills/artefact-interactif/SKILL.md
               read_file /skills/design-anthropic/SKILL.md
               (le serveur refuse render_artefact tant que les deux ne sont pas lus)
2. cadrage   : qui lit, pour quoi faire, dans quel vocabulaire
3. plan      : palette, hiérarchie, composants, contrôles
4. code      : html + css + jsFunctions, une seule fois, dans l'appel
5. appel     : render_artefact(artefact_id=…, html=…, css=…,
               jsFunctions=[…], largeur=360, theme="clair")
6. diagnostic: lire les erreurs de rendu et de console du retour
7. retouche  : corriger_artefact(artefact_id, champ="css"|"html"|"jsFunctions",
               remplacement=…, nouveau=…)
               ou render_artefact avec le même artefact_id et tout le code
```

Un `artefact_id` = un bloc. Rappeler `render_artefact` avec le même
identifiant remplace le bloc en place, sans doublon. Ne recopie jamais le code
dans ta réponse : l'écran s'affiche à la fin de l'appel.

## 2. Couleur : uniquement les variables CARSO

| Variable | Rôle |
|---|---|
| `--carso-fond` | fond de page |
| `--carso-surface` | carte, bloc |
| `--carso-surface-douce` | bloc secondaire, champ |
| `--carso-texte` | texte principal |
| `--carso-texte-doux` | texte secondaire, légende |
| `--carso-bord` | bordure, filet |
| `--carso-accent` | action principale, valeur mise en avant |
| `--carso-accent-texte` | texte posé sur l'accent |
| `--carso-succes`, `--carso-alerte`, `--carso-danger` | états |

Aucune couleur de fond ou de texte en dur (`#fff`, `#111`) : en thème sombre
une couleur fixe devient illisible. Seule une série de graphique peut garder une
teinte fixe, lisible dans les deux thèmes.

Pour une page HTML livrée dans un document, la palette passe par les variables
du moteur (`--primary`, `--accent`, `--fond`, `--texte`) ; les palettes prêtes
sont dans `theme-factory`.

## 3. Typographie, hiérarchie, espace

- une famille système (`system-ui`, `Segoe UI`, `Georgia`), ou deux clairement
  distinctes : un titre, un texte ;
- échelle nette en `rem` : titre, sous-titre, texte, légende. Aucune taille
  intermédiaire choisie au hasard ;
- trois niveaux au plus : ce qu'on voit d'abord, ce qu'on lit ensuite, le
  détail ;
- lignes de 45 à 75 caractères, interligne aéré, texte jamais sous 12 px ;
- une même grille de marges ; chaque bloc tient dans son cadre ;
- 3 à 5 couleurs au plus : un fond, une encre, un accent ;
- l'audace à un seul endroit : un grand chiffre, une bande, un en-tête
  typographique. Le reste est calme.

## 4. Pièges

| Piège | Ce qu'il faut faire |
|---|---|
| Couleur en dur (`#fff`, `#111`) | passer par `var(--carso-…)`, sinon illisible en thème sombre |
| Largeur fixe en pixels ou en `vw` | `box-sizing: border-box`, une colonne dans 360 px |
| Police distante (`@import`, CDN) | elle ne se charge pas hors ligne : rester sur le système |
| Bibliothèque d'interface (React, Vite, Tailwind, shadcn) | interdite : HTML, CSS et JavaScript purs |
| Contrôle sans effet visible | chaque bouton change l'écran, sinon le retirer |
| `artefact_id` neuf pour une retouche | le bloc est dupliqué : garder le même identifiant |
| Texte recopié dans la réponse | inutile : `render_artefact` affiche le bloc |
| Paragraphe en capitales, tiret cadratin | à supprimer |
| Petite étiquette en capitales au-dessus de chaque titre | tic de page générée, à éviter |

## 5. Mots utiles

- un bouton dit ce qu'il fait : « Calculer », « Réinitialiser ». Le résultat
  porte le même nom ;
- nommer du point de vue de la personne : « présences », pas « table de
  jointure » ;
- voix active, casse de phrase, pas de remplissage ;
- un message d'erreur dit ce qui a échoué et quoi faire ;
- un écran vide propose une action.

## 6. Contrôle avant de présenter

1. Aucune couleur d'interface en dur : seulement `--carso-*`.
2. Chaque contrôle de l'écran a un effet visible.
3. Le diagnostic ne signale aucune erreur JavaScript ni console.
4. Un seul accent, un seul point focal.
5. Aucune valeur inventée ; une donnée manquante s'écrit `(à compléter)`.
6. Tu n'as pas vu l'écran : dis que le bloc est affiché, jamais qu'il « rend
   bien ».
