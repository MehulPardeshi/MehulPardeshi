#!/usr/bin/env python3
"""Draw assets/generated/activity-{dark,light}.svg: one bar per week of GitHub
contributions since the start of the semester. Standard library only.

In the daily Action it reads the calendar with the built-in GITHUB_TOKEN:
    GITHUB_TOKEN=... GH_LOGIN=MehulPardeshi python scripts/activity.py
By hand, without handling a token in this script:
    gh api graphql -f query="$(python scripts/activity.py --print-query)" > /tmp/cal.json
    python scripts/activity.py --input /tmp/cal.json

It writes only under assets/generated/ and never touches README.md. If GitHub
cannot be reached or returns no weeks it prints a warning, leaves the old files
alone and exits 0. scripts/selfcheck.py fails the run when the strip has been
stale for more than a week.
"""
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.request

LOGIN = os.environ.get("GH_LOGIN", "MehulPardeshi")
SINCE = dt.date(2026, 8, 24)          # a Monday. Roll forward each semester.
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "generated")
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,'Liberation Mono',monospace"
PAL = {
    "dark": dict(panel="#11141A", hair="#232830", muted="#8B9098", acc="#F5A524"),
    "light": dict(panel="#FFFFFF", hair="#DAD7CE", muted="#5B6068", acc="#D97706"),
}
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def soft_exit(msg):
    print("::warning::activity.py: %s. Nothing written." % msg)
    sys.exit(0)


def start(today):
    """SINCE, or the Monday 52 weeks back once SINCE is more than a year old (GitHub's limit is one year)."""
    floor = today - dt.timedelta(days=357)
    floor += dt.timedelta(days=(7 - floor.weekday()) % 7)
    return max(SINCE, floor)


def query(today):
    return ('{user(login:"%s"){contributionsCollection(from:"%sT00:00:00Z",to:"%sT23:59:59Z")'
            '{contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}'
            % (LOGIN, start(today).isoformat(), today.isoformat()))


def fetch(today):
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        sys.exit("activity.py: no GITHUB_TOKEN and no --input file")   # a set-up fault, so this one is loud
    req = urllib.request.Request("https://api.github.com/graphql",
                                 data=json.dumps({"query": query(today)}).encode(),
                                 headers={"Authorization": "bearer " + token, "User-Agent": "profile-activity-strip"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def label(d):
    return "%d %s %d" % (d.day, MONTHS[d.month - 1], d.year)


def weekly(data, today):
    weeks = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    out, since = {}, start(today)
    for w in weeks:
        for day in w["contributionDays"]:
            d = dt.date.fromisoformat(day["date"])
            if since <= d <= today:
                mon = d - dt.timedelta(days=d.weekday())
                out[mon] = out.get(mon, 0) + day["contributionCount"]
    mon = since
    while mon <= today:
        out.setdefault(mon, 0)
        mon += dt.timedelta(days=7)
    return [out[k] for k in sorted(out)]


def svg(theme, counts, today):
    p = PAL[theme]
    n, total, top = len(counts), sum(counts), max(max(counts), 1)
    gap = 12
    bw = min(36.0, (752 - gap * (n - 1)) / n)
    x0 = (840 - (n * bw + (n - 1) * gap)) / 2
    base, maxh = 118, 88
    cap = "%s contributions since %s" % (format(total, ","), label(start(today)))
    alt = "Weekly GitHub contributions since %s, %s in total, updated %s." % (label(start(today)), format(total, ","), label(today))
    o = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 190" role="img" aria-label="%s"><title>%s</title>' % (alt, alt),
         "<style>text{font-family:%s}@keyframes g{from{transform:scaleY(0)}to{transform:none}}"
         ".b{transform-box:fill-box;transform-origin:50%% 100%%;animation:g .6s cubic-bezier(.2,.8,.2,1) both}"
         "@media (prefers-reduced-motion:reduce){*{animation:none!important}}</style>" % MONO,
         '<rect x="0.5" y="0.5" width="839" height="189" rx="20" fill="%s" stroke="%s"/>' % (p["panel"], p["hair"]),
         '<path d="M44 %dH796" stroke="%s"/>' % (base + 1, p["hair"])]
    for i, c in enumerate(counts):
        h = max(4.0, maxh * c / top)
        last = i == n - 1
        o.append('<rect class="b" style="animation-delay:%dms" x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="5" fill="%s"%s/>'
                 % (i * 40, x0 + i * (bw + gap), base - h, bw, h, p["acc"] if last else p["muted"],
                    "" if last else ' fill-opacity=".8"'))
    o.append('<text x="420" y="164" font-size="28" text-anchor="middle" fill="%s">%s</text>' % (p["muted"], cap))
    o.append("</svg>")
    return "".join(o) + "\n"


def main():
    today = dt.datetime.now(dt.timezone.utc).date()
    if "--print-query" in sys.argv:
        print(query(today))
        return
    if "--input" in sys.argv:
        data = json.load(open(sys.argv[sys.argv.index("--input") + 1]))
    else:
        try:
            data = fetch(today)
        except (urllib.error.URLError, OSError, ValueError) as e:
            soft_exit("GitHub could not be read (%s)" % type(e).__name__)
    try:
        counts = weekly(data, today)
    except (KeyError, TypeError, ValueError):
        soft_exit("unexpected API answer")
    if not counts or sum(counts) == 0:
        soft_exit("no weeks or no contributions returned")
    files = {t: svg(t, counts, today) for t in PAL}
    os.makedirs(OUT, exist_ok=True)
    for t, s in files.items():
        open(os.path.join(OUT, "activity-%s.svg" % t), "w", encoding="utf-8").write(s)
    print("weeks=%d total=%d" % (len(counts), sum(counts)))


if __name__ == "__main__":
    main()
