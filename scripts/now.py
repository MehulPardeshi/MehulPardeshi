#!/usr/bin/env python3
"""Draw assets/generated/now-{dark,light}.svg: the "Now building" card.

It lists up to four of the most recently pushed public repos of one account
(no forks, no archived repos, nothing named in scripts/hidden_repos.txt, nothing
older than MAX_AGE_DAYS) with name, description, main language and how long ago
the last push was. Standard library only.

    python scripts/now.py                  reads the public GitHub API
    python scripts/now.py --input r.json   reads a saved API answer instead

It only ever reads public data: the same list a logged-out visitor sees. A token
in GITHUB_TOKEN is used when present, only to avoid the anonymous rate limit.
It writes only under assets/generated/ and never touches README.md. If GitHub
cannot be reached or answers with something unexpected, it prints a warning,
writes nothing and exits 0, so yesterday's card stays. scripts/selfcheck.py
fails the run when the card has been stale for more than a week.
"""
import datetime as dt
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from xml.sax.saxutils import escape

LOGIN = os.environ.get("GH_LOGIN", "MehulPardeshi")
MAX_REPOS = 4
MAX_AGE_DAYS = 120
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "generated")
SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,'Liberation Mono',monospace"
PAL = {
    "dark": dict(panel="#11141A", hair="#232830", ink="#F2F2EE", muted="#8B9098", acc="#F5A524"),
    "light": dict(panel="#FFFFFF", hair="#DAD7CE", ink="#111317", muted="#5B6068", acc="#B45309"),
}
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
L, R = 44, 796


def soft_exit(msg):
    print("::warning::now.py: %s. Nothing written." % msg)
    sys.exit(0)


def hidden():
    names, hashes = set(), set()
    path = os.path.join(ROOT, "scripts", "hidden_repos.txt")
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.lower().startswith("sha256:"):
            hashes.add(line[7:].strip().lower())
        else:
            names.add(line.lower())
    return names, hashes


def fetch():
    req = urllib.request.Request(
        "https://api.github.com/users/%s/repos?type=owner&sort=pushed&direction=desc&per_page=100" % LOGIN,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "profile-now-card"})
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def clean(s, cap):
    """Plain text only: no control characters, emoji or symbols, no at sign, capped length."""
    s = (s or "").replace("\u2014", ", ").replace("\u2013", "-")
    s = "".join(ch for ch in s if ch == " " or (ch.isprintable() and ord(ch) < 0x2000 and ch != "@"))
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) > cap:
        s = s[:cap - 3].rstrip(" ,.;:-") + "..."
    return s


def pick(data, today):
    names, hashes = hidden()
    rows = []
    for r in data:
        if not isinstance(r, dict) or not isinstance(r.get("name"), str):
            continue
        name = r["name"]
        low = name.lower()
        if r.get("private") or r.get("visibility", "public") != "public":
            continue
        if r.get("fork") or r.get("archived") or r.get("disabled"):
            continue
        if low in names or hashlib.sha256(low.encode()).hexdigest() in hashes:
            continue
        if (r.get("owner") or {}).get("login", LOGIN).lower() != LOGIN.lower():
            continue
        try:
            pushed = dt.datetime.strptime(r["pushed_at"], "%Y-%m-%dT%H:%M:%SZ").date()
        except (KeyError, TypeError, ValueError):
            continue                                # an empty repo has no push date: leave it off
        days = max(0, (today - pushed).days)
        if days > MAX_AGE_DAYS:
            continue
        rows.append((pushed, dict(name=clean(name, 30), desc=clean(r.get("description"), 200),
                                  lang=clean(r.get("language"), 18), days=days)))
    rows.sort(key=lambda x: x[0], reverse=True)
    return [x[1] for x in rows[:MAX_REPOS]]


def ago(days):
    return "updated today" if days == 0 else "updated 1 day ago" if days == 1 else "updated %d days ago" % days


def label(d):
    return "%d %s %d" % (d.day, MONTHS[d.month - 1], d.year)


