---
name: generation-document
description: >
  Produire un livrable DOCX, PDF, PPTX ou XLSX professionnel (rapport,
  proposition, devis, compte rendu, lettre, CV, note) avec l'outil
  generer_document_professionnel : thème CARSO par défaut, couverture,
  sommaire numéroté et pagination, mais DESIGN LIBRE par CSS (<style>,
  variables, polices, couleurs, alignements, images de fond, HTML en image,
  modèle en image avec modele_image_id, décor de fond bg-image-html, images
  HTML, animations/transitions PPTX). À charger dès qu'un document, un
  fichier ou un export est demandé. C'est l'unique voie de document libre ;
  generer_document(document_spec) reste celle de la structure imposée.
---

# SKILL : génération de documents professionnels (DOCX / PDF / PPTX)

Tu produis des documents du niveau d'un cabinet de conseil : clairs, aérés,
hiérarchisés, cohérents. Ton outil par défaut est **`generer_document_professionnel`**.

## 1. Principe fondamental

L'outil **fournit un thème professionnel par défaut** : palette, polices,
marges, en-tête (titre), pied de page « 2 / 5 », couverture pleine page, sommaire
avec numéros de page **calculés**. Ce thème est une **base, jamais une prison** :
tu écris le contenu du `<body>` ET le design que tu veux en CSS libre.

- Tu peux écrire une balise `<style>` dans `contenu_html`, des attributs
  `style="…"` et/ou le paramètre `css_supplementaire` (feuille prioritaire).
- Tu peux redéfinir n'importe quelle classe du thème (`.cover`, `table.data`,
  `h1`, `.callout`…) : le CSS de l'agent vient APRÈS le thème dans la cascade.
- Pour changer l'ambiance **de tous les formats** d'un coup, écris des variables
  dans `:root` : `--primary`, `--accent`, `--soft`, `--callout`, `--fond`,
  `--texte`, `--police-titres`, `--police-texte`.
- `@page { margin: 12mm 15mm; }` règle les marges (PDF et DOCX).
- `<script>`, `<iframe>`, `<form>` sont supprimés et signalés. Le CSS est
  nettoyé (`@import`, `javascript:`, `expression()`, `url(file:)` retirés).
- **Deux documents ne doivent pas se ressembler** : choisis une palette, une
  typographie, une couverture et une mise en page adaptées au sujet et au public
  (section 3, « Design libre », et skill `design-anthropic`).
- Tu choisis aussi les paramètres :

