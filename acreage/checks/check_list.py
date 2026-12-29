#!/usr/bin/env python3
"""Check the website's light list (acreage-list.js, made by build_site.py) against the master data.
  python3 -I checks/check_list.py SITE_DIR
Every block must be there, in the same order, and every value must equal the master's. The only differences allowed are fields that
are left out (they must be ones no list shows) and "stay", which is kept as 1. The copy of the full file in SITE_DIR must be the
master with only alert_rules blanked. Reads files only; changes nothing."""
import json, os, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); out = sys.argv[1]
sys.path.insert(0, HERE)
from public_clean import clean_acreage_data_js
# what cards, filters, sorts, the map, Saved and Compare read (agency/agent field 'ag' is stripped from all public data)
SHOWN = ("id s sub addr pc a pt p uo type bed feats flags desc sold lat lng approx chk listed dom cuts town city rain house ppa first lga "
         "fair ratio v offer walk drop gs gok gstar lots rough mt_warn nt").split()
GX = "town city hol path bad mapcreek".split()
read = lambda p: open(p, encoding="utf-8", newline="").read()
load = lambda t: json.loads(t.split("=", 1)[1].strip().rstrip(";"))
master_text = read(os.path.join(HERE, "acreage-data.js"))
cleaned_master_text = clean_acreage_data_js(master_text, quiet=True)
M = load(cleaned_master_text); T = load(read(os.path.join(out, "acreage-list.js")))
site_full = load(read(os.path.join(out, "acreage-data.js")))
fails, n = [], 0
if read(os.path.join(out, "acreage-data.js")) != cleaned_master_text: fails.append("the site's full data file does not match the cleaned master")
if any("ag" in x for x in site_full.get("listings", [])): fails.append("agency/agent field 'ag' is still in the site's full data file")
if any("ag" in x for x in T.get("listings", [])): fails.append("agency/agent field 'ag' is still in the light list")
if [x["id"] for x in M["listings"]] != [x["id"] for x in T["listings"]]: fails.append("the light list has different blocks, or a different order")
same = lambda a, b: a == b and type(a) is type(b)
for m, t in zip(M["listings"], T["listings"]):
    for k in SHOWN:
        n += 1
        if (k in m) != (k in t) or not same(m.get(k), t.get(k)): fails.append(f"{m['id']}: {k} is {t.get(k)!r}, master {m.get(k)!r}")
    for k in GX:
        n += 1
        if not same((m.get("gx") or {}).get(k), (t.get("gx") or {}).get(k)): fails.append(f"{m['id']}: growth {k} differs")
    for k, v in t.items():   # nothing invented, nothing changed
        if k == "gx": bad = any(kk not in m["gx"] or m["gx"][kk] != vv for kk, vv in v.items())
        elif k == "stay": bad = bool(v) != bool(m.get("stay"))
        else: bad = k not in m or m[k] != v
        if bad: fails.append(f"{m['id']}: {k} is not in the master, or differs")
for k, v in T.items():
    if k not in ("listings", "lite", "soldn", "sold90", "alert_rules") and M.get(k) != v: fails.append(f"{k} differs from the master")
if T.get("soldn") != len(M["sold"]): fails.append("the number of sales differs")
if T.get("alert_rules"): fails.append("the owner's alert rules are in the light list")
if fails: print(f"LIST CHECK FAILED: {len(fails)}\n - " + "\n - ".join(fails[:20])); sys.exit(1)
print(f"LIST CHECK PASSED: {len(T['listings']):,} blocks, {n:,} shown values equal the master")