def svg(theme, rows, today):
    p = PAL[theme]
    stamp = "as of " + label(today)
    if rows:
        alt = "Public repositories pushed to most recently, %s: %s." % (stamp, ", ".join(
            "%s (%s)" % (r["name"], ago(r["days"])) for r in rows))
    else:
        alt = "No public repository was pushed to in the last %d days, %s." % (MAX_AGE_DAYS, stamp)
    body, y = [], 14
    for i, r in enumerate(rows):
        two = bool(r["lang"] or r["desc"])
        h = 92 if two else 60
        if i:
            body.append('<path d="M%d %dH%d" stroke="%s"/>' % (L, y, R, p["hair"]))
        g = ['<g class="r" style="animation-delay:%dms">' % (i * 90)]
        name = r["name"]
        attr = ' textLength="440" lengthAdjust="spacingAndGlyphs"' if len(name) > 26 else ""
        g.append('<text x="%d" y="%d" font-size="28" font-weight="700" fill="%s"%s>%s</text>'
                 % (L, y + 42, p["ink"], attr, escape(name)))
        g.append('<text class="m" x="%d" y="%d" font-size="22" text-anchor="end" fill="%s">%s</text>'
                 % (R, y + 42, p["muted"], escape(ago(r["days"]))))
        if two:
            x = L
            if r["lang"]:
                w = round(len(r["lang"]) * 13.25)
                g.append('<text class="m" x="%d" y="%d" font-size="22" fill="%s" textLength="%d" '
                         'lengthAdjust="spacingAndGlyphs">%s</text>' % (x, y + 76, p["acc"], w, escape(r["lang"])))
                x += w + 18
            if r["desc"]:
                room = int((R - x) / 13.5)          # generous per-letter width so no font overflows
                d = r["desc"] if len(r["desc"]) <= room else r["desc"][:room - 3].rstrip(" ,.;:-") + "..."
                g.append('<text x="%d" y="%d" font-size="24" fill="%s">%s</text>' % (x, y + 76, p["muted"], escape(d)))
        g.append("</g>")
        body.append("".join(g))
        y += h
    if not rows:
        body.append('<text x="%d" y="%d" font-size="24" fill="%s">Nothing pushed in public in the last %d days.</text>'
                    % (L, y + 44, p["muted"], MAX_AGE_DAYS))
        y += 60
    body.append('<path d="M%d %dH%d" stroke="%s"/>' % (L, y, R, p["hair"]))
    body.append('<text class="m" x="%d" y="%d" font-size="22" text-anchor="end" fill="%s">%s</text>'
                % (R, y + 36, p["muted"], escape(stamp)))
    H = y + 56
    q = {'"': "&quot;"}
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 %d" role="img" aria-label="%s"><title>%s</title>'
            "<style>text{font-family:%s}.m{font-family:%s}"
            "@keyframes r{from{opacity:.4;transform:translateY(6px)}to{opacity:1;transform:none}}"
            ".r{animation:r .6s ease-out both}"
            "@media (prefers-reduced-motion:reduce){*{animation:none!important}}</style>"
            '<rect x="0.5" y="0.5" width="839" height="%d" rx="20" fill="%s" stroke="%s"/>%s</svg>\n'
            % (H, escape(alt, q), escape(alt), SANS, MONO, H - 1, p["panel"], p["hair"], "".join(body)))


def main():
    today = dt.datetime.now(dt.timezone.utc).date()
    try:
        if "--input" in sys.argv:
            data = json.load(open(sys.argv[sys.argv.index("--input") + 1], encoding="utf-8"))
        else:
            data = fetch()
    except (urllib.error.URLError, OSError, ValueError) as e:
        soft_exit("GitHub could not be read (%s)" % type(e).__name__)
    try:
        if not isinstance(data, list):
            raise TypeError
        rows = pick(data, today)
        files = {t: svg(t, rows, today) for t in PAL}
    except (KeyError, TypeError, ValueError, AttributeError):
        soft_exit("unexpected API answer")
    os.makedirs(OUT, exist_ok=True)
    for t, s in files.items():
        with open(os.path.join(OUT, "now-%s.svg" % t), "w", encoding="utf-8") as f:
            f.write(s)
    print("now card: %d repos (%s)" % (len(rows), ", ".join(r["name"] for r in rows) or "none"))


if __name__ == "__main__":
    main()
