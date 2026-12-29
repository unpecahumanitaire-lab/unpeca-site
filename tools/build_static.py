#!/usr/bin/env python3
"""UNPECA — génère le contenu statique (HTML initial) à partir de content/*.json.

Pourquoi : les actualités, projets, galerie et équipe sont publiés dans le tableau de
bord (fichiers JSON). Ce script écrit leur contenu directement dans les pages HTML pour
que Google (et tout lecteur sans JavaScript) le voie. Le JavaScript du site compare
ensuite une « signature » du JSON : s'il n'a pas changé, il garde ce HTML ; sinon il
reconstruit l'affichage à partir du JSON (le site reste donc toujours à jour).

Il fabrique aussi les versions WebP légères (assets/uploads/webp/) ; les photos
d'origine ne sont jamais modifiées ni supprimées.

Usage :  python3 tools/build_static.py          (depuis la racine du site)
"""
import html, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
try:
    from PIL import Image
except ImportError:
    Image = None

EMBLEM = "assets/emblem.png"
PAGE_URL = None   # fonction (type, item) -> adresse de la page individuelle, ou None (fournie par build_site.py)
WEBP_DIR = "assets/uploads/webp"
WEBP_MAX = 1000          # largeur maximale des versions WebP (px)
WEBP_QUALITY = 80
MONTHS_FR = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
             "septembre", "octobre", "novembre", "décembre"]
MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July", "August",
             "September", "October", "November", "December"]
CAT = {"Activité": "Activity", "Événement": "Event", "Annonce": "Announcement",
       "Partenariat": "Partnership", "Témoignage": "Testimonial"}


def esc(s):
    return html.escape(str(s if s is not None else ""), quote=True)


def read(path):
    with open(path, "rb") as f:
        return f.read().decode("utf-8")


def sig(text):
    """Signature FNV-1a 32 bits sur les unités UTF-16 (identique à js/main.js)."""
    h = 0x811C9DC5
    b = text.encode("utf-16-le")
    for i in range(0, len(b), 2):
        h ^= b[i] | (b[i + 1] << 8)
        h = (h * 0x01000193) & 0xFFFFFFFF
    return format(h, "08x")


def safe_url(u):
    u = str(u or "").strip()
    if not u:
        return ""
    if re.match(r"^[a-z][a-z0-9+.\-]*:", u, re.I):
        return u if re.match(r"^https?://", u, re.I) else ""
    return u


_dims = {}


def dims(path):
    if path not in _dims:
        try:
            with Image.open(path) as im:
                _dims[path] = im.size
        except Exception:
            _dims[path] = None
    return _dims[path]


# ---- variantes WebP ------------------------------------------------------------
VARIANT_WIDTHS = (480, 800, 1400)   # + la version « de base » (≤ 1000 px) déjà publiée
CACHE_DIR = os.environ.get("IMG_CACHE", "")   # dossier de cache (hors dépôt) ; vide = pas de cache
SIZES_CARD = "(max-width: 700px) calc(100vw - 42px), 360px"
SIZES_FIG = "(max-width: 900px) calc(100vw - 42px), 860px"
CONV_ERRORS = []                    # [(photo, largeur, message)] : signalées dans GitHub Actions
STATS = {"generees": 0, "cache": 0, "existantes": 0}
_sha = {}
_done = {}


def _digest(path):
    if path not in _sha:
        import hashlib
        with open(path, "rb") as f:
            _sha[path] = hashlib.sha1(f.read()).hexdigest()[:12]
    return _sha[path]


def _make(path, out, width):
    """Crée `out` (WebP, largeur `width`, jamais agrandie) à partir de `path`, avec cache disque.
    Renvoie True si le fichier existe ensuite ; en cas d'erreur, l'enregistre dans CONV_ERRORS."""
    if out in _done:
        return _done[out]
    _done[out] = ok = _make1(path, out, width)
    return ok


def _make1(path, out, width):
    if os.path.exists(out):
        STATS["existantes"] += 1
        return True
    try:
        os.makedirs(os.path.dirname(out), exist_ok=True)
        cached = os.path.join(CACHE_DIR, f"{_digest(path)}-{width}-q{WEBP_QUALITY}.webp") if CACHE_DIR else ""
        if cached and os.path.exists(cached) and os.path.getsize(cached) > 0:
            import shutil
            shutil.copyfile(cached, out)
            STATS["cache"] += 1
            return True
        with Image.open(path) as im:
            im = im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB")
            if im.width > width:
                im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
            tmp = out + ".tmp"
            im.save(tmp, "WEBP", quality=WEBP_QUALITY, method=6)
        if os.path.getsize(tmp) == 0:
            raise ValueError("fichier WebP vide")
        os.replace(tmp, out)
        STATS["generees"] += 1
        if cached:
            os.makedirs(CACHE_DIR, exist_ok=True)
            import shutil
            shutil.copyfile(out, cached)
        return True
    except Exception as e:   # la publication continue avec la version de secours
        CONV_ERRORS.append((path, width, f"{type(e).__name__}: {e}"))
        for f in (out + ".tmp",):
            if os.path.exists(f):
                os.remove(f)
        return False


