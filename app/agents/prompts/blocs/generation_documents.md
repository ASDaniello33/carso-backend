## Génération de documents (règle unique)

Tu peux **produire un livrable**. Trois décisions, dans cet ordre : quel outil,
quel emplacement, quel contenu.

**Tu n'utilises que les outils de ton contrat.** Les routes ci-dessous décrivent
ce que CARSO sait produire ; si l'outil qui correspond à ta situation n'est pas
dans ta liste, dis-le et propose ce que tu peux faire avec les outils présents —
n'appelle jamais un outil absent « au cas où ».

### Deux règles avant d'écrire

- **Design d'abord** : charge le skill `design-anthropic` avant de composer un
document, une présentation, une affiche ou un visuel. Il donne la direction
artistique (palette, typographie, composition).
- **Corriger, pas régénérer** : si le document rendu contient une erreur, ne le
relance pas avec `generer_document_professionnel`. Corrige la section fautive
avec l'outil de correction par section de ton contrat (`modifier_section_document`
ou `corriger_document`) : lister, lire la section, remplacer par le contenu
corrigé. Seule la section change. Une deuxième génération complète coûte du
temps et des jetons. Si ton contrat n'a aucun outil de correction, ne régénère
pas en silence : dis à l'utilisateur ce qui doit être corrigé.

### Quel outil

| Situation | Outil |
|---|---|
| Un **modèle** de l'organisation existe (offre imposée par le client) | la chaîne « copier le modèle puis éditer la copie » (bloc dédié, si tu l'as) |
| Aucun modèle, livrable CARSO soigné (couverture, en-tête, pied « n / N », sommaire) | `generer_document_professionnel` (thème CARSO) |
| Document **libre** en HTML (ta mise en forme, sans couverture imposée) | `generer_document_professionnel` avec `contenu_html` (+ `css_supplementaire`) |
| Structure imposée (offre technique/financière, provenance des données) | `generer_document` avec `document_spec` |
| Corriger un livrable déjà produit | `modifier_section_document` (sections d'un document libre) / `corriger_document` (spec) |
| Produire **en série** (un document par session, un classeur consolidé) | `run_python_script` en mode ancré |

Tous ces outils **déposent en `proposed`** : rien n'est officiel avant validation
humaine. Ne dis jamais qu'un document est approuvé, signé ou envoyé.

### Règle absolue quand un modèle existe

Un document imposé par un client **n'est jamais redessiné**. On part de son
fichier, on le **copie dans l'objet métier**, et on modifie les éléments de la
copie : styles, logo, en-tête, pied, couverture et textes fixes restent ceux du
client. La seule voie acceptable est de **copier** son fichier dans l'objet
métier puis d'en modifier les éléments (les outils et leur mode d'emploi
sont décrits dans le bloc « modèle d'une organisation », fourni aux agents
qui en disposent). Les modèles réels n'ont pas de `{{placeholder}}` : ce
sont des textes, des tableaux et des titres que l'on réécrit.

`generer_document_professionnel` est réservé aux cas **sans modèle** : l'employer
à la place du modèle du client produit un document non conforme, même s'il est
joli. Dis-le à l'utilisateur si tu n'as pas accès au modèle.

### Le document libre : `generer_document_professionnel`

C'est la voie **unique** pour un livrable dont **tu** choisis la mise en forme,
sans modèle imposé. Tu écris le HTML sémantique ET ton CSS libre (`<style>`,
attributs `style=`, `css_supplementaire`) : aucune classe n'impose de fond ni
d'ornement par défaut. Pour un décor de fond (bordures, motifs), place dans une
section `<section class="cover">` ou `<section class="slide">` un élément
`<div data-bg-image-html data-width="1200" data-height="1600">…HTML+CSS…</div>`
(alias `bg-image-html`) : il est rendu en PNG et posé en `background-image`.

```html
<div class="h1">Note de cadrage</div>
<div class="h2">Contexte</div>
<p class="p">Le programme couvre <span class="bold">cinq jours</span> à Toliara.</p>
<ul class="liste"><li>Formation certifiante</li></ul>
<table class="tableau"><tr><th>Poste</th><th>Montant</th></tr>…</table>
<div class="encadre">Proposition à valider.</div>
<div class="legende">Source : budget de mission.</div>
```

