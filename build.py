#!/usr/bin/env python3
"""Life with Hunter — tiny static site builder.

Reads Markdown posts written in the CMS (/admin) from content/, renders
HTML pages into dist/. No third-party packages: runs on Netlify's build
image as `python3 build.py`. Python 3.8+.
"""
import datetime
import html
import json
import os
import re
import shutil

ROOT = os.path.dirname(os.path.abspath(__file__))
CONTENT = os.path.join(ROOT, "content")
STATIC = os.path.join(ROOT, "static")
DIST = os.path.join(ROOT, "dist")

SITE_NAME = "Life with Hunter"
INSTAGRAM = "https://www.instagram.com/whatever.sassy/"
ASSET_VERSION = "13"


def esc(s):
    return html.escape(str(s if s is not None else ""), quote=True)


# --------------------------------------------------------------------------
# Front matter (the YAML subset Decap CMS writes)
# --------------------------------------------------------------------------
def _scalar(v):
    v = v.strip()
    if v == "":
        return ""
    if v[0] == "'" and v[-1] == "'" and len(v) >= 2:
        return v[1:-1].replace("''", "'")
    if v[0] == '"' and v[-1] == '"' and len(v) >= 2:
        try:
            return json.loads(v)
        except ValueError:
            return v[1:-1]
    low = v.lower()
    if low in ("true", "yes"):
        return True
    if low in ("false", "no"):
        return False
    if low in ("null", "~"):
        return None
    if re.fullmatch(r"-?\d+", v):
        return int(v)
    if re.fullmatch(r"-?\d+\.\d+", v):
        return float(v)
    return v


def parse_front_matter(text):
    if not text.startswith("---"):
        return {}, text
    parts = re.split(r"^---\s*$", text, maxsplit=2, flags=re.M)
    if len(parts) < 3:
        return {}, text
    lines = parts[1].strip("\n").split("\n")
    body = parts[2].lstrip("\n")
    data = {}
    i = 0
    while i < len(lines):
        line = lines[i]
        m = re.match(r"^([A-Za-z0-9_]+):\s?(.*)$", line)
        if not m:
            i += 1
            continue
        key, val = m.group(1), m.group(2).strip()
        if val in ("|", "|-", "|+", ">", ">-", ">+"):
            block = []
            i += 1
            while i < len(lines) and (lines[i].startswith("  ") or lines[i].strip() == ""):
                block.append(lines[i][2:] if lines[i].startswith("  ") else "")
                i += 1
            if val.startswith("|"):
                data[key] = "\n".join(block).strip("\n")
            else:
                paras = "\n".join(block).strip("\n").split("\n\n")
                data[key] = "\n\n".join(" ".join(p.split("\n")) for p in paras)
            continue
        if val == "":
            items = []
            i += 1
            while i < len(lines) and re.match(r"^\s*-\s", lines[i]):
                items.append(_scalar(re.sub(r"^\s*-\s", "", lines[i])))
                i += 1
            data[key] = items
            continue
        # continuation lines of a plain multi-line scalar
        j = i + 1
        while j < len(lines) and lines[j].startswith("  ") and not re.match(r"^\s*-\s", lines[j]):
            val += " " + lines[j].strip()
            j += 1
        data[key] = _scalar(val)
        i = j
    return data, body


# --------------------------------------------------------------------------
# Markdown (the subset the CMS editor produces)
# --------------------------------------------------------------------------
def inline(s):
    s = esc(s)
    s = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+&quot;([^&]*)&quot;)?\)",
               lambda m: '<img src="%s" alt="%s" loading="lazy">' % (m.group(2), m.group(1)), s)
    s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", r'<a href="\2">\1</a>', s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", s)
    s = re.sub(r"(?<![\w_])_(?!\s)(.+?)(?<!\s)_(?![\w_])", r"<em>\1</em>", s)
    s = s.replace("  \n", "<br>").replace("\\\n", "<br>")
    return s


def markdown(text):
    out = []
    blocks = re.split(r"\n\s*\n", text.replace("\r\n", "\n").strip())
    for b in blocks:
        b = b.strip("\n")
        if not b.strip():
            continue
        fig = re.fullmatch(r'!\[([^\]]*)\]\(([^)\s]+)(?:\s+"([^"]*)")?\)', b.strip())
        if fig:
            alt, src, title = fig.group(1), fig.group(2), fig.group(3) or fig.group(1)
            cap = '<figcaption class="label">%s</figcaption>' % esc(title) if title else ""
            out.append('<figure><img src="%s" alt="%s" loading="lazy">%s</figure>' % (esc(src), esc(alt), cap))
            continue
        h = re.match(r"^(#{1,4})\s+(.*)$", b)
        if h and "\n" not in b:
            lvl = max(2, len(h.group(1)))
            out.append("<h%d>%s</h%d>" % (lvl, inline(h.group(2)), lvl))
            continue
        lines = b.split("\n")
        if all(l.startswith(">") for l in lines):
            inner = " ".join(re.sub(r"^>\s?", "", l) for l in lines)
            out.append("<blockquote>%s</blockquote>" % inline(inner))
            continue
        if all(re.match(r"^\s*[-*]\s", l) for l in lines):
            out.append("<ul>%s</ul>" % "".join("<li>%s</li>" % inline(re.sub(r"^\s*[-*]\s", "", l)) for l in lines))
            continue
        if all(re.match(r"^\s*\d+\.\s", l) for l in lines):
            out.append("<ol>%s</ol>" % "".join("<li>%s</li>" % inline(re.sub(r"^\s*\d+\.\s", "", l)) for l in lines))
            continue
        out.append("<p>%s</p>" % inline(b))
    return "\n".join(out)


# --------------------------------------------------------------------------
# Content loading
# --------------------------------------------------------------------------
def to_date(v):
    if isinstance(v, datetime.date):
        return v
    s = str(v or "")[:10]
    try:
        return datetime.date.fromisoformat(s)
    except ValueError:
        return datetime.date(1970, 1, 1)


