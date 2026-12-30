/* UNPECA — comportement du site (langue, menu, contenus modifiables, formulaire) */
(function () {
  "use strict";

  /* ---------- Langue FR / EN ---------- */
  var LANGS = ["fr", "en"];
  function getLang() {
    var l = null;
    try { l = localStorage.getItem("unpeca-lang"); } catch (e) {}
    // Français par défaut ; l'anglais seulement si le visiteur l'a choisi
    return LANGS.indexOf(l) > -1 ? l : "fr";
  }
  function setLang(l) {
    document.documentElement.setAttribute("lang", l);
    try { localStorage.setItem("unpeca-lang", l); } catch (e) {}
    document.querySelectorAll(".lang button").forEach(function (b) {
      b.setAttribute("aria-pressed", b.getAttribute("data-lang") === l ? "true" : "false");
    });
    document.querySelectorAll("[data-title-fr]").forEach(function () {});
    var t = document.documentElement.getAttribute("data-title-" + l);
    if (t) document.title = t;
    document.querySelectorAll("[data-aria-fr]").forEach(function (el) {
      el.setAttribute("aria-label", el.getAttribute("data-aria-" + l) || el.getAttribute("data-aria-fr"));
    });
    document.querySelectorAll("img[data-alt-fr]").forEach(function (im) {
      var a = im.getAttribute("data-alt-" + l) || im.getAttribute("data-alt-fr");
      if (a !== null) im.setAttribute("alt", a);
    });
  }
  setLang(getLang());

  /* ---------- Année du copyright (automatique ; valeur de repli dans le HTML : 2026\u20132027) ---------- */
  (function () {
    var y = new Date().getFullYear();
    var txt = "2026\u2013" + Math.max(2027, y);
    document.querySelectorAll("[data-year]").forEach(function (el) { el.textContent = txt; });
  })();
  document.querySelectorAll(".lang button").forEach(function (b) {
    b.addEventListener("click", function () { setLang(b.getAttribute("data-lang")); });
  });

  /* ---------- Menu mobile ---------- */
  var burger = document.querySelector(".burger");
  var nav = document.querySelector("nav.main");
  if (burger && nav) {
    burger.addEventListener("click", function () {
      var open = nav.classList.toggle("open");
      burger.setAttribute("aria-expanded", open ? "true" : "false");
    });
  }

  /* ---------- Utilitaires ---------- */
  function h(tag, attrs, children) {
    var e = document.createElement(tag);
    if (attrs) Object.keys(attrs).forEach(function (k) {
      if (k === "class") e.className = attrs[k];
      else if (k === "text") e.textContent = attrs[k];
      else if (attrs[k] !== null && attrs[k] !== undefined) e.setAttribute(k, attrs[k]);
    });
    (children || []).forEach(function (c) { if (c) e.appendChild(c); });
    return e;
  }
  // Texte bilingue : deux <span> dont un seul est visible
  function bi(fr, en, tag, cls) {
    var wrap = document.createDocumentFragment();
    var f = h(tag || "span", { "class": "fr" + (cls ? " " + cls : ""), text: fr || "" });
    var e = h(tag || "span", { "class": "en" + (cls ? " " + cls : ""), text: en || fr || "" });
    wrap.appendChild(f); wrap.appendChild(e);
    return wrap;
  }
  function paragraphs(text) {
    var frag = document.createDocumentFragment();
    String(text || "").split(/\n{1,}/).forEach(function (p) {
      if (p.trim()) frag.appendChild(h("p", { text: p.trim() }));
    });
    return frag;
  }
  function safeUrl(u) {
    u = String(u || "").trim();
    if (!u) return "";
    // Avec un protocole (xxx:), seuls http et https sont acceptés ; sinon c'est un chemin du site
    if (/^[a-z][a-z0-9+.\-]*:/i.test(u)) return /^https?:\/\//i.test(u) ? u : "";
    return u;
  }
  function fmtDate(iso, lang) {
    var d = new Date(iso);
    if (isNaN(d)) return "";
    try {
      return d.toLocaleDateString(lang === "en" ? "en-GB" : "fr-FR", { day: "numeric", month: "long", year: "numeric" });
    } catch (e) { return iso; }
  }
  function dateBi(iso) {
    var f = h("time", { "class": "fr", datetime: iso, text: fmtDate(iso, "fr") });
    var e = h("time", { "class": "en", datetime: iso, text: fmtDate(iso, "en") });
    var frag = document.createDocumentFragment(); frag.appendChild(f); frag.appendChild(e);
    return frag;
  }
  // Signature (FNV-1a 32 bits) du fichier JSON : identique à celle de tools/build_static.py.
  // Si elle correspond à celle du HTML déjà publié, le contenu statique est conservé.
  function fnv(text) {
    var x = 0x811c9dc5;
    for (var i = 0; i < text.length; i++) { x ^= text.charCodeAt(i); x = Math.imul(x, 0x01000193) >>> 0; }
    return ("00000000" + (x >>> 0).toString(16)).slice(-8);
  }
  function load(name) {
    return fetch("/content/" + name + ".json", { cache: "no-cache" })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.text(); })
      .then(function (txt) { var d = JSON.parse(txt); if (d && typeof d === "object") d.__sig = fnv(txt); return d; })
      .catch(function () { return null; });
  }
  // Adresses des pages individuelles (content/slugs.json) : utilisées seulement quand l'affichage est reconstruit
  var slugsP = null;
  function getSlugs() { return slugsP || (slugsP = load("slugs")); }
  function pageLink(reg, kind, it) {
    if (!reg || !reg[kind] || !it.body_fr) return null;
    var map = reg[kind], keys = Object.keys(map);
    for (var i = 0; i < keys.length; i++) {
      var e = map[keys[i]];
      if (e && (e.title_fr === it.title_fr || (e.aliases || []).indexOf(it.title_fr) > -1)) {
        var a = h("a", { "class": "more-link", href: "/" + kind + "/" + keys[i] + "/" });
        a.appendChild(bi("Voir la page complète →", "View the full page →"));
        return a;
      }
    }
    return null;
  }
  function isCurrent(box, data) {
    return !!(data && box.getAttribute("data-sig") && data.__sig === box.getAttribute("data-sig"));
  }
  // Image de carte : vraie balise <img> (texte alternatif FR/EN), même rendu que l'ancien fond CSS
  function coverImg(src, altFr, altEn) {
    return h("img", { "class": "cover", src: src, alt: altFr, "data-alt-fr": altFr, "data-alt-en": altEn, loading: "lazy", decoding: "async" });
  }
  function altOf(it, banner, logo) {
    if (it.image_alt_fr || it.image_alt_en) {
      var f = it.image_alt_fr || it.image_alt_en;
      if (it.image_alt_en) return [f, it.image_alt_en];
      if (it.image_alt_fr && !banner && !logo) return [f, "Photo: " + (it.title_en || it.title_fr || "")];
      return [f, f];
    }
    var tf = it.title_fr || "", te = it.title_en || tf;
    if (logo) return ["Logo complet de l'UNPECA", "Full UNPECA logo"];
    if (banner) return ["Bannière : " + tf, "Banner: " + te];
    return ["Photo : " + tf, "Photo: " + te];
  }
  function emptyBox(frText, enText) {
    var d = h("div", { "class": "empty" });
    d.appendChild(bi(frText, enText));
    return d;
  }
  var EMBLEM = "assets/emblem.png";

  /* ---------- Actualités ---------- */
  document.querySelectorAll("[data-news]").forEach(function (box) {
    var limit = parseInt(box.getAttribute("data-news"), 10) || 0;
    Promise.all([load("actualites"), getSlugs()]).then(function (res) {
      var data = res[0], reg = res[1];
      if (isCurrent(box, data)) return;
      var items = (data && data.items) || [];
      items.sort(function (a, b) { return String(b.date).localeCompare(String(a.date)); });
      var pinnedItems = items.filter(function (x) { return x.pinned; });
      items = items.filter(function (x) { return !x.pinned; });
      if (limit) items = items.slice(0, limit);
      items = pinnedItems.concat(items);
      box.textContent = "";
      if (!items.length) {
        box.appendChild(emptyBox("Aucune actualité pour le moment.", "No news yet."));
        return;
      }
      items.forEach(function (it) {
        var img = safeUrl(it.image);
        var thumb = h("div", { "class": "thumb" + (img && /banniere/i.test(img) ? " poster" : "") + (it.pinned && img && /logo/i.test(img) ? " logo" : "") });
        if (img) { var al = altOf(it, /banniere/i.test(img), !!(it.pinned && /logo/i.test(img))); thumb.appendChild(coverImg(img, al[0], al[1])); }
        if (img && /banniere/i.test(img)) { var pi = new Image(); pi.onload = function () { if (pi.naturalWidth && pi.naturalHeight) thumb.style.aspectRatio = pi.naturalWidth + " / " + pi.naturalHeight; }; pi.src = img; }
        if (!img) thumb.appendChild(h("img", { "class": "ph", src: EMBLEM, alt: "" }));
        var body = h("div", { "class": "body" });
        var meta = h("div", { "class": "news-meta" });
        var t = h("span", { "class": "news-date" }); t.appendChild(dateBi(it.date));
        meta.appendChild(t);
        if (it.location) meta.appendChild(h("span", { text: "· " + it.location }));
        if (it.category) {
          var CAT = { "Activité": "Activity", "Événement": "Event", "Annonce": "Announcement", "Partenariat": "Partnership", "Témoignage": "Testimonial" };
          var cs = h("span", { "class": "cat" }); cs.appendChild(bi(it.category, CAT[it.category] || it.category)); meta.appendChild(cs);
        }
        body.appendChild(meta);
        var h3 = h("h3"); h3.appendChild(bi(it.title_fr, it.title_en)); body.appendChild(h3);
        var sm = h("div"); sm.appendChild(bi(it.summary_fr, it.summary_en, "p")); body.appendChild(sm);
        if (it.body_fr || it.body_en) {
          var det = h("details");
          var s = h("summary"); s.appendChild(bi("Lire la suite", "Read more")); det.appendChild(s);
          var f = h("div", { "class": "fr" }); f.appendChild(paragraphs(it.body_fr));
          var e = h("div", { "class": "en" }); e.appendChild(paragraphs(it.body_en || it.body_fr));
          det.appendChild(f); det.appendChild(e); body.appendChild(det);
        }
        var nl = pageLink(reg, "actualites", it); if (nl) body.appendChild(nl);
        var card = h("article", { "class": "card news-card" + (it.pinned ? " pinned" : "") }, [thumb, body]);
        box.appendChild(card);
      });
    });
  });

  /* ---------- Galerie ---------- */
  var gal = document.querySelector("[data-gallery]");
  var vids = document.querySelector("[data-videos]");
  if (gal || vids) {
    if (gal) bindGallery(gal);
    load("galerie").then(function (data) {
      data = data || {};
      if (gal && isCurrent(gal, data)) gal = null;
      if (gal) {
        gal.textContent = "";
        var photos = data.photos || [];
        if (!photos.length) gal.appendChild(emptyBox("Les photos seront publiées prochainement.", "Photos coming soon."));
        photos.forEach(function (p) {
          var src = safeUrl(p.image); if (!src) return;
          var fig = h("figure");
          fig.appendChild(h("img", { src: src, alt: p.caption_fr || "", "data-alt-fr": p.caption_fr || "", "data-alt-en": p.caption_en || p.caption_fr || "", loading: "lazy", decoding: "async" }));
          if (p.caption_fr || p.caption_en) {
            var cap = h("figcaption"); cap.appendChild(bi(p.caption_fr, p.caption_en)); fig.appendChild(cap);
          }
          gal.appendChild(fig);
        });
        if (photos.length) gal.className = "gallery";
        bindGallery(gal);
      }
      if (vids) {
        vids.textContent = "";
        var vs = data.videos || [];
        if (!vs.length) vids.appendChild(emptyBox("Les vidéos seront publiées prochainement.", "Videos coming soon."));
        vs.forEach(function (v) {
          var m = String(v.youtube_url || "").match(/(?:youtu\.be\/|v=|embed\/|shorts\/)([A-Za-z0-9_-]{11})/);
          if (!m) return;
          var box = h("div", { "class": "video" });
          box.appendChild(h("iframe", {
            src: "https://www.youtube-nocookie.com/embed/" + m[1],
            title: v.title || "Vidéo UNPECA", loading: "lazy", allowfullscreen: "",
            allow: "accelerometer; encrypted-media; picture-in-picture"
          }));
          vids.appendChild(box);
        });
        if (vs.length) vids.className = "videos";
      }
    });
  }
  // Clic sur une photo : agrandissement (fonctionne sur le HTML statique comme sur le HTML reconstruit)
  function bindGallery(gal) {
    if (gal.getAttribute("data-bound") === "1" && !gal.hasAttribute("data-rebuilt")) return;
    gal.setAttribute("data-bound", "1");
    gal.addEventListener("click", function (e) {
      var fig = e.target.closest ? e.target.closest("figure") : null;
      var im = fig && fig.querySelector("img");
      if (im) openLightbox(im.getAttribute("src"), im.getAttribute("data-alt-fr") || im.getAttribute("alt"));
    });
  }
  function openLightbox(src, alt) {
    var lb = document.querySelector(".lightbox");
    if (!lb) { lb = h("div", { "class": "lightbox", role: "dialog", "aria-modal": "true" }); document.body.appendChild(lb); lb.addEventListener("click", function () { lb.classList.remove("open"); }); }
    lb.textContent = ""; lb.appendChild(h("img", { src: src, alt: alt || "" })); lb.classList.add("open");
  }
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") { var lb = document.querySelector(".lightbox"); if (lb) lb.classList.remove("open"); }
  });

  /* ---------- Équipe ---------- */
  var team = document.querySelector("[data-team]");
  if (team) {
    load("equipe").then(function (data) {
      if (isCurrent(team, data)) return;
      var items = (data && data.items) || [];
      team.textContent = "";
      items.forEach(function (p) {
        var ph = safeUrl(p.photo);
        var av;
        if (ph) {
          av = h("div", { "class": "avatar photo" });
          av.appendChild(h("img", { src: ph, alt: p.name || "", width: "864", height: "1152", loading: "lazy", decoding: "async" }));
        } else {
          av = h("div", { "class": "avatar photo" }); av.textContent = String(p.name || "?").replace(/^(M\.|Mme)\s+/, "").trim().charAt(0).toUpperCase();
        }
        var c = h("div", { "class": "card person top team-card", style: "--c:var(--orange)" }, [av]);
        c.appendChild(h("h3", { text: p.name || "" }));
        var role = h("div", { "class": "role" }); role.appendChild(bi(p.role_fr, p.role_en)); c.appendChild(role);
        if (p.bio_fr || p.bio_en) c.appendChild(bi(p.bio_fr, p.bio_en, "p"));
        team.appendChild(c);
      });
      if (!items.length) team.appendChild(emptyBox("L'équipe sera présentée prochainement.", "Team coming soon."));
    });
  }

  /* ---------- Partenaires ---------- */
  var partners = document.querySelector("[data-partners]");
  if (partners) {
    load("partenaires").then(function (data) {
      var items = (data && data.items) || [];
      partners.textContent = "";
      var hideEmpty = partners.hasAttribute("data-hide-empty");
      var sec = partners.closest("section");
      if (!items.length) {
        if (hideEmpty) return;
        partners.className = ""; partners.appendChild(emptyBox("Les partenaires seront présentés prochainement.", "Partners coming soon.")); return;
      }
      if (hideEmpty && sec) sec.style.display = "";
      items.forEach(function (p) {
        var inner;
        var logo = safeUrl(p.logo);
        if (logo) inner = h("img", { src: logo, alt: p.name || "", loading: "lazy" });
        else inner = h("span", { text: p.name || "" });
        var url = safeUrl(p.url);
        var card = h("div", { "class": "card partner" }, [url ? h("a", { href: url, target: "_blank", rel: "noopener" }, [inner]) : inner]);
        partners.appendChild(card);
      });
    });
  }

  /* ---------- Documents ---------- */
  var docs = document.querySelector("[data-docs]");
  if (docs) {
    load("documents").then(function (data) {
      var items = (data && data.items) || [];
      docs.textContent = "";
      if (!items.length) { docs.appendChild(emptyBox("Les documents seront disponibles prochainement.", "Documents will be available soon.")); return; }
      items.forEach(function (d) {
        var f = safeUrl(d.file); if (!f) return;
        var left = h("div");
        var t = h("h3"); t.appendChild(bi(d.title_fr, d.title_en)); left.appendChild(t);
        if (d.description_fr || d.description_en) left.appendChild(bi(d.description_fr, d.description_en, "p"));
        var a = h("a", { "class": "btn ghost", href: f, download: "" });
        a.appendChild(bi("Télécharger", "Download"));
        docs.appendChild(h("div", { "class": "card doc" }, [left, a]));
      });
    });
  }

  /* ---------- Projets ---------- */
  var projects = document.querySelector("[data-projects]");
  if (projects) {
    Promise.all([load("projets"), getSlugs()]).then(function (res) {
      var data = res[0], reg = res[1];
      if (isCurrent(projects, data)) return;
      var items = (data && data.items) || [];
      projects.textContent = "";
      if (!items.length) { projects.className = ""; projects.appendChild(emptyBox("Les fiches projets seront publiées prochainement.", "Project pages will be published soon.")); return; }
      items.forEach(function (p) {
        var img = safeUrl(p.image);
        var thumb = h("div", { "class": "thumb" });
        if (img) { var pal = altOf(p, false, false); thumb.appendChild(coverImg(img, pal[0], pal[1])); }
        else thumb.appendChild(h("img", { "class": "ph", src: EMBLEM, alt: "" }));
        var body = h("div", { "class": "body" });
        var t = h("h3"); t.appendChild(bi(p.title_fr, p.title_en)); body.appendChild(t);
        if (p.location || p.period) {
          var pm = h("div", { "class": "news-meta" });
          if (p.period) pm.appendChild(h("span", { text: p.period }));
          if (p.location) pm.appendChild(h("span", { text: (p.period ? "· " : "") + p.location }));
          body.insertBefore(pm, t);
        }
        body.appendChild(bi(p.description_fr, p.description_en, "p"));
        if (p.body_fr || p.body_en) {
          var pd = h("details");
          var ps = h("summary"); ps.appendChild(bi("Lire la suite", "Read more")); pd.appendChild(ps);
          var pf = h("div", { "class": "fr" }); pf.appendChild(paragraphs(p.body_fr));
          var pe = h("div", { "class": "en" }); pe.appendChild(paragraphs(p.body_en || p.body_fr));
          pd.appendChild(pf); pd.appendChild(pe); body.appendChild(pd);
        }
        var pl = pageLink(reg, "projets", p); if (pl) body.appendChild(pl);
        projects.appendChild(h("article", { "class": "card news-card" + (items.length === 1 ? " wide" : "") }, [thumb, body]));
      });
    });
  }

  /* ---------- Réseaux sociaux ---------- */
  var ICONS = {
    facebook: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M13.5 21v-8h2.7l.4-3.2h-3.1V7.8c0-.9.3-1.5 1.6-1.5h1.7V3.4c-.3 0-1.3-.1-2.4-.1-2.4 0-4 1.5-4 4.1v2.4H7.6V13h2.8v8h3.1z"/></svg>',
    youtube: '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill-rule="evenodd" d="M21.6 7.2a2.5 2.5 0 0 0-1.8-1.8C18.2 5 12 5 12 5s-6.2 0-7.8.4A2.5 2.5 0 0 0 2.4 7.2C2 8.8 2 12 2 12s0 3.2.4 4.8a2.5 2.5 0 0 0 1.8 1.8C5.8 19 12 19 12 19s6.2 0 7.8-.4a2.5 2.5 0 0 0 1.8-1.8c.4-1.6.4-4.8.4-4.8s0-3.2-.4-4.8zM10 15V9l5.2 3L10 15z"/></svg>',
    linkedin: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4.98 3.5a2.5 2.5 0 1 1 0 5 2.5 2.5 0 0 1 0-5zM3 9.5h4v11H3v-11zm6.5 0h3.8v1.5h.1c.5-1 1.8-1.8 3.7-1.8 3.9 0 4.6 2.5 4.6 5.8v5.5h-4v-4.9c0-1.2 0-2.7-1.7-2.7s-1.9 1.3-1.9 2.6v5H9.5v-11z"/></svg>',
    instagram: '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill-rule="evenodd" d="M7.5 3h9A4.5 4.5 0 0 1 21 7.5v9a4.5 4.5 0 0 1-4.5 4.5h-9A4.5 4.5 0 0 1 3 16.5v-9A4.5 4.5 0 0 1 7.5 3zm0 1.8A2.7 2.7 0 0 0 4.8 7.5v9a2.7 2.7 0 0 0 2.7 2.7h9a2.7 2.7 0 0 0 2.7-2.7v-9a2.7 2.7 0 0 0-2.7-2.7h-9zM12 7.5a4.5 4.5 0 1 1 0 9 4.5 4.5 0 0 1 0-9zm0 1.8a2.7 2.7 0 1 0 0 5.4 2.7 2.7 0 0 0 0-5.4zm5-3.1a1.1 1.1 0 1 1 0 2.2 1.1 1.1 0 0 1 0-2.2z"/></svg>'
  };
  var LABELS = { facebook: "Facebook", youtube: "YouTube", linkedin: "LinkedIn", instagram: "Instagram" };
  var socials = document.querySelectorAll("[data-social]");
  if (socials.length) {
    load("reglages").then(function (cfg) {
      cfg = cfg || {};
      socials.forEach(function (box) {
        box.textContent = "";
        Object.keys(ICONS).forEach(function (k) {
          var u = safeUrl(cfg[k]);
          if (!u) return;
          var a = h("a", { href: u, target: "_blank", rel: "noopener", "aria-label": LABELS[k] });
          a.innerHTML = ICONS[k];
          box.appendChild(a);
        });
        // Aucun lien renseigné : on masque le bloc et son titre
        if (!box.children.length) {
          box.style.display = "none";
          var prev = box.previousElementSibling;
          if (prev && /^H[34]$/.test(prev.tagName)) prev.style.display = "none";
        }
      });
    });
  }

  /* ---------- Copier (coordonnées de don) ---------- */
  document.querySelectorAll("[data-copy]").forEach(function (b) {
    b.addEventListener("click", function () {
      var txt = b.getAttribute("data-copy");
      var note = b.parentNode.querySelector(".copied");
      function ok() { if (note) { note.classList.add("show"); setTimeout(function () { note.classList.remove("show"); }, 2200); } }
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(txt).then(ok, function () {});
      else { var ta = h("textarea"); ta.value = txt; document.body.appendChild(ta); ta.select(); try { document.execCommand("copy"); ok(); } catch (e) {} ta.remove(); }
    });
  });

  /* ---------- Sujet présélectionné (?sujet=...) ---------- */
  try {
    var sj = new URLSearchParams(location.search).get("sujet");
    var sel = document.getElementById("a-subject");
    if (sj && sel) Array.prototype.forEach.call(sel.options, function (o) { if (o.getAttribute("data-key") === sj) sel.value = o.value; });
  } catch (e) {}

  /* ---------- Formulaire de contact ---------- */
  var form = document.querySelector("form.contact");
  if (form) {
    form.addEventListener("input", function (ev) { if (ev.target && ev.target.removeAttribute) ev.target.removeAttribute("aria-invalid"); });
    form.addEventListener("submit", function (ev) {
      ev.preventDefault();
      var msg = form.querySelector(".form-msg");
      var lang = document.documentElement.getAttribute("lang");
      function show(cls, fr, en) { msg.className = "form-msg " + cls; msg.textContent = lang === "en" ? en : fr; }
      var fd = new FormData(form);
      if (fd.get("_gotcha")) return; // anti-spam

      // Contrôle des champs avant envoi
      var fields = ["name", "email", "message"];
      fields.forEach(function (n) { var el = form.elements[n]; if (el) el.removeAttribute("aria-invalid"); });
      var errs = [], firstBad = null;
      function bad(n, fr, en) { errs.push(lang === "en" ? en : fr); var el = form.elements[n]; if (el) { el.setAttribute("aria-invalid", "true"); if (!firstBad) firstBad = el; } }
      var vName = String(fd.get("name") || "").trim(), vEmail = String(fd.get("email") || "").trim(), vMsg = String(fd.get("message") || "").trim();
      if (!vName) bad("name", "Veuillez indiquer votre nom.", "Please enter your name.");
      if (!vEmail) bad("email", "Veuillez indiquer votre adresse e-mail.", "Please enter your email address.");
      else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(vEmail)) bad("email", "L'adresse e-mail semble incorrecte (exemple : nom@domaine.com).", "The email address looks incorrect (example: name@domain.com).");
      if (!vMsg) bad("message", "Veuillez écrire votre message.", "Please write your message.");
      if (errs.length) {
        msg.className = "form-msg err"; msg.textContent = errs.join(" ");
        if (firstBad) firstBad.focus();
        return;
      }
      var endpoint = form.getAttribute("data-endpoint") || "";
      if (!endpoint || endpoint.indexOf("VOTRE_ID") > -1) {
        // Mode de secours : ouvre le logiciel de messagerie de la personne
        var body = (fd.get("message") || "") + "\n\n— " + (fd.get("name") || "") + (fd.get("phone") ? " (" + fd.get("phone") + ")" : "") + " <" + (fd.get("email") || "") + ">";
        window.location.href = "mailto:" + form.getAttribute("data-mailto") + "?subject=" + encodeURIComponent(fd.get("subject") || "Contact depuis le site") + "&body=" + encodeURIComponent(body);
        show("ok", "Votre messagerie va s'ouvrir pour envoyer le message.", "Your email app will open to send the message.");
        return;
      }
      var btn = form.querySelector("button[type=submit]"); btn.disabled = true;
      fetch(endpoint, { method: "POST", body: fd, headers: { Accept: "application/json" } })
        .then(function (r) {
          if (!r.ok) throw new Error(r.status);
          form.reset();
          show("ok", "Merci ! Votre message a bien été envoyé. Nous vous répondrons rapidement.", "Thank you! Your message was sent. We will reply shortly.");
        })
        .catch(function () {
          show("err", "L'envoi a échoué. Écrivez-nous directement par email ou WhatsApp.", "Sending failed. Please email us or use WhatsApp.");
        })
        .then(function () { btn.disabled = false; });
    });
  }
})();