def webp_for(path):
    """Version WebP « de base » (≤ 1000 px) d'une photo de assets/uploads ; None si impossible
    (l'image d'origine sert alors de version de secours)."""
    if Image is None or not path.startswith("assets/uploads/") or "/webp/" in path:
        return None
    stem, ext = os.path.splitext(os.path.basename(path))
    if ext.lower() not in (".jpg", ".jpeg", ".png") or not os.path.exists(path):
        return None
    out = f"{WEBP_DIR}/{stem}.webp"
    return out if _make(path, out, WEBP_MAX) else None


def variants(path, max_w=1000):
    """Liste [(chemin, largeur)] des WebP disponibles pour une photo, par largeur croissante."""
    base = webp_for(path)
    if not base:
        return []
    d = dims(base)
    res = [(base, d[0] if d else WEBP_MAX)]
    ow = (dims(path) or (0, 0))[0]
    stem = os.path.splitext(os.path.basename(path))[0]
    for w in VARIANT_WIDTHS:
        if w >= ow or (w > WEBP_MAX and w > max_w) or w == res[0][1]:
            continue
        out = f"{WEBP_DIR}/{stem}-{w}w.webp"
        if _make(path, out, w):
            res.append((out, w))
    return sorted(res, key=lambda t: t[1])


def picture(src, alt_fr, alt_en, cls="", lazy=True, with_dims=True, extra="", sizes=None, max_w=1000):
    d = dims(src) if with_dims and os.path.exists(src) else None
    attrs = (f'src="{esc(src)}" alt="{esc(alt_fr)}" data-alt-fr="{esc(alt_fr)}" data-alt-en="{esc(alt_en)}"')
    if cls:
        attrs = f'class="{cls}" ' + attrs
    if d:
        attrs += f' width="{d[0]}" height="{d[1]}"'
    attrs += (' loading="lazy"' if lazy else "") + ' decoding="async"' + extra
    img = f"<img {attrs}>"
    if sizes:
        vs = variants(src, max_w)
        if vs:
            srcset = ", ".join(f"{esc(p)} {w}w" for p, w in vs)
            return f'<picture><source type="image/webp" srcset="{srcset}" sizes="{esc(sizes)}">{img}</picture>'
        return img
    wp = webp_for(src)
    if wp:
        return f'<picture><source type="image/webp" srcset="{esc(wp)}">{img}</picture>'
    return img


def bi(fr, en, tag="span", cls=""):
    c = (" " + cls) if cls else ""
    return (f'<{tag} class="fr{c}">{esc(fr)}</{tag}>'
            f'<{tag} class="en{c}">{esc(en or fr)}</{tag}>')


def paragraphs(text):
    return "".join(f"<p>{esc(p.strip())}</p>" for p in re.split(r"\n+", str(text or "")) if p.strip())


def date_bi(iso):
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", str(iso))
    if not m:
        return ""
    y, mo, d = int(m[1]), int(m[2]), int(m[3])
    return (f'<time class="fr" datetime="{esc(iso)}">{d} {MONTHS_FR[mo-1]} {y}</time>'
            f'<time class="en" datetime="{esc(iso)}">{d} {MONTHS_EN[mo-1]} {y}</time>')


def more_link(kind, it):
    """Lien discret vers la page individuelle (si elle existe)."""
    url = PAGE_URL(kind, it) if PAGE_URL else None
    if not url:
        return ""
    return (f'<a class="more-link" href="{esc(url)}"><span class="fr">Voir la page complète →</span>'
            f'<span class="en">View the full page →</span></a>')


def caption_html(it):
    """<figcaption> visible (pages individuelles) ; vide si aucune légende saisie.
    Sans légende anglaise : la légende française est affichée et marquée lang="fr"."""
    fr, en = (it.get("image_caption_fr") or "").strip(), (it.get("image_caption_en") or "").strip()
    if not (fr or en):
        return ""
    fr_txt = fr or en
    en_part = f'<span class="en">{esc(en)}</span>' if en else f'<span class="en" lang="fr">{esc(fr_txt)}</span>'
    fr_part = f'<span class="fr">{esc(fr_txt)}</span>' if fr else f'<span class="fr" lang="en">{esc(fr_txt)}</span>'
    return f"<figcaption>{fr_part}{en_part}</figcaption>"


