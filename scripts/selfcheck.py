#!/usr/bin/env python3
"""Self-check for the daily workflow. Standard library only. Exits non-zero only on a real fault:

  - a generated image is missing, is not valid XML, is too big, or holds anything
    other than plain shapes and text (no script, no outside reference, no at sign);
  - an image has not been redrawn for more than STALE_DAYS (GitHub kept failing);
  - with --only-generated: the run changed any file outside assets/generated/.

A single failed GitHub call is not a fault: the drawing scripts keep yesterday's
image and warn, and this check passes until the image is a week old.
"""
import datetime as dt
import glob
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GEN = os.path.join(ROOT, "assets", "generated")
WANT = ["activity-dark.svg", "activity-light.svg"]
MAX_KB = 8
STALE_DAYS = 7
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
BAD = ["<script", "<foreignObject", "<animate", "<set ", "<image", "<use", "<filter", "<iframe",
       "href=", "url(", "@import", "@font-face", "javascript:", "<!ENTITY", "<!DOCTYPE"]
errors = []


def main():
    today = dt.datetime.now(dt.timezone.utc).date()
    for fn in WANT:
        path = os.path.join(GEN, fn)
        if not os.path.exists(path):
            errors.append("%s is missing" % fn)
            continue
        raw = open(path, encoding="utf-8").read()
        if len(raw.encode()) > MAX_KB * 1024:
            errors.append("%s is over %d KB" % (fn, MAX_KB))
        for b in BAD:
            if b in raw:
                errors.append("%s contains %s" % (fn, b))
        try:
            root = ET.fromstring(raw)
        except ET.ParseError as e:
            errors.append("%s is not valid XML (%s)" % (fn, e))
            continue
        if root.get("role") != "img" or not root.get("aria-label"):
            errors.append("%s has no role or aria-label" % fn)
        if "prefers-reduced-motion" not in raw:
            errors.append("%s has no reduced-motion rule" % fn)
        texts = [root.get("aria-label", "")]
        texts += [el.text or "" for el in root.iter() if el.tag.split("}")[-1] in ("text", "title", "tspan")]
        text = " | ".join(texts)
        if "@" in text:
            errors.append("%s shows an at sign" % fn)
        m = re.search(r"(?:updated|as of) (\d{1,2}) ([A-Z][a-z]{2}) (\d{4})", root.get("aria-label", ""))
        if not m or m.group(2) not in MONTHS:
            errors.append("%s carries no date" % fn)
        else:
            drawn = dt.date(int(m.group(3)), MONTHS.index(m.group(2)) + 1, int(m.group(1)))
            if (today - drawn).days > STALE_DAYS:
                errors.append("%s was last redrawn on %s, more than %d days ago" % (fn, drawn.isoformat(), STALE_DAYS))
    extra = sorted(os.path.basename(p) for p in glob.glob(os.path.join(GEN, "*")) if os.path.basename(p) not in WANT)
    if extra:
        errors.append("unexpected files in assets/generated: %s" % ", ".join(extra))
    if "--only-generated" in sys.argv:
        out = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
        for line in out.splitlines():
            if not line[3:].strip('"').startswith("assets/generated/"):
                errors.append("the run changed a file outside assets/generated: %s" % line[3:])
    if errors:
        for e in errors:
            print("::error::selfcheck: " + e)
        sys.exit(1)
    print("selfcheck passed: %d generated images" % len(WANT))


if __name__ == "__main__":
    main()