| Paramètre | Valeurs | Conseil |
|---|---|---|
| `titre` (obligatoire) | texte | Titre court : il apparaît en haut de chaque page et dans les métadonnées |
| `contenu_html` (obligatoire) | HTML du corps | Les composants de la section 3 |
| `format` | `pdf` (livrable à remettre), `docx` | `docx` seulement si l'utilisateur doit modifier le fichier |
| `theme` | `corporate` (bleu), `moderne` (violet), `nature` (vert) | `corporate` par défaut ; `nature` pour RSE/santé/agro ; `moderne` pour tech/créatif |
| `orientation` | `portrait`, `paysage` | `paysage` si un tableau a plus de 6 colonnes |
| `auteur` | texte | Toujours le renseigner si connu |
| `nom_fichier` | texte sans extension | Optionnel (dérivé du titre sinon) |
| `css_supplementaire` | CSS libre | Prioritaire sur le `<style>` du document ; variables et styles de blocs traduits en DOCX/PPTX/XLSX, CSS complet en PDF |
| `modele_image_id` | UUID d'un document image | Copie la palette et le design de l'image modèle (analyser d'abord avec `analyze_document_reference`) ; ton CSS reste prioritaire |

### Quel outil choisir

```text
copier le modèle puis l'éditer  MODÈLE D'UNE ORGANISATION : son fichier est
                                 copié tel quel dans l'objet métier (style,
                                 logo, en-tête, couverture conservés), puis
                                 modifié (texte à style gardé, ou HTML + images
                                 base64). Voie PRIORITAIRE dès qu'un modèle
                                 existe (skill docx-officiels ; outils exacts
                                 dans le bloc « modèle d'une organisation »).
generer_document_professionnel   PAR DÉFAUT **sans modèle**, y compris pour un
                                 document LIBRE : thème CARSO de base + CSS
                                 libre (design écrit par toi), couverture,
                                 sommaire numéroté, avertissements.
                                 format="pptx" = présentation 16:9 native (deck)
                                 avec transitions/animations natives.
generer_document(document_spec)  structure IMPOSÉE : sections et provenances
                                 obligatoires (offre technique/financière).
```

### Direction artistique : charge `design-anthropic`

Pour choisir le thème, composer une affiche, une présentation ou un document
visuellement soigné, lis aussi le skill `design-anthropic` (principes de
design, palettes prêtes à l'emploi, contrôle avant de présenter). Il complète
ce guide : ici la mécanique des outils, là le choix du design.

### Un modèle existe ? Il fait loi

Si l'organisation impose son document, tu ne produis **pas** un document au
thème CARSO « équivalent » : tu fais remplir **son** fichier (copie, puis zones
de contenu). Un livrable joli mais redessiné est un livrable non conforme.
Cherche le modèle, lis ses éléments, copie son fichier dans l'objet métier,
puis modifie cette copie — la procédure et les outils exacts sont dans le skill
`docx-officiels` et le bloc « modèle d'une organisation ». Aucun modèle ⇒
`generer_document_professionnel`, en le disant.

## 2. Méthode (à suivre à chaque fois)

1. **Comprendre** : type de document, public, objectif, longueur. S'il manque une
   information essentielle (nom du client, montants, dates), **demande-la** avant
   de générer.
2. **Planifier** le plan (H1 / H2 / H3) avant d'écrire.
3. **Rédiger** un contenu concret. Pour chaque information, choisis le meilleur
   composant : chiffres clés → `table.kpi` ; données comparatives, planning,
   tarifs → `table.data` ; message important, recommandation, risque →
   `.callout` ; étapes → `<ol>` ; énumération courte → `<ul>`.
4. **Construire** le HTML avec les composants de la section 3.
5. **Relire** avec la checklist (section 6).
6. **Appeler l'outil**, puis **lire le résultat** (section 5) : corriger chaque
   avertissement et régénérer avant de présenter.

## 2 bis. Document long : écris par SECTIONS (obligatoire au-delà de ~10 pages)

Écrire tout le corps d'un document long dans les arguments d'un SEUL tool call
produit une génération géante qui fait taire le fournisseur : le run meurt et
l'outil n'est jamais exécuté. À l'inverse, multiplier les appels minuscules
ressemble à une boucle pour l'utilisateur. La règle : **peu d'appels, chacun
rempli au maximum utile**.

1. `action="demarrer"` avec `titre`, `format`, `theme`, `orientation`,
   `type_document` (+ `auteur`, ancre si réelle) — **sans** `contenu_html` — et
   surtout **`plan`** : la liste des parties du document, un titre par appel
   `section` à venir. Annonce ce plan à l'utilisateur avant de générer. L'outil
   renvoie un `brouillon_id` et la première partie à écrire.
2. `action="section"` avec `brouillon_id` et le HTML d'**une partie**
   (`<h1>…</h1>` + son contenu), dans l'ordre du plan. Vise **le maximum de
   contenu par appel** (jusqu'à 30 000 caractères par appel : plusieurs
   sous-sections, plusieurs diapositives ou plusieurs pages dans une même
   partie) pour garder un total de 3 à 5 appels sur un document ordinaire.
   Chaque retour porte sa `progression` (« Partie 2/4 ») : le chat l'affiche
   sous le nom de l'outil, l'utilisateur voit le document avancer.
3. Une section à corriger ? `action="section"` avec `section_index` (numéro
   1-based) : elle est **remplacée**, sans réécrire le reste.
4. `action="finaliser"` avec `brouillon_id` (et `graphiques` s'il y a des
   graphiques) : le moteur assemble, rend et dépose le document complet, et le
   brouillon disparaît.

Le retour de `finaliser` porte les mêmes `pages`/`avertissements` que
`action="generer"` : lis les avertissements, corrige la section fautive par
`section_index`, re-finalise. Ne redémarre un brouillon que si le plan change.

Un livrable **redéposé** avec le même nom, le même type et le même
rattachement ne lève pas de conflit : c'est une **nouvelle version** (v2, v3…),
annoncée par `version` et `nouvelle_version_de` dans le retour. Ne renomme
jamais un document pour contourner un conflit — corrige et redépose.

## 2 ter. Corriger un document DÉJÀ DÉPOSÉ : par section, jamais en entier

Une relecture remonte un montant, une phrase, une diapositive à changer. Ne
régénère **pas** le document : `modifier_section_document` part de la source
conservée au dépôt.

1. `action="lister"` avec `document_id` → la liste des sections (index, titre,
   taille). C'est ce numéro qui sert ensuite, jamais un numéro recompté à la main.
2. `action="lire"` avec `section_index` → le **HTML exact** de cette section :
   c'est la source à corriger. Sans lui, `lister` ne donne que les titres, et on
   est tenté de tout régénérer pour une faute ponctuelle (constat 15/11 : un
   document de 6 parties régénéré deux fois pour du Markdown `**` résiduel).
3. `action="remplacer"` avec `section_index` + `contenu_html` (**une** partie :
   `<h1>…</h1>` + son contenu ; deux titres = deux appels), en repartant du HTML
   lu à l'étape 2 corrigé. Pour insérer : `action="ajouter"` (après
   `section_index`, à la fin si omis) ; pour retirer : `action="supprimer"`.
4. Le document est re-rendu et déposé en **nouvelle version** (v2, v3…) : nom,
   type et rattachement conservés, ancienne version intacte, statut `proposed`.
   Le PDF jumeau suit. Puis `render_document` → `proposer_telechargement_document`.
   Cette nouvelle version est le dépôt normal, pas une régénération : aucune
   partie du contenu n'est réécrite par le modèle.

Un deck PPTX se corrige pareil : **une** `<section class="slide">` par
appel. Un document importé (ou produit par `generer_document`) n'a pas de
source : l'outil le dit et renvoie vers une nouvelle génération.

## 2 quater. Deuxième dépôt du même livrable = nouvelle version

Redéposer un document de même nom, même type et même rattachement (nouvelle
itération, régénération complète) crée **v2, v3**… : ne renomme jamais le
fichier en `_v2` pour contourner un conflit — la version est portée par le
document, et c'est elle que l'interface affiche.

## 3. Composants disponibles

### Design libre : CSS, variables, images, modèle en image

**CSS libre** — alignements, tailles en `pt`/`em`, niveaux H1/H2/H3, couleurs
(`#hex`, `rgb()`), polices (`Poppins`, `'Times New Roman'`…), marges/paddings,
bordures, fonds, images de fond, sélecteurs de classe ou d'élément :

```html
<style>
  :root { --primary: #7c2d12; --accent: #f59e0b; --fond: #fffbf5;
          --police-titres: Poppins; --police-texte: Georgia; }
  h1 { font-family: Poppins; color: #7c2d12; text-transform: uppercase;
       letter-spacing: 1px; text-align: right; }
  .cover { background: #7c2d12; background-image: url(image:fond); }
  .cover-title { font-size: 40pt; color: #ffcc00; }
  p.center { text-align: center; font-size: 12pt; color: #334155; }
  .callout { background-color: #fef3c7; border-left: 5pt solid #f59e0b; }
  @page { margin: 12mm 15mm; }
</style>
<section class="cover"><h1 class="cover-title">Titre</h1></section>
<h1>1. Partie</h1>
<p class="center">Paragraphe centré en 12 pt.</p>
```

Ce que chaque format sait faire du CSS :

| Format | CSS appliqué |
|---|---|
| `pdf` | **Tout** par Chromium (flex/grid, dégradés, ombres, `@page`, polices). Le format le plus fidèle : à privilégier pour un design ambitieux |
| `docx` | Styles natifs Word : paragraphes (alignement, taille, couleur, police, marges, fond, bordures), titres H1-H3, runs, tableaux, encadrés, couverture, `@page` (marges), fond de page `body` et image de fond de `.cover`/`body` (ancrée derrière le texte). flex/grid/absolute ne sont pas traduits |
| `pptx` | Variables du thème (palette, polices) + style de **chaque** `<section class="slide" style="background-color:…; color:…; background-image:url(…); font-family:…">` : chaque diapositive peut avoir sa propre ambiance |
| `xlsx` | `style="…"` et règles `<style>` des cellules (`color`, `background-color`, `font-family`, `font-size`, `text-align`, `font-weight`, `font-style`, `text-decoration`) + attributs `data-couleur`/`data-fond` en `#hex`, `data-police`, `data-italique`, `data-souligne` |

**Images** (tous formats) :

- URL distante : `<img src="https://…" alt="…">` — téléchargée, vérifiée et
  embarquée par le serveur (aucune requête réseau au rendu) ;
- stockage CARSO : `<figure data-image="id"></figure>` + paramètre `images`
  (`document_id` ou `chemin` logique), ou `<img src="image:id">`, ou
  `background-image: url(image:id)` dans le CSS ;
- SVG inline : `<svg viewBox="…">` nettoyé (vectoriel en PDF, PNG ailleurs) ;
- **HTML en image** : `<figure data-image-html data-width="800" data-height="400">…HTML+CSS…</figure>` — rendu en PNG (flex, grid, dégradés, coins arrondis) puis embarqué, avec sa `<figcaption>` ;
- `data:image/…` accepté ; **les chemins disque (`file:`, `/…`, `C:…`) sont refusés** (avertissement) : passer par le stockage ou une URL.
- En `xlsx`, une image va dans la feuille « Illustrations » ou à la cellule
  visée (`data-feuille="Feuille" data-cellule="F4"`) ;
- En `pptx`, `background-image` sur une `<section class="slide">` remplit la diapositive.

**Copier le design d'une image modèle** :

1. l'utilisateur dépose une image (capture d'une page, affiche, couverture) ;
2. `analyze_document_reference(document_id=…)` accepte les images et renvoie
   `style_spec` : `palette`, `couleurs_dominantes`, `css_suggere`,
   `design_image` (orientation, bandeau) et `avertissements` ;
