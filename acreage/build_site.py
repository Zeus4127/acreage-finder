#!/usr/bin/env python3
"""Build the public website (gh-pages) from site.html: seven real pages next to the data files.
   python3 -I build_site.py OUTDIR
site.html is the website design (23 Dec 2026). acreage.html stays the phone app's page: the app downloads it from main."""
import datetime, glob, json, os, re, shutil, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from sync_shared import inject_shared, load_shared
from public_clean import assert_public_clean, clean_acreage_data_js
args = sys.argv[1:]
out = None
drop_release = None
drop_log = None
i = 0
while i < len(args):
    if args[i] == "--drop-release" and i + 1 < len(args):
        drop_release = args[i + 1]; i += 2
    elif args[i] == "--drop-log" and i + 1 < len(args):
        drop_log = args[i + 1]; i += 2
    elif not args[i].startswith("-") and out is None:
        out = args[i]; i += 1
    else:
        sys.exit(f"build_site: unknown option {args[i]!r}")
if not out:
    sys.exit("usage: python3 -I build_site.py OUTDIR [--drop-release SPEC]")
os.makedirs(os.path.join(out, "media"), exist_ok=True)
s = inject_shared(open(os.path.join(HERE, "site.html"), encoding="utf-8").read(), load_shared(HERE))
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
shutil.copy(os.path.join(HERE, "site-sw.js"), os.path.join(out, "sw.js"))   # the offline copy, website only
# The owner's own alert limits (alert_rules) and agency/agent names (ag) are stripped from every public file.
# The data file in this folder, made by the daily refresh, is not changed.
raw_data = open(os.path.join(HERE, "acreage-data.js"), encoding="utf-8", newline="").read()
data = clean_acreage_data_js(raw_data, drop_release=drop_release, drop_log_path=drop_log, stage="public_clean_site")
open(os.path.join(out, "acreage-data.js"), "w", encoding="utf-8", newline="").write(data)
# A light copy of the same listings, so Home and Search show blocks without waiting for the full file. Every value is copied as it
# is from the data above; nothing is worked out again. The page gets the fields left out here from the full file when a block opens.
# LEFT_OUT is what no list, filter, sort, map or Compare row shows: a new field is kept by default, so the lists can't lose one.
LEFT_OUT = {"hist", "cids", "u", "subst", "cfair", "lvl", "comps", "nsold", "region", "br", "lga_g", "minlot_ha", "minsrc", "nosplit",
            "zone", "zone_name", "rent", "q", "ct", "lo", "hi"}
GX_KEEP = {"town", "city", "hol", "path", "bad", "mapcreek"}   # the parts of the growth workings that lists use
TOP_OUT = {"listings", "sold", "nsw", "qbig", "areas", "latest"}

def light_list(text):
    d = json.loads(text.split("=", 1)[1].strip().rstrip(";"))
    rows = []
    for x in d["listings"]:
        y = {k: v for k, v in x.items() if k not in LEFT_OUT}
        if isinstance(y.get("gx"), dict): y["gx"] = {k: v for k, v in y["gx"].items() if k in GX_KEEP}
        if y.get("stay"): y["stay"] = 1   # lists only need to know there is short-stay income nearby
        rows.append(y)
    day = lambda t: datetime.date.fromisoformat(str(t)[:10])
    sold, last = d.get("sold") or [], day(d["scanned"])
    lite = {k: v for k, v in d.items() if k not in TOP_OUT}
    lite.update(lite=1, soldn=len(sold), sold90=sum(1 for c in sold if c.get("sold") and (last - day(c["sold"])).days <= 90), listings=rows)
    return "window.ACREAGE_DATA=" + json.dumps(lite, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + ";\n"

try: lite = light_list(data)
except Exception as e:   # never stop a publish, and never leave an old list behind: without data in it the pages use the full file
    print("build_site: light list not made, the pages will use the full file:", e); lite = "/* no light list this time: the pages use acreage-data.js */\n"
open(os.path.join(out, "acreage-list.js"), "w", encoding="utf-8", newline="").write(lite)
for f in glob.glob(os.path.join(HERE, "media", "*.jpg")) + [os.path.join(HERE, "media", "CREDITS.md")] + glob.glob(os.path.join(HERE, "site-media", "*")):
    shutil.copy(f, os.path.join(out, "media"))
assert_public_clean(out)
print("Built the website in", out)
