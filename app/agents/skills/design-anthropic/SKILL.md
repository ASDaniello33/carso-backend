---
name: design-anthropic
description: >
  Direction artistique des livrables CARSO (documents PDF, DOCX, PPTX, XLSX,
  affiches et visuels) : principes de design repris des skills Anthropic
  (canvas-design, theme-factory, frontend-design), adaptés aux outils CARSO.
  À charger avant de composer une affiche, une présentation ou un document
  visuellement soigné, ou pour choisir thème, palette et mise en page.
---

# SKILL : design des livrables CARSO

Adapté des skills Anthropic `canvas-design`, `theme-factory` et `frontend-design`
(source : https://github.com/anthropics/skills, licence Apache-2.0, copie dans
`LICENSE.txt`). Contenu réécrit pour CARSO : données réelles uniquement, aucun
tiret cadratin, sortie en proposition.

## 1. Quand charger ce skill

- avant une **affiche**, un logo, un visuel ;
- avant une **application interactive** (`render_artefact`) : le skill
  `artefact-interactif` complète ce guide pour la mise en page étroite, les
  interactions et la vérification ;
- avant une **présentation** (`format="pptx"`) ou un **document** soigné ;
- quand l'utilisateur demande « quelque chose de beau », « un design », « une
  charte », « une mise en page » ;
- quand tu hésites entre les thèmes, les palettes, les composants ou les figures.

Il complète `generation-document` (méthode et composants du moteur),
`artefact-interactif` (applications interactives) et `docx-officiels` /
`pdf-officiels` / `xlsx-officiels` (lecture et modèles). Un
modèle imposé par l'organisation reste prioritaire : on ne redessine pas son
document. Si un outil nommé ici n'est pas dans ton contrat, ne l'appelle pas.

## 2. Principes de direction artistique

### S'ancrer dans le sujet

Un livrable juste pour ce sujet, pas un modèle générique. Avant de composer,
identifie le sujet, le public et le geste attendu (informer, convaincre,
célébrer, recruter). Une affiche pour un atelier agricole à Toliara et un
rapport pour un bailleur ne se ressemblent pas. Les couleurs, les formes et la
typographie viennent de cet univers.

### Dépenser l'audace à un seul endroit

Choisis **un** élément mémorable (un très grand titre, une photographie, un
bloc de couleur, un chiffre monumental) et laisse tout le reste calme et
ordonné. Une affiche avec trois idées fortes n'a aucune idée forte.

### La hiérarchie se voit d'un coup d'œil

Trois niveaux au plus par composition : ce que l'on voit d'abord, ce que l'on
lit ensuite, le détail. Si tout est gros ou coloré, rien ne ressort. L'œil doit
savoir où se poser en une seconde.

### Typographie

- Une famille, ou deux clairement distinctes (un titre, un texte) ; jamais
  trois.
- Une échelle nette et constante (titre très grand, sous-titre, texte,
  légende). Pas de tailles intermédiaires choisies au hasard.
- Le texte suit une ligne lisible : 45 à 75 caractères par ligne pour un
  paragraphe ; interligne aéré.
- Pas de paragraphe en capitales, pas de texte en dessous de 10 pt (papier)
  ou 12 px (affiche), pas de tiret cadratin.
- Évite les tics de page générée : petit libellé en capitales au-dessus de
  chaque titre, mot isolé mis en couleur dans un titre, étiquette en forme
  « MOT : fragment ». Ce ne sont pas des choix, seulement des réflexes.

### Couleur et matière

- 3 à 5 couleurs au plus : un fond, une encre, un accent, éventuellement un
  secondaire. Une seule couleur d'accent porte l'attention.
- Contraste réel entre texte et fond (lisible en niveaux de gris) : un texte
  clair sur photo claire est illisible, ajoute un voile ou change de fond.
- Pas de dégradé décoratif, pas d'ombre douce sous chaque bloc : surface nette
  et bordures fines suffisent presque toujours.

### Espace et composition

