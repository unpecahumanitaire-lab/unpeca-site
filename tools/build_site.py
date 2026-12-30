#!/usr/bin/env python3
"""UNPECA — assemble le site publié (dossier _site/) à partir des fichiers du dépôt.

Appelé automatiquement par GitHub Actions à chaque publication (voir .github/workflows).
Il peut aussi être lancé à la main :   python3 tools/build_site.py

Ce que fait ce script (les fichiers sources du dépôt ne sont jamais écrasés, sauf
content/slugs.json qui ne fait que s'enrichir) :
  1. met à jour content/slugs.json (adresses stables des pages) ;
  2. copie le site dans _site/ ;
  3. écrit les actualités, projets, galerie et équipe dans le HTML + versions WebP ;
  4. crée une page par projet et par actualité disposant d'un texte complet ;
  5. régénère sitemap.xml ; applique la règle « noindex » des pages vides ;
  6. contrôle tout (liens, images, titres, canonical, sitemap...) : en cas d'erreur
     le script s'arrête avec un code d'erreur et RIEN n'est publié.
"""
import datetime, hashlib, html, json, os, re, shutil, subprocess, sys, unicodedata
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "_site")
B = "https://unpecamali.org/"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_static as bs  # noqa: E402
import seo_data as sd  # noqa: E402

try:
    from PIL import Image
except ImportError:
    Image = None

KINDS = {  # type -> (dossier, page de rubrique, libellé FR/EN de la rubrique, étiquette FR/EN)
    "projets": ("projets", "projets.html", ("Ce que nous faisons", "What we do"), ("Projet", "Project")),
    "actualites": ("actualites", "actualites.html", ("Actualités", "News"), ("Actualité", "News")),
}
STOP = set("le la les l de du des d un une et en au aux a à pour sur dans par ce cette ces son sa ses nos notre "
           "votre vos qui que quoi dont ou où est sont avec sans chez vers entre faveur".split())
EXCLUDE_COPY = {".git", ".github", "_site", "tools", "well-known", "workflow", "MAINTENANCE.md", "README.md",
                "GUIDE-MISE-EN-LIGNE.md", "__pycache__"}
ERRORS = []
WARNINGS = []


def fail(msg):
    ERRORS.append(msg)


def rd(path):
    with open(path, "rb") as f:
        return f.read().decode("utf-8")


