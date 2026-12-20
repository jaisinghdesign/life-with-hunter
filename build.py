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
NAV = [("Stories", "/stories/"), ("Routes", "/#routes"), ("Field notes", "/#notes"), ("About", "/about/")]


def layout(title, body, settings, active="", description=""):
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
    return """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{desc}">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}">
<link rel="alternate" type="application/rss+xml" title="{site}" href="/rss.xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Caveat:wght@400;700&family=DM+Sans:opsz,wght@9..40,400;9..40,500;9..40,600&family=Instrument+Serif:ital@0;1&family=JetBrains+Mono:wght@500&family=Newsreader:ital,opsz,wght@0,6..72,400;1,6..72,400&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/css/styles.css?v=2">
<link rel="icon" href="data:image/svg+xml,<svg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 100 100%22><circle cx=%2250%22 cy=%2250%22 r=%2250%22 fill=%22%23F2A93B%22/><text x=%2250%22 y=%2270%22 font-size=%2260%22 text-anchor=%22middle%22 font-family=%22Georgia%22 font-style=%22italic%22 fill=%22%2317130F%22>H</text></svg>">
</head>
<body>
<div class="ticker" aria-label="Ticker"><div class="ticker__track">{spans}{spans_dup}</div></div>
<header class="nav">
  <div class="wrap nav__inner">
    <a class="logo" href="/"><b>{site}</b><small>est. Pune · 350cc</small></a>
    <button class="nav__toggle" aria-expanded="false" aria-controls="nav-links">Menu</button>
    <ul class="nav__links" id="nav-links">{nav}</ul>
    <a class="btn" href="/#newsletter">Ride along</a>
  </div>
</header>
<main>
{body}
</main>
<footer class="footer">
  <div class="wrap">
    <div class="footer__top">
      <div>
        <p class="display-m" style="color:var(--paper)">Still reading? You’d make a great pillion.</p>
        <p>Stories, routes and chai reviews from the saddle of a Hunter 350.</p>
      </div>
      <div class="footer__cols">
        <ul><li class="label marigold">Read</li><li><a href="/stories/">Stories</a></li><li><a href="/#routes">Routes</a></li><li><a href="/#notes">Field notes</a></li></ul>
        <ul><li class="label marigold">Ride along</li><li><a href="/#newsletter">Sunday Sidecar</a></li><li><a href="{ig}" rel="noopener">Instagram</a></li><li><a href="/rss.xml">RSS</a></li></ul>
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
<script src="/js/main.js" defer></script>
</body>
</html>
""".format(title=esc(full_title), desc=esc(desc), site=SITE_NAME, spans=spans, spans_dup=spans.replace("<span", '<span aria-hidden="true"'),
           nav=nav, ig=INSTAGRAM, year=datetime.date.today().year, body=body)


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
        '<a class="chip" href="/stories/?c=%s">%s</a>' % (slugify(c), esc(c)) for c in cats)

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

    ig = "".join('<a href="%s" rel="noopener"><img src="%s" alt="" loading="lazy"></a>' % (INSTAGRAM, esc(src)) for src in settings.get("instagram_images", []))

    body = """
<div class="wrap hero">
  <div class="hero__copy">
    <span class="label rust">{kicker}</span>
    <h1 class="display-xxl">Romanticising life, <em>one kilometre</em> at a time.</h1>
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
  </div>
</div>

<div class="wrap"><div class="stats">{stats}</div></div>

<section class="wrap" id="stories" style="padding-top:128px">
  <div class="section-head">
    <div><span class="label rust">01 — Stories</span><h2 class="display-xl">Latest from the <em>saddle</em></h2></div>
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
      <div style="display:flex;flex-direction:column;gap:12px"><span class="label rust">02 — Field notes</span><h2 class="display-xl">Small thoughts, big <em>helmet hair</em></h2></div>
      <span class="hand">(the stuff too short for a story)</span>
    </div></div>
    <div class="notes">{notes}</div>
  </div>
</section>

<section class="section" id="routes">
  <div class="wrap routes">
    <div class="routes__copy">
      <div style="display:flex;flex-direction:column;gap:12px">
        <span class="label rust">03 — Routes</span>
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

<section class="wrap" style="padding-block:112px">
  <div class="section-head" style="margin-bottom:32px">
    <h2 class="display-l">{site}, <em>in squares</em></h2>
    <a class="link" href="{igurl}" rel="noopener">@whatever.sassy →</a>
  </div>
  <div class="ig-grid">{ig}</div>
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
    return layout("Stories", body, settings, active="Stories", description="All stories from Life with Hunter.")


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

    tags = s.get("tags") or []
    tag_html = "".join('<a class="chip" href="/stories/?c=%s">%s</a>' % (slugify(t), esc(t)) for t in tags)

    hero_cap = ""
    if s.get("image_caption") or s.get("image_note"):
        hero_cap = '<figcaption><span class="label">%s</span><span class="hand">%s</span></figcaption>' % (esc(s.get("image_caption", "")), esc(s.get("image_note", "")))

    body = """
