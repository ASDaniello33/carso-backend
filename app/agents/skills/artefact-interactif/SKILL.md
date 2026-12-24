---
name: artefact-interactif
description: >
  Construire une application interactive fiable pour render_artefact et
  corriger_artefact : direction visuelle, mise en page étroite 360 px avec les
  variables --carso-*, interactions qui marchent (boutons, curseurs, calculs),
  formulaire envoyé à l'agent par sendMessage, vérification hors ligne et
  correction ciblée. À charger avant d'écrire ou de corriger le code d'un
  artefact interactif.
---

# Application interactive dans le chat (CARSO)

Adapté des skills Anthropic `frontend-design` et `webapp-testing`
(https://github.com/anthropics/skills, licence Apache-2.0, copie dans
`LICENSE.txt`), réécrit pour le cadre CARSO : hors ligne, thème clair/sombre par
variables, panneau étroit, sortie en proposition.

## 1. Quand charger ce skill

- avant tout appel à `render_artefact` ou `corriger_artefact` ;
- quand l'utilisateur demande un simulateur, un calculateur, un planning
  manipulable, un graphique dynamique ou un tableau de bord interactif ;
- quand une application existante a un défaut d'affichage ou un contrôle sans
  effet (un bouton qui ne change rien).

**Deuxième lecture obligatoire :** ce skill ne remplace pas `design-anthropic`.
Avant d'écrire le code, lis aussi `/skills/design-anthropic/SKILL.md` avec
`read_file` (palette, typographie, hiérarchie, composants) : la direction
visuelle vient de ce skill. Le serveur refuse `render_artefact` tant que les
deux skills (`/skills/artefact-interactif/SKILL.md` et
`/skills/design-anthropic/SKILL.md`) n'ont pas été lus. Lis aussi le contrat du
bloc « Artefact interactif » du prompt système : largeur, thèmes, diagnostic,
honnêteté.

## 2. Contrat de l'outil (à respecter)

- `render_artefact` : `artefact_id`, `css`, `html` (obligatoire),
  `jsFunctions`, `jsExpressions`, `largeur=360` (défaut) ou `1000` pour l'Agent
  Statistique, `theme="clair"` (défaut) ou `"sombre"`.
- Écris le code **une seule fois** dans l'appel : ne le recopie jamais dans ta
  réponse. L'interface affiche l'application dès la fin de l'appel ; le
  diagnostic texte sert à corriger, pas à afficher.
- Un `artefact_id` = un bloc. Rappeler `render_artefact` avec le même
  identifiant remplace le bloc en place, sans doublon.
- Retouche ciblée : `corriger_artefact` (`artefact_id`, `champ` = `html`, `css`
  ou `jsFunctions`, `remplacement` exact, `nouveau`). Refonte complète :
  `render_artefact` avec le même `artefact_id` et tout le code.
- Exécution **hors ligne** : aucune ressource externe (CDN, police distante,
  image `http(s)`) n'est chargée. HTML, CSS, SVG, Canvas et JavaScript pur
  uniquement. Aucune image ne t'est renvoyée : ne dis jamais que tu as vu le
  rendu.

## 3. Direction visuelle

- **Ancre le design dans le sujet** : le public, l'usage et le vocabulaire du
  domaine guident la mise en forme. Évite le modèle générique (dégradés violets,
  cartes identiques alignées, police par défaut sans intention).
- **Dépense l'audace à un seul endroit** : un élément marquant (un grand
  chiffre, un en-tête coloré, une frise), le reste calme et lisible.
- **Hiérarchie** : trois niveaux au plus (ce qu'on voit d'abord, ce qu'on lit
  ensuite, le détail). Un titre, une phrase de contexte, puis les contrôles.
- **Typographie** : une seule famille système (`system-ui`, `Segoe UI`,
  `Georgia`), des tailles en `rem`/`em`, des lignes de moins de 80 caractères.
  Pas d'import de police distante.
- **Couleur** : uniquement les variables CARSO (`--carso-fond` pour le fond de
  page, `--carso-accent` pour l'action principale, `--carso-surface` pour les
  cartes, `--carso-bord` pour les bordures, `--carso-texte-doux` pour le
  secondaire). Aucune couleur de fond ni de texte en dur (`#fff`, `#111`) : en
  thème sombre une couleur fixe devient illisible. Seules les séries d'un
  graphique peuvent avoir une couleur fixe lisible dans les deux thèmes.
- **Contrôles lisibles** : boutons, curseurs, champs et listes utilisent
  `var(--carso-surface-douce)`, `var(--carso-texte)`, `var(--carso-bord)` et
  `var(--carso-accent)` ; l'état actif, le focus clavier et l'état désactivé se
  voient.
- **Mots utiles** : un bouton dit ce qu'il fait (« Calculer », « Réinitialiser »)
  et le résultat porte le même nom ; la casse est celle d'une phrase, sans
  remplissage ni formule creuse.

## 4. Mise en page dans 360 px

