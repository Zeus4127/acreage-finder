#!/usr/bin/env python3
"""Release check for the data: stops a release if the scan, cleaning, or scoring has gone wrong.
Compares unique valid listings with the last version that passed (checks/last-good.json), its
rolling 30-day high, and an optional --baseline file (such as the currently published site's
acreage-data.js). Exit 1 with plain reasons on failure (never a traceback).
  python3 -I checks/check_data.py                             check master acreage-data.js
  python3 -I checks/check_data.py SITE_DIR                    check built site's cleaned acreage-data.js
  python3 -I checks/check_data.py SITE_DIR --baseline FILE    also compare against last published site
  python3 -I checks/check_data.py --accept                    check, and remember these numbers as good
  python3 -I checks/check_data.py --drop-release SPEC         one-time release for an exact genuine drop

Drop thresholds (proven across all 152 historical refreshes in git history, 0 false stops):
  - Single-step drop (vs last-good.json / --baseline / public_clean):
      >= 2%  -> loud WARNING in the log, continues
      >= 10% -> DATA CHECK FAILED (exit 1), stops publishing and keeps the last good site
  - Rolling 30-day high drop (catches slow multi-day shrinking; max real history drop is 8.20%):
      >= 10% -> loud WARNING in the log, continues
      >= 15% -> DATA CHECK FAILED (exit 1), stops publishing and keeps the last good site"""
import datetime
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = lambda f: os.path.join(HERE, f)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import public_clean

DROP_WARN_FRAC = 0.02       # 2%: loud WARNING (>6x the worst normal refresh drop of 0.30%)
DROP_STOP_FRAC = 0.10       # 10%: stop publishing (>33x normal max; above the 7.38% Farm Property removal)
ROLLING_DAYS = 30
ROLLING_WARN_FRAC = 0.10    # 10% vs 30-day rolling high: loud WARNING (0 false warns in 152 commits; max was 8.20%)
ROLLING_STOP_FRAC = 0.15    # 15% vs 30-day rolling high: stop slow shrinking (0 false stops in 152 commits)
DROP_MIN_BASE = 500
MAX_DUP_FRAC = public_clean.MAX_DUP_FRAC
ALLOWED_DROP_STAGES = {"check_data", "check_data_accept", "publish_site"}


def _parse_iso_day(val, fallback=None):
    if isinstance(val, str) and len(val.strip()) >= 10:
        try:
            return datetime.date.fromisoformat(val.strip()[:10])
        except ValueError:
            pass
    return fallback or datetime.datetime.now(datetime.timezone.utc).date()


def stats_from_text(s):
    _, d = public_clean.parse_acreage_data_js(s)
    L = d["listings"]
    unique_valid, total_rows, invalid_rows, dup_rows = public_clean.listing_counts(L)
    valid_rows = []
    seen_ids = set()
    for r in L:
        if not public_clean.is_valid_listing_row(r):
            continue
        rid = str(r["id"]).strip()
        if rid in seen_ids:
            continue
        seen_ids.add(rid)
        valid_rows.append(r)
    live = [r for r in valid_rows if not r.get("uo")]
    bad_num = sum(
        1 for r in valid_rows for k in ("p", "a", "fair", "gs")
        if isinstance(r.get(k), float) and (math.isnan(r[k]) or math.isinf(r[k]))
    )
    return {
        "listings": unique_valid,
        "rows": total_rows,
        "invalid_rows": invalid_rows,
        "dup_rows": dup_rows,
        "live": len(live),
        "priced": sum(1 for r in live if r.get("fair")),
        "scored": sum(1 for r in live if r.get("gs") is not None),
        "musts": sum(1 for r in live if r.get("gok")),
        "standouts": sum(1 for r in live if r.get("gstar")),
        "bad_numbers": bad_num,
        "bytes": len(s),
        "scanned": d.get("scanned", ""),
    }