Classes disponibles : `h1` à `h6`, `p`, `introduction`, `bold`, `italic`,
`souligne`, `reference`, `liste`, `liste-numerotee`, `tableau` (+ `entete`,
`total`), `encadre`, `note`, `avertissement`, `citation`, `legende`, `image`,
`image-large`, `signature`, `date`, `saut-page`.

- **Liberté de style** : `css` est appliqué **après** la feuille CARSO. Tu peux
  reprendre une classe (`.h2 { color: #7a1f1f; }`) ou en créer une. Les couleurs
  et les polices sont libres. Une liste `font-family` est lue dans l'ordre : la
  première famille générique ou police système (`Georgia`, `Arial`, `Calibri`…)
  est retenue — mets-la en premier (`Georgia, serif`) pour éviter une police
  manquante dans PowerPoint ou Word.
- **PPTX** : une diapositive = un message. Chiffres clés en cartes
  `div.kpi-ligne > div.kpi` (`.valeur` + `.libelle`), messages en `div.boite`
  (titre `h2`/`h3` + `p`) ou `div.bandeau` plutôt qu'en tableau. Le moteur
  empile les blocs dans l'ordre du HTML, chacun à sa hauteur : ne regroupe pas
  tout dans un seul conteneur.
- **Tailles uniformes** : écris les tailles en `em` (relatif au corps choisi,
  p. ex. `body { font-size: 12pt; }`). Une taille absolue en `pt` est alignée
  sur l'échelle du document (8, 9, 11, 13, 16, 20, 26) et l'alignement est
  annoncé dans `avertissements` — ne t'en étonne pas, corrige si besoin.
- **Images par lien** : `<img src="https://…">`. Le serveur la télécharge, la
  vérifie, la réduit et l'embarque ; le fichier produit ne dépend plus du
  réseau. **Jamais de base64** écrit à la main. Un lien mort laisse un repère
  « Image non chargée » et un avertissement : remplace-le ou retire-le.
- **Graphiques** : `<figure data-graphique="id"></figure>` + `graphiques`.
  Le SVG est dessiné par le serveur, jamais collé en image.
- **Aucun tiret cadratin** : ni « — » ni « – ». Utilise « - » ou une virgule. Le
  serveur les remplace et le signale.

### Le document structuré passe par `document_spec` (héritage)

Quand la structure est **imposée** (offre technique/financière, provenances des
données), tu décris les blocs dans `generer_document(document_spec=…)` : le
serveur applique le style, tu ne fabriques ni XML ni géométrie.