3. `generer_document_professionnel(..., modele_image_id=…)` applique ce CSS
   modèle **avant** le CSS de l'agent (le tien reste prioritaire) et renvoie
   `design_modele`.

Les polices ne se déduisent pas d'une image : fixe-les avec
`--police-titres` / `--police-texte` d'après le modèle (ou `lire_image`).

### Page de couverture (documents de 3 pages ou plus)
```html
<section class="cover">
  <div class="cover-label">Rapport d'analyse</div>
  <h1 class="cover-title">Titre principal du document</h1>
  <p class="cover-subtitle">Sous-titre explicatif sur une ou deux lignes</p>
  <div class="cover-meta">Préparé pour <strong>Client SA</strong> · Octobre 2026 · Version 1.0</div>
</section>
```
La couverture est rendue sur une page séparée, sans en-tête ni numéro de page.
Ne pas mettre de `<div class="page-break"></div>` juste après : la couverture
est déjà une page à part et le saut produirait une page blanche.

### Sommaire (documents de 5 pages ou plus)
```html
<nav class="toc" data-niveaux="3"><h2>Sommaire</h2></nav>
<div class="page-break"></div>
```
Laisse le `<nav>` **vide** : l'outil le remplit avec les titres (H1-H2 par défaut,
`data-niveaux="3"` pour inclure les H3) et calcule les numéros de page. Pas de
sommaire pour un document de moins de 4 pages.

### Titres et introduction
```html
<h1>1. Contexte</h1>
<p class="lead">Une phrase d'accroche qui résume la section.</p>
<h2>1.1 Sous-partie</h2>
<h3>Point détaillé</h3>
```