/* ---- Don : choix du montant (accueil) et récapitulatif (page Agir) ---- */
(function () {
  var RATE_EUR = 655.957; // parité fixe FCFA / euro
  function lang() { return document.documentElement.getAttribute("lang") === "en" ? "en" : "fr"; }
  function num(n, l) {
    var s = new Intl.NumberFormat(l === "en" ? "en-US" : "fr-FR", { maximumFractionDigits: 2 }).format(n);
    return s.replace(/[\u202f\u00a0]/g, "\u00a0");
  }
  function money(n, c, l) {
    var v = num(n, l);
    if (l === "en") return c === "EUR" ? "\u20ac" + v : c === "USD" ? "$" + v : v + " FCFA";
    return v + "\u00a0" + (c === "EUR" ? "\u20ac" : c === "USD" ? "$\u00a0US" : "FCFA");
  }
  function parse(v) {
    v = String(v || "").replace(/[\s\u00a0\u202f]/g, "").replace(",", ".");
    if (!/^\d+(\.\d{1,2})?$/.test(v)) return NaN;
    return parseFloat(v);
  }

  var form = document.querySelector(".don-form");
  if (form) {
    var input = document.getElementById("don-amount"), cur = document.getElementById("don-cur"),
        eq = document.getElementById("don-eq"), err = document.getElementById("don-err"),
        chips = Array.prototype.slice.call(form.querySelectorAll(".don-chip"));
    function refresh() {
      var a = parse(input.value);
      chips.forEach(function (b) {
        b.setAttribute("aria-pressed", String(cur.value === "XOF" && a === parseFloat(b.getAttribute("data-amount"))));
      });
      eq.textContent = "";
      if (!isNaN(a) && cur.value === "EUR") {
        var f = Math.round(a * RATE_EUR);
        eq.textContent = lang() === "en"
          ? "About " + num(f, "en") + " FCFA (fixed rate: \u20ac1 = 655.957 FCFA)"
          : "Soit environ " + num(f, "fr") + "\u00a0FCFA (parit\u00e9 fixe : 1\u00a0\u20ac = 655,957\u00a0FCFA)";
      } else if (cur.value === "USD") {
        eq.textContent = lang() === "en"
          ? "For gifts in US dollars, we will guide you on the next step."
          : "Pour un don en dollars, nous vous guidons \u00e0 l'\u00e9tape suivante.";
      }
      err.hidden = true;
    }
    chips.forEach(function (b) {
      b.setAttribute("aria-pressed", "false");
      b.addEventListener("click", function () {
        cur.value = "XOF"; input.value = num(parseFloat(b.getAttribute("data-amount")), "fr"); refresh();
      });
    });
    input.addEventListener("input", refresh);
    cur.addEventListener("change", refresh);
    document.querySelectorAll(".lang button").forEach(function (b) { b.addEventListener("click", function () { setTimeout(refresh, 0); }); });
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var a = parse(input.value);
      if (isNaN(a) || a <= 0 || a > 1e9) { err.hidden = false; input.focus(); return; }
      var f = form.querySelector('input[name="freq"]:checked').value;
      window.location.href = "agir.html?a=" + encodeURIComponent(a) + "&c=" + cur.value + "&f=" + f + "#don";
    });
  }

  var rec = document.getElementById("don-recap");
  if (rec) {
    var q = new URLSearchParams(window.location.search), a = parseFloat(q.get("a")),
        c = q.get("c"), f = q.get("f");
    if (isFinite(a) && a > 0 && a <= 1e9 && ["XOF", "EUR", "USD"].indexOf(c) > -1 && ["once", "monthly"].indexOf(f) > -1) {
      var spans = { fr: rec.querySelectorAll(".fr"), en: rec.querySelectorAll(".en") };
      ["fr", "en"].forEach(function (l) {
        var fr = l === "fr", m = money(a, c, l), notes = [];
        spans[l][0].textContent = (fr ? "Votre don : " : "Your donation: ") + m + " \u00b7 " +
          (f === "monthly" ? (fr ? "chaque mois" : "every month") : (fr ? "une fois" : "once"));
        if (c === "EUR") {
          var x = num(Math.round(a * RATE_EUR), l);
          notes.push(fr ? "Soit environ " + x + "\u00a0FCFA (parit\u00e9 fixe)." : "About " + x + " FCFA (fixed rate).");
        }
        if (c === "USD") notes.push(fr
          ? "Pour un don en dollars, merci de nous contacter au +223 76 36 90 55 ou sur WhatsApp : nous vous indiquerons la meilleure fa\u00e7on de proc\u00e9der."
          : "For a gift in US dollars, please contact us on +223 76 36 90 55 or WhatsApp: we will tell you the best way to proceed.");
        if (f === "monthly") notes.push(fr
          ? "Pour un don mensuel, programmez un virement permanent aupr\u00e8s de votre banque, ou renouvelez votre envoi Orange Money chaque mois."
          : "For a monthly gift, set up a standing bank transfer, or repeat your Orange Money transfer every month.");
        notes.push(fr ? "Choisissez ci-dessous le moyen d'envoi qui vous convient." : "Choose below the way of sending that suits you.");
        spans[l][1].textContent = notes.join(" ");
      });
      rec.hidden = false;
    }
  }
})();
