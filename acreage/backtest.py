#!/usr/bin/env python3
"""How good are the fair prices? Price each real sale as if it were for sale (leaving that sale out of
its own comparisons) and compare with what it actually sold for. Writes backtest.json.

  python3 -I backtest.py
"""
import json, os, random, statistics, sys
ARGS = list(sys.argv); sys.argv = [sys.argv[0]]
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import scan_acreage as S

def band(a): return "10-50" if a < 50 else "50-200" if a < 200 else "200-1000" if a < 1000 else "1000+"

def prev_blend():
    try: return json.load(open(os.path.join(HERE, "backtest.json"))).get("blend")
    except Exception: return None

def acc(rs, w, r):
    """How close the likely sale came to the real sale: rs = (asking, comparison value, sold)."""
    e = [abs((a * r) ** w * c ** (1 - w) / s - 1) for a, c, s in rs]
    return {"n": len(e), "median_err": round(statistics.median(e), 3), "within10": round(sum(x <= .1 for x in e) / len(e), 3),
            "within20": round(sum(x <= .2 for x in e) / len(e), 3)}

def learn_blend(prev):
    """Blocks we saw for sale, then saw sell: how much should the block's own asking price count, next to what
    similar blocks point to? Learn on the older sales, keep it only if it beats the old way on the newest sales."""
    hist = json.load(open(os.path.join(HERE, "listings-history.json")))
    rows = sorted([(h.get("sold_date") or h["gone"], h["ask"], h["cfair"], h["sold_price"]) for h in hist.values()
                   if h.get("sold_price") and h.get("ask") and h.get("cfair") and (h.get("sold_date") or h.get("gone"))])
    if len(rows) < 30:
        print("blend: only", len(rows), "watched sales; keeping", prev); return prev
    cut = int(len(rows) * 0.6); older, newest = [x[1:] for x in rows[:cut]], [x[1:] for x in rows[cut:]]
    r = round(statistics.median(s / a for a, c, s in older), 3)
    w = min((acc(older, w, r)["median_err"], w) for w in [i / 20 for i in range(19)])[1]   # up to 0.9: comparisons always count
    old, new = acc(newest, 0, 1), acc(newest, w, r)
    keep = new["median_err"] < old["median_err"] and new["within20"] >= old["within20"]
    out = {"w": w if keep else 0.0, "r": r if keep else 1.0, "learned_on": f"{len(older)} watched sales to {rows[cut - 1][0]}",
           "tested_on": f"{len(newest)} newest watched sales", "old_way": old, "new_way": new, "kept": keep, "tuned_on": rows[-1][0]}
    print("blend:", out, flush=True)
    return out