### Chiffres clés (2 à 4 par ligne, jamais plus)
```html
<table class="kpi"><tr>
  <td><span class="kpi-value">+24 %</span><span class="kpi-label">Croissance CA</span></td>
  <td><span class="kpi-value">1 250</span><span class="kpi-label">Clients actifs</span></td>
</tr></table>
```
`kpi-value` : un chiffre court (6 caractères max). `kpi-label` : 1 à 3 mots.

### Tableau de données
```html
<table class="data">
  <thead><tr><th>Produit</th><th class="num">Quantité</th><th class="num">Montant</th></tr></thead>
  <tbody>
    <tr><td>Licence Pro</td><td class="num">12</td><td class="num">4 800 €</td></tr>
    <tr><td>Formation</td><td class="num">2</td><td class="num">1 600 €</td></tr>
  </tbody>
  <tfoot><tr><td>Total</td><td></td><td class="num">6 400 €</td></tr></tfoot>
</table>
```
- `<thead>` **obligatoire** (sans lui, l'outil le signale).
- Classe `num` sur les colonnes de chiffres (alignées à droite).
- 6 colonnes maximum en portrait.

### Encadrés
```html
<div class="callout">Information ou point clé.</div>
<div class="callout success"><strong>Recommandation :</strong> …</div>
<div class="callout warning"><strong>Attention :</strong> …</div>
<div class="callout danger"><strong>Risque :</strong> …</div>
```
1 à 3 phrases par encadré. Pas plus de 2 encadrés par page.

### Deux colonnes
```html
<table class="layout"><tr>
  <td>Colonne gauche</td>
  <td>Colonne droite</td>
</tr></table>
```
`table.layout` est la façon **fidèle dans tous les formats** de faire des
colonnes. En PDF uniquement, `display:flex`/`grid` fonctionnent (Chromium) ; en
DOCX/PPTX ils ne sont pas traduits (avertissement).

### Divers
| Besoin | Code |
|---|---|
| Saut de page | `<div class="page-break"></div>` |
| Étiquette | `<span class="badge">Nouveau</span>` |
| Chiffres clés | `<div class="kpi-ligne"><div class="kpi"><span class="valeur">4</span><span class="libelle">Lots</span></div>…</div>` (ou `table.kpi`) ; en PPTX : cartes natives |
| Encadré titré | `<div class="boite"><h2>Titre</h2><p>Texte court.</p></div>` (ou `div.bandeau`) ; en PPTX : encadré séparé, titre en gras |
| Image | `<figure><img src="https://…" alt="…"><figcaption>Figure 1 – Légende</figcaption></figure>` ou `<figure data-image="id"></figure>` + `images`. En DOCX : `float:left\|right` (habillage carré), `position:absolute` + `top`/`left`/`z-index` (devant ou derrière le texte), `width` et marges auto sont respectés |
| Image de fond | `style="background-image:url(image:fond)"` (stockage) ou `url(https://…)` ; `body`/`.cover` en DOCX (ancrée derrière le texte), section `slide` en PPTX |
| HTML en image | `<figure data-image-html data-width="800">…HTML+CSS…</figure>` |
| Signature | `<div class="signature"><p>Antananarivo, le 10 octobre 2026</p><p><strong>Nom Prénom</strong><br>Fonction</p></div>` |

Une image entre par **URL http(s)**, **stockage CARSO** (`data-image`,
`image:id`, `url(image:id)`), data URI, SVG inline ou HTML en image. Les
chemins disque (`file:`, `/…`, `C:…`) sont refusés avec un avertissement.

### Graphiques (barres, courbes, camembert, anneau)

Pour insérer un graphique à partir de chiffres réels : écris une **ancre vide** à
l'endroit voulu, puis déclare les données dans le paramètre `graphiques` du tool.

> **Les trois voies ci-dessous valent pour TOUS les outils de génération**
> (INC-123). L'outil change la façon de les déclarer, jamais le résultat :
>
> | Outil | Graphique | Illustration | SVG libre |
> |---|---|---|---|
> | `generer_document_professionnel` | paramètre `graphiques` + ancre `<figure data-graphique>` | paramètre `illustrations` + ancre `<figure data-illustration>` | `<svg>` inline |
> | `generer_document` (`document_spec`) | bloc `{"type": "graphique", "variante": …}` | bloc `{"type": "illustration", "variante": …}` | bloc `{"type": "image", "svg": "…"}` |
>
> Le rendu suit le format : vectoriel en HTML, PNG en DOCX/PDF, image ancrée
> dans un classeur XLSX.

```html
<h2>1. Résultats</h2>
<p>Le CA 2026 dépasse l'objectif de 8 %.</p>
<figure data-graphique="ca-trimestres"></figure>
<div class="callout success"><strong>Lecture :</strong> le T4 porte la croissance.</div>
```

```json
"graphiques": [{
  "id": "ca-trimestres",
  "type": "bar",
  "titre": "CA par trimestre (M MGA)",
  "labels": ["T1", "T2", "T3", "T4"],
  "series": [{"nom": "2025", "valeurs": [120, 180, 150, 190]},
             {"nom": "2026", "valeurs": [160, 210, 240, 250]}],
  "y_label": "M MGA",
  "legende": "Figure 1 – Évolution du chiffre d'affaires"
}]
```

| Règle | Détail |
|---|---|
| Chiffres d'abord | Ce paramètre sert à **représenter des données réelles** : toi, tu fournis uniquement des chiffres lus ou donnés |
| `id` unique | Le corps et `graphiques` doivent se correspondre exactement : ancre sans spec ou spec sans ancre = erreur explicite |
| `type` | `bar` (comparer des séries) · `line` (évolution) · `pie` (répartition, ≤ 5–6 parts) · `donut` (répartition + total au centre) |
| `series` / `valeurs` | `series` pour bar/line, `valeurs` pour pie/donut — jamais les deux |
| Valeurs | Issues d'une lecture (`search_*`, `lire_document`) ou de l'utilisateur : jamais inventées ; en barres, les négatives sont acceptées (axe zéro tracé) |
| PDF / DOCX | PDF : graphique **vectoriel** (net à l'impression). DOCX : converti en PNG haute résolution automatiquement |
| Placement | L'ancre se place APRÈS le paragraphe qui commente le graphique ; chaque figure porte sa `legende` (figcaption) |

### Modifier le modèle d'une organisation (INC-129)

Quand un client impose **son** modèle (offre, rapport, CV, courrier), ne le
redessine pas et ne le régénère pas : copie-le, puis réécris ses éléments.

```text
1. lister les modèles de l'organisation   → identifiant, nom, version
2. lire les éléments du modèle            → element_id, texte, style
3. copier le fichier dans l'objet métier  → la copie devient le document
4. modifier la copie :
     élément : "1. Contexte de l'intervention"
     section : "<p>Le client souhaite…</p><ul><li>…</li></ul>"
     figure  : "<p><img src=\"data:image/png;base64,…\"/></p>"
5. relire les éléments de la copie        ← identifiants recalculés
```

| Règle | Détail |
|---|---|
| Aucun placeholder | Les modèles réels n'ont pas de `{{clé}}` : on réécrit des textes, des titres et des tableaux existants |
| Style préservé | le remplacement de texte garde le style du paragraphe et reprend la mise en forme du premier run ; pour mixer les styles, fournir des segments |
| HTML | le remplissage accepte `h1`-`h6`, `p`, `ul`/`ol`, `table` (fusions), `img` en data URI base64 et `<svg>` (rasterisé) |
| Images | Base64 uniquement : aucun chemin local, aucune URL supposée accessible |
| Identifiants | Toujours lus, jamais inventés ; ils changent après chaque édition |
| Versions | Chaque édition crée une version ; le document reste `proposed` |
| Modèle PDF | Pas de structure éditable : `generer_document` avec `modele: {organisation_id, type_document}` (identité visuelle seulement) |

### Livrable produit par script, rattaché à l'objet (INC-124)

Un script peut produire un fichier **sous** le dossier métier et le faire
déposer : ajoute `ancre` + `entity_id`, et déclare chaque fichier dans `livrables`.
Le script tourne dans un dossier de travail supprimé après l'appel ; il lit le
dossier de l'objet et les modèles de l'organisation. Code de sortie ≠ 0 ⇒ rien
n'est déposé. Sans `ancre`, le script reste dans ton espace personnel.

### Schémas et illustrations (SVG écrit par toi)

Un graphique représente des **chiffres** ; un **schéma** représente une **idée** :
organigramme, chaîne de responsabilités, flux d'un processus, cycle, frise
chronologique, carte mentale, schéma technique. Dans ce cas, écris toi-même un
`<svg>` inline — c'est autorisé et attendu.

```html
<h2>2. Organisation de la mission</h2>
<figure>
  <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 150" role="img">
    <title>Organigramme de l'équipe</title>
    <rect x="140" y="8" width="120" height="32" rx="6" fill="#1E3A5F"/>
    <text x="200" y="28" text-anchor="middle" font-family="Arial" font-size="11" fill="#ffffff">Chef de mission</text>
    <line x1="200" y1="40" x2="200" y2="62" stroke="#333" stroke-width="1.5"/>
    <line x1="70" y1="62" x2="330" y2="62" stroke="#333" stroke-width="1.5"/>
    <line x1="70" y1="62" x2="70" y2="84" stroke="#333" stroke-width="1.5"/>
    <rect x="20" y="84" width="100" height="30" rx="6" fill="#EFF6FF" stroke="#2563EB"/>
    <text x="70" y="103" text-anchor="middle" font-family="Arial" font-size="11" fill="#1F2937">Formateur</text>
    <rect x="280" y="84" width="100" height="30" rx="6" fill="#EFF6FF" stroke="#2563EB"/>
    <text x="330" y="103" text-anchor="middle" font-family="Arial" font-size="11" fill="#1F2937">Logistique</text>
  </svg>
  <figcaption>Figure 2 – Organisation de l'équipe</figcaption>
</figure>
```

| Règle | Détail |
|---|---|
| `viewBox` | Obligatoire en pratique : c'est lui qui met le schéma à l'échelle de la page. `xmlns` est ajouté s'il manque |
| `<title>` | Donne-la : elle devient le **texte alternatif** de l'image en DOCX |
| Couleurs explicites | `fill` / `stroke` sur chaque forme : le thème ne colore **pas** le SVG. Reprends les teintes du thème (`#1E3A5F`, `#2563EB`, `#EFF6FF` en corporate) |
| Texte dans le SVG | `<text>` avec `font-family="Arial"` et `font-size` en px — le SVG ne connaît pas les styles du thème |
| Flèches | Un `<defs><marker id="fleche">…</marker></defs>` puis `marker-end="url(#fleche)"` sur la ligne — la référence interne `#…` est acceptée |
| Interdits | `<script>`, `<foreignObject>`, animation (`<animate>`) ; toute référence `http(s)://` ou `file://` est **retirée** (un schéma ne dépend d'aucune ressource distante) |
| Taille | Raisonnable : un schéma plus large que la page est réduit (PDF), une image plus haute que la page est réduite aussi (DOCX) |
| PDF / DOCX | PDF : schéma **vectoriel** (net à l'impression). DOCX : converti en PNG haute résolution — un livrable à remettre en PDF reste le meilleur choix pour un schéma |

Un schéma **remplace** un paragraphe explicatif : place-le après la phrase qui le
commente, dans un `<figure>` avec sa `<figcaption>`. N'écris pas de schéma
décoratif, et n'y mets aucune donnée inventée.

### Illustre par défaut (même sans demande explicite)

Un document long se lit mieux **illustré**. Quand le CONTENU s'y prête, ajoute
toi-même le visuel qui remplace ou résume le texte — sans attendre qu'on te le
demande. L'utilisateur doit comprendre d'un coup d'œil ce qu'un paragraphe
explique en dix lignes :

| Ce que dit le texte | Visuel à ajouter |
|---|---|
| étapes, phases, cycle, processus ordonnés | frise / cycle en `<svg>` inline |
| comparaison de chiffres (catégories, périodes) | graphique `bar` / `line` via `graphiques=[…]` |
| répartition d'un total en parts | `pie` / `donut` |
| structure, acteurs, responsabilités | organigramme `<svg>` |
| flux, circuit entre entités | schéma à flèches `<svg>` |
| évolution dans le temps | courbe `line` |
| plan, jalons d'un projet | frise + `table.data` de détail |

Les garde-fous, inchangés mais **décisifs** :

- **Données réelles uniquement** : un visuel sans chiffres réels à montrer ne
  s'ajoute pas — et jamais de valeur inventée pour « remplir » un graphique ;
- **1 visuel par idée** : illustre l'idée principale d'une section, pas chaque
  phrase ; pas de visuel décoratif de remplissage ;
- toujours une `<figcaption>` (« Figure N – … »), placée après la phrase qui
  commente le visuel ;
- un tableau court (≤ 4 lignes) reste un tableau : ne double pas l'information
  en tableau + graphique ;
- **PPTX** : une diapositive visuelle vaut mieux qu'une diapositive à 7 puces —
  mets la figure ou le graphique, et déplace le commentaire à l'oral dans
  `aside.notes`. Une figure seule ou un bandeau large passe automatiquement
  pleine largeur dans le deck.

### Présentation (format="pptx") — une idée par diapositive

Quand l'utilisateur demande une **présentation** (deck, slides, PowerPoint),
même outil avec `format="pptx"` et un `contenu_html` en diapositives :

```html
<section class="cover">
  <div class="cover-label">Présentation</div>
  <h1 class="cover-title">Offre de formation DATA 2026</h1>
  <p class="cover-subtitle">Proposition technique</p>
  <div class="cover-meta">CARSO · Octobre 2026</div>
</section>
<section class="slide">
  <h1>Synthèse</h1>
  <p class="lead">Le message clé en une phrase.</p>
  <div class="kpi-ligne">
    <div class="kpi"><span class="valeur">5 j</span><span class="libelle">Durée</span></div>
    <div class="kpi"><span class="valeur">12</span><span class="libelle">Participants</span></div>
  </div>
  <div class="boite"><h2>À retenir</h2><p>Un message court, une ou deux phrases.</p></div>
  <div class="bandeau">Décision attendue avant le 30 juin.</div>
  <aside class="notes">Ce que je dis à l'oral, hors diapositive.</aside>
</section>
```

| Règle | Pourquoi |
|---|---|
| `<section class="cover">` en premier | la couverture ouvre le deck |
| UNE `<section class="slide">` par diapositive, `h1` = titre | une diapositive sans titre est muette |
| 6 puces maximum, puce ≤ 180 caractères, ≤ 4 chiffres clés | une diapositive porte une idée, pas un document |
| chiffres clés : cartes `div.kpi-ligne > div.kpi` (`.valeur` + `.libelle`) | rendues en cartes natives ; `table.kpi` reste accepté (bandeau de chiffres) |
| messages et blocs : `div.boite` (titre `h2`/`h3` + `p`) ou `div.bandeau`, pas un `table.layout` | chaque encadré est un bloc distinct (fond, bordure, titre en gras), pas un tableau |
| tableau ≤ 6 colonnes et ≤ 10 lignes | le reste est illisible projeté |
| `aside.notes` sur chaque diapositive de contenu | notes présentateur PowerPoint |
| `figure`/ancre `data-graphique` admises | converties en image PNG (PowerPoint ne lit pas le SVG) |
| une idée visuelle = une diapo figure, texte en `notes` | une diapo illustrée se lit ; une diapo à 7 puces se saute |
| figure seule ou bandeau large (frise, cycle) | automatiquement PLEINE LARGEUR dans la diapositive |

Le moteur empile chaque bloc dans l'ordre du HTML (texte, chiffres clés,
figure, tableau, encadrés), chacun à sa hauteur estimée : pas de bloc unique
collé en bas, pas de grand vide central. Si une diapositive est « trop
chargée » ou « trop haute », coupe-la en deux. Le retour porte `diapositives`
(et non `pages`). Un deck revient avec un **PDF d'aperçu** (`documents.pdf`,
une page par diapositive) : `render_document` le lit pour contrôler le rendu
avant de présenter. `orientation` et `css_supplementaire` n'ont aucun effet sur
un deck (16:9 fixe).

## 4. Recettes par type de document

| Type | Structure recommandée |
|---|---|
| Présentation / deck | `format="pptx"` : cover → synthèse (lead + kpi) → contexte → solution → planning (table.data) → conclusion (callout) |
| Rapport / étude | cover → toc → synthèse (kpi + callout success) → sections numérotées → conclusion → annexes |
| Offre / proposition | cover → contexte du besoin → solution proposée → planning (table.data) → moyens (table.data + tfoot) → conditions → signature |
| Devis / facture | pas de cover ; `table.layout` (émetteur / client) → h1 « Devis n° … » → table.data avec tfoot (HT, TVA, TTC) → conditions de paiement |
| Compte rendu | pas de cover ; h1 + lead (date, lieu, participants) → points abordés (h2) → décisions (callout success) → actions (table.data : action / responsable / échéance) |
| Lettre | pas de cover ; `table.layout` (expéditeur / destinataire) → objet en `<strong>` → corps → signature |
| CV | h1 nom + lead poste → `table.layout` (compétences / expériences) → sections courtes |
| Note / mémo (1–2 pages) | h1 → lead → 2 ou 3 h2 → callout final. Ni cover ni toc |
| Fiche technique / checklist | h1 → paires (table.layout) → table.data des points de contrôle → callout d'attention |

## 5. Lire le résultat de l'outil

Le retour porte `statut`, `nom`, `type_document`, `pages`, `avertissements`,
`conseil` et `documents` :

```json
{
  "statut": "proposed",
  "nom": "bilan_t3_2026.pdf",
  "documents": {"principal": "…", "format": "pdf"},
  "pages": 4,
  "avertissements": [],
  "conseil": "Rendu sans avertissement : vérifie tout de même l'aperçu des pages."
}
```

- **Le document naît en PROPOSITION** : il n'est officiel qu'après validation
  humaine. Ne l'annonce jamais comme définitif.
- Pour un DOCX, `documents.pdf` porte le **PDF jumeau** déposé en même temps :
  c'est lui qui donne l'aperçu (`render_document` ne rend que des PDF).
- **Corrige chaque avertissement** puis régénère :

| Avertissement | Correction |
|---|---|
| flex/grid/absolute/float détecté (DOCX/PPTX) | Rendu fidèle en PDF seulement (en DOCX, une image en `float`/`absolute` est gérée) : remplace par `table.layout`/`div.kpi-ligne` ou génère un PDF |
| Image de fond CSS d'un bloc (DOCX) | En DOCX elle n'est posée que sur `body` et `.cover` : utilise une `<img>`, ces deux sélecteurs, ou génère un PDF |
| Image locale refusée / Image distante non intégrée | Utilise `<figure data-image='id'>` + `images` (stockage), une URL `http(s)` valide, ou `url(image:id)` en CSS |
| CSS : @import ou url(file:/javascript:) ignoré | Retire l'import ou l'URL interdite (aucune ressource externe n'entre dans le document) |
| Syntaxe Markdown détectée | `**x**` → `<strong>x</strong>`, `## x` → `<h2>x</h2>` |
| Placeholder détecté (`[Nom]`, `XXX`, lorem ipsum) | Mets la vraie valeur, ou demande-la à l'utilisateur |
| Aucun titre `<h1>` | Ajoute une hiérarchie de titres |
| Formules creuses | Reformule de façon concrète |
| Restes de conversation d'assistant | Supprime « Bien sûr ! », « Voici votre… » |
| Tableau de N colonnes | `orientation: "paysage"` ou découpe le tableau |
| Tableau sans `<thead>` | Ajoute la ligne d'en-tête |
| Image distante non intégrée (DOCX) | Image locale ou `data:image` |
| Ancre de graphique en double / sans id | Un `id` unique par graphique, une seule ancre chacun |
| SVG sans viewBox ni largeur | Ajoute `viewBox="0 0 800 400"` : sans lui, le schéma ne se met pas à l'échelle |
| `<foreignObject>` retiré du SVG | Dessine avec les primitives SVG (rect, circle, path, text) — pas de HTML dans un schéma |
| Référence distante retirée du SVG | Un schéma n'embarque que du dessin : pas d'URL `http`, pas de fichier externe |
| Attribut d'événement retiré | `onclick`/`onload` n'ont aucun sens dans un document : supprime-les |
| SVG dans un DOCX | Attendu : converti en image. Pour un schéma vectoriel net, livre en `pdf` |
| Beaucoup de contenu sur une seule page | Ajoute des sauts de page / découpe en sections |

- Ensuite : `render_document` pour VOIR les pages, puis
  `proposer_telechargement_document` avec l'identifiant **réel**.
- Quand le document est bon, donne à l'utilisateur le **nombre de pages** et un
  résumé en une phrase. N'affiche pas le HTML sauf si on te le demande.

## 6. Règles de qualité du contenu

- Phrases concrètes : faits, chiffres, dates, noms, exemples. Pas de remplissage.
- Paragraphes de 2 à 5 phrases, une idée par paragraphe.
- Varier les composants : pas plus de 2 listes à puces d'affilée ; chaque page doit
  avoir au moins un élément visuel (kpi, tableau, encadré, graphique) quand le contenu s'y prête.
- Numéroter les sections des documents longs (1., 1.1…).
- Chiffres au format français : `1 250`, `4 800 €`, `12,5 %`.
- **Jamais le tiret cadratin « — »** dans un document : le remplacer par « : »,
  une virgule ou des parenthèses (le moteur remonte un avertissement et il
  faudra régénérer).
- Éviter : « Il est important de noter que », « Dans un monde en constante
  évolution », « jouer un rôle crucial », « En somme », « Plongeons »,
  « N'hésitez pas à ».
- Jamais de Markdown dans le HTML. Jamais de placeholders `[Nom]` : demande
  l'information ou utilise « (à compléter) » en le signalant à l'utilisateur.
- **Aucune donnée inventée** : les montants, dates, effectifs, lieux et
  disponibilités viennent d'une lecture réelle (`search_*`, `lire_document`) ou de
  l'utilisateur. Une donnée absente s'écrit « (à compléter) » — jamais un blanc
  silencieux, jamais une valeur plausible.
- Le `type_document` de dépôt est un vocabulaire **fermé**, à reprendre
  exactement : `offre`, `appel_proposition`, `cv`, `fiche_technique`,
  `fiche_presence`, `liste_beneficiaires`, `checklist`, `rapport`,
  `justificatif`, `budget`, `template`, `autre`, `non_classe`. Les noms de
  profils (`offre_financiere`, `offre_technique`) n'en sont PAS : pour une offre
  technique ou financière, le type est `offre` — le profil se règle dans le
  contenu du document, pas dans le type.
- L'ancre métier (`ancre` + `entity_id`) n'est renseignée que si l'objet existe
  réellement : **jamais d'identifiant inventé**.

## 7. Contraintes techniques

- `<script>`, `<iframe>`, `<form>` sont interdits (supprimés). Le CSS est
  nettoyé : `@import`, `expression()`, `javascript:`, `url(file:)` retirés.
- Tout le CSS standard est permis (alignements, tailles, couleurs, polices,
  marges, fonds, images de fond, sélecteurs). Les polices doivent être
  disponibles sur le serveur ou être des polices système : pas de `@import` de
  police externe.
- `display:flex`/`grid` sont fidèles en PDF (Chromium) ; en DOCX/PPTX ils sont
  signalés et ignorés : utilise `table.layout`, `div.kpi-ligne` ou livre en PDF.
  En DOCX, une **image** accepte `float:left|right` (habillage carré sur la
  marge), `position:absolute` avec `top`/`left`/`right`/`bottom` et `z-index`
  négatif (derrière le texte) ou positif (devant), la largeur CSS et
  l'alignement (`text-align` hérité ou marges auto, centré par défaut). Les
  autres `position:absolute` (texte) sont signalés et ignorés.
- **Polices** : une liste CSS `font-family` est lue dans l'ordre ; la première
  famille générique (`sans-serif`, `serif`, `monospace`) ou connue
  (`Georgia`, `Arial`, `Calibri`, `Times New Roman`…) est retenue. Mets la
  police système voulue en premier (`font-family: Georgia, serif`) pour éviter
  une « police manquante » dans PowerPoint ou Word.
- Le DOCX est un vrai document Word (styles Titre 1/2/3, sommaire Word, tableaux
  colorés, numéros de page). Word peut proposer de **mettre à jour les champs** à
  l'ouverture : c'est normal, préviens l'utilisateur d'accepter.
- Le PDF est le rendu le plus fidèle (navigateur Chromium côté serveur) :
  choisis-le par défaut pour un design ambitieux.
- Le rendu prend quelques secondes (chaque appel de l'outil) : c'est normal,
  n'appelle pas l'outil plusieurs fois avec le même contenu.

## 8. Checklist avant d'appeler l'outil

- [ ] Hiérarchie H1 > H2 > H3 respectée, sections numérotées si le document est long
- [ ] Couverture si ≥ 3 pages, sommaire (vide) si ≥ 5 pages
- [ ] Chiffres clés en cartes `div.kpi-ligne > div.kpi` (ou `table.kpi`), tableaux en `table.data` avec `<thead>` et classe `num`
- [ ] Au moins un `callout` pour le message principal
- [ ] Design adapté au sujet (palette, police, couverture, mise en page) : pas le thème par défaut par réflexe
- [ ] Aucun Markdown, aucun placeholder ; `<script>` absent ; chemins disque absents (images par stockage/URL/HTML en image)
- [ ] `titre` et `auteur` renseignés, `theme` et `orientation` choisis
- [ ] `type_document` pris dans le vocabulaire fermé, ancre seulement si réelle

## 9. Exemple minimal complet

```json
{
  "titre": "Compte rendu – Comité projet du 9 octobre 2026",
  "format": "pdf",
  "auteur": "Équipe projet",
  "theme": "corporate",
  "type_document": "rapport",
  "contenu_html": "<h1>Comité projet – 9 octobre 2026</h1><p class=\"lead\">Participants : C. Martin, J. Diallo, L. Petit. Durée : 1 h.</p><h2>1. Avancement</h2><p>Le lot 2 est livré avec une semaine d'avance. Le lot 3 démarre le 14 octobre.</p><div class=\"callout success\"><strong>Décision :</strong> la recette du lot 2 est validée.</div><h2>2. Actions</h2><table class=\"data\"><thead><tr><th>Action</th><th>Responsable</th><th>Échéance</th></tr></thead><tbody><tr><td>Planifier la recette du lot 3</td><td>J. Diallo</td><td>18/10/2026</td></tr><tr><td>Mettre à jour le budget</td><td>L. Petit</td><td>21/10/2026</td></tr></tbody></table>"
}
```