def resolve_data_path(path):
    if os.path.isdir(path):
        return os.path.join(path, "acreage-data.js")
    return path


def stats(target_path=None):
    fpath = resolve_data_path(target_path) if target_path else P("acreage-data.js")
    try:
        s = open(fpath, encoding="utf-8").read()
    except OSError as exc:
        raise ValueError(f"could not read {fpath}: {exc.strerror or exc}") from None
    return stats_from_text(s)


def rolling_high_from_good(good, now_day):
    """Return (high_count, high_date_str, clean_history_entries) over the last ROLLING_DAYS days."""
    entries = {}
    if isinstance(good, dict):
        raw_hist = good.get("history")
        if isinstance(raw_hist, list):
            for item in raw_hist:
                if isinstance(item, (list, tuple)) and len(item) >= 2:
                    d_str, cnt = str(item[0])[:10], item[1]
                    if isinstance(cnt, int) and not isinstance(cnt, bool) and cnt > 0:
                        try:
                            dt = datetime.date.fromisoformat(d_str)
                        except ValueError:
                            continue
                        age = (now_day - dt).days
                        if 0 <= age <= ROLLING_DAYS:
                            entries[d_str] = max(entries.get(d_str, 0), cnt)
        g_cnt = good.get("listings")
        if isinstance(g_cnt, int) and not isinstance(g_cnt, bool) and g_cnt > 0:
            g_day = _parse_iso_day(good.get("scanned"), fallback=now_day)
            age = (now_day - g_day).days
            if 0 <= age <= ROLLING_DAYS:
                ds = g_day.isoformat()
                entries[ds] = max(entries.get(ds, 0), g_cnt)
    if not entries:
        return 0, "", []
    hist_list = [[d, entries[d]] for d in sorted(entries)]
    best_d = max(entries, key=lambda d: (entries[d], d))
    return entries[best_d], best_d, hist_list


def check_listing_drop(base_count, now_count, source_label, fails, warnings,
                       warn_frac=DROP_WARN_FRAC, stop_frac=DROP_STOP_FRAC, stop_events=None):
    if not base_count or base_count < DROP_MIN_BASE or now_count >= base_count:
        return
    dropped = base_count - now_count
    frac = dropped / base_count
    pct = frac * 100.0
    if frac >= stop_frac:
        msg = (
            f"listings fell from {base_count:,} to {now_count:,} "
            f"(-{dropped:,}, -{pct:.1f}% vs {source_label}; stop limit {stop_frac * 100:.0f}%) - "
            f"keeping the last good site"
        )
        if stop_events is not None:
            stop_events.append((base_count, now_count, source_label, msg))
        else:
            fails.append(msg)
    elif frac >= warn_frac:
        warnings.append(
            f"WARNING: listings fell from {base_count:,} to {now_count:,} "
            f"(-{dropped:,}, -{pct:.1f}% vs {source_label}; warn at {warn_frac * 100:.0f}%, "
            f"stop at {stop_frac * 100:.0f}%)"
        )


def _fail_plain(reasons):
    print("DATA CHECK FAILED:\n - " + "\n - ".join(reasons))
    sys.exit(1)


