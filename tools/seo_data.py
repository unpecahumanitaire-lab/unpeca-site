#!/usr/bin/env python3
"""UNPECA — données structurées (JSON-LD) et suivi des dates de modification (lastmod).

Module utilisé par tools/build_site.py. Règles de fond :
  * UNPECA est décrite comme « Organization » (jamais « NGO ») ;
  * aucune information institutionnelle n'est inventée : on n'utilise que ce qui est affiché sur
    le site ou saisi dans le tableau de bord (content/reglages.json) ;
  * aucun numéro de téléphone n'est publié dans les données structurées tant qu'il n'a pas été
    confirmé dans tools/site-config.json (clé « telephones_confirmes ») ;
  * aucune date n'est inventée : une date de modification n'existe que si un changement de contenu
    a réellement été observé (voir Lastmod).
"""
import datetime, hashlib, json, os, re
from html.parser import HTMLParser

B = "https://unpecamali.org/"
ORG_ID = B + "#organization"
SITE_ID = B + "#website"
ORG_NAME = "UNPECA"
ORG_LEGAL = "Union pour la Promotion de l'Égalité des Chances, Aide et Action"
ORG_DESC = ("L'UNPECA est une association humanitaire et sociale malienne, à but non lucratif, apolitique et laïque. "
            "Elle œuvre dans les domaines humanitaire, social et du développement humain en faveur des populations "
            "vulnérables et défavorisées.")
ORG_SLOGAN = "Humanité Généreuse et Bonne !"
ORG_EMAIL = "unpecahumanitaire@gmail.com"
ORG_STREET = "Kalaban-Coro Plateau, Rue 142, Porte 683, Immeuble Complexe Tamba DOUMBIA"

# Seuls ces types peuvent apparaître dans les données structurées du site (« NGO » est volontairement absent).
ALLOWED_TYPES = {"Organization", "WebSite", "WebPage", "AboutPage", "ContactPage", "CollectionPage", "ImageGallery",
                 "BreadcrumbList", "ListItem", "NewsArticle", "Event", "Place", "PostalAddress", "ImageObject",
                 "ContactPoint", "Country"}


def iso_date(value):
    """Renvoie « AAAA-MM-JJ » si la valeur est une vraie date, sinon None."""
    s = str(value or "").strip()[:10]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return None
    try:
        datetime.date.fromisoformat(s)
    except ValueError:
        return None
    return s


def today_utc():
    return os.environ.get("LASTMOD_TODAY") or datetime.datetime.now(datetime.timezone.utc).date().isoformat()


# ------------------------------------------------------------------ éléments communs
def logo_node(root):
    node = {"@type": "ImageObject", "url": B + "assets/logo-web.png", "contentUrl": B + "assets/logo-web.png"}
    p = os.path.join(root, "assets", "logo-web.png")
    try:
        from PIL import Image
        with Image.open(p) as im:
            node["width"], node["height"] = im.size
    except Exception:
        pass
    return node


def org_ref(root):
    """Éditeur / organisateur, version courte, répétée sur les pages (chaque page est lue seule par Google)."""
    return {"@type": "Organization", "@id": ORG_ID, "name": ORG_NAME, "url": B, "logo": logo_node(root)}


def site_ref():
    return {"@type": "WebSite", "@id": SITE_ID, "url": B, "name": ORG_NAME}


def organization_full(root, cfg, reglages):
    same = [reglages[k] for k in ("facebook", "youtube", "linkedin", "instagram")
            if str(reglages.get(k) or "").startswith("https://")]
    contact = {"@type": "ContactPoint", "contactType": "customer service", "email": ORG_EMAIL,
               "availableLanguage": ["fr", "en"], "areaServed": "ML"}
    contacts = [contact]
    for tel in cfg.get("telephones_confirmes", []) or []:   # vide tant que non confirmés
        contacts.append(dict(contact, telephone=tel))
    org = {"@type": "Organization", "@id": ORG_ID, "name": ORG_NAME, "alternateName": "UNPECA Mali",
           "legalName": ORG_LEGAL, "description": ORG_DESC, "slogan": ORG_SLOGAN, "url": B,
           "logo": logo_node(root), "email": ORG_EMAIL,
           "address": {"@type": "PostalAddress", "streetAddress": ORG_STREET,
                       "addressLocality": "Bamako", "addressCountry": "ML"},
           "areaServed": {"@type": "Country", "name": "Mali"},
           "contactPoint": contacts}
    if same:
        org["sameAs"] = same
    return org