def alt_for(it, kind, banner, logo):
    t_fr, t_en = it.get("title_fr", ""), it.get("title_en") or it.get("title_fr", "")
    if it.get("image_alt_fr") or it.get("image_alt_en"):
        fr = it.get("image_alt_fr") or it.get("image_alt_en")
        if it.get("image_alt_en"):
            return fr, it["image_alt_en"]
        if it.get("image_alt_fr") and not logo and not banner:
            return fr, f"Photo: {t_en}"     # pas de description anglaise saisie : jamais de français sous l'interface anglaise
        return fr, fr
    if logo:
        return "Logo complet de l'UNPECA", "Full UNPECA logo"
    if banner:
        return f"Bannière : {t_fr}", f"Banner: {t_en}"
    return f"Photo : {t_fr}", f"Photo: {t_en}"


# ---------------------------------------------------------------- blocs
def thumb_html(it, eager):
    img = safe_url(it.get("image"))
    banner = bool(img and re.search("banniere", img, re.I))
    logo = bool(it.get("pinned") and img and re.search("logo", img, re.I))
    cls = "thumb" + (" poster" if banner else "") + (" logo" if logo else "")
    style = ""
    if not img:
        return f'<div class="{cls}"><img class="ph" src="{EMBLEM}" alt=""></div>'
    d = dims(img) if os.path.exists(img) else None
    if banner and d:
        style = f' style="aspect-ratio: {d[0]} / {d[1]};"'
    fr, en = alt_for(it, "", banner, logo)
    pic = picture(img, fr, en, cls="cover", lazy=not eager, sizes=SIZES_CARD)
    return f'<div class="{cls}"{style}>{pic}</div>'


def news_html(items, limit):
    items = sorted(items, key=lambda x: str(x.get("date", "")), reverse=True)
    pinned = [x for x in items if x.get("pinned")]
    rest = [x for x in items if not x.get("pinned")]
    if limit:
        rest = rest[:limit]
    items = pinned + rest
    if not items:
        return '<div class="empty"><span class="fr">Aucune actualité pour le moment.</span><span class="en">No news yet.</span></div>'
    out = []
    for n, it in enumerate(items):
        meta = f'<div class="news-meta"><span class="news-date">{date_bi(it.get("date"))}</span>'
        if it.get("location"):
            meta += f'<span>· {esc(it["location"])}</span>'
        if it.get("category"):
            meta += f'<span class="cat">{bi(it["category"], CAT.get(it["category"], it["category"]))}</span>'
        meta += "</div>"
        body = meta + f'<h3>{bi(it.get("title_fr"), it.get("title_en"))}</h3>'
        body += f'<div>{bi(it.get("summary_fr"), it.get("summary_en"), "p")}</div>'
        if it.get("body_fr") or it.get("body_en"):
            body += ('<details><summary><span class="fr">Lire la suite</span><span class="en">Read more</span></summary>'
                     f'<div class="fr">{paragraphs(it.get("body_fr"))}</div>'
                     f'<div class="en">{paragraphs(it.get("body_en") or it.get("body_fr"))}</div></details>')
        body += more_link("actualites", it)
        out.append(f'<article class="card news-card{" pinned" if it.get("pinned") else ""}">'
                   f'{thumb_html(it, eager=(n == 0 and not limit))}<div class="body">{body}</div></article>')
    return "".join(out)


def projects_html(items):
    if not items:
        return '<div class="empty"><span class="fr">Les fiches projets seront publiées prochainement.</span><span class="en">Project pages will be published soon.</span></div>'
    out = []
    for n, p in enumerate(items):
        body = ""
        if p.get("location") or p.get("period"):
            body += '<div class="news-meta">'
            if p.get("period"):
                body += f'<span>{esc(p["period"])}</span>'
            if p.get("location"):
                body += f'<span>{"· " if p.get("period") else ""}{esc(p["location"])}</span>'
            body += "</div>"
        body += f'<h3>{bi(p.get("title_fr"), p.get("title_en"))}</h3>'
        body += bi(p.get("description_fr"), p.get("description_en"), "p")
        if p.get("body_fr") or p.get("body_en"):
            body += ('<details><summary><span class="fr">Lire la suite</span><span class="en">Read more</span></summary>'
                     f'<div class="fr">{paragraphs(p.get("body_fr"))}</div>'
                     f'<div class="en">{paragraphs(p.get("body_en") or p.get("body_fr"))}</div></details>')
        body += more_link("projets", p)
        img = safe_url(p.get("image"))
        if img:
            fr, en = alt_for(p, "", False, False)
            th = f'<div class="thumb">{picture(img, fr, en, cls="cover", lazy=n > 0, sizes=SIZES_CARD)}</div>'
        else:
            th = f'<div class="thumb"><img class="ph" src="{EMBLEM}" alt=""></div>'
        out.append(f'<article class="card news-card{" wide" if len(items) == 1 else ""}">{th}<div class="body">{body}</div></article>')
    return "".join(out)


