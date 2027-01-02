#!/usr/bin/env python3
"""Phone alerts for new Standouts and new matches for "My rules" (alert-rules.json).

Writes alerts-feed.json (the newest alerts). The Acreage Finder phone app checks that file in the background
every few hours and shows an Android notification for anything new, for free. (ntfy still works too if the
ACREAGE_NTFY_TOPIC environment variable is set, but isn't needed.) alerted.json remembers what was announced
(read_told says how). If the Standout rules can't run (no Node, or a broken rule file) it stops with exit code 1 and changes nothing.

  ACREAGE_NTFY_TOPIC=your-topic python3 -I alerts.py
"""
import json, math, os, re, shutil, subprocess, sys, urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.argv = [sys.argv[0]]; sys.path.insert(0, HERE)
P = lambda f: os.path.join(HERE, f)

_CHK_RX = re.compile(r'"(\d{4,8})":\["(?:\\.|[^"\\])*",[0-9.]+,"(part|gone|catch)"')
_ONE_RX = re.compile(r'"(\d{4,8})":\["(?:\\.|[^"\\])*",[0-9.]+,"')


def flagged_catch_ids():
    """Return IDs of Dell-verified part-sold, gone, 1-title, or serious-catch blocks listed in site.html."""
    out = set()
    try:
        s = open(P("site.html"), encoding="utf-8", errors="replace").read()
    except Exception:
        return out
    for cid, _ in _CHK_RX.findall(s):
        out.add(cid)
    m = re.search(r"ONE\s*=\s*\{([\s\S]{0,1200}?)\},", s)
    if m:
        for cid in _ONE_RX.findall(m.group(1)):
            out.add(cid)
    return out


def drop_unused_sources(feed):
    """Take out alerts for blocks from legacy dropped sources or verified part-sold/gone/serious-catch blocks.
    Phones remember every alert they have seen, so a shorter feed never sends an old alert again."""
    feed["alerts"] = [
        a for a in feed.get("alerts", [])
        if not str(a.get("id", "")).startswith("fp")
        and (not a.get("url") or "farmbuy.com" in str(a.get("url") or "").lower())
    ]
    bad_ids = flagged_catch_ids()
    if bad_ids:
        feed["alerts"] = [a for a in feed.get("alerts", []) if str(a.get("id", "")) not in bad_ids]
    return feed


def page_rules(rows, scanned=None, now=None):
    """Ask the page's own rule file (shared_assess.js, through standout_rules.js) about these listings, so alerts can't drift from the
    website and the phone page. Returns what standout_rules.js prints (see the top of that file) with "maps", "stars", "gone" and "bad" as sets,
    or None if it couldn't run.
    scanned: when the listings were read (left out = just now). now: the clock in milliseconds (tests only)."""
    node = shutil.which("node")
    if not node:
        print("alerts: node not found, so the Standout rules can't run"); return None
    ask = {"listings": rows, "now": now}
    if scanned is not None: ask["scanned"] = scanned
    try:
        try: text = json.dumps(ask, allow_nan=False)
        except ValueError: text = json.dumps(_no_nan(ask))   # a number that isn't a number counts as missing
        r = subprocess.run([node, P("standout_rules.js")], input=text, capture_output=True, encoding="utf-8", timeout=180,
                           env={**os.environ, "TZ": "Australia/Sydney"})   # the phone's day, whatever computer this runs on
        if r.returncode: raise RuntimeError((r.stderr or "").strip()[-200:])
        got = json.loads(r.stdout)
        return {"shown": dict(got["shown"]), "same": dict(got["same"]), **{k: set(got[k]) for k in ("maps", "stars", "gone", "bad")}}
    except Exception as e:
        print("alerts: the Standout rules didn't run:", e); return None


def _no_nan(x):
    if isinstance(x, float): return x if math.isfinite(x) else None
    if isinstance(x, dict): return {k: _no_nan(v) for k, v in x.items()}
    return [_no_nan(v) for v in x] if isinstance(x, list) else x


def maps_checked(rows, scanned=None, now=None):
    """Ids of blocks whose flood, bushfire and vegetation maps were all checked. None pass if the rules can't run."""
    return (page_rules(rows, scanned, now) or {"maps": set()})["maps"]


STAR, NEW = "⭐ Standout", "New block for your rules"
# Blocks announced as Standouts before alerted.json kept track of it (from the saved history of alerts-feed.json, 15 Nov 2026 to 2 Jan 2027).
OLD_STARS = {"339181", "377421", "387433", "400899", "416377", "420242", "420773", "431645", "431811", "432111", "435496", "440769"}


def price(v):
    """A price we can use: a plain number above zero. Anything else (none, 0, words) is no price, the same as on the page."""
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 < v < math.inf else None