PAGE_TYPES = {"a-propos": "AboutPage", "contact": "ContactPage", "projets": "CollectionPage",
              "actualites": "CollectionPage", "galerie": "ImageGallery"}


def main_page_graph(root, cfg, reglages, name, url, title, desc, h1, lastmod):
    """Données structurées d'une page principale ; name = nom du fichier sans .html (« index » pour l'accueil)."""
    home = name == "index"
    ptype = "WebPage" if home else PAGE_TYPES.get(name, "WebPage")
    page = {"@type": ptype, "@id": url + "#webpage", "url": url, "name": title, "description": desc,
            "inLanguage": "fr", "isPartOf": {"@id": SITE_ID} if home else site_ref()}
    if lastmod:
        page["dateModified"] = lastmod
    if home or ptype in ("AboutPage", "ContactPage"):
        page["about"] = {"@id": ORG_ID} if home else org_ref(root)
    if home:
        site = dict(site_ref(), inLanguage="fr", publisher={"@id": ORG_ID})
        return [organization_full(root, cfg, reglages), site, page]
    page["breadcrumb"] = {"@id": url + "#breadcrumb"}
    crumbs = {"@type": "BreadcrumbList", "@id": url + "#breadcrumb", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Accueil", "item": B},
        {"@type": "ListItem", "position": 2, "name": h1 or title, "item": url}]}
    return [page, crumbs]


def to_script(graph):
    data = {"@context": "https://schema.org", "@graph": graph}
    return ('<script type="application/ld+json">\n'
            + json.dumps(data, ensure_ascii=False, indent=2).replace("</", "<\\/") + "\n</script>")


def inject_jsonld(html_text, graph):
    """Remplace tout JSON-LD existant de la page par le bloc généré."""
    html_text = re.sub(r'<script type="application/ld\+json">.*?</script>\n?', "", html_text, flags=re.S)
    return html_text.replace("</head>", to_script(graph) + "\n</head>", 1)


# ------------------------------------------------------------------ pages individuelles
def image_node(url, width=None, height=None):
    node = {"@type": "ImageObject", "url": url}
    if width and height:
        node["width"], node["height"] = width, height
    return node


def individual_graph(root, kind, url, section_name, section_url, headline, desc, og_abs, og_is_card, location,
                     date, date_debut, date_fin, lastmod, short):
    """Pages d'un projet ou d'une actualité.
       Actualité  -> NewsArticle (date de publication réelle).
       Projet     -> WebPage ; + Event seulement si une vraie date de début a été saisie dans le tableau de bord.
       La légende des photos n'est jamais reprise ici."""
    img = image_node(og_abs, 1200, 630) if og_is_card else image_node(og_abs)
    crumbs = {"@type": "BreadcrumbList", "@id": url + "#breadcrumb", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Accueil", "item": B},
        {"@type": "ListItem", "position": 2, "name": section_name, "item": section_url},
        {"@type": "ListItem", "position": 3, "name": short(headline, 90), "item": url}]}
    place = {"@type": "Place", "name": location} if location else None
    graph = [crumbs]
    if kind == "actualites":
        art = {"@type": "NewsArticle", "@id": url + "#article", "headline": short(headline, 110), "description": desc,
               "inLanguage": "fr", "mainEntityOfPage": url, "url": url,
               "image": [img], "isPartOf": site_ref(), "author": org_ref(root), "publisher": org_ref(root)}
        if date:
            art["datePublished"] = date
        if lastmod:
            art["dateModified"] = lastmod
        if place:
            art["contentLocation"] = place
        graph.append(art)
        return graph
    page = {"@type": "WebPage", "@id": url + "#webpage", "url": url, "name": headline, "description": desc,
            "inLanguage": "fr", "isPartOf": site_ref(), "breadcrumb": {"@id": url + "#breadcrumb"},
            "primaryImageOfPage": img, "publisher": org_ref(root)}
    if lastmod:
        page["dateModified"] = lastmod
    if place:
        page["contentLocation"] = place
    graph.append(page)
    start = iso_date(date_debut)
    if start:
        end = iso_date(date_fin)
        ev = {"@type": "Event", "@id": url + "#event", "name": headline, "description": desc, "url": url,
              "startDate": start, "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
              "image": [img], "organizer": org_ref(root)}
        if end and end >= start:
            ev["endDate"] = end
        if location:
            ev["location"] = {"@type": "Place", "name": location, "address": location}
        page["mainEntity"] = {"@id": url + "#event"}
        graph.append(ev)
    return graph