- `box-sizing: border-box` partout. Aucune largeur fixe en pixels ni en `vw`
  sur `body`, les cartes ou les tableaux.
- Une seule colonne par défaut ; les grilles utilisent
  `grid-template-columns: repeat(auto-fit, minmax(min(220px, 100%), 1fr))` ;
  sous 600 px tout s'empile (`@media (max-width: 600px)`).
- Un tableau large tient dans `<div class="tableau-defilant">` avec
  `overflow-x: auto; max-width: 100%`. Au plus 3 ou 4 colonnes, en-têtes courts,
  cellules resserrées (`padding: 4px 6px; font-size: 0.8rem`).
- Pas de hauteur fixe en `vh` : la hauteur de l'iframe est mesurée sur le
  contenu ; un `100vh` coupe l'application.
- Espacement régulier et compact : marges de 12 à 16 px, une carte par section,
  pas de grands vides.

## 5. Interactions qui marchent (obligatoire)

Un contrôle qui ne change rien à l'écran est un défaut de livraison. Avant
d'appeler l'outil, vérifie chaque point :

1. **Chaque contrôle a un effet visible** : un bouton modifie un texte, une
   classe, une valeur ou une liste ; un curseur ou un champ met à jour le
   résultat affiché. Aucun bouton décoratif.
2. **Le câblage est explicite** : `addEventListener('click', …)` sur chaque
   bouton, ou `onclick` ; chaque identifiant utilisé par le script existe dans
   le HTML (`getElementById` sans faute de casse) et l'écouteur est posé après
   le DOM (dans `jsFunctions` + un appel d'initialisation dans `jsExpressions`,
   ou un script en fin de HTML).
3. **L'état initial est calculé** : `jsExpressions` appelle la fonction
   d'affichage au démarrage (par exemple `recalculer()`), pour que le résultat
   ne soit jamais vide avant le premier clic.
4. **Les fonctions sont définies avant d'être appelées** : une fonction appelée
   dans `jsExpressions` doit être déclarée dans `jsFunctions` (portée globale).
5. **Les cas limites sont gérés** : champ vide, valeur zéro ou négative,
   division par zéro, saisie non numérique. Un message lisible s'affiche à la
   place d'un `NaN` ou d'un résultat muet.
6. **Pas de rechargement de page** : un `<button type="button">` dans un
   `<form>` n'envoie pas le formulaire ; `preventDefault()` si un formulaire est
   utilisé.
7. **Un seul état de vérité** : le résultat affiché est recalculé à partir des
   entrées, jamais recopié à la main d'un endroit à l'autre.
8. **Auto-contrôle sans navigateur** : relis le HTML et le JavaScript ligne à
   ligne (ids, fonctions, appels) et décris le comportement attendu de chaque
   bouton. Si `render_artefact` signale une erreur JavaScript ou console,
   corrige-la avant de conclure.

## 6. Formulaire envoyé à l'agent

- Si l'application collecte des saisies ou des choix (champs, cases, listes,
  boutons radio, curseurs), ajoute un bouton **« Envoyer à l'agent »** qui
  rassemble les valeurs et appelle
  `await Websandbox.connection.remote.sendMessage({ text })`.
- `text` est un résumé bref, structuré et compréhensible seul : première ligne
  qui rappelle le contexte (« Réponse au formulaire : <sujet> »), puis une ligne
  par champ renseigné (`Nom du champ : valeur`), 1 à 4000 caractères ; n'inclus
  que les champs réellement remplis.
- Pendant l'appel, désactive le bouton (« Envoi… ») ; à la résolution, affiche
  « Réponse envoyée à l'agent » et réactive le bouton ; en cas d'erreur, affiche
  un message lisible et réactive le bouton.
- Appel **uniquement sur un clic explicite** : jamais au chargement, dans un
  timer, à la saisie ni à la modification d'un champ. `sendPrompt({ text })` ne
  fait que pré-remplir la saisie du chat : ne l'utilise pas pour un formulaire.
- Lien externe : `openLink({ url })` avec une URL `https`.

## 7. Vérifier, corriger, livrer

- Lis le diagnostic texte : `erreurs_js` et `erreurs_console` vides,
  `debordement_horizontal` faux, `ressources_externes_bloquees` à zéro,
  `hauteur_totale` cohérente.
- Pour une application destinée aux deux thèmes, rappelle `render_artefact`
  avec le **même code** et `theme="sombre"` : seul le diagnostic est refait.
- Corrige par `corriger_artefact` (texte exact à remplacer) dès qu'une ligne
  change ; garde `render_artefact` pour une refonte complète.
- Termine par une phrase factuelle : « application exécutée hors ligne, aucune
  erreur JavaScript », jamais « j'ai vu le rendu ».

## 8. Sources et licence

Principes repris de `frontend-design` (ancrage dans le sujet, audace unique,
typographie, structure utile, critique) et de `webapp-testing` (vérifier les
interactions et les journaux, attendre l'état prêt, cas limites), adaptés aux
contraintes CARSO. Licence Apache-2.0 : voir `LICENSE.txt`.
