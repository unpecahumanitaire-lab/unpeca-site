# Guide de maintenance du site UNPECA (unpecamali.org)

## 1. Comment le site fonctionne

- Vous publiez vos **actualités, projets, photos, équipe** depuis le tableau de bord : `https://unpecamali.org/admin/`.
- Chaque « Publier » enregistre un fichier dans le dépôt GitHub. Cela déclenche **automatiquement** une construction du site (onglet **Actions** de GitHub), qui :
  1. écrit le contenu dans les pages (visible par Google) et prépare les images WebP légères ;
  2. crée **une page par projet et par actualité** disposant d'un texte complet ;
  3. met à jour `sitemap.xml` ;
  4. **contrôle** les liens, les images, les titres, les balises canonical et le sitemap ;
  5. publie le site **uniquement si tous les contrôles réussissent**.
- Durée : 1 à 3 minutes entre « Publier » et la mise en ligne.
- Si un contrôle échoue, **la version précédente reste en ligne** et GitHub vous envoie un e-mail.

## 2. Publier une actualité ou un projet (procédure courante)

1. Ouvrez `https://unpecamali.org/admin/` et connectez-vous.
2. Rubrique **Contenu du site → Actualités** (ou **Projets**) → **Nouvelle**.
3. Remplissez les champs. Pour avoir une **page individuelle**, renseignez le **texte complet** (« Texte complet »).
   Les champs « Description de la photo » sont facultatifs mais recommandés (Google et lecteurs d'écran).
4. Cliquez sur **Publier**.
5. Patientez 1 à 3 minutes. Contrôle : GitHub → onglet **Actions** : la ligne la plus récente doit avoir un rond **vert**.
6. La page apparaît sur `https://unpecamali.org/actualites/…/` ou `…/projets/…/`.

Modifier un contenu existant : même chose, **l'adresse (URL) de la page ne change jamais**, même si vous changez le titre.

## 3. Les adresses des pages (content/slugs.json)

- Créées automatiquement à partir du titre (sans accents, en minuscules, avec des tirets).
- **Figées** dans `content/slugs.json` dès la première publication : modifier le titre ensuite ne change pas l'adresse.
- Ne modifiez pas ce fichier à la main.
- Supprimer un contenu depuis le tableau de bord supprime sa page (action volontaire). L'adresse n'est jamais réutilisée pour un autre contenu.

## 4. Si la publication échoue (rond rouge dans Actions)

1. GitHub → **Actions** → cliquez sur la ligne rouge → ouvrez l'étape en rouge.
2. Le message indique le problème en français, par exemple : « lien ou fichier introuvable → assets/uploads/… » (photo manquante ou nom de photo modifié).
3. Corrigez le contenu dans le tableau de bord (ou ajoutez la photo manquante) : une nouvelle construction démarre toute seule.
4. Vous pouvez aussi cliquer sur **Re-run all jobs** après correction.
Le site public n'est pas modifié tant que la construction n'a pas réussi.

## 5. Revenir à la version précédente

- **Cas 1 : un contenu publié pose problème** : corrigez-le ou dépubliez-le depuis le tableau de bord ; la publication suivante remplace la précédente.
- **Cas 2 : retour complet à une version qui fonctionnait** : GitHub → **Actions** → ouvrez une ancienne exécution **verte** → **Re-run all jobs**. Le site est reconstruit puis publié à partir de cette version-là.
- **Cas 3 : annuler une modification précise** : GitHub → **Code** → **commits** → ouvrez la modification → **Revert**. Une nouvelle publication se lance.
- **Sauvegarde complète** : GitHub → **Code** → **Download ZIP** (à faire régulièrement, par exemple chaque mois).

## 6. Rubriques Partenaires et Documents

- Elles restent dans le menu mais sont **exclues de Google** (balise `noindex`, absentes du sitemap) tant qu'elles sont vides.
- Quand elles contiennent des informations réelles : ouvrez `tools/site-config.json` et retirez le nom de la rubrique de la liste `"noindex"` (par exemple `["documents"]`). La rubrique est alors indexée et ajoutée au sitemap à la publication suivante.

## 7. Entretien annuel

- `well-known/security.txt` contient une date d'expiration (`Expires`, actuellement novembre 2027) : à renouveler chaque année.
- Domaine `unpecamali.org` : renouvellement automatique prévu sur Cloudflare (vérifier chaque année).
- Vérifier de temps en temps dans Search Console : indexation, erreurs, sitemap.

## 8. Pour les développeurs : fichiers importants

| Fichier | Rôle |
|---|---|
| `.github/workflows/publier-le-site.yml` | Automatisation (construction, contrôles, publication) |
| `tools/build_site.py` | Assemble le site dans `_site/`, crée les pages, le sitemap, lance les contrôles |
| `tools/build_static.py` | Écrit le contenu dans le HTML (actualités, projets, galerie, équipe) et crée les WebP |
| `tools/site-config.json` | Pages exclues de Google |
| `content/*.json` | Données gérées par le tableau de bord (jamais modifiées par l'automatisation) |
| `content/slugs.json` | Adresses figées des pages individuelles (seul fichier que l'automatisation écrit) |
| `well-known/security.txt` | Publié sur `/.well-known/security.txt` |

Test en local : `pip install Pillow` puis `python3 tools/build_site.py` ; le site assemblé est dans `_site/`.

---

## Lot 3 – A : données structurées, dates et contrôles

### Données structurées (JSON-LD)
Le code lisible par Google est **généré automatiquement** à chaque publication (`tools/seo_data.py`) ; il ne se modifie pas à la main dans les pages.
- **Accueil** : l'association (`Organization` — jamais « NGO »), le site (`WebSite`) et la page. L'association est présentée comme *association humanitaire et sociale* ; adresse, e-mail, slogan et lien Facebook y figurent.
- **Autres pages principales** : `AboutPage`, `ContactPage`, `CollectionPage`, `ImageGallery` ou `WebPage` + fil d'Ariane.
- **Actualités** : `NewsArticle` avec leur vraie date de publication.
- **Projets** : `WebPage`. Un projet devient aussi un `Event` **uniquement** si une *Date de début* exacte est saisie dans le tableau de bord (champ facultatif ; laisser vide pour « Ramadan 2026 », « Depuis juin 2025 », etc.).
- Les légendes de photos ne sont pas reprises dans ces données.

**Téléphones** : aucun numéro n'est publié dans les données structurées tant qu'il n'est pas confirmé. Pour en autoriser un, ajoutez-le dans `tools/site-config.json`, clé `telephones_confirmes` (ex. `["+22300000000"]`). Toute autre présence d'un numéro bloque la publication.

**Réseaux sociaux** : les liens saisis dans *Réglages* du tableau de bord (Facebook, YouTube, LinkedIn, Instagram) sont repris automatiquement ; un compte non officiel ne doit donc jamais y être saisi.

### Dates de modification du sitemap (`content/lastmod.json`)
- Le workflow calcule une empreinte du contenu de chaque page. Le fichier `content/lastmod.json` (géré automatiquement, ne pas modifier) garde ces empreintes.
- **Première exécution** : seules les empreintes sont enregistrées, **aucune date**. Le sitemap n'a donc pas de `<lastmod>` au départ.
- Ensuite, une page reçoit la **date du jour** uniquement si son contenu a réellement changé (ou si elle est nouvelle). Une page inchangée garde sa date.
- Un changement de mise en page ou de code qui ne touche pas au texte ou aux photos ne change aucune date.

### Contrôles supplémentaires (publication bloquée en cas d'erreur)
JSON-LD valide et conforme (types autorisés, pas de téléphone non confirmé, dates valides) ; Organization présente sur l'accueil ; fil d'Ariane sur chaque page ; dates du sitemap valides et jamais dans le futur ; ligne `Sitemap` dans `robots.txt` ; `security.txt` non expiré.
**Avertissements** (visibles dans le résumé de l'exécution, sans bloquer) : titres ou descriptions en double, photos sans description saisie, dates de projet illisibles, `security.txt` bientôt expiré (moins de 60 jours).

### Résumé et contrôle en ligne
- Chaque exécution affiche un **résumé** en bas de sa page (onglet Actions → l'exécution).
- Après la publication, une tâche « Vérifier le site en ligne » contrôle l'accueil, le sitemap, `robots.txt` et `security.txt`. Si elle échoue, le site est déjà publié : GitHub envoie un e-mail d'alerte, il suffit de vérifier le site.

### Retour arrière
Inchangé : Actions → choisir une exécution réussie précédente → *Re-run all jobs*. Pour les fichiers : restaurer depuis les sauvegardes `sauvegarde-avant-lotA-*`.

## Lot B — Images, légendes et performance

**Tableau de bord (projets et actualités)** : deux types de textes, clairement séparés.
- *Texte alternatif de la photo* (français / anglais) : **non affiché**. Lu par Google et par les lecteurs d'écran. Champs `image_alt_fr` / `image_alt_en` (inchangés). Texte anglais vide : « Photo: titre anglais » est utilisé.
- *Légende visible sous la photo* (français / anglais) : **affichée** sous la photo de la page complète (`image_caption_fr` / `image_caption_en`). Vide = aucune légende. Légende anglaise vide = la légende française s'affiche (balisée `lang="fr"`). Les légendes n'apparaissent pas sur les cartes ni dans les données structurées.

**Images** : les photos d'origine (`assets/uploads/`) et les logos d'origine ne sont jamais modifiés. À chaque publication, le site fabrique des versions WebP de 480, 800, 1000 et (pages complètes) 1400 px, jamais agrandies ; le navigateur choisit la plus adaptée à l'écran. Logos : `assets/logo-header.png` (en-tête/pied de page) et `assets/logo-hero.webp` (accueil) sont des copies allégées ; `logo-web.png` et `logo-hero.png` restent en place (JSON-LD, secours).

**Cache** : les WebP déjà fabriqués sont mémorisés par GitHub Actions (étape « Récupérer le cache des images »). Une publication sans nouvelle photo ne reconvertit rien. En cas de doute : onglet Actions → Caches → supprimer « img-v1-… » (le prochain passage recrée tout, sans risque).

**Erreurs de conversion** : si une photo ne peut pas être convertie, la publication continue avec la photo d'origine, mais l'erreur est signalée : annotation jaune « Conversion d'image échouée » dans l'exécution, et section « ⚠️ Erreurs de conversion d'images » dans le résumé du job.

**Retour arrière** : (1) onglet Actions → ouvrir une exécution verte antérieure au Lot B → *Re-run all jobs* ; ou (2) restaurer les sauvegardes `sauvegarde-avant-lotB-*.zip`. Aucun contenu (`content/*.json`) n'est modifié par le Lot B.