# ------------------------------------------------------------------ empreintes de contenu
class _FP(HTMLParser):
    """Texte visible + description et nom des images : insensible aux changements de balisage."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, a):
        a = dict(a)
        if tag in ("script", "style"):
            self.skip += 1
        elif tag == "img":
            stem = re.sub(r"-\d+w$", "", os.path.splitext(os.path.basename(a.get("src", "")))[0])
            self.parts.append("[img:" + stem + "|" + (a.get("alt") or "") + "]")
        elif tag == "iframe":
            self.parts.append("[iframe:" + (a.get("src") or "") + "]")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.skip:
            self.skip -= 1

    def handle_data(self, d):
        if not self.skip and d.strip():
            self.parts.append(re.sub(r"\s+", " ", d.strip()))


def page_fingerprint(html_text):
    m = re.search(r"<main\b.*?</main>", html_text, flags=re.S)
    p = _FP()
    p.feed(m.group(0) if m else html_text)
    return hashlib.sha256("\n".join(p.parts).encode("utf-8")).hexdigest()[:16]


ITEM_FIELDS = ("title_fr", "title_en", "summary_fr", "summary_en", "description_fr", "description_en", "body_fr",
               "body_en", "location", "period", "date", "category", "image", "image_alt_fr", "image_alt_en",
               "date_debut", "date_fin", "image_caption_fr", "image_caption_en")


def item_fingerprint(root, item):
    h = hashlib.sha256()
    h.update(json.dumps({k: item.get(k) or "" for k in ITEM_FIELDS}, ensure_ascii=False, sort_keys=True).encode("utf-8"))
    img = str(item.get("image") or "").lstrip("/")
    p = os.path.join(root, img)
    if img and os.path.isfile(p):
        with open(p, "rb") as f:
            h.update(hashlib.sha256(f.read()).digest())
    return h.hexdigest()[:16]


class Lastmod:
    """Suivi des dates de modification, page par page.

    * 1re exécution (aucun fichier) : on n'enregistre QUE les empreintes ; aucune date n'est attribuée.
    * Ensuite : une page n'obtient une date (celle du jour) que si son contenu a vraiment changé
      ou si la page est nouvelle. Une page inchangée garde sa date.
    """
    NOTE = ("Suivi automatique des dates de modification (sitemap.xml). Fichier géré par GitHub Actions : "
            "ne pas modifier à la main. Une date n'est enregistrée qu'après une modification réelle du contenu.")

    def __init__(self, path, today):
        self.path, self.today = path, today
        self.baseline = not os.path.exists(path)
        self.pages = {} if self.baseline else json.load(open(path, encoding="utf-8")).get("pages", {})
        self.log = []

    def update(self, key, fp):
        prev = self.pages.get(key)
        if self.baseline:
            self.pages[key] = {"hash": fp, "lastmod": None}
        elif prev is None:
            self.pages[key] = {"hash": fp, "lastmod": self.today}
            self.log.append((key, "nouvelle page"))
        elif prev.get("hash") != fp:
            self.pages[key] = {"hash": fp, "lastmod": self.today}
            self.log.append((key, "contenu modifié"))

    def get(self, key):
        return (self.pages.get(key) or {}).get("lastmod")

    def text(self):
        return json.dumps({"_note": self.NOTE, "pages": self.pages}, ensure_ascii=False, indent=2, sort_keys=True) + "\n"

    def save(self):
        t = self.text()
        if not os.path.exists(self.path) or open(self.path, encoding="utf-8").read() != t:
            with open(self.path, "w", encoding="utf-8", newline="\n") as f:
                f.write(t)
            return True
        return False