def main():
    args = sys.argv[1:]
    accept = False
    baseline_path = None
    target_path = None
    drop_release = None
    drop_log = None
    drop_stage = None
    last_good_path = P("checks/last-good.json")
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--accept":
            accept = True
            i += 1
        elif a == "--baseline" and i + 1 < len(args):
            baseline_path = args[i + 1]
            i += 2
        elif a == "--drop-release" and i + 1 < len(args):
            drop_release = args[i + 1]
            i += 2
        elif a == "--drop-log" and i + 1 < len(args):
            drop_log = args[i + 1]
            i += 2
        elif a == "--drop-stage" and i + 1 < len(args):
            drop_stage = args[i + 1]
            i += 2
        elif a == "--last-good" and i + 1 < len(args):
            last_good_path = args[i + 1]
            i += 2
        elif not a.startswith("-") and target_path is None:
            target_path = a
            i += 1
        else:
            _fail_plain([f"unknown or incomplete option {a!r}"])

    stage = drop_stage or ("check_data_accept" if accept else "check_data")
    if stage not in ALLOWED_DROP_STAGES:
        _fail_plain([f"unknown --drop-stage {stage!r} (allowed: {', '.join(sorted(ALLOWED_DROP_STAGES))})"])

    try:
        now = stats(target_path)
    except ValueError as exc:
        _fail_plain([str(exc)])

    fails = []
    warnings = []
    stop_events = []

    if now["invalid_rows"]:
        fails.append(f"{now['invalid_rows']:,} listing rows are invalid or missing required fields")
    if now["rows"] >= DROP_MIN_BASE and now["dup_rows"] / now["rows"] > MAX_DUP_FRAC:
        fails.append(
            f"{now['dup_rows']:,} duplicate listing IDs in {now['rows']:,} rows "
            f"(only {now['listings']:,} unique valid listings; limit {MAX_DUP_FRAC * 100:.0f}% duplicates)"
        )

    if target_path is None and not fails:
        # Also verify the post-clean public unique listing count so a cleaner drop cannot hide behind raw counts.
        try:
            raw_s = open(P("acreage-data.js"), encoding="utf-8").read()
            _, raw_d = public_clean.parse_acreage_data_js(raw_s)
            rep = {"scrubbed_fields": [], "omitted_fields": [], "dropped_listings": []}
            public_clean.clean_acreage_data(raw_d, report=rep)
            check_listing_drop(
                rep.get("listings_before", 0),
                rep.get("listings_after", 0),
                "public_clean",
                fails,
                warnings,
                stop_events=stop_events,
            )
            now["clean_listings"] = rep.get("listings_after", now["listings"])
        except Exception as exc:
            fails.append(f"could not verify cleaned listing count: {exc}")

    good = None
    if os.path.exists(last_good_path):
        try:
            loaded_good = json.load(open(last_good_path, encoding="utf-8"))
            if isinstance(loaded_good, dict):
                good = loaded_good
            else:
                warnings.append(f"WARNING: ignoring non-object {last_good_path}")
        except Exception as exc:
            warnings.append(f"WARNING: could not read {last_good_path}: {exc}")

    eff_listings = now.get("clean_listings", now["listings"])
    if eff_listings < 2000:
        fails.append(f"only {eff_listings:,} unique valid listings (expected 2,000+)")
    if now["bad_numbers"]:
        fails.append(f"{now['bad_numbers']} prices or scores are not real numbers")
    if now["live"] and now["priced"] / now["live"] < 0.6:
        fails.append(f"only {now['priced']} of {now['live']} blocks have a likely sale price")
    if now["live"] and now["scored"] / now["live"] < 0.8:
        fails.append(f"only {now['scored']} of {now['live']} blocks have a Growth score")
    if not 1 <= now["standouts"] <= 300:
        fails.append(f"{now['standouts']} Standouts (expected 1 to 300)")
    if now["bytes"] > 15_000_000:
        fails.append(f"data file is {now['bytes'] / 1e6:.1f} MB (limit 15)")

    now_day = _parse_iso_day(now.get("scanned"))
    high30, high30_day, hist_entries = rolling_high_from_good(good, now_day)
    good_listings = good.get("listings", 0) if good else 0

    if good:
        check_listing_drop(good_listings, eff_listings, "last-good.json", fails, warnings, stop_events=stop_events)
        if high30 >= DROP_MIN_BASE:
            check_listing_drop(
                high30,
                eff_listings,
                f"30-day high ({high30_day})",
                fails,
                warnings,
                warn_frac=ROLLING_WARN_FRAC,
                stop_frac=ROLLING_STOP_FRAC,
                stop_events=stop_events,
            )

    base_listings = 0
    if baseline_path and os.path.exists(resolve_data_path(baseline_path)):
        try:
            base = stats(baseline_path)
        except ValueError as exc:
            fails.append(f"could not read baseline {baseline_path}: {exc}")
        else:
            base_listings = base.get("listings", 0)
            check_listing_drop(base_listings, eff_listings, "last published site", fails, warnings, stop_events=stop_events)

    # Evaluate one-time drop release if any drop stop fired (never auto-created; works only for exact old/new/date)
    used_rel = None
    if stop_events:
        if not drop_release:
            for _, _, _, msg in stop_events:
                fails.append(msg)
        else:
            # Determine primary step baseline so a genuine step release (good_listings -> eff_listings) also covers
            # a simultaneous 30-day-high stop on the exact same transition.
            step_bases = [ev[0] for ev in stop_events if not ev[2].startswith("30-day high")]
            primary_old = step_bases[0] if step_bases else stop_events[0][0]
            all_match = True
            rel_err = None
            candidate_rel = None
            for ev_old, ev_new, ev_src, _ in stop_events:
                alt_old = primary_old if ev_src.startswith("30-day high") and step_bases else None
                rel, err = public_clean.validate_drop_release_for_change(
                    drop_release, ev_old, ev_new, stage=stage, log_path=drop_log, allow_alt_old=alt_old
                )
                if rel is None:
                    all_match = False
                    rel_err = err
                    break
                candidate_rel = rel
            if all_match and candidate_rel is not None:
                used_rel = candidate_rel
            else:
                fails.append(f"drop release refused: {rel_err}")
                for _, _, _, msg in stop_events:
                    fails.append(msg)

    # Check proportional priced/musts drops (scaled proportionally if a genuine drop release was approved)
    if good:
        scale = (eff_listings / good_listings) if (used_rel and good_listings > 0 and eff_listings < good_listings) else 1.0
        if good.get("musts") and now["musts"] < good["musts"] * 0.5 * scale:
            fails.append(f"blocks ticking the must-haves fell from {good['musts']} to {now['musts']}")
        if good.get("priced") and now["priced"] < good["priced"] * 0.7 * scale:
            fails.append(f"priced blocks fell from {good['priced']} to {now['priced']}")

    if fails:
        for w in warnings:
            print(w, file=sys.stderr)
            print(w)
        _fail_plain(fails)

    if used_rel is not None:
        sources = ", ".join(ev[2] for ev in stop_events)
        public_clean.record_drop_release(used_rel, stage=stage, source_label=sources, log_path=drop_log)
        wmsg = (
            f"WARNING: one-time drop release used ({used_rel['old']:,} -> {used_rel['new']:,} "
            f"on {used_rel['date']} for {sources})"
            + (f" — {used_rel['reason']}" if used_rel.get("reason") else "")
        )
        warnings.append(wmsg)

    for w in warnings:
        print(w, file=sys.stderr)
        print(w)

    if accept:
        day_s = now_day.isoformat()
        if used_rel is not None:
            # Genuine drop accepted: reset 30-day rolling high window to the newly confirmed count
            new_hist = [[day_s, eff_listings]]
        else:
            hmap = {d: c for d, c in hist_entries}
            hmap[day_s] = max(hmap.get(day_s, 0), eff_listings)
            new_hist = [[d, hmap[d]] for d in sorted(hmap)]
        save = {
            "listings": eff_listings,
            "live": now["live"],
            "priced": now["priced"],
            "scored": now["scored"],
            "musts": now["musts"],
            "standouts": now["standouts"],
            "bad_numbers": now["bad_numbers"],
            "bytes": now["bytes"],
            "scanned": now["scanned"],
            "history": new_hist,
        }
        json.dump(save, open(last_good_path, "w", encoding="utf-8"), indent=1)
    print("DATA CHECK PASSED", {k: now[k] for k in ("listings", "priced", "musts", "standouts")})


if __name__ == "__main__":
    main()