- L'alignement est visible : tout se cale sur une même grille de marges.
- Le vide est une composante, pas un manque à combler. Mieux vaut retirer un
  accessoire que d'ajouter un décor (la règle du miroir).
- Chaque élément est contenu dans la page, avec des marges franches, sans
  chevauchement ni texte coupé.
- Structure = information : numérote seulement une vraie séquence (étapes,
  frise) ; un filet sépare, il ne décore pas.

### Des mots utiles

Le texte d'un livrable fait partie du design. Phrases courtes, voix active,
verbes simples. Un titre annonce le contenu ou l'action, pas une humeur. Pas de
remplissage (« Dans un monde en constante évolution », « il est important de
noter que »), pas de majuscules criardes, pas de promesse creuse. Les chiffres
viennent d'une lecture réelle ; une valeur absente s'écrit `(à compléter)`.

### Deux passes

1. **Plan** : thème ou palette, hiérarchie, composants, figures. Vérifie que le
   plan ne serait pas le même pour n'importe quel autre sujet ; corrige ce qui
   est un réflexe.
2. **Critique** : relis le rendu comme un directeur artistique. Aligne,
   espace, allège, retire. Ne rajoute pas de décor pour « améliorer ».

## 3. Documents (PDF, DOCX, PPTX, XLSX)

### Choisir le thème du moteur

Le générateur professionnel (`generer_document_professionnel`) accepte
**trois** noms exacts, ni plus ni moins :

| Thème | Quand | Palette |
|---|---|---|
| `corporate` | défaut : offre, rapport, bailleur, institutionnel | bleu marine, bleu vif |
| `moderne` | technologie, innovation, création, association | violet |
| `nature` | agriculture, santé, environnement, développement local | vert |

Ne passe jamais le nom d'une palette de la section 5 à `theme` : le moteur le
refuserait. Choisis le thème moteur le plus proche de l'intention.

### Design libre : le thème est une base, pas une prison

`generer_document_professionnel` honore ton CSS : balise `<style>`, attributs
`style="…"`, `css_supplementaire` (prioritaire). Tu peux redéfinir n'importe
quelle classe du thème (`.cover`, `table.data`, `h1`, `.callout`…) :

```html
<style>
  :root { --primary: #1a2332; --accent: #2d8b8b; --fond: #f1faee;
          --police-titres: Poppins; --police-texte: Georgia; }
  .cover { background: #1a2332; }
  .cover-title { font-size: 42pt; letter-spacing: 1px; }
  h1 { font-family: Poppins; color: #1a2332; text-transform: uppercase; }
  p.center { text-align: center; font-size: 12pt; color: #264653; }
  @page { margin: 14mm 16mm; }
</style>
```

- Les variables `--primary`, `--accent`, `--soft`, `--callout`, `--fond`,
  `--texte`, `--police-titres`, `--police-texte` changent l'ambiance de **tous**
  les formats (PDF, DOCX, PPTX, XLSX). Les palettes de la section 5 deviennent
  donc utilisables sur un document professionnel via ces variables.
- **PDF** : tout le CSS est rendu par Chromium (flex/grid, dégradés, `@page`).
  **DOCX** : styles Word natifs (paragraphes, titres, tableaux, couverture,
  images de fond `body`/`.cover`, marges). **PPTX** : chaque `<section
  class="slide" style="background-color:…; color:…; background-image:url(…);
  font-family:…">` a sa propre ambiance. **XLSX** : `style="…"` et règles CSS des
  cellules, couleurs `#hex`, `data-police`, `data-italique`, `data-souligne`.
- **Images** : URL http(s) téléchargée et embarquée ; stockage CARSO
  (`<figure data-image>`/`images`, `<img src="image:id">`, CSS
  `url(image:id)`) ; SVG inline ; **HTML en image**
  (`<figure data-image-html data-width="800">…</figure>`) ; **décor de fond**
  `<div data-bg-image-html data-width="1200" data-height="1600">…HTML+CSS…</div>`
  (alias `bg-image-html`) placé dans une section `cover`/`slide` : rendu PNG
  posé en `background-image` de la section ; chemins disque refusés.