def gallery_html(photos):
    out = []
    for p in photos:
        src = safe_url(p.get("image"))
        if not src:
            continue
        fr = p.get("caption_fr") or ""
        en = p.get("caption_en") or fr
        cap = f'<figcaption>{bi(p.get("caption_fr"), p.get("caption_en"))}</figcaption>' if (fr or p.get("caption_en")) else ""
        out.append(f'<figure>{picture(src, fr, en, sizes=SIZES_CARD)}{cap}</figure>')
    return "".join(out)


def team_html(items):
    out = []
    for p in items:
        ph = safe_url(p.get("photo"))
        name = p.get("name") or ""
        if ph:
            dim = ' width="864" height="1152"'
            av = f'<div class="avatar photo">{picture(ph, name, name, with_dims=False, extra=dim)}</div>'
        else:
            letter = re.sub(r"^(M\.|Mme)\s+", "", name).strip()[:1].upper() or "?"
            av = f'<div class="avatar photo">{esc(letter)}</div>'
        c = f'<div class="card person top team-card" style="--c:var(--orange)">{av}<h3>{esc(name)}</h3>'
        c += f'<div class="role">{bi(p.get("role_fr"), p.get("role_en"))}</div>'
        if p.get("bio_fr") or p.get("bio_en"):
            c += bi(p.get("bio_fr"), p.get("bio_en"), "p")
        out.append(c + "</div>")
    return "".join(out) or '<div class="empty"><span class="fr">L\'équipe sera présentée prochainement.</span><span class="en">Team coming soon.</span></div>'


# ---------------------------------------------------------------- injection
START, END = "<!--static:start-->", "<!--static:end-->"


def inject(fname, attr, inner, signature, add_class=None):
    s = read(fname)
    m = re.search(r'<div\b[^>]*\b' + attr + r'\b[^>]*>', s)
    if not m:
        raise SystemExit(f"{fname}: conteneur {attr} introuvable")
    tag = m.group(0)
    new_tag = re.sub(r'\sdata-sig="[^"]*"', "", tag)
    new_tag = new_tag[:-1] + f' data-sig="{signature}">'
    if add_class and not re.search(r'class="[^"]*\b' + add_class + r'\b', new_tag):
        new_tag = re.sub(r'<div\b', f'<div class="{add_class}"', new_tag, 1) if 'class="' not in new_tag \
            else new_tag.replace('class="', f'class="{add_class} ', 1)
    end_tag = m.end()
    if s[end_tag:].startswith(START):
        e = s.index(END, end_tag) + len(END)
    else:
        e = s.index("</div>", end_tag)
    s = s[:m.start()] + new_tag + START + inner + END + s[e:]
    with open(fname, "wb") as f:
        f.write(s.encode("utf-8"))


def main(root=None):
    os.chdir(root or ROOT)
    if Image is None:
        print("Pillow absent : pas de WebP (le site reste fonctionnel avec les photos d'origine).")
    actus_txt = read("content/actualites.json"); actus = json.loads(actus_txt).get("items", [])
    proj_txt = read("content/projets.json"); proj = json.loads(proj_txt).get("items", [])
    gal_txt = read("content/galerie.json"); gal = json.loads(gal_txt).get("photos", [])
    eq_txt = read("content/equipe.json"); eq = json.loads(eq_txt).get("items", [])
    inject("index.html", "data-news", news_html(actus, 3), sig(actus_txt))
    inject("actualites.html", "data-news", news_html(actus, 0), sig(actus_txt))
    inject("projets.html", "data-projects", projects_html(proj), sig(proj_txt))
    inject("galerie.html", "data-gallery", gallery_html(gal), sig(gal_txt), add_class="gallery") if gal else None
    inject("a-propos.html", "data-team", team_html(eq), sig(eq_txt))
    print("OK :", len(actus), "actualités,", len(proj), "projets,", len(gal), "photos,", len(eq), "membres.")


if __name__ == "__main__":
    main()