def wr(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as f:
        f.write(text.encode("utf-8"))


def esc(s):
    return html.escape(str(s if s is not None else ""), quote=True)


# ------------------------------------------------------------------ slugs
def ascii_tokens(text):
    t = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode().lower()
    t = t.replace("'", " ").replace("’", " ")
    return re.findall(r"[a-z0-9]+", t)


def make_slug(title, taken):
    head = re.split(r"\s*:\s*", str(title), maxsplit=1)[0]
    toks = [t for t in ascii_tokens(head) if t not in STOP]
    if len(toks) < 3:
        toks = [t for t in ascii_tokens(title) if t not in STOP]
    for n in range(5, 12):
        slug = "-".join(toks[:n])[:60].strip("-")
        if slug and slug not in taken:
            return slug
    base, i = "-".join(toks[:5]) or "page", 2
    while f"{base}-{i}" in taken:
        i += 1
    return f"{base}-{i}"


def update_slugs(items_by_kind, registry):
    """Rattache chaque contenu à son adresse (créée une seule fois, jamais modifiée)."""
    taken = {s for k in KINDS for s in registry.get(k, {})}
    assigned = {}   # (kind, index) -> slug
    for kind, items in items_by_kind.items():
        reg = registry.setdefault(kind, {})
        used = set()
        todo = [i for i, it in enumerate(items) if it.get("body_fr")]
        # A. même titre (ou ancien titre)
        for i in list(todo):
            t = items[i].get("title_fr", "")
            for slug, e in reg.items():
                if slug not in used and (e.get("title_fr") == t or t in e.get("aliases", [])):
                    assigned[(kind, i)] = slug; used.add(slug); todo.remove(i); break
        # B. même photo (titre modifié)
        for i in list(todo):
            img = items[i].get("image") or ""
            for slug, e in reg.items():
                if img and slug not in used and e.get("image") == img:
                    assigned[(kind, i)] = slug; used.add(slug); todo.remove(i)
                    old = e.get("title_fr")
                    if old and old != items[i].get("title_fr") and old not in e.setdefault("aliases", []):
                        e["aliases"].append(old)
                    e["title_fr"] = items[i].get("title_fr", ""); break
        # C. un seul contenu et une seule adresse restants : même page, renommée
        free = [s for s in reg if s not in used]
        if len(todo) == 1 and len(free) == 1:
            i, slug = todo[0], free[0]
            e = reg[slug]
            old = e.get("title_fr")
            if old and old not in e.setdefault("aliases", []):
                e["aliases"].append(old)
            e["title_fr"] = items[i].get("title_fr", ""); e["image"] = items[i].get("image") or ""
            assigned[(kind, i)] = slug; used.add(slug); todo = []
        # D. nouveaux contenus
        for i in todo:
            slug = make_slug(items[i].get("title_fr", ""), taken)
            taken.add(slug)
            reg[slug] = {"title_fr": items[i].get("title_fr", ""), "image": items[i].get("image") or "", "aliases": []}
            assigned[(kind, i)] = slug; used.add(slug)
        # mémoriser la photo courante
        for i in range(len(items)):
            slug = assigned.get((kind, i))
            if slug and items[i].get("image"):
                reg[slug]["image"] = items[i]["image"]
    return assigned


# ------------------------------------------------------------------ images
def og_image(src, out_dir):
    """Image de partage 1200x630 (jpg léger) créée à partir de la photo d'origine."""
    if Image is None or not src or not os.path.exists(src):
        return None
    stem = os.path.splitext(os.path.basename(src))[0]
    rel = f"assets/uploads/og/{stem}.jpg"
    dest = os.path.join(out_dir, rel)
    if not os.path.exists(dest):
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with Image.open(src) as im:
            im = im.convert("RGBA") if im.mode in ("RGBA", "LA", "P") else im.convert("RGB")
            w, h = im.size
            canvas = Image.new("RGB", (1200, 630), "white")
            if 1.3 <= w / h <= 2.3:     # photo « classique » : recadrage centré
                r = max(1200 / w, 630 / h)
                im2 = im.resize((round(w * r), round(h * r)), Image.LANCZOS)
                l, t = (im2.width - 1200) // 2, (im2.height - 630) // 2
                canvas.paste(im2.crop((l, t, l + 1200, t + 630)).convert("RGB"))
            else:                        # bannière ou portrait : image entière sur fond blanc
                r = min(1100 / w, 570 / h)
                im2 = im.resize((round(w * r), round(h * r)), Image.LANCZOS)
                alpha = im2.split()[-1] if im2.mode == "RGBA" else None
                canvas.paste(im2.convert("RGB"), ((1200 - im2.width) // 2, (630 - im2.height) // 2), alpha)
            canvas.save(dest, "JPEG", quality=82, optimize=True)
    return rel


# ------------------------------------------------------------------ pages individuelles
def short(text, n):
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(text) <= n:
        return text
    cut = text[:n].rsplit(" ", 1)[0].rstrip(",;: ")
    return cut + "…"


def seo_title(title):
    title = re.sub(r"\s+", " ", str(title)).strip()
    if len(title) <= 62:
        return title
    no_paren = re.sub(r"\s*\([^)]*\)\s*$", "", title).strip()   # retire « (2e édition) » final
    if len(no_paren) <= 72:
        return no_paren
    head = re.split(r"\s*:\s*", title, maxsplit=1)[0]
    return head if len(head) >= 18 else short(title, 62)


def absolutize(chunk):
    """Rend les liens relatifs (css/, assets/, page.html) valables depuis /projets/xxx/."""
    return re.sub(r'(href|src)="(?!https?:|/|#|mailto:|tel:|data:)([^"]*)"', r'\1="/\2"', chunk)


def build_page_shell(site):
    s = rd(os.path.join(site, "actualites.html"))
    head = s[:s.index("</head>")]
    body_start = s[s.index("<body"):s.index("<main")]
    foot = s[s.index("</main>") + len("</main>"):]
    body_start = absolutize(body_start)
    body_start = re.sub(r'\s+aria-current="page"', "", body_start)
    foot = absolutize(foot)
    keep = []
    for ln in head.split("\n"):
        if re.match(r'<(title|meta name="(description|twitter:[a-z]+|robots)"|meta property="(og:[a-z:_]+)"|link rel="canonical")', ln):
            continue
        if ln.startswith("<html"):
            continue
        keep.append(absolutize(ln))
    return keep, body_start, foot


def bi_html(fr, en, tag="span", cls=""):
    return bs.bi(fr, en, tag, cls)


def build_individual_pages(site, kind, items, assigned, shell, lm, cfg):
    folder, section_page, (sec_fr, sec_en), (lab_fr, lab_en) = KINDS[kind]
    head_lines, body_start, foot = shell
    pages = []
    entries = [(i, it, assigned[(kind, i)]) for i, it in enumerate(items) if (kind, i) in assigned]
    for pos, (i, it, slug) in enumerate(entries):
        url = f"{B}{folder}/{slug}/"
        t_fr, t_en = it.get("title_fr", ""), it.get("title_en") or it.get("title_fr", "")
        summ_fr = it.get("summary_fr") or it.get("description_fr") or ""
        summ_en = it.get("summary_en") or it.get("description_en") or summ_fr
        desc = short(summ_fr if len(summ_fr) >= 50 else (summ_fr + " " + str(it.get("body_fr") or "")).strip(), 158)
        title = seo_title(t_fr) + " — UNPECA"
        title_en = seo_title(t_en) + " — UNPECA"
        img = bs.safe_url(it.get("image"))
        og = og_image(img, site) if img else None
        og_abs = B + og if og else B + "assets/og-unpeca.png"
        alt_fr, alt_en = bs.alt_for(it, kind, bool(img and re.search("banniere", img, re.I)), False)
        date = str(it.get("date", ""))[:10] if kind == "actualites" and re.match(r"\d{4}-\d{2}-\d{2}", str(it.get("date", ""))) else ""
        # -- JSON-LD (voir tools/seo_data.py)
        lastmod = lm.get(url)
        graph = sd.individual_graph(
            ROOT, kind, url, sec_fr, B + section_page, t_fr, desc, og_abs, True, it.get("location"), date,
            it.get("date_debut"), it.get("date_fin"), lastmod, short)
        ld = json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False, indent=2).replace("</", "<\\/")
        # -- <head>
        h = ['<!doctype html>', f'<html lang="fr" data-title-fr="{esc(title)}" data-title-en="{esc(title_en)}">']
        h += [ln for ln in head_lines if not ln.startswith("<!doctype")]
        seo = [f'<title>{esc(title)}</title>', f'<meta name="description" content="{esc(desc)}">',
               f'<link rel="canonical" href="{url}">',
               f'<meta property="og:type" content="article">', f'<meta property="og:url" content="{url}">',
               '<meta property="og:site_name" content="UNPECA">', f'<meta property="og:title" content="{esc(title)}">',
               f'<meta property="og:description" content="{esc(desc)}">', f'<meta property="og:image" content="{og_abs}">']
        if og:
            seo += ['<meta property="og:image:width" content="1200">', '<meta property="og:image:height" content="630">']
        seo += [f'<meta property="og:image:alt" content="{esc(alt_fr)}">']
        if date:
            seo += [f'<meta property="article:published_time" content="{date}">']
        seo += ['<meta name="twitter:card" content="summary_large_image">', f'<meta name="twitter:title" content="{esc(title)}">',
                f'<meta name="twitter:description" content="{esc(desc)}">', f'<meta name="twitter:image" content="{og_abs}">',
                f'<script type="application/ld+json">\n{ld}\n</script>']
        h = [ln for ln in h]
        # insérer le bloc SEO juste après la balise referrer
        k = next((n for n, ln in enumerate(h) if 'name="referrer"' in ln), 3)
        h[k + 1:k + 1] = seo
        h.append("</head>")
        # -- contenu
        meta = '<div class="news-meta">'
        if date:
            meta += f'<span class="news-date">{bs.date_bi(date)}</span>'
        elif it.get("period"):
            meta += f'<span>{esc(it["period"])}</span>'
        if it.get("location"):
            meta += f'<span>{"· " if (date or it.get("period")) else ""}{esc(it["location"])}</span>'
        if it.get("category"):
            meta += f'<span class="cat">{bs.bi(it["category"], bs.CAT.get(it["category"], it["category"]))}</span>'
        meta += "</div>"
        figure = ""
        if img:
            pic = bs.picture(img, alt_fr, alt_en, cls="", lazy=False, sizes=bs.SIZES_FIG, max_w=1400,
                             extra=' fetchpriority="high"')
            pic = pic.replace('src="assets', 'src="/assets').replace('srcset="assets', 'srcset="/assets').replace(', assets/', ', /assets/')
            figure = f'<figure class="article-fig">{pic}{bs.caption_html(it)}</figure>'
        body_fr = bs.paragraphs(it.get("body_fr"))
        body_en = bs.paragraphs(it.get("body_en") or it.get("body_fr"))
        others = [(j, o, s) for j, o, s in entries if s != slug]
        near = (others[pos:] + others[:pos])[:3] if others else []
        related = ""
        if near:
            lis = "".join(f'<li><a href="/{folder}/{s}/">{bs.bi(o.get("title_fr"), o.get("title_en"))}</a></li>' for _, o, s in near)
            related = (f'<aside class="related" aria-labelledby="rel"><h2 id="rel">{bs.bi("À lire aussi" if kind == "actualites" else "Autres projets", "More news" if kind == "actualites" else "Other projects")}</h2><ul>{lis}</ul></aside>')
        crumb = (f'<nav class="breadcrumb" aria-label="Fil d\'Ariane" data-aria-fr="Fil d\'Ariane" data-aria-en="Breadcrumb"><ol><li><a href="/">{bs.bi("Accueil", "Home")}</a></li>'
                 f'<li><a href="/{section_page}">{bs.bi(sec_fr, sec_en)}</a></li>'
                 f'<li aria-current="page">{bs.bi(short(t_fr, 70), short(t_en, 70))}</li></ol></nav>')
        main = (f'<main id="contenu">\n\n<div class="page-hero"><div class="wrap">{crumb}'
                f'<span class="eyebrow">{bs.bi(lab_fr, lab_en)}</span>'
                f'<h1>{bs.bi(t_fr, t_en)}</h1>'
                f'<p>{bs.bi(summ_fr, summ_en)}</p></div></div><div class="colorbar"></div>\n\n'
                f'<section class="block"><div class="wrap"><article class="article">{figure}{meta}'
                f'<div class="prose"><div class="fr">{body_fr}</div><div class="en">{body_en}</div></div>'
                f'<p class="btn-row"><a class="btn ghost" href="/{section_page}">{bs.bi("← Retour : " + sec_fr, "← Back: " + sec_en)}</a>'
                f'<a class="btn ghost" href="/contact.html">{bs.bi("Nous contacter", "Contact us")}</a></p>'
                f'</article>{related}</div></section>\n\n</main>')
        page = "\n".join(h) + "\n" + body_start + main + foot
        wr(os.path.join(site, folder, slug, "index.html"), page)
        pages.append({"url": url, "path": f"{folder}/{slug}/index.html", "lastmod": lastmod, "kind": kind, "slug": slug})
    return pages


# ------------------------------------------------------------------ sitemap, robots
SITEMAP_ORDER = [("", "/"), ("a-propos.html", None), ("projets.html", None), ("actualites.html", None),
                 ("galerie.html", None), ("partenaires.html", None), ("engagements.html", None),
                 ("documents.html", None), ("agir.html", None), ("contact.html", None),
                 ("confidentialite.html", None), ("mentions-legales.html", None)]


def set_robots(site, name, noindex):
    p = os.path.join(site, name + ".html")
    if not os.path.exists(p):
        return
    s = re.sub(r'<meta name="robots"[^>]*>\n?', "", rd(p))
    if noindex:
        s = s.replace('<meta name="referrer"', '<meta name="robots" content="noindex, follow">\n<meta name="referrer"', 1)
    wr(p, s)


def write_sitemap(site, noindex, pages, lm):
    rows = []
    for path, _ in SITEMAP_ORDER:
        if path[:-5] in noindex:
            continue
        d = lm.get(B + path)
        rows.append(f"  <url><loc>{B}{path}</loc>{f'<lastmod>{d}</lastmod>' if d else ''}</url>")
    for p in pages:
        d = f"<lastmod>{p['lastmod']}</lastmod>" if p["lastmod"] else ""
        rows.append(f"  <url><loc>{p['url']}</loc>{d}</url>")
    wr(os.path.join(site, "sitemap.xml"),
       '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(rows) + "\n</urlset>\n")
    return [re.search(r"<loc>(.*?)</loc>", r).group(1) for r in rows]


# ------------------------------------------------------------------ données structurées des pages principales
def h1_text(text):
    m = re.search(r"<h1[^>]*>(.*?)</h1>", text, flags=re.S)
    if not m:
        return ""
    fr = re.search(r'<span class="fr">(.*?)</span>', m.group(1), flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html.unescape(fr.group(1) if fr else m.group(1)))).strip()


def nav_label(text, path):
    """Nom de la page dans le menu (ex. « Contact »), plus court que le titre H1."""
    m = re.search(r'<a href="' + re.escape(path) + r'"[^>]*><span class="fr">(.*?)</span>', text, flags=re.S)
    return re.sub(r"<[^>]+>", "", html.unescape(m.group(1))).strip() if m else ""


def inject_main_jsonld(site, cfg, reglages, lm, skip):
    """Écrit les données structurées de chaque page principale indexable (le JSON-LD de la source est remplacé)."""
    for path, _ in SITEMAP_ORDER:
        name = path[:-5] if path else "index"
        if name in skip:
            continue
        p = os.path.join(site, "index.html" if not path else path)
        text = rd(p)
        sc = Scan(); sc.feed(text)
        url = B + path
        graph = sd.main_page_graph(ROOT, cfg, reglages, name, url, sc.title.strip(), sc.meta.get("description", ""),
                                   nav_label(text, path) or h1_text(text), lm.get(url))
        wr(p, sd.inject_jsonld(text, graph))


# ------------------------------------------------------------------ contrôles
class Scan(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""; self.in_title = False; self.h1 = 0; self.meta = {}; self.canon = None
        self.links = []; self.imgs = []; self.ld = []; self._ld = False; self.robots = ""

    def handle_starttag(self, tag, a):
        a = dict(a)
        if tag == "title": self.in_title = True
        elif tag == "h1": self.h1 += 1
        elif tag == "meta":
            k = a.get("name") or a.get("property")
            if k: self.meta[k] = a.get("content", "")
            if a.get("name") == "robots": self.robots = a.get("content", "")
        elif tag == "link" and a.get("rel") == "canonical": self.canon = a.get("href")
        elif tag == "script" and a.get("type") == "application/ld+json": self._ld = True; self.ld.append("")
        if tag == "a" and a.get("href"): self.links.append(a["href"])
        if tag in ("img", "source", "script", "link"):
            for k in ("src", "srcset", "href"):
                if a.get(k) and tag != "a": self.links.append(a[k].split()[0])
        if tag == "img": self.imgs.append(a)

    def handle_endtag(self, tag):
        if tag == "title": self.in_title = False
        if tag == "script": self._ld = False

    def handle_data(self, d):
        if self.in_title: self.title += d
        if self._ld: self.ld[-1] += d


def resolve(site, page_path, href):
    href = href.split("#")[0].split("?")[0]
    if not href or re.match(r"^(https?:|mailto:|tel:|data:|javascript:)", href):
        if href.startswith(B):
            href = "/" + href[len(B):]
        else:
            return True
    base = "/" if href.startswith("/") else "/" + os.path.dirname(page_path) + "/"
    full = os.path.normpath(os.path.join(site, (base + href).lstrip("/") if not href.startswith("/") else href.lstrip("/")))
    return os.path.exists(full) or os.path.exists(os.path.join(full, "index.html"))


def verify(site, sitemap_urls, pages, noindex, old_registry, new_registry, items_by_kind, assigned):
    indexable = {B: "index.html"}
    for u in sitemap_urls:
        indexable[u] = "index.html" if u == B else u[len(B):] + ("index.html" if u.endswith("/") else "")
    seen_urls = set()
    for url, rel in indexable.items():
        p = os.path.join(site, rel)
        if not os.path.exists(p):
            fail(f"sitemap : {url} ne correspond à aucun fichier"); continue
        if url in seen_urls: fail(f"sitemap : doublon {url}")
        seen_urls.add(url)
        sc = Scan(); sc.feed(rd(p))
        if sc.h1 != 1: fail(f"{rel} : {sc.h1} balises H1 (1 attendue)")
        if not sc.title.strip(): fail(f"{rel} : title vide")
        d = sc.meta.get("description", "")
        if not 50 <= len(d) <= 200: WARNINGS.append(f"{rel} : meta description de {len(d)} caractères (idéal : 70 à 160)")
        if sc.canon != url: fail(f"{rel} : canonical {sc.canon} ≠ {url}")
        if sc.meta.get("og:url") != url: fail(f"{rel} : og:url incorrect")
        if "noindex" in sc.robots: fail(f"{rel} : noindex sur une page du sitemap")
        for k in ("og:title", "og:description", "og:image", "twitter:card", "twitter:image"):
            if not sc.meta.get(k): fail(f"{rel} : balise {k} manquante")
        for blob in sc.ld:
            try: json.loads(blob)
            except Exception: fail(f"{rel} : JSON-LD invalide")
    for n in noindex:
        p = os.path.join(site, n + ".html")
        if os.path.exists(p):
            sc = Scan(); sc.feed(rd(p))
            if "noindex" not in sc.robots: fail(f"{n}.html : noindex absent")
            if B + n + ".html" in sitemap_urls: fail(f"{n}.html : présent dans le sitemap")
    # liens et images de toutes les pages
    for dp, dn, fn in os.walk(site):
        rel_dir = os.path.relpath(dp, site)
        if rel_dir.startswith("admin"): continue
        for f in fn:
            if not f.endswith(".html"): continue
            rel = os.path.normpath(os.path.join(rel_dir, f))
            sc = Scan(); sc.feed(rd(os.path.join(dp, f)))
            for h in set(sc.links):
                if not resolve(site, rel, h): fail(f"{rel} : lien ou fichier introuvable → {h}")
            for im in sc.imgs:
                if im.get("alt") is None: fail(f"{rel} : image sans attribut alt ({im.get('src')})")
    # signatures du contenu statique
    for page, attr, name in [("index.html", "data-news", "actualites"), ("actualites.html", "data-news", "actualites"),
                             ("projets.html", "data-projects", "projets"), ("galerie.html", "data-gallery", "galerie"),
                             ("a-propos.html", "data-team", "equipe")]:
        m = re.search(r'\b' + attr + r'\b[^>]*\bdata-sig="([0-9a-f]{8})"', rd(os.path.join(site, page)))
        if not m or m.group(1) != bs.sig(rd(os.path.join(site, "content", name + ".json"))):
            fail(f"{page} : contenu statique non synchronisé avec content/{name}.json")
        elif "<!--static:start-->" not in rd(os.path.join(site, page)):
            fail(f"{page} : contenu statique absent")
    # pages individuelles
    expected = sum(1 for kind, its in items_by_kind.items() for it in its if it.get("body_fr"))
    if len(pages) != expected: fail(f"pages individuelles : {len(pages)} créées pour {expected} contenus")
    slugs = [p["slug"] for p in pages if p["kind"]]
    for p in pages:
        if not re.match(r"^[a-z0-9]+(-[a-z0-9]+)*$", p["slug"]): fail(f"adresse non conforme : {p['slug']}")
    for kind in KINDS:
        s = list(new_registry.get(kind, {}))
        if len(s) != len(set(s)): fail("slugs en double")
        for old in old_registry.get(kind, {}):
            if old not in new_registry.get(kind, {}): fail(f"adresse existante disparue : {kind}/{old}")
    return not ERRORS


def walk_ld(node, types, keys):
    if isinstance(node, dict):
        t = node.get("@type")
        for x in ([t] if isinstance(t, str) else (t or [])):
            types.append(x)
        for k, v in node.items():
            keys.append((k, v))
            walk_ld(v, types, keys)
    elif isinstance(node, list):
        for v in node:
            walk_ld(v, types, keys)


def verify_seo(site, sitemap_urls, cfg, items_by_kind, lm):
    """Contrôles des données structurées, des dates et de la cohérence SEO (erreurs = publication bloquée)."""
    phones = set(cfg.get("telephones_confirmes", []) or [])
    titles, descs = {}, {}
    for url in sitemap_urls:
        rel = "index.html" if url == B else url[len(B):] + ("index.html" if url.endswith("/") else "")
        p = os.path.join(site, rel)
        if not os.path.exists(p):
            continue
        text = rd(p)
        sc = Scan(); sc.feed(text)
        titles.setdefault(sc.title.strip(), []).append(url)
        descs.setdefault(sc.meta.get("description", ""), []).append(url)
        if not sc.ld:
            fail(f"{rel} : aucune donnée structurée (JSON-LD)"); continue
        types, keys = [], []
        for blob in sc.ld:
            try:
                walk_ld(json.loads(blob), types, keys)
            except Exception:
                fail(f"{rel} : JSON-LD invalide")
        for t in types:
            if t not in sd.ALLOWED_TYPES:
                fail(f"{rel} : type de données structurées non autorisé « {t} » (UNPECA reste une Organization)")
        for k, v in keys:
            if k == "telephone" and v not in phones:
                fail(f"{rel} : numéro de téléphone non confirmé dans les données structurées")
            if k in ("datePublished", "dateModified", "startDate", "endDate") and not sd.iso_date(v):
                fail(f"{rel} : date invalide dans les données structurées ({k} = {v})")
            if k == "dateModified" and str(v) > sd.today_utc():
                fail(f"{rel} : dateModified dans le futur ({v})")
        if "Event" in types and not any(k == "startDate" for k, _ in keys):
            fail(f"{rel} : Event sans date de début")
        if url == B:
            orgs = [v for k, v in keys if k == "@id" and v == sd.ORG_ID]
            if "Organization" not in types or not orgs:
                fail("index.html : l'Organization UNPECA est absente des données structurées")
        elif "BreadcrumbList" not in types:
            fail(f"{rel} : fil d'Ariane absent des données structurées")
    for t, us in titles.items():
        if len(us) > 1:
            WARNINGS.append(f"titre identique sur {len(us)} pages ({t[:50]}…) : {', '.join(u[len(B):] or '/' for u in us)}")
    for d, us in descs.items():
        if d and len(us) > 1:
            WARNINGS.append(f"description identique sur {len(us)} pages : {', '.join(u[len(B):] or '/' for u in us)}")
    # sitemap : dates valides, jamais dans le futur
    sm = rd(os.path.join(site, "sitemap.xml"))
    for d in re.findall(r"<lastmod>(.*?)</lastmod>", sm):
        if not sd.iso_date(d) or d > sd.today_utc():
            fail(f"sitemap.xml : date lastmod invalide ({d})")
    if B + "sitemap.xml" not in rd(os.path.join(site, "robots.txt")):
        fail("robots.txt : ligne Sitemap manquante ou incorrecte")
    # dates saisies dans le tableau de bord
    for it in items_by_kind.get("projets", []):
        a, b = it.get("date_debut"), it.get("date_fin")
        if a and not sd.iso_date(a):
            WARNINGS.append(f"projet « {it.get('title_fr', '')[:40]} » : date de début illisible, ignorée")
        elif a and b and (not sd.iso_date(b) or sd.iso_date(b) < sd.iso_date(a)):
            WARNINGS.append(f"projet « {it.get('title_fr', '')[:40]} » : date de fin incohérente, ignorée")
    # photos sans description saisie
    nodesc = [it.get("title_fr", "") for k in ("projets", "actualites") for it in items_by_kind.get(k, [])
              if it.get("body_fr") and it.get("image") and not (it.get("image_alt_fr") or it.get("image_alt_en"))]
    if nodesc:
        WARNINGS.append(f"{len(nodesc)} photo(s) sans description saisie (texte alternatif par défaut « Photo : titre ») : "
                        + " ; ".join(t[:35] for t in nodesc[:6]) + (" …" if len(nodesc) > 6 else ""))
    # security.txt : date d'expiration
    sp = os.path.join(site, ".well-known", "security.txt")
    if os.path.exists(sp):
        m = re.search(r"^Expires:\s*(\d{4}-\d{2}-\d{2})", rd(sp), flags=re.M)
        if m:
            left = (datetime.date.fromisoformat(m.group(1)) - datetime.date.fromisoformat(sd.today_utc())).days
            if left < 0:
                fail("security.txt : date d'expiration dépassée")
            elif left < 60:
                WARNINGS.append(f"security.txt expire dans {left} jours : à renouveler (well-known/security.txt)")


def tree_hash(root, subs):
    h = hashlib.sha256()
    for sub in subs:
        base = os.path.join(root, sub)
        for dp, dn, fn in sorted(os.walk(base)):
            dn.sort()
            for f in sorted(fn):
                if "/webp" in dp or "/og" in dp: continue
                p = os.path.join(dp, f)
                h.update(os.path.relpath(p, root).encode()); h.update(open(p, "rb").read())
    return h.hexdigest()


def write_summary(ok, pages, urls, lm):
    """Résumé lisible dans l'onglet Actions (si disponible)."""
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    L = ["## " + ("✅ Contrôles réussis" if ok else "❌ Contrôles échoués : rien n'a été publié"), "",
         f"- Pages individuelles : **{len(pages)}**  \n- Adresses au sitemap : **{len(urls)}**"]
    if lm.baseline:
        L.append("- Suivi des dates : référence initiale enregistrée (aucune date attribuée)")
    for key, why in lm.log:
        L.append(f"- Date de modification enregistrée : `{key[len(B):] or '/'}` ({why})")
    L += ["", f"- Images WebP : **{bs.STATS['generees']}** générée(s), **{bs.STATS['cache']}** reprise(s) du cache, "
          f"{bs.STATS['existantes']} déjà présente(s)"]
    if bs.CONV_ERRORS:
        L += ["", "### ⚠️ Erreurs de conversion d'images (une version de secours est utilisée ; le site est bien publié)"]
        L += [f"- `{ph}` (largeur {w}px) : {m}" for ph, w, m in bs.CONV_ERRORS]
    if WARNINGS:
        L += ["", "### Avertissements (ne bloquent pas la publication)"] + [f"- {w}" for w in WARNINGS]
    if ERRORS:
        L += ["", "### Erreurs"] + [f"- {e}" for e in ERRORS]
    with open(path, "a", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")


# ------------------------------------------------------------------ main
def main():
    os.chdir(ROOT)
    cfg = json.load(open("tools/site-config.json", encoding="utf-8"))
    noindex = cfg.get("noindex", [])
    content = {n: json.load(open(f"content/{n}.json", encoding="utf-8")) for n in ["actualites", "projets", "galerie", "equipe"]}
    items_by_kind = {"projets": content["projets"].get("items", []), "actualites": content["actualites"].get("items", [])}
    reg_path = "content/slugs.json"
    old_registry = json.load(open(reg_path, encoding="utf-8")) if os.path.exists(reg_path) else {}
    old_copy = json.loads(json.dumps(old_registry))
    registry = json.loads(json.dumps(old_registry))
    assigned = update_slugs(items_by_kind, registry)
    registry["_note"] = ("Adresses (URL) des pages individuelles. Fichier géré automatiquement : une adresse, une fois créée, "
                         "ne change jamais, même si le titre est modifié. Ne pas modifier à la main.")
    new_text = json.dumps(registry, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if not os.path.exists(reg_path) or rd(reg_path) != new_text:
        wr(reg_path, new_text)
        print("content/slugs.json mis à jour.")

    # --- copie du site
    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    shutil.copytree(ROOT, OUT, ignore=lambda d, names: [n for n in names if n in EXCLUDE_COPY] if d == ROOT else
                    [n for n in names if n in (".git", "__pycache__")])
    # pages individuelles : toujours reconstruites depuis les contenus (une page dont le contenu a été supprimé disparaît)
    for kind in KINDS:
        d = os.path.join(OUT, KINDS[kind][0])
        if os.path.isdir(d):
            shutil.rmtree(d)
    if os.path.exists(os.path.join(OUT, "content", "lastmod.json")):   # fichier de suivi : non publié
        os.remove(os.path.join(OUT, "content", "lastmod.json"))
    wr(os.path.join(OUT, ".nojekyll"), "")
    if os.path.exists("well-known/security.txt"):
        os.makedirs(os.path.join(OUT, ".well-known"), exist_ok=True)
        shutil.copy("well-known/security.txt", os.path.join(OUT, ".well-known", "security.txt"))

    # --- contenu statique + WebP (dans _site)
    lookup = {(k, items_by_kind[k][i].get("title_fr"), items_by_kind[k][i].get("image")): slug
              for (k, i), slug in assigned.items()}

    def page_url(kind, it):
        slug = lookup.get((kind, it.get("title_fr"), it.get("image"))) if it.get("body_fr") else None
        return f"/{KINDS[kind][0]}/{slug}/" if slug else None
    bs.PAGE_URL = page_url
    bs.main(OUT)
    os.chdir(ROOT)

    # --- suivi des dates de modification (empreintes de contenu)
    reglages = json.load(open("content/reglages.json", encoding="utf-8")) if os.path.exists("content/reglages.json") else {}
    lm = sd.Lastmod("content/lastmod.json", sd.today_utc())
    for path, _ in SITEMAP_ORDER:
        lm.update(B + path, sd.page_fingerprint(rd(os.path.join(OUT, path or "index.html"))))
    for (kind, i), slug in sorted(assigned.items()):
        lm.update(f"{B}{KINDS[kind][0]}/{slug}/", sd.item_fingerprint(ROOT, items_by_kind[kind][i]))

    # --- pages individuelles
    shell = build_page_shell(OUT)
    pages = []
    os.chdir(OUT)   # les versions WebP sont fabriquées dans _site (jamais dans le dépôt)
    try:
        for kind in ("projets", "actualites"):
            pages += build_individual_pages(OUT, kind, items_by_kind[kind], assigned, shell, lm, cfg)
    finally:
        os.chdir(ROOT)
    # /projets/ et /actualites/ : renvoient vers la rubrique (pas indexées, absentes du sitemap)
    for kind in KINDS:
        folder, section_page = KINDS[kind][0], KINDS[kind][1]
        wr(os.path.join(OUT, folder, "index.html"),
           f'<!doctype html>\n<html lang="fr"><head><meta charset="utf-8"><title>{esc(KINDS[kind][2][0])} — UNPECA</title>\n'
           f'<meta name="robots" content="noindex, follow"><link rel="canonical" href="{B}{section_page}">\n'
           f'<meta http-equiv="refresh" content="0; url=/{section_page}"></head>'
           f'<body><p><a href="/{section_page}">{esc(KINDS[kind][2][0])}</a></p></body></html>\n')
    for n in ("partenaires", "documents"):
        set_robots(OUT, n, n in noindex)
    inject_main_jsonld(OUT, cfg, reglages, lm, set(noindex))
    urls = write_sitemap(OUT, noindex, pages, lm)

    ok = verify(OUT, urls, pages, noindex, old_copy, registry, items_by_kind, assigned)
    # les données d'origine ne doivent jamais avoir été touchées
    for n in ("actualites", "projets", "galerie", "equipe", "partenaires", "documents"):
        if os.path.exists(f"content/{n}.json") and rd(f"content/{n}.json") != rd(os.path.join(OUT, "content", f"{n}.json")):
            fail(f"content/{n}.json altéré dans _site")
    verify_seo(OUT, urls, cfg, items_by_kind, lm)
    ok = not ERRORS
    if ok:
        if lm.save():
            print("content/lastmod.json " + ("créé (référence initiale : empreintes seules, aucune date)" if lm.baseline else "mis à jour."))
        for key, why in lm.log:
            print(f"  date de modification enregistrée : {key[len(B):] or '/'} ({why})")
    write_summary(ok, pages, urls, lm)
    gha = bool(os.environ.get("GITHUB_ACTIONS"))
    for w in WARNINGS:
        print(("::warning title=Avertissement du site::" + w) if gha else "AVERTISSEMENT : " + w)
    for photo, width, msg in bs.CONV_ERRORS:
        m = f"Conversion WebP impossible : {photo} (largeur {width}px) : {msg}. Version de secours utilisée, la publication continue."
        print(("::warning title=Conversion d'image échouée::" + m) if gha else "AVERTISSEMENT : " + m)
    print(f"Images WebP : {bs.STATS['generees']} générée(s), {bs.STATS['cache']} reprise(s) du cache, "
          f"{bs.STATS['existantes']} déjà présente(s), {len(bs.CONV_ERRORS)} erreur(s) de conversion.")
    print(f"Pages individuelles : {len(pages)} | URL au sitemap : {len(urls)} | contrôles : {'RÉUSSIS' if ok else 'ÉCHEC'}")
    for p in pages:
        print("  ", p["url"])
    if not ok:
        print("\nERREURS :")
        for e in ERRORS:
            print(" -", e)
        sys.exit(1)


if __name__ == "__main__":
    main()