- **Aucune classe par défaut n'impose de fond ni d'ornement** : `.cover`,
  `h1`, `.callout` sont neutres, ton CSS et tes attributs `style=` décident.
  En PPTX, les conteneurs `div` stylés deviennent des boîtes natives et les
  animations/transitions sont des attributs de section :
  `data-transition="fade|push|wipe|cover|split|zoom|dissolve|cut"`,
  `data-transition-speed="slow|med|fast"`,
  `data-animation="fade|wipe|rise|zoom|appear"`,
  `data-animation-trigger="auto|click"`, `data-animation-duration="500"`,
  `data-animation-delay="0"`, `data-animation-stagger="150"` (ms).
- **Modèle en image** : `analyze_document_reference` accepte une image
  (palette, orientation, `css_suggere`), puis
  `generer_document_professionnel(modele_image_id=…)` applique ce design avant
  ton CSS. Les polices ne se déduisent pas d'une image : choisis-les.
- **Ne reproduis pas le même document par défaut** : change au moins la palette
  ou la typographie et la forme de la couverture selon le sujet ; garde les
  règles de lisibilité et de contraste de la section 2.

### Composition par type

- **Rapport / offre / note** : une idée par section, le titre dit ce que la
  section démontre. Pas de mur de texte : alterne paragraphes, tableau, chiffres
  clés, encadré, figure.
- **Couverture** (3 pages ou plus) : titre court, sous-titre utile, méta
  discrètes. Un seul accent, pas d'illustration de remplissage.
- **Sommaire** (5 pages ou plus) : `nav.toc` vide, le moteur calcule les pages.
  Jamais de sommaire recopié à la main.
- **Chiffres clés** : 2 à 4 par bandeau, une valeur courte avec son unité et un
  libellé en 1 à 3 mots. Toujours leur source dans le texte ou la légende.
- **Tableaux** : un tableau pour comparer, pas pour tout dire. En-tête
  obligatoire (`thead`), unités dans le titre ou l'en-tête, chiffres à droite
  (`num`), ligne de total (`tfoot`). Six colonnes au plus en portrait, sinon
  `orientation="paysage"` ou découpe.
- **Graphiques** : `bar` pour comparer, `line` pour une évolution, `pie` ou
  `donut` pour une répartition (5 à 6 parts au plus). Pas de données décoratives :
  chaque valeur est réelle et lue. Une figure porte sa légende (`Figure N : ...`).
- **Schémas** : `<svg>` inline avec `viewBox`, `<title>`, couleurs explicites
  du thème, `<text>` lisible ; pas de `<script>`, de `<foreignObject>` ni de
  ressource distante.
- **Présentation (`pptx`)** : une idée par diapositive, 6 puces de 180
  caractères au plus, 4 chiffres clés au plus, tableau de 6 colonnes et 10
  lignes au plus. Une diapositive visuelle (figure ou bandeau large) l'emporte
  sur une diapositive à sept puces ; le commentaire va dans `aside.notes`.
  Varie l'ambiance par section (`style=`, `data-bg-image-html`) et ajoute
  transitions/animations sobres (`data-transition`, `data-animation`) ; les
  conteneurs `div` stylés sont rendus en boîtes natives. Relis tes
  diapositives : un deck n'a pas d'aperçu.
- **Classeur (`xlsx`)** : un tableau clair par feuille, colonnes nommées,
  unités indiquées, pas de cellule inventée pour combler un trou.

### Contrôle avant de présenter

- Le premier écran (couverture ou première page) donne envie de continuer.
- Chaque page a un point d'entrée visuel ; aucune n'est un pavé gris.
- Aucun avertissement du moteur laissé de côté ; aucune donnée inventée.

## 4. Affiches et visuels : méthode en deux temps

Le rendu d'une affiche passe par l'outil d'affiche (`generer_affiche` si tu
l'as) : une page HTML complète, rendue en PNG. Aucun JavaScript, aucune URL
distante, aucun chemin local.

### 4.1 Poser une philosophie visuelle