def read_told():
    """What alerted.json remembers, or None if there is no usable file. It is one plain list:
      "123456"            this block has been announced (or was there on the first run)
      "star:123456"       it has been announced as a Standout, so never again
      "same:123456:ab12"  a short code for its address, size and price, so a second ad for the same block is recognised
      "format:2"          written by this version. Without it the file is the older kind: ids only."""
    if not os.path.exists(P("alerted.json")): return None
    try:
        got = json.load(open(P("alerted.json"), encoding="utf-8"))
        if not isinstance(got, list): raise ValueError("it isn't a list")
        items = [str(x) for x in got if isinstance(x, (str, int)) and str(x).strip()]
        if got and not items: raise ValueError("nothing in it can be read")
    except Exception as e:
        print("alerts: alerted.json is damaged, so this run remembers today's blocks and sends nothing:", e); return None
    return {"sent": {x for x in items if ":" not in x}, "stars": {x[5:] for x in items if x.startswith("star:")},
            "same": dict(x[5:].split(":") for x in items if x.startswith("same:") and x.count(":") == 2), "new_kind": "format:2" in items}


def save(name, data, **how):
    """Write the whole file beside the old one, then swap, so a run that stops half way can't leave a damaged file."""
    with open(P(name) + ".tmp", "w", encoding="utf-8") as f: json.dump(data, f, **how)
    os.replace(P(name) + ".tmp", P(name))


def one_block(ads, lead_id):
    """The listing the page shows for a block. With two ads for it, what either ad says about the land counts, as on the page."""
    r = dict(next((x for x in ads if str(x["id"]) == lead_id), ads[0]))
    if len(ads) > 1:
        for k in ("feats", "flags"): r[k] = sorted({v for x in ads for v in x.get(k) or []})
        r["chk"] = {k: v for x in [x for x in ads if x["id"] != r["id"]] + [r] if isinstance(x.get("chk"), dict) for k, v in x["chk"].items()}
    if not isinstance(r.get("chk"), dict): r["chk"] = None
    r["p"], r["fair"] = price(r.get("p")), price(r.get("fair"))
    if not (r["p"] and r["fair"]) and r.get("v") in ("great", "good"): r["v"] = None   # nothing to compare, so not a deal
    return r


def money_words(r):
    return ((f"asking ${r['p']:,.0f}" if r["p"] else "price on request") + (f", Growth {r['gs']}/100" if r.get("gs") is not None else "")
            + (f", likely sale ${r['fair']:,.0f}" if r["fair"] else ""))


def feed_entry(why, r, now, again):
    """One line of alerts-feed.json. again: this block was announced before, as something less than a Standout. The phone skips any id it has
    already seen, so the Standout alert gets an id of its own."""
    key = str(r["id"])
    return {**({"id": key + "-standout", "block": key} if again else {"id": key}), "when": now.isoformat(timespec="minutes"), "title": why + ": " + str(r.get("sub")) + " " + r["s"],
            "text": f"{round(r['a'])} acres, " + money_words(r),
            "url": r.get("u") or "", "def": 0 if why == NEW else 1,
            # the facts the phone needs to apply "My rules" itself (same rules as the page)
            "m": {"p": r["p"] or 0, "a": r["a"], "tk": round(r["town"][1] * 1.3) if r.get("town") else 9999, "ck": round(r["city"][1] * 1.3) if r.get("city") else 9999,
                  "rain": r.get("rain") or 0, "s": r["s"], "house": 1 if r.get("house") else 0, "v": r.get("v") or "",
                  "water": 1 if set(r.get("feats") or []) & {"creek", "river", "dam", "bore"} else 0,
                  "flood": 1 if ((r.get("chk") or {}).get("flood") or "flood" in (r.get("flags") or [])) else 0, "veg": 1 if (r.get("chk") or {}).get("veg") else 0,
                  "fire": 1 if ((r.get("chk") or {}).get("fire") or (r.get("chk") or {}).get("burnt")) else 0, "stay": 1 if r.get("stay") else 0,
                  "lots": r.get("lots") or 0, "gok": r.get("gok") or 0, "gs": r.get("gs") or 0, "star": 1 if why == STAR else 0}}