<article>
  <header class="wrap article-head">
    <a class="label rust" href="/stories/?c={catslug}" style="text-decoration:none">Stories / {cat}</a>
    <h1 class="display-xxl">{title}</h1>
    {deck}
    <div class="byline"><img src="/img/portrait.jpg" alt=""><div><b>by whatever.sassy</b><span class="label">{date}{rt}</span></div></div>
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
    <div class="chips" style="margin:0">{tags}</div>
    <div class="author">
      <img src="/img/portrait.jpg" alt="">
      <div><span class="label rust">Written by</span><h3>the girl on the Hunter</h3><p class="muted">Pune-based rider and writer. Collects ghats, chai stops and unsolicited advice from petrol pump uncles.</p></div>
      <a class="btn" href="{ig}" rel="noopener">Follow</a>
    </div>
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
                     date=fmt_date(s["date_obj"]), rt=" · %s" % esc(s["read_time"]) if s.get("read_time") else "",
                     img=esc(s.get("image")), alt=esc(s.get("image_alt", "")), cap=hero_cap, log=log,
                     content=markdown(s.get("body", "")), margin=margin, tags=tag_html, ig=INSTAGRAM,
                     related="".join(card(x) for x in related))
    return layout(s.get("title", "Story"), body, settings, active="Stories", description=s.get("excerpt", ""))


def page_about(settings):
    about = settings.get("about", {})
    paras = "".join("<p>%s</p>" % esc(p) for p in about.get("story", []))
    beliefs = "".join("<li><b>%s</b><span>%s</span></li>" % (esc(b.get("belief")), esc(b.get("detail"))) for b in about.get("beliefs", []))
    spec = "".join("<div><dt>%s</dt><dd>%s</dd></div>" % (esc(x.get("label")), esc(x.get("value"))) for x in about.get("bike", []))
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
    <div class="badge"><span class="label">Pune, India</span><span class="label">Female rider · Hunter 350</span></div>
  </div>
</div>
<section class="wrap">
  <div class="split" style="padding-block:112px">
    <div style="display:flex;flex-direction:column;gap:12px"><span class="label rust">01 — The short version</span><h2 class="display-l">How a commute turned into a <em>love story</em></h2></div>
    <div class="prose">{paras}</div>
  </div>
</section>
<section class="section section--deep">
  <div class="wrap">
    <div style="display:flex;flex-direction:column;gap:12px;margin-bottom:48px"><span class="label rust">02 — The manifesto</span><h2 class="display-xl">Things I believe, <em>on and off the bike</em></h2></div>
    <ol class="beliefs">{beliefs}</ol>
  </div>
</section>
<section class="section section--ink">
  <div class="wrap meet">
    <img src="/img/hero-ghats.jpg" alt="The motorcycle on a ghat road at sunset" loading="lazy">
    <div class="meet__copy">
      <span class="label marigold">03 — Meet Hunter</span>
      <h2 class="display-xl">The <em>other half</em> of this blog</h2>
      <dl class="spec">{spec}</dl>
    </div>
  </div>
</section>
<section class="section" id="work">
  <div class="wrap">
    <div class="section-head">
      <div><span class="label rust">04 — Work with me</span><h2 class="display-xl">Brands, tourism boards &amp; <em>fellow riders</em></h2></div>
      {contact}
    </div>
    <div class="offers">{offers}</div>
    <p class="label">PR &amp; collabs: {email_txt}or slide into the DMs <a href="{ig}" rel="noopener">@whatever.sassy</a></p>
  </div>
</section>""".format(intro=esc(about.get("intro", "")), paras=paras, beliefs=beliefs, spec=spec, offers=offers, contact=contact,
                     email_txt=(esc(email) + " · ") if email else "", ig=INSTAGRAM)
    return layout("About", body, settings, active="About", description=about.get("intro", ""))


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
    write("thanks/index.html", page_simple("Thanks", "You’re on the pillion list", "See you <em>on Sunday.</em>",
                                           "The first Sunday Sidecar will land in your inbox soon. Pack snacks.", settings))
    write("404.html", page_simple("Lost", "Error 404 · wrong turn", "This road <em>doesn’t exist.</em>",
                                  "Even Google Maps gets it wrong sometimes. Let’s get you back on the highway.", settings))
    write("rss.xml", rss(stories, settings))
    print("Built %d stories, %d notes into dist/" % (len(stories), len(notes)))


if __name__ == "__main__":
    main()