Avant d'écrire le HTML, fixe en quelques lignes (dans ton raisonnement, ou dans
le message si l'utilisateur la demande) une intention claire, pas une recette :

1. **Nom du mouvement** (1 à 2 mots) : « Silence minéral », « Chaleur solaire »,
   « Structure claire ».
2. **Ce qui le porte** : espace et forme, couleur et matière, échelle et rythme,
   composition, hiérarchie. Décide ce qui est grand, ce qui est rare, ce qui se
   répète.
3. **La référence subtile** : le sujet s'insinue dans la forme (une trame de
   champs, un rythme de comptage, une courbe de rivière) sans être annoncé ni
   illustré au premier degré. Ne copie jamais le travail d'un artiste ou un logo
   existant.
4. **L'artisanat** : le résultat doit sembler travaillé avec soin, précis, sans
   approximation. Le soin se voit dans l'alignement, l'espace et le contraste,
   pas dans l'accumulation de décors.

L'affiche est un objet visuel : environ **90 % de design, 10 % de texte**. Le
texte est rare et fait partie de la composition (un très grand mot, une phrase
courte, une information utile), jamais un paragraphe.

### 4.2 Construire l'affiche (HTML et CSS)

- Enveloppe : `<style>` puis un bloc de largeur fixe ; `body { margin: 0 }`.
  `width` est **obligatoire** en pixels (par exemple 1080) ; omets `height` pour
  que la hauteur suive le contenu ; `scale: 2` pour un export net.
- Tu peux utiliser flexbox, grid, dégradés, ombres, coins arrondis et SVG inline.
- **Palette** : 3 à 5 couleurs au plus issues d'une même famille d'intention
  (section 5, ou palette créée pour le sujet). Une couleur d'accent, pas cinq.
- **Typographie** : polices système uniquement (une famille, ou deux bien
  distinctes : titre / texte). Une échelle franche. Rien ne déborde, rien ne se
  chevauche ; marges franches sur les quatre côtés.
- **Image réelle** : `<img data-image="photo" alt="...">` (ou
  `<figure data-image="photo">`) et `images: [{id: "photo", document_id: "..."}]`
  avec un identifiant réel rendu par `lire_image`. Jamais
  de base64 recopié, jamais de chemin local, jamais d'URL distante : ils sont
  retirés ou ignorés par le rendu.
- **SVG inline** : `viewBox` obligatoire, `<title>`, couleurs explicites,
  primitives `rect`, `circle`, `path`, `line`, `text` ; pas de `<script>`, pas de
  `<foreignObject>`, pas de ressource `http` ni de fichier externe.
- **Mise en page** : un seul point focal. Le texte est lisible à distance
  (contraste fort, pas de texte fin sur photo chargée). Pas de paragraphe, pas
  de puces, pas de tiret cadratin.
- **Autres visuels** (tableau de bord, carte, aperçu) : une question par écran,
  hiérarchie tuile → graphique → tableau, sources visibles, pas plus de
  widgets que nécessaire pour répondre.

### 4.3 Seconde passe, avant d'appeler l'outil

- Rien ne touche le bord sans marge ; aucun texte ni élément ne se chevauche.
- Le contraste est suffisant partout ; rien n'est rogné en bas.
- Un seul élément concentre l'attention ; le reste est calme.
- Chaque mot est utile ; chaque chiffre est réel ou `(à compléter)`.
- L'instinct de rajouter un décor se traite en retirant ou en affinant
  l'existant : alignement, échelle, espace, couleur.
- Après l'appel : lis les `avertissements` (image retirée, réduction, taille) et
  corrige avant de présenter. Si tu disposes de l'outil d'affichage
  (`afficher_image`), montre l'image avec son `document_id` réel ; sinon propose
  son téléchargement.

## 5. Palettes prêtes à l'emploi (theme-factory)

Palettes Anthropic prêtes à l'emploi pour une affiche ou un document HTML libre.
Les noms de polices sont indicatifs : si la police n'est pas installée, prends
une seule famille système, en gras pour les titres.