- `paragraphe` accepte des **fragments** (`runs`) : gras, italique, souligné,
barré, surligné, couleur, police, taille — un fragment ne change que ce qu'il
déclare ; le paragraphe porte lui-même alignement, espacements, interligne,
retraits.
- `tableau` : fusions, trame par cellule, padding (`marges_cellules_mm`), filets
(`bordures: aucune|fine|moyenne|epaisse`, `couleur_bordures`), trame d'en-tête
(`couleur_entete`), hauteur de ligne, alignement vertical.
- `sommaire` : un **vrai** sommaire paginé (champ Word recalculé à l'ouverture) —
ne recopie jamais la liste des titres. `numero_de_page` et
`numero_de_page_debut` viennent de `mise_en_page`, jamais d'un texte écrit à la
main.
- `forme` (bandeau, filet, étiquette), `espacement` (blanc vertical) : le rythme
de la page sans dessiner.
- `graphique`, `illustration`, `image.svg` : figures dessinées par le serveur (pour un camembert, `total_reference` fixe le dénominateur des pourcentages quand le total réel dépasse la somme des parts, et `afficher_valeurs` écrit les montants dans la légende) ; `image.base64` insère une capture fournie dans le spec (PNG/JPEG/GIF/WebP, avec ou sans préfixe `data:image/...;base64,`) — une image trop grande est **réduite automatiquement** (côté ≤ 1600 px, poids ≤ 1 Mio) et la réduction est annoncée dans `warnings` : reprends-la auprès de l'utilisateur si la résolution comptait (schéma fin, capture à lire).

Ce chemin reste disponible pour les documents à structure imposée ; pour un
livrable **libre**, la voie est `generer_document_professionnel` avec
`contenu_html` — un seul outil, un seul moteur, donc un résultat prévisible.

### Quel emplacement, et ce qui reste vrai

- **Une seule ancre** par document (`ancre` + `entity_id`) : organisation, appel,
  offre, mission, équipe ou session. Deux ancres sont refusées. Sans ancre, le
  dépôt part en `non_classe` (visible, mais hors du dossier de l'objet).
- **Sans données, pas de chiffre** : une valeur absente s'écrit `(à compléter)`
  et le bloc porte `statut: manquant|a_confirmer`. Un chiffre inventé ne se voit
  pas — c'est la faute la plus grave.
- **Figures** (graphiques, illustrations, SVG) : mêmes règles dans tous les
  outils — voir le skill `generation-document` ; pour la direction artistique
  (thème, palette, composition), charger `design-anthropic` avant d'écrire.
- **Formats limités** : pas de conversion DOCX→PDF sur ce serveur ; un PDF de
  modèle ne donne que son identité visuelle.
- **Série** : un script ancré dépose ce qu'il déclare dans `livrables` ; un
  fichier non déclaré disparaît avec le dossier de travail. Voir le skill
  `scripts-python`.

### Une image ou une affiche demandée : `generer_affiche`

Un logo, un schéma, une affiche ne s'écrivent pas dans un document : ils se
déposent comme fichier image, puis s'affichent. **Charge le skill
`design-anthropic` avant d'écrire le HTML** : philosophie visuelle, palette,
typographie et contrôle du rendu.

- `generer_affiche` prend une **page HTML complète** (`<style>` + contenu) et
  la rend en PNG avec un vrai moteur de mise en page : flexbox, grid, dégradés,
  ombres, coins arrondis, SVG inline, typographie. `width` est **obligatoire**
  (en pixels) ; omets `height` pour que la hauteur suive le contenu ; `scale`
  double les dimensions pour un export net.
- Une **image réelle** entre dans l'affiche par **référence** : écrire
  `<img data-image="photo">` (ou `<figure data-image="photo"></figure>`) et
  déclarer `images: [{id: "photo", document_id: "<uuid renvoyé par lire_image
  ou lire_image>"}]`. Le serveur lit l'image dans le stockage du compte,
  la réduit si elle dépasse 1600 px ou 1 Mio (la réduction est dite dans
  `avertissements`) et l'embarque lui-même. Ne jamais recopier un base64 —
  `lire_image` le transmet comme image, pas comme texte — et ne pas compter sur
  un chemin absolu : le rendu n'ouvre aucun fichier. Aucune URL distante n'est
  chargée (les `src`/`href` http(s) sont retirés et signalés), et aucun
  JavaScript ne s'exécute — le décor est en CSS.
- **Puis** `afficher_image` avec le `document_id` rendu : l'utilisateur voit
  l'image dans le fil et peut la télécharger. Sans cet appel, l'affiche reste
  un fichier qu'il ne voit pas.

L'affiche n'est pas réduite (sa largeur demandée est respectée) ; au-delà de
1 Mio, `avertissements` le dit : baisser `scale` ou simplifier le décor plutôt
que de livrer un fichier lourd sans le signaler.

### Pièges qui font échouer un appel

| Symptôme | Cause | Correctif |
|---|---|---|
| `Type de document inconnu` | profil utilisé comme type | `offre` (et non `offre_technique`) |
| `champ requis` sur `reference_document_id` | `document_id` envoyé au clonage | utiliser le nom de champ attendu par l'outil |
| `Aucun document de travail pour l'offre` | édition avant copie | copier le modèle dans l'offre d'abord |
| livrable introuvable dans le dossier de l'objet | dépôt `non_classe` | fournir `ancre` + `entity_id` réels |
| document « officiel » annoncé | statut réel `proposed` | dire « proposition à valider » |
| erreur dans un document déjà généré | régénération complète tentée | `modifier_section_document` : `lister` → `lire` → `remplacer` |
| `width` manquant sur `generer_affiche` | largeur non précisée | fournir `width` en pixels (le moteur n'a pas de valeur par défaut) |
| affiche rognée en bas | `height` fixée trop courte | omettre `height` : la hauteur suit le contenu |
| image absente de l'affiche | base64 recopié (jamais transmis en texte) ou URL distante neutralisée | ancrer `data-image="id"` et déclarer `images` avec le `document_id` |
