"""Put the newest public Instagram posts in content/site.json (home page feed).

Reads Instagram's public profile embed, so no login or key is needed.
If Instagram gives nothing usable, site.json is left alone and the run fails
visibly instead of emptying the feed.
"""
import json
import pathlib
import re
import sys
import urllib.request

USER = "whatever.sassy"
LIMIT = 6
SITE = pathlib.Path(__file__).resolve().parent / "content" / "site.json"


def parse(html):
    """Return [(timestamp, url)] for the account's own posts, newest first."""
    for m in re.finditer(r'"contextJSON":("(?:[^"\\]|\\.)*")', html):
        ctx = json.loads(json.loads(m.group(1))).get("context", {})
        posts = {}
        for item in ctx.get("graphql_media") or []:
            media = item.get("shortcode_media") or {}
            code, ts = media.get("shortcode"), media.get("taken_at_timestamp")
            owner = (media.get("owner") or {}).get("username")
            if owner == USER and ts and re.fullmatch(r"[A-Za-z0-9_-]{5,20}", code or ""):
                kind = "reel" if media.get("__typename") == "GraphVideo" else "p"
                posts[code] = (ts, "https://www.instagram.com/%s/%s/" % (kind, code))
        if posts:
            return sorted(posts.values(), reverse=True)
    return []


def main():
    req = urllib.request.Request("https://www.instagram.com/%s/embed/" % USER, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        latest = [url for _, url in parse(r.read().decode("utf-8", "replace"))]
    if not latest:
        sys.exit("Instagram returned no posts; site.json left unchanged.")
    settings = json.loads(SITE.read_text(encoding="utf-8"))
    current = settings.get("instagram_posts") or []
    # Fewer than LIMIT returned: fill up with what the site already shows.
    code = lambda u: u.rstrip("/").split("/")[-1]
    have = {code(u) for u in latest}
    new = (latest + [u for u in current if code(u) not in have])[:LIMIT]
    if new == current:
        print("Already up to date.")
        return
    settings["instagram_posts"] = new
    SITE.write_text(json.dumps(settings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Updated:", *new, sep="\n  ")


if __name__ == "__main__":
    main()