def main():
    import scan_acreage as S
    if hasattr(sys.stdout, "reconfigure"): sys.stdout.reconfigure(errors="replace")   # a screen that can't print the star mustn't stop the alerts
    d = json.loads(open(P("acreage-data.js"), encoding="utf-8").read().split("=", 1)[1].strip().rstrip(";"))
    try: rules = json.load(open(P("alert-rules.json"), encoding="utf-8"))
    except Exception: rules = {}
    said = page_rules(d["listings"], d.get("scanned") or "")
    if said is None:   # nothing has been written yet, so the next run that works picks up everything from here
        sys.exit("alerts: STOPPED. The Standout rules couldn't run, so no alerts were made and nothing was marked as sent. The next run that works will catch up.")
    told = read_told()
    first = told is None       # first run: remember everything, send nothing
    told = told or {"sent": set(), "stars": set(), "same": {}, "new_kind": False}
    sent, starred, same = told["sent"], told["stars"], told["same"]
    try:
        feed = json.load(open(P("alerts-feed.json"), encoding="utf-8"))
        feed["alerts"] = [a for a in feed["alerts"] if isinstance(a, dict)]
    except Exception: feed = {"alerts": []}
    block_of = lambda a: str(a.get("block") or a.get("id"))
    older = not told["new_kind"]   # the older file doesn't say which blocks were announced as Standouts: work it out once
    if older: starred |= {block_of(a) for a in feed["alerts"] if STAR in str(a.get("title"))} | (OLD_STARS & sent)
    topic = os.environ.get("ACREAGE_NTFY_TOPIC", "").strip()
    now = datetime.now(timezone.utc); new = []; bad_ids = flagged_catch_ids()
    unread = [f"number {i + 1} in the list" for i in sorted(said["bad"])]
    # one entry per block: two ads for the same block go together under the one the page shows
    blocks = {}
    for i, r in enumerate(d["listings"]):
        if i in said["bad"]: continue
        key = str(r["id"])
        if r.get("uo") or r.get("sold") or key in said["gone"] or key in bad_ids: continue
        if getattr(S, "GONE_PT", None) and r.get("pt") and S.GONE_PT.search(str(r["pt"])): continue
        blocks.setdefault(said["shown"].get(key, key), []).append(r)
    sent_codes, star_codes = ({same[i] for i in known if i in same} for known in (sent, starred))
    for key, ads in blocks.items():
        try:
            ids = {str(x["id"]) for x in ads}; codes = {said["same"][i] for i in ids if i in said["same"]}
            r = one_block(ads, key); star = key in said["stars"] and str(r["id"]) == key
            was_told, was_star = bool(ids & sent or codes & sent_codes), bool(ids & starred or codes & star_codes)   # by this ad, or an earlier ad for the same block
            why = None
            if star: why = STAR
            elif rules and S.match_rules(r, rules): why = "Matches your rules"
            # also send good candidates: the phone app checks them against the rules set on the phone
            elif r.get("gok") or r.get("v") in ("great", "good"): why = NEW
            if not why and not was_told: continue
            # an older file's blocks were all announced already: a Standout among them today isn't news
            if not first and (not was_told or (star and not was_star and not older)):
                new.append((why, r, feed_entry(why, r, now, was_told), codes | ids))
            sent |= ids; same.update({i: said["same"][i] for i in ids if i in said["same"]})
            if star or was_star: starred |= ids
        except Exception as e: unread.append(f"{key} ({type(e).__name__}: {e})")
    if unread: print("alerts: skipped", len(unread), "listing(s) that couldn't be read, not marked as sent:", "; ".join(unread[:5]))
    # the feed the phone app reads: newest first, last 60 days, at most 400
    drop_unused_sources(feed)
    for _, r, entry, names in new:
        feed["alerts"] = [a for a in feed["alerts"] if not {block_of(a), same.get(block_of(a))} & names]   # the new alert replaces an earlier, lesser one
        feed["alerts"].insert(0, entry)
    # an alert is called a Standout only while the pages call that block one. Changing the label never sends it again.
    now_codes = {said["same"][i] for i in said["stars"] if i in said["same"]}
    for a in feed["alerts"]:
        i, title = block_of(a), str(a.get("title")); star = said["shown"].get(i, i) in said["stars"] or same.get(i) in now_codes
        if star == (STAR in title): continue
        a["title"] = STAR + title[title.find(":"):] if star and ":" in title else title.replace(STAR, NEW); a["def"] = 1 if star else 0
        if a.get("m"): a["m"]["star"] = a["def"]
    cut = (now - timedelta(days=60)).isoformat()
    feed["alerts"] = [a for a in feed["alerts"] if str(a.get("when") or "") >= cut][:400]
    feed["updated"] = now.isoformat(timespec="minutes")
    save("alerts-feed.json", feed, indent=0)
    save("alerted.json", sorted(sent) + ["format:2"] + sorted("same:%s:%s" % x for x in same.items()) + sorted("star:" + i for i in starred))   # last: nothing counts as sent until the feed has it
    if first: print("alerts: first run, remembered", len(sent), "blocks; nothing sent"); return
    print("alerts: new", len(new), "| sending" if topic else "| no ntfy topic set, not sending")
    for why, r, *_ in [w for w in new if w[0] != NEW][:10]:
        msg = f"{why}: {round(r['a'])} ac {r.get('sub')} {r['s']}, " + money_words(r)
        if not topic: print("  ", msg); continue
        try:
            urllib.request.urlopen(urllib.request.Request("https://ntfy.sh/" + topic, data=msg.encode(),
                                   headers={"Title": "Acreage Finder", "Click": r.get("u") or "", "Tags": "house"}), timeout=15)
        except Exception as e: print("  alert failed", e)


if __name__ == "__main__":
    main()