def main():
    d = json.loads(open(os.path.join(HERE, "acreage-data.js")).read().split("=", 1)[1].strip().rstrip(";"))
    rows = d["listings"]; model = d["model"]
    sold = S.load_sold()
    asking = [r for r in rows if r.get("p") and r["a"] < S.STATION_ACRES]
    for r in asking: r["house"] = bool(r.get("house"))
    sales = [x for x in sold if x["a"] < S.STATION_ACRES]
    random.seed(7)
    nsw = [x for x in sales if x.get("src") == "nsw"]
    test = [x for x in sales if x.get("src") != "nsw"] + random.sample(nsw, min(800, len(nsw)))
    out = []
    for kind, pool_all in (("asking prices only", asking), ("asking + sales (what the app uses)", asking + sales)):
        res = []
        for t in test:
            pool = [c for c in pool_all if c["id"] != t["id"]]
            subj = dict(t); subj.pop("is_sold", None)
            fair, cs, lvl = S.price_one(subj, model, pool)
            if fair: res.append((t, fair / t["p"]))
        def summ(rs):
            r = [x[1] for x in rs]
            if len(r) < 10: return None
            return {"n": len(r), "median_ratio": round(statistics.median(r), 3),
                    "median_abs_err": round(statistics.median(abs(x - 1) for x in r), 3),
                    "within20": round(sum(1 for x in r if abs(x - 1) <= .2) / len(r), 3),
                    "within35": round(sum(1 for x in r if abs(x - 1) <= .35) / len(r), 3)}
        o = {"pool": kind, "all": summ(res),
             "by_state": {s: summ([x for x in res if x[0]["s"] == s]) for s in sorted({x[0]["s"] for x in res})},
             "by_size": {b: summ([x for x in res if band(x[0]["a"]) == b]) for b in ("10-50", "50-200", "200-1000", "1000+")},
             "by_source": {k: summ([x for x in res if (x[0].get("src") or "farmbuy") == k]) for k in ("farmbuy", "fp", "nsw")}}
        out.append(o)
        print(kind, json.dumps(o["all"]), flush=True)
        for k in ("by_state", "by_size", "by_source"): print("  ", k, {a: (b["median_ratio"], b["median_abs_err"], b["within20"], b["n"]) for a, b in o[k].items() if b})
    res = {"tests": out}
    try:   # keep last week's learned gap unless re-tuning now
        prev = json.load(open(os.path.join(HERE, "backtest.json")))
        if "tuned_k" in prev: res["tuned_k"], res["tuned_on"] = prev["tuned_k"], prev.get("tuned_on")
    except Exception: pass
    if "--tune" in ARGS:   # learn how far under asking blocks really sell, from the latest sales
        best = None
        for k in (0.74, 0.78, 0.82, 0.86, 0.90, 0.94):
            S.ASK_TO_SALE = k; rs = []
            for t in test:
                subj = dict(t); subj.pop("is_sold", None)
                fair, cs, lvl = S.price_one(subj, model, [c for c in asking + sales if c["id"] != t["id"]])
                if fair: rs.append(fair / t["p"])
            m = statistics.median(rs); err = statistics.median(abs(x - 1) for x in rs)
            print("  k", k, "median", round(m, 3), "error", round(err, 3), flush=True)
            if best is None or abs(m - 1) + err < best[0]: best = (abs(m - 1) + err, k)
        res["tuned_k"] = best[1]; res["tuned_on"] = d["scanned"][:10]
        print("tuned ask-to-sale:", best[1])
    if "--tune" in ARGS:   # learn the likely-sale mix from blocks we watched until they sold
        res["blend"] = learn_blend(prev_blend())
    else:
        if prev_blend(): res["blend"] = prev_blend()
    # honest test, the Track Edge way: learn the asking-to-sale gap on older sales only, then judge on the newest
    # fifth of sales, each priced only with sales that happened before it (no peeking at the future)
    dated = sorted([t for t in test if (t.get("sold") or t.get("date"))], key=lambda t: t.get("sold") or t.get("date"))
    if len(dated) >= 200:
        cut = int(len(dated) * 0.8); older, newest = dated[:cut], dated[cut:]
        cutoff = newest[0].get("sold") or newest[0].get("date")
        def run(ts, k):
            S.ASK_TO_SALE = k; rs = []
            for t in ts:
                when = t.get("sold") or t.get("date")
                pool = [c for c in asking if c["id"] != t["id"]] + [c for c in sales if c["id"] != t["id"] and (c.get("sold") or c.get("date") or "9999") < when]
                subj = dict(t); subj.pop("is_sold", None)
                fair, cs, lvl = S.price_one(subj, model, pool)
                if fair: rs.append(fair / t["p"])
            return rs
        fit = []
        for k in (0.74, 0.78, 0.82, 0.86, 0.90):
            rs = run(older, k); fit.append((abs(statistics.median(rs) - 1) + statistics.median(abs(x - 1) for x in rs), k))
        k = min(fit)[1]; rs = run(newest, k)
        res["honest"] = {"learned_on": f"{len(older)} sales before {cutoff}", "tested_on": f"{len(rs)} newest sales from {cutoff}", "k": k,
                         "median_ratio": round(statistics.median(rs), 3), "median_abs_err": round(statistics.median(abs(x - 1) for x in rs), 3),
                         "within20": round(sum(1 for x in rs if abs(x - 1) <= .2) / len(rs), 3), "within35": round(sum(1 for x in rs if abs(x - 1) <= .35) / len(rs), 3),
                         "offer_band_ok": round(sum(1 for x in rs if 0.85 <= x <= 1.15) / len(rs), 3)}
        print("honest test:", res["honest"], flush=True)
    json.dump(res, open(os.path.join(HERE, "backtest.json"), "w"), indent=1)

if __name__ == "__main__":
    main()