def fmt_date(d):
    return "%d %s %d" % (d.day, d.strftime("%b"), d.year)


def load_folder(name):
    items = []
    folder = os.path.join(CONTENT, name)
    if not os.path.isdir(folder):
        return items
    for fn in sorted(os.listdir(folder)):
        if not fn.endswith(".md"):
            continue
        with open(os.path.join(folder, fn), encoding="utf-8") as f:
            data, body = parse_front_matter(f.read())
        if data.get("draft") is True:
            continue
        data["slug"] = data.get("slug") or fn[:-3]
        data["body"] = body
        data["date_obj"] = to_date(data.get("date"))
        if name == "stories" and not data.get("read_time"):
            words = len(re.findall(r"\w+", body))
            data["read_time"] = "%d min read" % max(1, round(words / 220.0))
        items.append(data)
    items.sort(key=lambda x: x["date_obj"], reverse=True)
    return items


def load_settings():
    path = os.path.join(CONTENT, "site.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def slugify(s):
    return re.sub(r"[^a-z0-9]+", "-", str(s).lower()).strip("-")


# --------------------------------------------------------------------------
# Layout
# --------------------------------------------------------------------------
# Logo: headlamp ring + italic H with a winding-road crossbar + tail-light dot
MARK_INNER = (
    '<circle cx="32" cy="32" r="29.5" stroke="currentColor" stroke-width="3"/>'
    '<circle cx="32" cy="32" r="24.5" stroke="currentColor" stroke-width="1" stroke-dasharray="1.4 3.1"/>'
    '<path class="m-glint" d="M13.6 24.5 A19.5 19.5 0 0 1 24 13.8" stroke="#F2A93B" stroke-width="2.2" stroke-linecap="round"/>'
    '<path d="M21.2 46.5 L26.6 17.5 L32 17.5 L26.6 46.5 Z M36.8 46.5 L42.2 17.5 L47.6 17.5 L42.2 46.5 Z" fill="currentColor"/>'
    '<path d="M23.4 17.5 H34.6 M39 17.5 H50.2 M18 46.5 H29.4 M33.6 46.5 H45" stroke="currentColor" stroke-width="1.6"/>'
    '<path class="m-road" d="M13.5 37 C 21 27.5, 28.5 41, 35.5 33 S 46.5 26.5, 51 29" stroke="#F2A93B" stroke-width="4.6" stroke-linecap="round"/>'
    '<path class="m-dash" d="M14.2 36.4 C 21.2 27.6, 28.5 40.4, 35.5 32.4 S 46.5 26, 50.5 28.4" stroke="#17130F" stroke-width="0.9" stroke-dasharray="2 2.3" stroke-opacity="0.6"/>'
    '<circle class="m-tail" cx="48.5" cy="43.5" r="2.5" fill="#D9541E"/>'
)


def mark(cls="logo__mark", size=44):
    return '<svg class="%s" width="%d" height="%d" viewBox="0 0 64 64" fill="none" aria-hidden="true">%s</svg>' % (cls, size, size, MARK_INNER)


def stamp():
    return """<svg class="stamp" viewBox="0 0 200 200" aria-hidden="true">
  <defs><path id="stamp-ring" d="M100,100 m-78,0 a78,78 0 1,1 156,0 a78,78 0 1,1 -156,0"/></defs>
  <circle cx="100" cy="100" r="96" fill="#F2A93B"/>
  <g class="stamp__ring"><text><textPath href="#stamp-ring">LIFE WITH HUNTER ✺ EST. PUNE ✺ 350CC OF DELUSION ✺ </textPath></text></g>
  <circle cx="100" cy="100" r="46" fill="#F4EEE3" stroke="#17130F" stroke-width="1.5"/>
  <g transform="translate(64 64) scale(1.125)" style="color:#17130F" fill="none">%s</g>
</svg>""" % MARK_INNER


NAV = [("Stories", "/stories/"), ("Routes", "/#routes"), ("Field notes", "/#notes"), ("About me", "/about/")]
SEARCH_ICON = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/></svg>'


def layout(title, body, settings, active="", description="", image="", path="/", og_type="website", jsonld=None, body_class=""):
    base = settings.get("site_url", "").rstrip("/")
    desc = description or settings.get("description", "")
    ticker_items = settings.get("ticker", [])
    spans = "".join(
        '<span%s>%s</span>' % (' class="hl"' if i == 2 else "", esc(t)) for i, t in enumerate(ticker_items)
    )
    nav = "".join(
        '<li><a href="%s"%s>%s</a></li>' % (href, ' aria-current="page"' if label == active else "", label)
        for label, href in NAV
    )
    full_title = "%s — %s" % (title, SITE_NAME) if title != SITE_NAME else "%s — %s" % (SITE_NAME, settings.get("tagline", ""))
    img = image or "/img/og-default.jpg"
    abs_img = base + img if img.startswith("/") else img
    ld = '<script type="application/ld+json">%s</script>' % json.dumps(jsonld, ensure_ascii=False) if jsonld else ""
    return """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#D8F25C">
<title>{title}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="{url}">
<meta property="og:site_name" content="{site}">
<meta property="og:type" content="{og_type}">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{img}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{title}">
<meta name="twitter:description" content="{desc}">
<meta name="twitter:image" content="{img}">
<link rel="alternate" type="application/rss+xml" title="{site}" href="/rss.xml">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Caveat:wght@400;700&family=DM+Sans:opsz,wght@9..40,400;9..40,500;9..40,600&family=Instrument+Serif:ital@0;1&family=JetBrains+Mono:wght@500&family=Newsreader:ital,opsz,wght@0,6..72,400;1,6..72,400&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/css/styles.css?v={ver}">
{ld}
</head>
<body class="{body_class}">
<a class="skip" href="#main">Skip to content</a>
<div class="ticker" aria-label="Ticker"><div class="ticker__track">{spans}{spans_dup}</div></div>
<header class="nav">
  <div class="wrap nav__inner">
    <a class="logo" href="/" aria-label="{site} home">{mark}<b>{site}</b><small>est. Pune · 350cc</small></a>
    <ul class="nav__links" id="nav-links">{nav}</ul>
    <div class="nav__actions">
      <a class="nav__search" href="/search/" aria-label="Search stories">{search}</a>
      <button class="nav__toggle" aria-expanded="false" aria-controls="nav-links">Menu</button>
      <a class="btn" href="/#newsletter">Ride along</a>
    </div>
  </div>
</header>
<main id="main">
{body}
</main>
<footer class="footer">
  <div class="wrap">
    <div class="footer__top">
      <div class="footer__intro">
        {stamp}
        <p class="display-m" style="color:var(--paper)">Still reading? You’d make a great pillion.</p>
        <p>Stories, routes and chai reviews from the saddle of a Hunter 350.</p>
      </div>
      <div class="footer__cols">
        <ul><li class="label marigold">Read</li><li><a href="/stories/">All stories</a></li><li><a href="/search/">Search</a></li><li><a href="/#routes">Routes</a></li><li><a href="/#notes">Field notes</a></li></ul>
        <ul><li class="label marigold">Ride along</li><li><a href="/#newsletter">Sunday Sidecar</a></li><li><a href="{ig}" rel="noopener">Instagram</a></li><li><a href="/rss.xml">RSS feed</a></li></ul>
        <ul><li class="label marigold">Hello</li><li><a href="/about/">About</a></li><li><a href="/about/#work">Work with me</a></li></ul>
      </div>
    </div>
    <p class="wordmark" aria-hidden="true">{site}</p>
    <div class="footer__bottom">
      <span class="label">© {year} {site} · @whatever.sassy</span>
      <span class="label">Ride safe. Wear the helmet. Romanticise everything.</span>
    </div>
  </div>
</footer>
<button class="to-top" aria-label="Back to top">↑</button>
<script src="/js/main.js?v={ver}" defer></script>
</body>
</html>
""".format(title=esc(full_title), desc=esc(desc), site=SITE_NAME, spans=spans, spans_dup=spans.replace("<span", '<span aria-hidden="true"'),
           nav=nav, ig=INSTAGRAM, year=datetime.date.today().year, body=body, url=esc(base + path), img=esc(abs_img),
           og_type=og_type, ld=ld, mark=mark(), search=SEARCH_ICON, stamp=stamp(), ver=ASSET_VERSION, body_class=body_class)


# --------------------------------------------------------------------------
# Components
# --------------------------------------------------------------------------
def story_url(s):
    return "/stories/%s/" % s["slug"]


def meta_row(s, with_date=False):
    bits = ['<span class="label">%s</span>' % esc(s.get("category", "Story"))]
    if s.get("read_time"):
        bits.append('<span class="label">·</span><span class="label">%s</span>' % esc(s["read_time"]))
    if with_date:
        bits.append('<span class="label">·</span><span class="label">%s</span>' % fmt_date(s["date_obj"]))
    return '<div class="meta">%s</div>' % "".join(bits)


def card(s):
    tags = " ".join([slugify(s.get("category", ""))] + [slugify(t) for t in (s.get("tags") or [])])
    return """<a class="card reveal" href="{url}" data-category="{tags}">
  <div class="zoom"><img src="{img}" alt="" loading="lazy"></div>
  {meta}
  <h3>{title}</h3>
  <p>{excerpt}</p>
</a>""".format(url=story_url(s), tags=esc(tags), img=esc(s.get("image", "")),
               meta=meta_row(s), title=esc(s.get("title")), excerpt=esc(s.get("excerpt", "")))


def dots(n):
    try:
        n = int(n)
    except (TypeError, ValueError):
        n = 0
    return '<span class="dots" aria-label="%d of 3">%s</span>' % (n, "".join('<i class="%s"></i>' % ("on" if i < n else "") for i in range(3)))


def italicise(title, phrase):
    t = esc(title)
    if phrase and esc(phrase) in t:
        t = t.replace(esc(phrase), "<em>%s</em>" % esc(phrase), 1)
    return t


# --------------------------------------------------------------------------
# Pages
# --------------------------------------------------------------------------
def page_home(stories, notes, settings):
    featured = next((s for s in stories if s.get("featured")), stories[0] if stories else None)
    rest = [s for s in stories if s is not featured]
    listed, more = rest[:4], rest[4:7]
    ride = next((s for s in stories if s.get("route_name")), None)

    ride_card = ""
    if ride:
        ride_card = """<a class="ride-card" href="{url}" style="text-decoration:none">
  <span class="label rust">Latest ride · {date}</span>
  <span class="display-m">{route}</span>
  <hr>
  <div class="ride-card__stats">
    <div><b>{dist}</b><span class="label">distance</span></div>
    <div><b>{time}</b><span class="label">ride</span></div>
    <div><b>{chai}</b><span class="label">chai stops</span></div>
  </div>
</a>""".format(url=story_url(ride), date=esc(ride["date_obj"].strftime("%d %b")), route=esc(ride.get("route_name")),
               dist=esc(ride.get("distance", "–")), time=esc(ride.get("ride_time", "–")), chai=esc(str(ride.get("chai_stops", "–")).split(" ")[0]))

    stats = "".join('<div><b>%s</b><span class="label">%s</span></div>' % (esc(x.get("number")), esc(x.get("label"))) for x in settings.get("stats", []))

    feat_html = ""
    if featured:
        feat_html = """<a class="feature reveal" href="{url}">
  <span class="hot">🔥 must read</span>
  <div class="zoom"><img src="{img}" alt="" loading="lazy"></div>
  {meta}
  <h2 class="display-l">{title}</h2>
  <p>{excerpt}</p>
</a>""".format(url=story_url(featured), img=esc(featured.get("image")), meta=meta_row(featured, True),
               title=esc(featured.get("title")), excerpt=esc(featured.get("excerpt", "")))

    list_html = "".join("""<li><a href="{url}">
  <span class="num">{n:02d}</span>
  <div><span class="label">{cat}</span><h3>{title}</h3></div>
  <img src="{img}" alt="" loading="lazy">
</a></li>""".format(url=story_url(s), n=i + 2, cat=esc(s.get("category")), title=esc(s.get("title")), img=esc(s.get("image"))) for i, s in enumerate(listed))

    cats = sorted({s.get("category") for s in stories if s.get("category")})
    chips = '<a class="chip" aria-pressed="true" href="/stories/">All</a>' + "".join(
        '<a class="chip" href="/category/%s/">%s</a>' % (slugify(c), esc(c)) for c in cats)

    more_html = ""
    if more:
        more_html = """<div class="wrap" style="padding-block:72px 128px">
  <div class="chips"><span class="label">Browse by mood:</span>{chips}</div>
  <div class="cards">{cards}</div>
</div>""".format(chips=chips, cards="".join(card(s) for s in more))

    rot = ["-1.5deg", "1.2deg", "-0.8deg"]
    notes_html = "".join("""<article class="note reveal{lilac}" style="--r:{r}">
  <span class="label">{date} · {place}</span>
  <p>{text}</p>
</article>""".format(lilac=" note--lilac" if n.get("color") == "lilac" else "", r=rot[i % 3],
                     date=esc(n["date_obj"].strftime("%d %b")), place=esc(n.get("place", "")), text=esc(n.get("text") or n.get("body", "").strip()))
                         for i, n in enumerate(notes[:3]))

    routes = settings.get("routes", [])
    routes_rows = "".join("""<tr><td class="n">{n:02d}</td><td class="r">{name}</td><td>{dist}</td><td>{season}</td><td>{dots}</td></tr>""".format(
        n=i + 1, name=esc(r.get("name")), dist=esc(r.get("distance")), season=esc(r.get("season")), dots=dots(r.get("twistiness")))
        for i, r in enumerate(routes))

    quote = featured.get("pull_quote") if featured else ""
    quote_html = ""
    if quote:
        quote_html = """<section class="section section--ink">
  <div class="wrap quote-band">
    <img src="{img}" alt="" loading="lazy">
    <blockquote class="reveal">
      <span class="label marigold">From the journal</span>
      <p>“{q}”</p>
      <cite class="label" style="color:var(--sand)">— from “{t}”, {d}</cite>
    </blockquote>
  </div>
</section>""".format(img=esc(featured.get("quote_image") or "/img/pov-hairpin.jpg"), q=esc(quote), t=esc(featured.get("title", "").split(":")[0]),
                     d=esc(featured["date_obj"].strftime("%b %Y")))

    posts = [u.strip() for u in (settings.get("instagram_posts") or []) if isinstance(u, str) and "instagram.com/" in u][:6]
    if posts:
        ig = '<div class="ig-feed">%s</div><script async src="https://www.instagram.com/embed.js"></script>' % "".join(
            '<div class="ig-post"><blockquote class="instagram-media" data-instgrm-permalink="%s" data-instgrm-version="14"><a href="%s" rel="noopener">View this post on Instagram</a></blockquote></div>' % (esc(u.split("?")[0]), esc(u.split("?")[0])) for u in posts)
    else:
        ig = '<div class="ig-grid">%s</div>' % "".join('<a href="%s" rel="noopener"><img src="%s" alt="" loading="lazy"></a>' % (INSTAGRAM, esc(src)) for src in settings.get("instagram_images", []))

    body = """
<div class="wrap hero">
  <div class="hero__copy">
    <span class="vibe"><i></i>{kicker}</span>
    <h1 class="display-xxl">Romanticising life, <em class="scribble">one kilometre<svg viewBox="0 0 300 80" preserveAspectRatio="none" aria-hidden="true"><path d="M8 52 C 60 74, 210 78, 290 46 C 300 30, 250 8, 160 8 C 70 8, 10 22, 14 44"/></svg></em> at a time.</h1>
    <span class="hand">*on a delusion premium subscription</span>
    <p class="lede">{lede}</p>
    <div class="hero__ctas">
      <a class="btn" href="{feat_url}">Read the latest story</a>
      <a class="link" href="/about/">Meet the rider →</a>
    </div>
  </div>
  <div class="hero__visual">
    <img src="/img/hero-ghats.jpg" alt="A rider beside a black motorcycle on a ghat road at golden hour" fetchpriority="high">
    {ride_card}
    <div class="sticker" aria-hidden="true">350cc of pure delusion</div>
    <span class="emoji e1" aria-hidden="true">🏍️</span><span class="emoji e2" aria-hidden="true">☕</span><span class="emoji e3" aria-hidden="true">✨</span><span class="emoji e4" aria-hidden="true">🫶</span>
    <span class="tag-sticker" aria-hidden="true">main character<br>energy</span>
  </div>
</div>

<div class="wrap"><div class="stats">{stats}</div></div>

<div class="tape" aria-hidden="true">
  <div class="tape__band tape__band--lime"><div class="tape__track"><span>no thoughts just ghats ✺ chai &gt; everything ✺ helmet hair don’t care ✺ main character energy ✺ </span><span>no thoughts just ghats ✺ chai &gt; everything ✺ helmet hair don’t care ✺ main character energy ✺ </span></div></div>
  <div class="tape__band tape__band--pink"><div class="tape__track tape__track--rev"><span>✿ delusion premium subscription ✿ girls who ride ✿ 350cc of vibes ✿ fog is a mood ✿ </span><span>✿ delusion premium subscription ✿ girls who ride ✿ 350cc of vibes ✿ fog is a mood ✿ </span></div></div>
</div>

<section class="wrap" id="stories" style="padding-top:128px">
  <div class="section-head">
    <div><span class="pill pill--pink">01 · Stories ✍️</span><h2 class="display-xl">Latest from the <em>saddle</em></h2></div>
    <a class="link" href="/stories/">All stories →</a>
  </div>
  <div class="feature-row">
    {feat}
    <ol class="story-list">{list}</ol>
  </div>
</section>
{more}

<section class="section section--deep" id="notes">
  <div class="wrap">
    <div class="section-head"><div class="head-note">
      <div style="display:flex;flex-direction:column;gap:12px"><span class="pill pill--lime">02 · Field notes 📝</span><h2 class="display-xl">Small thoughts, big <em>helmet hair</em></h2></div>
      <span class="hand">(the stuff too short for a story)</span>
    </div></div>
    <div class="notes">{notes}</div>
  </div>
</section>

<section class="section" id="routes">
  <div class="wrap routes">
    <div class="routes__copy">
      <div style="display:flex;flex-direction:column;gap:12px">
        <span class="pill pill--blue">03 · Routes 🗺️</span>
        <h2 class="display-xl">Ride the <em>map</em></h2>
        <p class="muted" style="max-width:32em">Tried, tested and slightly romanticised weekend routes out of Pune. Distances one way, chai stops not included.</p>
      </div>
      <table class="route-table">
        <thead><tr><th class="label">#</th><th class="label">Route</th><th class="label">Distance</th><th class="label">Best season</th><th class="label">Twistiness</th></tr></thead>
        <tbody>{routes}</tbody>
      </table>
    </div>
    <figure class="reveal">
      <img src="/img/konkan-coast.jpg" alt="A rider on a coastal road above the sea" loading="lazy">
      <figcaption><span class="label" style="color:var(--ink)">The Konkan descent</span><span class="hand">wish you were here</span></figcaption>
    </figure>
  </div>
</section>

{quote}

<section class="newsletter" id="newsletter">
  <div class="wrap newsletter__inner">
    <div class="newsletter__copy">
      <span class="label">The Sunday Sidecar</span>
      <h2>Letters from the saddle, <em>every Sunday.</em></h2>
      <p>One story, one route, one chai recommendation. No spam — just road dust.</p>
    </div>
    <form name="sidecar" method="POST" action="/thanks/" data-netlify="true" netlify-honeypot="bot-field">
      <input type="hidden" name="form-name" value="sidecar">
      <p class="hp"><label>Don’t fill this in: <input name="bot-field"></label></p>
      <div class="field">
        <label for="email" class="hp">Email</label>
        <input id="email" type="email" name="email" placeholder="your@email.com" required>
        <button class="btn" type="submit">Hop on</button>
      </div>
      <span class="hand">↳ join the pillion club. unsubscribe anytime, no hard feelings.</span>
    </form>
  </div>
</section>

<section class="wrap" id="instagram" style="padding-block:112px">
  <div class="section-head" style="margin-bottom:32px">
    <div><span class="pill pill--pink">Fresh from the gram 📸</span><h2 class="display-l">{site}, <em>in squares</em></h2></div>
    <a class="btn" href="{igurl}" rel="noopener">Follow @whatever.sassy</a>
  </div>
  {ig}
</section>
""".format(kicker=esc(settings.get("hero_kicker", "")), lede=esc(settings.get("hero_lede", "")),
           feat_url=story_url(featured) if featured else "/stories/", ride_card=ride_card, stats=stats,
           feat=feat_html, list=list_html, more=more_html, notes=notes_html, routes=routes_rows,
           quote=quote_html, site=SITE_NAME, igurl=INSTAGRAM, ig=ig)
    return layout(SITE_NAME, body, settings)


def page_stories(stories, settings):
    cats = sorted({s.get("category") for s in stories if s.get("category")})
    chips = '<button class="chip" aria-pressed="true" data-filter="all">All</button>' + "".join(
        '<button class="chip" aria-pressed="false" data-filter="%s">%s</button>' % (slugify(c), esc(c)) for c in cats)
    body = """
<section class="wrap" style="padding-block:88px 128px">
  <div class="section-head">
    <div><span class="label rust">The archive</span><h1 class="display-xl">Every story, <em>every kilometre</em></h1></div>
    <span class="label">{n} stories and counting</span>
  </div>
  <div class="chips" data-chips><span class="label">Browse by mood:</span>{chips}</div>
  <div class="cards" data-cards>{cards}</div>
</section>""".format(n=len(stories), chips=chips, cards="".join(card(s) for s in stories))
    return layout("Stories", body, settings, active="Stories", description="All stories from Life with Hunter.", path="/stories/")


def share_bar(s, settings):
    from urllib.parse import quote
    url = settings.get("site_url", "").rstrip("/") + story_url(s)
    t = s.get("title", "")
    links = [
        ("WhatsApp", "https://wa.me/?text=%s" % quote(t + " " + url)),
        ("X", "https://twitter.com/intent/tweet?text=%s&url=%s" % (quote(t), quote(url))),
        ("Facebook", "https://www.facebook.com/sharer/sharer.php?u=%s" % quote(url)),
        ("Email", "mailto:?subject=%s&body=%s" % (quote(t), quote(url))),
    ]
    a = "".join('<a class="chip" href="%s" target="_blank" rel="noopener">%s</a>' % (esc(h), n) for n, h in links)
    return '<div class="share" data-share data-url="%s" data-title="%s"><span class="label">Share this ride</span>%s<button class="chip" data-copy>Copy link</button><button class="chip" data-native hidden>Share…</button></div>' % (esc(url), esc(t), a)


def page_story(s, stories, settings):
    log = ""
    if s.get("route_name"):
        rows = [("Distance", s.get("distance")), ("Ride time", s.get("ride_time")), ("Road", s.get("road")),
                ("Fuel stop", s.get("fuel_stop")), ("Chai stops", s.get("chai_stops")), ("Best season", s.get("best_season"))]
        dl = "".join("<div><dt>%s</dt><dd>%s</dd></div>" % (k, esc(v)) for k, v in rows if v not in (None, ""))
        if s.get("twistiness"):
            dl += "<div><dt>Twistiness</dt><dd>%s</dd></div>" % dots(s.get("twistiness"))
        gpx = '<a class="btn" href="%s" download>Download GPX</a>' % esc(s["gpx"]) if s.get("gpx") else ""
        log = '<aside class="ride-log"><span class="label rust">Ride log</span><h2>%s</h2><dl>%s</dl>%s</aside>' % (esc(s["route_name"]), dl, gpx)
    else:
        log = "<div></div>"

    notes = s.get("margin_notes") or []
    margin = '<aside class="margin" aria-label="Margin notes">%s</aside>' % "".join('<p class="hand">%s</p>' % esc(n) for n in notes) if notes else "<div></div>"

    related = [x for x in stories if x is not s and x.get("category") == s.get("category")]
    related += [x for x in stories if x is not s and x not in related]
    related = related[:3]

    idx = stories.index(s)
    newer = stories[idx - 1] if idx > 0 else None
    older = stories[idx + 1] if idx + 1 < len(stories) else None
    pn = '<nav class="prev-next" aria-label="More stories">'
    pn += ('<a class="pn pn--prev" href="%s"><span class="label">← Older ride</span><b>%s</b></a>' % (story_url(older), esc(older["title"]))) if older else "<span></span>"
    pn += ('<a class="pn pn--next" href="%s"><span class="label">Newer ride →</span><b>%s</b></a>' % (story_url(newer), esc(newer["title"]))) if newer else "<span></span>"
    pn += "</nav>"

    tags = s.get("tags") or []
    tag_html = "".join('<a class="chip" href="/tags/%s/">#%s</a>' % (slugify(t), esc(t)) for t in tags)

    hero_cap = ""
    if s.get("image_caption") or s.get("image_note"):
        hero_cap = '<figcaption><span class="label">%s</span><span class="hand">%s</span></figcaption>' % (esc(s.get("image_caption", "")), esc(s.get("image_note", "")))

    base = settings.get("site_url", "").rstrip("/")
    jsonld = {
        "@context": "https://schema.org", "@type": "BlogPosting",
        "headline": s.get("title"), "description": s.get("excerpt", ""),
        "image": base + s.get("image", ""), "datePublished": s["date_obj"].isoformat(),
        "author": {"@type": "Person", "name": "The girl on the Hunter", "alternateName": "whatever.sassy", "url": INSTAGRAM},
        "publisher": {"@type": "Organization", "name": SITE_NAME},
        "mainEntityOfPage": base + story_url(s),
    }

    body = """
<div class="progress" aria-hidden="true"><span></span></div>
<article>
  <header class="wrap article-head">
    <a class="label rust" href="/category/{catslug}/" style="text-decoration:none">Stories / {cat}</a>
    <h1 class="display-xxl">{title}</h1>
    {deck}
    <div class="byline"><img src="/img/portrait.jpg" alt=""><div><b>by whatever.sassy</b><span class="label">{date} · {rt}</span></div></div>
  </header>
  <figure class="wrap article-hero" style="margin-block:0">
    <img src="{img}" alt="{alt}">
    {cap}
  </figure>
  <div class="wrap article-body">
    {log}
    <div class="prose">{content}</div>
    {margin}
  </div>
  <div class="wrap after">
    {share}
    <div class="chips" style="margin:0">{tags}</div>
    <div class="author">
      <img src="/img/portrait.jpg" alt="">
      <div><span class="label rust">Written by</span><h3>The girl on the Hunter</h3><p class="muted">Anonymous by choice, rider and writer by weekend. Collects ghats, chai stops and unsolicited advice from petrol pump uncles.</p></div>
      <a class="btn" href="{ig}" rel="noopener">Follow</a>
    </div>
    {pn}
    <section class="reply" id="reply">
      <span class="label rust">Leave a note for the writer</span>
      <h2 class="display-m">Ridden this road? Got a chai tip? Tell me.</h2>
      <form name="story-notes" method="POST" action="/thanks/note/" data-netlify="true" netlify-honeypot="bot-field">
        <input type="hidden" name="form-name" value="story-notes">
        <input type="hidden" name="story" value="{slug}">
        <p class="hp"><label>Don’t fill this in: <input name="bot-field"></label></p>
        <div class="reply__row">
          <label><span class="label">Your name</span><input name="name" required maxlength="80"></label>
          <label><span class="label">Email (never shown)</span><input type="email" name="email" maxlength="120"></label>
        </div>
        <label><span class="label">Your note</span><textarea name="message" rows="4" required maxlength="2000"></textarea></label>
        <button class="btn" type="submit">Send note</button>
      </form>
    </section>
  </div>
</article>
<section class="section section--deep">
  <div class="wrap">
    <h2 class="display-xl" style="margin-bottom:40px">Keep <em>riding</em></h2>
    <div class="cards">{related}</div>
  </div>
</section>""".format(catslug=slugify(s.get("category", "")), cat=esc(s.get("category", "")),
                     title=italicise(s.get("title"), s.get("title_italic")),
                     deck='<p class="deck">%s</p>' % esc(s["deck"]) if s.get("deck") else "",
                     date=fmt_date(s["date_obj"]), rt=esc(s.get("read_time", "")),
                     img=esc(s.get("image")), alt=esc(s.get("image_alt", "")), cap=hero_cap, log=log,
                     content=markdown(s.get("body", "")), margin=margin, tags=tag_html, ig=INSTAGRAM,
                     related="".join(card(x) for x in related), share=share_bar(s, settings), pn=pn, slug=esc(s["slug"]))
    return layout(s.get("title", "Story"), body, settings, active="Stories", description=s.get("excerpt", ""),
                  image=s.get("image", ""), path=story_url(s), og_type="article", jsonld=jsonld, body_class="is-story")


def page_listing(kicker, heading, intro, items, settings, path, title):
    body = """
<section class="wrap" style="padding-block:88px 128px">
  <div class="section-head">
    <div><a class="label rust" href="/stories/" style="text-decoration:none">{kicker}</a><h1 class="display-xl">{heading}</h1>{intro}</div>
    <span class="label">{n} {word}</span>
  </div>
  <div class="cards">{cards}</div>
</section>""".format(kicker=esc(kicker), heading=heading, intro='<p class="muted">%s</p>' % esc(intro) if intro else "",
                     n=len(items), word="story" if len(items) == 1 else "stories", cards="".join(card(s) for s in items))
    return layout(title, body, settings, active="Stories", path=path)


def page_search(settings):
    body = """
<section class="wrap search" style="padding-block:88px 128px">
  <span class="label rust">Search the journal</span>
  <h1 class="display-xl">Looking for a <em>road?</em></h1>
  <label class="search__field"><span class="hp">Search</span>
    <input type="search" id="q" placeholder="Try “fog”, “chai”, “Konkan”…" autocomplete="off" autofocus>
  </label>
  <p class="label" id="search-status" aria-live="polite"></p>
  <div class="cards" id="results"></div>
</section>"""
    return layout("Search", body, settings, path="/search/", body_class="is-search")


def search_index(stories):
    def plain(md):
        t = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", md)
        t = re.sub(r"[#>*_\[\]()`-]", " ", t)
        return re.sub(r"\s+", " ", t).strip()
    return json.dumps([{
        "title": s.get("title"), "url": story_url(s), "excerpt": s.get("excerpt", ""), "image": s.get("image", ""),
        "category": s.get("category", ""), "tags": s.get("tags") or [], "read_time": s.get("read_time", ""),
        "date": fmt_date(s["date_obj"]), "text": plain(s.get("body", ""))[:4000],
    } for s in stories], ensure_ascii=False)


def sitemap(urls, settings):
    base = settings.get("site_url", "").rstrip("/")
    items = "".join("<url><loc>%s</loc>%s</url>" % (esc(base + u), ("<lastmod>%s</lastmod>" % d) if d else "") for u, d in urls)
    return '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">%s</urlset>' % items


def page_about(settings):
    about = settings.get("about", {})
    paras = "".join("<p>%s</p>" % esc(p) for p in about.get("story", []))
    beliefs = "".join("<li><b>%s</b><span>%s</span></li>" % (esc(b.get("belief")), esc(b.get("detail"))) for b in about.get("beliefs", []))
    spec = "".join("<div><dt>%s</dt><dd>%s</dd></div>" % (esc(x.get("label")), esc(x.get("value"))) for x in about.get("bike", []))
    facts = "".join("<div><dt>%s</dt><dd>%s</dd></div>" % (esc(x.get("label")), esc(x.get("value"))) for x in about.get("quick_facts", []))
    hobbies = "".join('<div class="hobby"><b>%02d</b><h3>%s</h3><p>%s</p></div>' % (i + 1, esc(h.get("title")), esc(h.get("text"))) for i, h in enumerate(about.get("hobbies", [])))
    day = "".join('<li><span class="day__time">%s</span><span>%s</span></li>' % (esc(x.get("time")), esc(x.get("text"))) for x in about.get("day", []))
    timeline = "".join('<li class="tl"><span class="tl__when">%s</span><div><h3>%s</h3><span class="label">%s</span><p>%s</p></div></li>' % (esc(x.get("when")), esc(x.get("title")), esc(x.get("place")), esc(x.get("note"))) for x in about.get("timeline", []))
    if timeline:
        timeline = '  <div class="timeline-wrap">\n    <h3 class="display-m">The CV, <em>but make it fun</em></h3>\n    <ol class="timeline">%s</ol>\n  </div>\n' % timeline
    skills = "".join('<span class="skill">%s</span>' % esc(x) for x in about.get("skills", []))
    favs = "".join('<div class="fav"><span class="label">%s</span><b>%s</b></div>' % (esc(x.get("label")), esc(x.get("value"))) for x in about.get("favourites", []))
    offers = "".join('<div class="offer"><b>%02d</b><h3>%s</h3><p>%s</p></div>' % (i + 1, esc(o.get("title")), esc(o.get("text"))) for i, o in enumerate(about.get("offers", [])))
    email = about.get("email", "")
    contact = '<a class="btn" href="mailto:%s">Say hello</a>' % esc(email) if email else '<a class="btn" href="%s" rel="noopener">Say hello</a>' % INSTAGRAM
    body = """
<div class="wrap about-hero">
  <div class="hero__copy">
    <span class="label rust">About · the rider, the writer, the delusion</span>
    <h1 class="display-xxl">Hi. I’m the girl on <em>the Hunter.</em></h1>
    <span class="hand">(Hunter is the motorcycle. I’m the dramatic one.)</span>
    <p class="lede">{intro}</p>
  </div>
  <div class="portrait">
    <img src="/img/portrait.jpg" alt="The rider leaning on her motorcycle, helmet under her arm">
    <div class="badge"><span class="label">Name: classified</span><span class="label">Female rider · Hunter 350</span></div>
  </div>
</div>
<section class="wrap">
  <div class="split" style="padding-block:112px">
    <div style="display:flex;flex-direction:column;gap:12px"><span class="label rust">01 — The short version</span><h2 class="display-l">How a commute turned into a <em>love story</em></h2></div>
    <div class="prose">{paras}</div>
  </div>
</section>
<section class="wrap" id="me">
  <div class="split" style="padding-block:112px">
    <div style="display:flex;flex-direction:column;gap:12px"><span class="label rust">02 — Quick facts</span><h2 class="display-l">The <em>need-to-know</em></h2><aside class="facts-card"><dl class="facts">{facts}</dl></aside></div>
    <div style="display:flex;flex-direction:column;gap:28px">
      <span class="label rust">03 — The mystery</span>
      <h2 class="display-l">No name, <em>just the road</em></h2>
      <div class="prose"><p>{job}</p></div>
      <div class="skills">{skills}</div>
    </div>
  </div>
{timeline}</section>
<section class="section section--deep">
  <div class="wrap">
    <div style="display:flex;flex-direction:column;gap:12px;margin-bottom:48px"><span class="label rust">04 — Off the bike</span><h2 class="display-xl">Things I do when I’m <em>not riding</em></h2></div>
    <div class="hobbies">{hobbies}</div>
  </div>
</section>
<section class="section">
  <div class="wrap day-wrap">
    <div style="display:flex;flex-direction:column;gap:12px"><span class="label rust">05 — A day in my life</span><h2 class="display-xl">Weekdays, <em>roughly</em></h2><p class="hand">(weekends are a different story)</p></div>
    <ol class="day">{day}</ol>
  </div>
</section>
<section class="section section--deep">
  <div class="wrap">
    <div style="display:flex;flex-direction:column;gap:12px;margin-bottom:48px"><span class="label rust">06 — The manifesto</span><h2 class="display-xl">Things I believe, <em>on and off the bike</em></h2></div>
    <ol class="beliefs">{beliefs}</ol>
  </div>
</section>
<section class="section section--ink">
  <div class="wrap meet">
    <img src="/img/hero-ghats.jpg" alt="The motorcycle on a ghat road at sunset" loading="lazy">
    <div class="meet__copy">
      <span class="label marigold">07 — Meet Hunter</span>
      <h2 class="display-xl">The <em>other half</em> of this blog</h2>
      <dl class="spec">{spec}</dl>
    </div>
  </div>
</section>
<section class="section">
  <div class="wrap">
    <div style="display:flex;flex-direction:column;gap:12px;margin-bottom:48px"><span class="label rust">08 — Favourite things</span><h2 class="display-xl">A few of my <em>favourite things</em></h2></div>
    <div class="favs">{favs}</div>
  </div>
</section>
<section class="section section--deep" id="work">
  <div class="wrap">
    <div class="section-head">
      <div><span class="label rust">09 — Work with me</span><h2 class="display-xl">Brands, tourism boards &amp; <em>fellow riders</em></h2></div>
      {contact}
    </div>
    <div class="offers">{offers}</div>
    <p class="label">PR &amp; collabs: {email_txt}or slide into the DMs <a href="{ig}" rel="noopener">@whatever.sassy</a></p>
  </div>
</section>""".format(intro=esc(about.get("intro", "")), paras=paras, beliefs=beliefs, spec=spec, offers=offers, contact=contact,
                     email_txt=(esc(email) + " · ") if email else "", ig=INSTAGRAM,
                     facts=facts, job=esc(about.get("job", "")), hobbies=hobbies, day=day, favs=favs, timeline=timeline, skills=skills)
    return layout("About", body, settings, active="About me", description=about.get("intro", ""), image="/img/portrait.jpg", path="/about/")


def page_simple(title, kicker, heading, text, settings):
    body = """<div class="wrap simple"><span class="label rust">{k}</span><h1 class="display-xl">{h}</h1><p class="lede">{t}</p><a class="btn" href="/">Back to the road</a></div>""".format(
        k=esc(kicker), h=heading, t=esc(text))
    return layout(title, body, settings)


def rss(stories, settings):
    base = settings.get("site_url", "").rstrip("/")
    items = "".join("""<item><title>{t}</title><link>{u}</link><guid>{u}</guid><pubDate>{d}</pubDate><description>{e}</description></item>""".format(
        t=esc(s.get("title")), u=esc(base + story_url(s)), d=s["date_obj"].strftime("%a, %d %b %Y 07:00:00 +0530"), e=esc(s.get("excerpt", "")))
        for s in stories[:20])
    return """<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>{n}</title><link>{b}</link><description>{d}</description>{i}</channel></rss>""".format(
        n=SITE_NAME, b=esc(base or "/"), d=esc(settings.get("description", "")), i=items)


# --------------------------------------------------------------------------
def write(path, text):
    full = os.path.join(DIST, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(text)


def main():
    if os.path.isdir(DIST):
        shutil.rmtree(DIST)
    shutil.copytree(STATIC, DIST)
    settings = load_settings()
    stories = load_folder("stories")
    notes = load_folder("notes")

    write("index.html", page_home(stories, notes, settings))
    write("stories/index.html", page_stories(stories, settings))
    for s in stories:
        write("stories/%s/index.html" % s["slug"], page_story(s, stories, settings))
    write("about/index.html", page_about(settings))
    write("search/index.html", page_search(settings))
    write("search.json", search_index(stories))
    urls = [("/", None), ("/stories/", None), ("/about/", None)] + [(story_url(x), x["date_obj"].isoformat()) for x in stories]
    cats = {}
    tags = {}
    for x in stories:
        if x.get("category"):
            cats.setdefault(x["category"], []).append(x)
        for t in x.get("tags") or []:
            tags.setdefault(t, []).append(x)
    for c, items in cats.items():
        path = "/category/%s/" % slugify(c)
        write(path[1:] + "index.html", page_listing("Stories / category", "%s" % esc(c), "", items, settings, path, c))
        urls.append((path, None))
    for t, items in tags.items():
        path = "/tags/%s/" % slugify(t)
        write(path[1:] + "index.html", page_listing("Stories / tag", "#%s" % esc(t), "", items, settings, path, "#" + t))
        urls.append((path, None))
    write("thanks/index.html", page_simple("Thanks", "You’re on the pillion list", "See you <em>on Sunday.</em>",
                                           "The first Sunday Sidecar will land in your inbox soon. Pack snacks.", settings))
    write("thanks/note/index.html", page_simple("Thanks", "Note received", "Thank you, <em>fellow rider.</em>",
                                                "Your note just landed in my inbox. I read every single one — usually with chai.", settings))
    write("404.html", page_simple("Lost", "Error 404 · wrong turn", "This road <em>doesn’t exist.</em>",
                                  "Even Google Maps gets it wrong sometimes. Let’s get you back on the highway.", settings))
    write("rss.xml", rss(stories, settings))
    write("sitemap.xml", sitemap(urls, settings))
    write("robots.txt", "User-agent: *\nAllow: /\nDisallow: /admin/\nSitemap: %s/sitemap.xml\n" % settings.get("site_url", "").rstrip("/"))
    print("Built %d stories, %d notes into dist/" % (len(stories), len(notes)))


if __name__ == "__main__":
    main()
