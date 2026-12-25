#!/usr/bin/env python3
"""Build the public website (gh-pages) from site.html: seven real pages next to the data files.
   python3 -I build_site.py OUTDIR
site.html is the website design (23 Dec 2026). acreage.html stays the phone app's page: the app downloads it from main."""
import glob, os, re, shutil, sys
HERE = os.path.dirname(os.path.abspath(__file__))
out = sys.argv[1]
os.makedirs(os.path.join(out, "media"), exist_ok=True)
s = open(os.path.join(HERE, "site.html"), encoding="utf-8").read()
PAGES = {"home": ("index.html", "Acreage Finder"), "search": ("search.html", "Search · Acreage Finder"),
         "saved": ("saved.html", "Saved · Acreage Finder"), "insights": ("insights.html", "Insights · Acreage Finder"),
         "more": ("tools.html", "Tools · Acreage Finder"), "how": ("how.html", "How it works · Acreage Finder"),
         "compare": ("compare.html", "Compare · Acreage Finder")}
page = s.replace("</title>", "</title><script>window.AF_PAGES=1</script>", 1)
if "AF_PAGES=1" not in page: sys.exit("build_site: no <title> in site.html")
for v, (f, _) in PAGES.items():
    page = page.replace(f'href="#{v}"', f'href="{f}"')
for v, (f, t) in PAGES.items():
    q = page
    if v != "home":
        q = q.replace('id="v-home"', 'id="v-home" hidden', 1)
        q, n = re.subn(rf'(id="v-{v}") hidden', r"\1", q, count=1)
        if not n: sys.exit(f"build_site: no {v} section in site.html")
        q = re.sub("<title>.*?</title>", f"<title>{t}</title>", q, count=1)
    open(os.path.join(out, f), "w", encoding="utf-8", newline="\n").write(q)
for f in ("history-data.js", "aus-map.js", "alerts-feed.json"):
    shutil.copy(os.path.join(HERE, f), out)
# The owner's own alert limits (alert_rules) are for the phone app and the alerts, not the public website: blank them in
# the website's copy. The data file in this folder, made by the daily refresh, is not changed.
data = open(os.path.join(HERE, "acreage-data.js"), encoding="utf-8").read()
data, n = re.subn(r'"alert_rules":\{[^{}]*\}', '"alert_rules":{}', data, count=1)
if '"alert_rules"' in data and not n: sys.exit("build_site: couldn't blank alert_rules in acreage-data.js")
open(os.path.join(out, "acreage-data.js"), "w", encoding="utf-8", newline="").write(data)
for f in glob.glob(os.path.join(HERE, "media", "*.jpg")) + [os.path.join(HERE, "media", "CREDITS.md")] + glob.glob(os.path.join(HERE, "site-media", "*")):
    shutil.copy(f, os.path.join(out, "media"))
print("Built the website in", out)