| Palette | Encre | Accent | Secondaire | Fond | Polices indicatives | Pour |
|---|---|---|---|---|---|---|
| Ocean Depths | `#1a2332` | `#2d8b8b` | `#a8dadc` | `#f1faee` | DejaVu Sans Bold / DejaVu Sans | rapports, conseil, confiance |
| Sunset Boulevard | `#264653` | `#e76f51` | `#f4a261` | `#e9c46a` | DejaVu Serif Bold / DejaVu Sans | pitch créatif, événement |
| Forest Canopy | `#2d4a2b` | `#7d8471` | `#a4ac86` | `#faf9f6` | FreeSerif Bold / FreeSans | environnement, RSE |
| Modern Minimalist | `#36454f` | `#708090` | `#d3d3d3` | `#ffffff` | DejaVu Sans Bold / DejaVu Sans | tech, architecture, data |
| Golden Hour | `#4a403a` | `#f4a900` | `#c1666b` | `#d4b896` | FreeSans Bold / FreeSans | hôtellerie, artisanat |
| Arctic Frost | `#4a6fa5` | `#4a6fa5` | `#c0c0c0` | `#d4e4f7` | DejaVu Sans Bold / DejaVu Sans | santé, tech propre |
| Desert Rose | `#5d2e46` | `#d4a5a5` | `#b87d6d` | `#e8d5c4` | FreeSans Bold / FreeSans | mode, beauté, intérieur |
| Tech Innovation | `#ffffff` | `#0066ff` | `#00ffff` | `#1e1e1e` | DejaVu Sans Bold / DejaVu Sans | tech, lancement, IA |
| Botanical Garden | `#4a7c59` | `#f9a620` | `#b7472a` | `#f5f3ed` | DejaVu Serif Bold / DejaVu Sans | agriculture, alimentation |
| Midnight Galaxy | `#e6e6fa` | `#a490c2` | `#4a4e8f` | `#2b1e3e` | FreeSans Bold / FreeSans | divertissement, luxe |

Règles d'emploi : un fond clair appelle une encre foncée (et inversement) ;
l'accent sert à un seul rôle (titre, chiffre, bouton) ; un secondaire ne
concurrence pas l'accent. Pour un document au moteur professionnel, garde un
`theme` de la section 3 comme base et injecte la palette voulue par les
variables `:root` (`--primary`, `--accent`, `--soft`, `--callout`, `--fond`,
`--texte`) : elle s'applique aux quatre formats.

## 6. Erreurs de design fréquentes

| Symptôme | Correctif |
|---|---|
| Tout est arrondi, ombré, encadré | Réserve le cadre à ce qui se compare ; le reste vit dans l'espace |
| Dégradé ou forme décorative sans rôle | Supprime-le : le vide et la typographie suffisent |
| Plusieurs accents qui se disputent | Un seul accent, le reste neutre |
| Texte clair sur photo claire | Voile sombre, bandeau ou changement de fond ; contraste vérifié |
| Affiche pleine de paragraphes | 90 % visuel, 10 % texte : titre court + 1 à 3 informations |
| Police décorative illisible | Une famille système, échelle franche, gras pour le titre |
| SVG sans `viewBox` ou hors cadre | Ajoute `viewBox` et vérifie les marges ; aucun chevauchement |
| Image par chemin disque | Stockage (`data-image` + `images` ou `image:id`), URL http(s) valide, data URI ou HTML en image |
| Chiffre « plausible » pour remplir | Donnée lue ou `(à compléter)` ; jamais d'invention |
| Avertissement du moteur ignoré | Lire `avertissements`, corriger, regénérer |
| Tiret cadratin dans un texte | Deux-points, virgule ou parenthèses |

## 7. Sources et licence

Inspiré de `frontend-design` (direction artistique, typographie, critique),
`canvas-design` (philosophie visuelle, composition, artisanat) et `theme-factory`
(les dix palettes), https://github.com/anthropics/skills, Apache License 2.0.
Fichiers modifiés pour CARSO ; licence complète dans `LICENSE.txt`.
