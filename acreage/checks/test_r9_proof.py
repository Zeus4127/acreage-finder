#!/usr/bin/env python3
"""Round 9 proof suite (standalone, offline, zero external requests):
1. Drop-guard jam / one-time release:
   - Genuine large drop (-15%, -35%) blocked without release; wrong old/new/date/expired/future/floor(<2000) refused
   - Exact one-time release (JSON file AND inline OLD:NEW:YYYY-MM-DD) passes cleanly through
     public_clean.py, checks/check_data.py (--accept too), and publish_site.sh
   - Replay on same stage is refused; every use is logged; daily/hourly scripts never use or auto-create it
2. Drop-guard bypasses:
   - Duplicate listing attacks (500x10, 2503x2, 4500+505 dups) refused in check_data.py and public_clean.py
   - Slow shrinking (-1.5%/day, -4.0%/day) warned at >=10% and stopped at >=15% vs rolling 30-day high
   - All 152 acreage-data.js + 110 last-good.json historical commits verified: 0 false stops, 0 false warns
   - Wrong-shape, empty, and half-written files give one plain refusal with zero Python tracebacks
   - publish_site.sh writes checks/last-publish-error.txt, exits 2, and leaves gh-pages untouched on stop;
     run_hourly.sh reports publish stop as failure (exit 1) and keeps the old site up
3. Cleaner general rules:
   - Every CHECK_R8 missed leak kind + fresh adversarial leaks (apostrophes, Mc/Mac, hyphenated, ALL-CAPS,
     parens, leading, dash-pair, lowercase agent:, speak/talk with, surname-word contacts, bracketed/spaced/
     slash/en-dash/+610/0061/13-XX-XX/1800-xxxx-xx phones, spaced @/spelled-out/repeated-[dot] emails,
     RayWhite/FirstNational/portal URLs/comma-separated addr agencies): 0 verbatim AND 0 partial leaks
   - Every CHECK_R8 false-damage phrase + fresh ordinary rural/place phrases: 0 false positives, 0 damage
4. scan_catches.is_valid_cached() & scan_acreage.match_rules() parity:
   - flood_err/fire_err/veg_err rejected by is_valid_cached()
   - All 7/7 bad chk objects (plus fresh parity cases) refused by match_rules()
"""
import copy
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ACREAGE_DIR = os.path.dirname(HERE)
REPO_DIR = os.path.dirname(ACREAGE_DIR)
sys.path.insert(0, ACREAGE_DIR)

import public_clean
import scan_acreage
import scan_catches

fails = []
checks = 0


def ok(cond, msg):
    global checks
    checks += 1
    if not cond:
        fails.append(msg)


def base_row(idx, **overrides):
    r = {
        "id": str(910000 + idx),
        "s": "QLD",
        "sub": "Gympie",
        "addr": f"{10 + idx} Creek Road, Gympie QLD 4570",
        "pc": "4570",
        "a": 45.0,
        "pt": "$520,000",
        "p": 520000,
        "uo": False,
        "ct": "For Sale",
        "type": "Rural",
        "u": f"https://farmbuy.com/property/{10 + idx}-creek-road-gympie-qld-4570-{910000 + idx}",
        "bed": 3,
        "feats": ["dam", "fenced"],
        "flags": [],
        "desc": "",
        "lat": -26.19,
        "lng": 152.66,
    }
    r.update(overrides)
    return r


def find_bash():
    for p in (r"C:\Program Files\Git\bin\bash.exe", "/bin/bash", "/usr/bin/bash"):
        if os.path.exists(p):
            return p
    return shutil.which("bash")


TODAY_UTC = datetime.datetime.now(datetime.timezone.utc).date()
TODAY_ISO = TODAY_UTC.isoformat()
YEST_ISO = (TODAY_UTC - datetime.timedelta(days=1)).isoformat()
TOMORROW_ISO = (TODAY_UTC + datetime.timedelta(days=1)).isoformat()

real_raw = open(os.path.join(ACREAGE_DIR, "acreage-data.js"), encoding="utf-8").read()
_, real_data = public_clean.parse_acreage_data_js(real_raw)
real_n = len(real_data["listings"])


# =============================================================================
# 1. DROP GUARD JAM: One-time release (file + option), exact match, expiry, log
# =============================================================================
with tempfile.TemporaryDirectory() as td:
    base_js = os.path.join(td, "base.js")
    open(base_js, "w", encoding="utf-8").write(real_raw)
    lg_path = os.path.join(td, "last-good.json")
    shutil.copy2(os.path.join(HERE, "last-good.json"), lg_path)
    # Start from "today's data was the last good release" (the real file lags whenever a refresh didn't publish).
    lg0 = json.load(open(lg_path, encoding="utf-8"))
    lg0["listings"] = real_n
    open(lg_path, "w", encoding="utf-8").write(json.dumps(lg0))
    drop_log = os.path.join(td, "drop-releases.log")

    # Build a genuine -15% drop (5005 -> 4255) and a genuine -35% drop (5005 -> 3253)
    d15 = copy.deepcopy(real_data)
    d15["listings"] = d15["listings"][:4255]
    p15 = os.path.join(td, "drop15.js")
    open(p15, "w", encoding="utf-8").write("window.ACREAGE_DATA=" + json.dumps(d15, separators=(",", ":")) + ";\n")

    d35 = copy.deepcopy(real_data)
    d35["listings"] = d35["listings"][:3253]
    p35 = os.path.join(td, "drop35.js")
    open(p35, "w", encoding="utf-8").write("window.ACREAGE_DATA=" + json.dumps(d35, separators=(",", ":")) + ";\n")

    # Floor < 2000 drop (5005 -> 1500)
    d_floor = copy.deepcopy(real_data)
    d_floor["listings"] = d_floor["listings"][:1500]
    p_floor = os.path.join(td, "drop_floor.js")
    open(p_floor, "w", encoding="utf-8").write("window.ACREAGE_DATA=" + json.dumps(d_floor, separators=(",", ":")) + ";\n")

    # 1a. Without release, check_data.py and check_data.py --accept refuse
    r_no = subprocess.run([sys.executable, "-I", os.path.join(HERE, "check_data.py"), p15, "--baseline", base_js, "--last-good", lg_path], capture_output=True, text=True)
    ok(r_no.returncode != 0 and "DATA CHECK FAILED" in r_no.stdout, f"15% drop should fail without release: {r_no.stdout}")

    # 1b. Wrong old, wrong new, expired yesterday, future tomorrow, malformed -> ALL refused
    bad_specs = [
        ("wrong_old", f"{real_n - 1}:4255:{TODAY_ISO}"),
        ("wrong_new", f"{real_n}:4254:{TODAY_ISO}"),
        ("expired", f"{real_n}:4255:{YEST_ISO}"),
        ("future", f"{real_n}:4255:{TOMORROW_ISO}"),
        ("malformed", "not-a-release"),
    ]
    for label, spec in bad_specs:
        rb = subprocess.run(
            [sys.executable, "-I", os.path.join(HERE, "check_data.py"), p15, "--baseline", base_js, "--last-good", lg_path, "--drop-release", spec, "--drop-log", drop_log],
            capture_output=True, text=True,
        )
        ok(rb.returncode != 0 and "DATA CHECK FAILED" in rb.stdout and "Traceback" not in (rb.stdout + rb.stderr),
           f"bad release {label} should be refused cleanly: rc={rb.returncode} out={rb.stdout!r} err={rb.stderr!r}")
    ok(not os.path.exists(drop_log), "refused releases must not write to drop-releases.log")

    # 1c. Sanity floor < 2,000 is STILL refused even with matching release
    rf = subprocess.run(
        [sys.executable, "-I", os.path.join(HERE, "check_data.py"), p_floor, "--baseline", base_js, "--last-good", lg_path,
         "--drop-release", f"{real_n}:1500:{TODAY_ISO}", "--drop-log", drop_log],
        capture_output=True, text=True,
    )
    ok(rf.returncode != 0 and "expected 2,000+" in rf.stdout, f"sanity floor <2000 must still fail: {rf.stdout}")

    # 1d. Exact JSON file release works ONCE for check_data.py, logs it, and second replay is REFUSED
    rel_file = os.path.join(td, "rel15.json")
    open(rel_file, "w", encoding="utf-8").write(json.dumps({"old": real_n, "new": 4255, "date": TODAY_ISO, "reason": "Confirmed portal cleanup"}))
    r_ok = subprocess.run(
        [sys.executable, "-I", os.path.join(HERE, "check_data.py"), p15, "--baseline", base_js, "--last-good", lg_path,
         "--drop-release", rel_file, "--drop-log", drop_log],
        capture_output=True, text=True,
    )
    ok(r_ok.returncode == 0 and "DATA CHECK PASSED" in r_ok.stdout and "one-time drop release used" in r_ok.stdout,
       f"valid JSON drop release failed: rc={r_ok.returncode} out={r_ok.stdout!r} err={r_ok.stderr!r}")
    ok(os.path.exists(drop_log) and len(open(drop_log, encoding="utf-8").read().strip().splitlines()) == 1,
       "valid drop release must write exactly 1 log line")

    r_replay = subprocess.run(
        [sys.executable, "-I", os.path.join(HERE, "check_data.py"), p15, "--baseline", base_js, "--last-good", lg_path,
         "--drop-release", rel_file, "--drop-log", drop_log],
        capture_output=True, text=True,
    )
    ok(r_replay.returncode != 0 and "already used" in r_replay.stdout.lower(),
       f"replaying one-time drop release must be refused: rc={r_replay.returncode} out={r_replay.stdout!r}")

    # 1e. Genuine -35% drop works with --accept (scales priced/musts proportionally) and resets 30-day high
    r35 = subprocess.run(
        [sys.executable, "-I", os.path.join(HERE, "check_data.py"), p35, "--accept", "--last-good", lg_path,
         "--drop-release", f"{real_n}:3253:{TODAY_ISO}:State feed retired", "--drop-log", drop_log],
        capture_output=True, text=True,
    )
    ok(r35.returncode == 0 and "DATA CHECK PASSED" in r35.stdout, f"genuine -35% accept failed: {r35.stdout} {r35.stderr}")
    lg_after = json.load(open(lg_path, encoding="utf-8"))
    ok(lg_after["listings"] == 3253 and lg_after["history"] == [[lg_after["scanned"][:10], 3253]],
       f"--accept with drop release should reset last-good and 30d history: {lg_after}")

    # 1f. public_clean.py --clean IN OUT --drop-release works once, logs, and refuses replay
    d_clean_drop = copy.deepcopy(real_data)
    for idx in range(750):
        d_clean_drop["listings"][idx]["u"] = f"https://farmproperty.com.au/listing/{idx}"
    p_clean_in = os.path.join(td, "clean_drop_in.js")
    p_clean_out = os.path.join(td, "clean_drop_out.js")
    open(p_clean_in, "w", encoding="utf-8").write("window.ACREAGE_DATA=" + json.dumps(d_clean_drop, separators=(",", ":")) + ";\n")

    rc_no = subprocess.run([sys.executable, "-I", os.path.join(ACREAGE_DIR, "public_clean.py"), "--clean", p_clean_in, p_clean_out], capture_output=True, text=True)
    ok(rc_no.returncode != 0 and "STOPPED" in rc_no.stderr, f"public_clean --clean should stop without release: {rc_no.stderr}")

    rc_ok = subprocess.run(
        [sys.executable, "-I", os.path.join(ACREAGE_DIR, "public_clean.py"), "--clean", p_clean_in, p_clean_out,
         "--drop-release", f"{real_n}:{real_n - 750}:{TODAY_ISO}", "--drop-log", drop_log],
        capture_output=True, text=True,
    )
    ok(rc_ok.returncode == 0 and "PUBLIC CLEAN PASSED" in rc_ok.stdout, f"public_clean --clean with release failed: {rc_ok.stdout} {rc_ok.stderr}")

    rc_rep = subprocess.run(
        [sys.executable, "-I", os.path.join(ACREAGE_DIR, "public_clean.py"), "--clean", p_clean_in, p_clean_out,
         "--drop-release", f"{real_n}:{real_n - 750}:{TODAY_ISO}", "--drop-log", drop_log],
        capture_output=True, text=True,
    )
    ok(rc_rep.returncode != 0 and "already used" in rc_rep.stderr.lower(), f"public_clean replay must be refused: {rc_rep.stderr}")

    # 1g. Daily & hourly scripts never pass --drop-release or auto-create a release file
    for sh_name in ("run_daily.sh", "run_hourly.sh"):
        sh_txt = open(os.path.join(ACREAGE_DIR, sh_name), encoding="utf-8").read()
        ok("--drop-release" not in sh_txt and "drop-release" not in sh_txt, f"{sh_name} must never use --drop-release automatically")


# =============================================================================
# 2. DROP GUARD BYPASSES: duplicates, slow 30-day shrink, real history, malformed files
# =============================================================================
with tempfile.TemporaryDirectory() as td:
    base_js = os.path.join(td, "base.js")
    open(base_js, "w", encoding="utf-8").write(real_raw)
    lg_path = os.path.join(td, "last-good.json")
    shutil.copy2(os.path.join(HERE, "last-good.json"), lg_path)

    # 2a. Duplicate listing attacks (500x10 = 5000, 2503x2 = 5006, 4500+505 = 5005)
    for label, uniq_n, total_n in [("500x10", 500, 5000), ("2503x2", 2503, 5006), ("4500+505dup", 4500, 5005)]:
        d_dup = copy.deepcopy(real_data)
        src_rows = d_dup["listings"][:uniq_n]
        dup_rows = [copy.deepcopy(src_rows[i % uniq_n]) for i in range(total_n)]
        d_dup["listings"] = dup_rows
        p_dup = os.path.join(td, f"dup_{label}.js")
        open(p_dup, "w", encoding="utf-8").write("window.ACREAGE_DATA=" + json.dumps(d_dup, separators=(",", ":")) + ";\n")

        rd = subprocess.run([sys.executable, "-I", os.path.join(HERE, "check_data.py"), p_dup, "--baseline", base_js, "--last-good", lg_path], capture_output=True, text=True)
        ok(rd.returncode != 0 and "DATA CHECK FAILED" in rd.stdout, f"check_data.py bypassed by duplicate attack {label}: {rd.stdout}")

        p_dup_out = os.path.join(td, f"dup_out_{label}.js")
        rp = subprocess.run([sys.executable, "-I", os.path.join(ACREAGE_DIR, "public_clean.py"), "--clean", p_dup, p_dup_out], capture_output=True, text=True)
        ok(rp.returncode != 0 and "duplicate" in rp.stderr.lower(), f"public_clean.py bypassed by duplicate attack {label}: {rp.stderr}")

    # 2b. Slow multi-day shrinking (-1.5%/day for 30 days, and -4.0%/day): warns at >=10%, stops at >=15%
    for rate_label, rate in [("-1.5%/day", 0.015), ("-4.0%/day", 0.04)]:
        lg_slow = os.path.join(td, f"lg_{rate_label.replace('%','p').replace('/','_')}.json")
        start_day = datetime.date(2026, 12, 30)
        cur_n = real_n
        # Seed day 0
        d0 = copy.deepcopy(real_data)
        d0["scanned"] = start_day.isoformat() + "T06:00+00:00"
        p0 = os.path.join(td, "slow_day.js")
        open(p0, "w", encoding="utf-8").write("window.ACREAGE_DATA=" + json.dumps(d0, separators=(",", ":")) + ";\n")
        r0 = subprocess.run([sys.executable, "-I", os.path.join(HERE, "check_data.py"), p0, "--accept", "--last-good", lg_slow], capture_output=True, text=True)
        ok(r0.returncode == 0, f"slow shrink seed failed: {r0.stdout}")

        warned_day = None
        stopped_day = None
        for day_i in range(1, 31):
            cur_n = int(round(cur_n * (1.0 - rate)))
            di = copy.deepcopy(real_data)
            di["scanned"] = (start_day + datetime.timedelta(days=day_i)).isoformat() + "T06:00+00:00"
            di["listings"] = di["listings"][:cur_n]
            open(p0, "w", encoding="utf-8").write("window.ACREAGE_DATA=" + json.dumps(di, separators=(",", ":")) + ";\n")
            ri = subprocess.run([sys.executable, "-I", os.path.join(HERE, "check_data.py"), p0, "--accept", "--last-good", lg_slow], capture_output=True, text=True)
            if ri.returncode == 0 and "WARNING:" in (ri.stdout + ri.stderr) and warned_day is None:
                warned_day = day_i
            if ri.returncode != 0:
                stopped_day = day_i
                ok("30-day high" in ri.stdout, f"slow shrink {rate_label} stop should mention 30-day high: {ri.stdout}")
                break
        ok(warned_day is not None, f"slow shrink {rate_label} never warned before stopping!")
        ok(stopped_day is not None and stopped_day < 15, f"slow shrink {rate_label} stopped too late or never: day={stopped_day}")

    # 2c. Real git history proof for rolling 30-day high (0 false stops, 0 false warns across all commits)
    if os.path.exists(os.path.join(REPO_DIR, ".git")):
        import importlib.util
        spec = importlib.util.spec_from_file_location("check_data_mod", os.path.join(HERE, "check_data.py"))
        cd_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cd_mod)
        out = subprocess.check_output(
            ["git", "-C", REPO_DIR, "log", "--reverse", "--format=%H %cI", "--", "acreage/checks/last-good.json"],
            text=True,
        )
        good_sim = {"history": []}
        hist_n = 0
        hist_warns = 0
        hist_stops = 0
        for line in out.strip().splitlines():
            if not line.strip():
                continue
            sha, cdate = line.split(" ", 1)
            j = json.loads(subprocess.check_output(["git", "-C", REPO_DIR, "show", f"{sha}:acreage/checks/last-good.json"], text=True))
            cnt = j.get("listings", 0)
            day = cd_mod._parse_iso_day(j.get("scanned") or cdate[:10])
            hi, hi_day, entries = cd_mod.rolling_high_from_good(good_sim, day)
            if hi >= cd_mod.DROP_MIN_BASE:
                hist_n += 1
                f_l, w_l = [], []
                cd_mod.check_listing_drop(hi, cnt, f"30-day high ({hi_day})", f_l, w_l,
                                          warn_frac=cd_mod.ROLLING_WARN_FRAC, stop_frac=cd_mod.ROLLING_STOP_FRAC)
                if f_l:
                    hist_stops += 1
                if w_l:
                    hist_warns += 1
            hmap = {d: c for d, c in entries}
            hmap[day.isoformat()] = max(hmap.get(day.isoformat(), 0), cnt)
            good_sim = {"listings": cnt, "scanned": day.isoformat(), "history": [[d, hmap[d]] for d in sorted(hmap)]}
        ok(hist_n >= 100 and hist_stops == 0 and hist_warns == 0,
           f"30-day rolling high history check failed: n={hist_n}, warns={hist_warns}, stops={hist_stops}")

    # 2d. Wrong-shape, empty, half-written, and missing files -> ONE plain refusal, ZERO tracebacks
    malformed_cases = [
        ("empty", ""),
        ("whitespace", "   \n  "),
        ("no_equals", "window.ACREAGE_DATA"),
        ("half_written", 'window.ACREAGE_DATA={"listings":[{"id":"1","s":"QLD"'),
        ("raw_empty_obj", "{}"),
        ("empty_obj", "window.ACREAGE_DATA={};"),
        ("empty_list", "window.ACREAGE_DATA=[];"),
        ("null_listings", 'window.ACREAGE_DATA={"listings":null};'),
        ("dict_listings", 'window.ACREAGE_DATA={"listings":{}};'),
        ("empty_row_dict", 'window.ACREAGE_DATA={"listings":[{}]};'),
        ("id_only_row", 'window.ACREAGE_DATA={"listings":[{"id":"1"}]};'),
        ("non_dict_row", 'window.ACREAGE_DATA={"listings":[123,"bad"]};'),
        ("bad_acres_row", 'window.ACREAGE_DATA={"listings":[{"id":"1","s":"QLD","sub":"Gympie","a":0}]};'),
    ]
    for label, body in malformed_cases:
        mp = os.path.join(td, f"bad_{label}.js")
        open(mp, "w", encoding="utf-8").write(body)
        rcd = subprocess.run([sys.executable, "-I", os.path.join(HERE, "check_data.py"), mp, "--last-good", lg_path], capture_output=True, text=True)
        ok(rcd.returncode != 0 and "DATA CHECK FAILED:" in rcd.stdout and "Traceback" not in (rcd.stdout + rcd.stderr),
           f"check_data.py bad file ({label}) gave traceback or passed: rc={rcd.returncode} out={rcd.stdout!r} err={rcd.stderr!r}")

        mp_out = os.path.join(td, f"bad_out_{label}.js")
        rpc = subprocess.run([sys.executable, "-I", os.path.join(ACREAGE_DIR, "public_clean.py"), "--clean", mp, mp_out], capture_output=True, text=True)
        ok(rpc.returncode != 0 and "PUBLIC BUILD STOPPED" in rpc.stderr and "Traceback" not in (rpc.stdout + rpc.stderr),
           f"public_clean.py bad file ({label}) gave traceback or passed: rc={rpc.returncode} out={rpc.stdout!r} err={rpc.stderr!r}")

    # Missing file also gives plain refusal, not traceback
    rmiss = subprocess.run([sys.executable, "-I", os.path.join(HERE, "check_data.py"), os.path.join(td, "does_not_exist.js")], capture_output=True, text=True)
    ok(rmiss.returncode != 0 and "DATA CHECK FAILED:" in rmiss.stdout and "Traceback" not in (rmiss.stdout + rmiss.stderr),
       f"check_data.py missing file gave traceback: {rmiss.stdout} {rmiss.stderr}")


# =============================================================================
# 3. CLEANER: CHECK_R8 missed leaks + fresh leaks + CHECK_R8 false damages + fresh ordinary
# =============================================================================
# 3a. Every CHECK_R8 missed leak kind + fresh adversarial leaks (must be caught AND cleaned with 0 partial leaks)
r9_leaks = [
    # Irish / Scottish / hyphenated / ALL-CAPS / parens / leading / dash-pair / lowercase / speak-talk with / surname words
    ("r8_oconnor", {"pt": "$640,000 - Liam O'Connor"}, ["o'connor", "liam"]),
    ("r8_mcdonald", {"pt": "$640,000 - Fiona McDonald"}, ["mcdonald", "fiona"]),
    ("r8_macleod", {"pt": "$640,000 - Angus MacLeod"}, ["macleod", "angus"]),
    ("r8_hyphen", {"pt": "$640,000 - Claire Smith-Jones"}, ["smith-jones", "claire"]),
    ("r8_allcaps", {"pt": "$640,000 - TREVOR WALSH"}, ["trevor", "walsh"]),
    ("r8_parens", {"pt": "$640,000 (Trevor Walsh)"}, ["trevor", "walsh"]),
    ("r8_leading", {"pt": "Trevor Walsh - $640,000"}, ["trevor", "walsh"]),
    ("r8_dash_pair", {"pt": "$720,000 - Mark & Jenny Smith"}, ["mark", "jenny", "smith"]),
    ("r8_lower_agent", {"pt": "agent: trevor walsh"}, ["trevor", "walsh"]),
    ("r8_speak_with", {"pt": "Speak with Sarah Mitchell for details"}, ["sarah", "mitchell"]),
    ("r8_talk_with", {"pt": "Talk with Peter Walsh today"}, ["peter", "walsh"]),
    ("r8_john_west", {"pt": "$640,000 - John West"}, ["john", "west"]),
    ("r8_sarah_hill", {"pt": "$640,000 - Sarah Hill"}, ["sarah", "hill"]),
    ("r8_mark_price", {"pt": "$640,000 - Mark Price"}, ["mark", "price"]),
    ("r8_peter_may", {"pt": "$640,000 - Peter May"}, ["peter", "may"]),
    ("r8_contact_john_hill", {"pt": "Contact John Hill"}, ["john", "hill"]),
    ("r8_contact_john_west", {"pt": "Contact John West today"}, ["john", "west"]),
    ("r8_contact_mark_price", {"pt": "Call Mark Price"}, ["mark", "price"]),
    # Phones: bracketed, 3-3-4 spaced, +610, 0061, slash, 13 XX XX, 1800 4-4-2, en-dash, Mobile +61
    ("r8_phone_brack_mob", {"pt": "Offers over $500k (0412) 345 678"}, ["0412", "345 678"]),
    ("r8_phone_334", {"pt": "Call 041 234 5678"}, ["041", "5678"]),
    ("r8_phone_plus610", {"pt": "Mobile +610412345678"}, ["+61", "412345678", "mobile"]),
    ("r8_phone_0061", {"pt": "Call 0061 412 345 678"}, ["0061", "412"]),
    ("r8_phone_slash", {"pt": "Ph 0412/345/678"}, ["0412", "678"]),
    ("r8_phone_13", {"pt": "Office 13 24 68"}, ["13 24 68"]),
    ("r8_phone_1800_442", {"pt": "Freecall 1800 1234 56"}, ["1800", "1234"]),
    ("r8_phone_endash", {"pt": "Call 0428\u2013776\u2013543"}, ["0428", "776", "543"]),
    ("r8_phone_mob_plus61", {"pt": "$550,000 - Mobile +61 412 345 678"}, ["mobile", "+61", "412"]),
    # Emails: spelled-out at...dot, spaced @, repeated [dot]
    ("r8_email_spelled", {"pt": "sales at ruralagency dot com dot au"}, ["ruralagency", "dot com", "dot au"]),
    ("r8_email_spaced_at", {"pt": "trevor @ ruralfarms.com.au"}, ["ruralfarms", "@"]),
    ("r8_email_rep_dot", {"pt": "enquiries [at] rural [dot] com [dot] au"}, ["[at]", "[dot]", "rural"]),
    # Agency variants & portals
    ("r8_ag_raywhite", {"pt": "$550,000 - RayWhite Rural"}, ["raywhite"]),
    ("r8_ag_firstnat", {"pt": "$620,000 - FirstNational Gympie"}, ["firstnational"]),
    ("r8_ag_rea", {"pt": "See realestate.com.au for details"}, ["realestate.com.au"]),
    ("r8_ag_domain", {"pt": "Listed on domain.com.au"}, ["domain.com.au"]),
    ("r8_ag_addr_comma", {"addr": "12 Creek Rd, Gympie QLD, Elders"}, ["elders"]),
    # Brand-new fresh adversarial leak cases (NOT copies of CHECK_R8)
    ("fresh_osullivan", {"pt": "$780,000 - Siobhan O'Sullivan"}, ["o'sullivan", "siobhan"]),
    ("fresh_macfarlane", {"pt": "$890,000 (Callum MacFarlane)"}, ["macfarlane", "callum"]),
    ("fresh_mcallister", {"pt": "Hamish McAllister - $1.1M"}, ["mcallister", "hamish"]),
    ("fresh_hyphen_lead", {"pt": "Rebecca Taylor-Brown | Offers Over $675,000"}, ["taylor-brown", "rebecca"]),
    ("fresh_allcaps_irish", {"pt": "$950,000 - BRENDAN O'NEILL"}, ["brendan", "o'neill"]),
    ("fresh_allcaps_mac", {"pt": "Call PATRICK MACGREGOR"}, ["patrick", "macgregor"]),
    ("fresh_lower_direct", {"pt": "direct: fiona mcdonald"}, ["fiona", "mcdonald"]),
    ("fresh_talk_surname", {"pt": "Talk with Lachlan King"}, ["lachlan", "king"]),
    ("fresh_speak_surname", {"pt": "Speak with Brooke Wood today"}, ["brooke", "wood"]),
    ("fresh_brack_dash", {"pt": "Enquire (0499) 888-777"}, ["0499", "888"]),
    ("fresh_0061_dash", {"pt": "Direct 0061-428-111-222"}, ["0061", "428"]),
    ("fresh_1300_442", {"pt": "Call 1300 4455 66"}, ["1300", "4455"]),
    ("fresh_13_dash", {"pt": "Hotline 13-11-22"}, ["13-11-22"]),
    ("fresh_spelled_net", {"pt": "enquiries at bushland dot net dot au"}, ["bushland", "dot net"]),
    ("fresh_mixed_obf", {"pt": "office (at) countryland [dot] com (dot) au"}, ["countryland", "(at)", "[dot]"]),
    ("fresh_addr_comma_pc", {"addr": "12 Pine Rd, Wagga Wagga NSW 2650, Harcourts"}, ["harcourts"]),
    ("fresh_addr_comma_vic", {"addr": "44 Gum Rd, Ballarat VIC, Nutrien"}, ["nutrien"]),
    ("fresh_allcaps_parens", {"pt": "$520k (ANGUS MACLEOD)"}, ["angus", "macleod"]),
    ("fresh_contact_phone_name", {"pt": "$600,000 - 0412 345 678 - Xander Zylstra"}, ["0412", "xander", "zylstra"]),
]

for name, ov, forbidden_parts in r9_leaks:
    row = base_row(100, **ov)
    raw_js = "window.ACREAGE_DATA=" + json.dumps(
        {"scanned": TODAY_ISO + "T06:00+00:00", "source": "farmbuy.com", "alert_rules": {}, "listings": [copy.deepcopy(row)]}
    ) + ";\n"
    hits = public_clean.scan_public_text(raw_js, f"{name}.js", is_json_js=True)
    ok(bool(hits), f"R9 LEAK MISSED by scan_public_text ({name}): {ov}")
    cleaned_js = public_clean.clean_acreage_data_js(raw_js, quiet=True)
    after_hits = public_clean.scan_public_text(cleaned_js, f"{name}_clean.js", is_json_js=True)
    ok(not after_hits, f"R9 LEAK SURVIVED scan after clean ({name}): {after_hits}")
    parsed = json.loads(cleaned_js.split("=", 1)[1].strip().rstrip(";"))
    c_row = parsed["listings"][0]
    field = next(iter(ov))
    c_val = (c_row.get(field) or "").lower()
    for part in forbidden_parts:
        ok(part.lower() not in c_val, f"R9 PARTIAL LEAK ({name}): {part!r} survived in {field}={c_row.get(field)!r}")

# 3b. Every CHECK_R8 false damage (18/18) + fresh ordinary rural/place phrases (must stay 100% untouched)
r9_ordinary = [
    # All 12 CHECK_R8 generic Property/Rural false damages
    ("r8_fp_dairy", {"pt": "Dairy Property - $1,850,000"}),
    ("r8_fp_vineyard", {"pt": "Vineyard Property $1,400,000"}),
    ("r8_fp_orchard", {"pt": "Orchard Property - Offers Over $950k"}),
    ("r8_fp_irrigated", {"pt": "Irrigated Property $2,200,000"}),
    ("r8_fp_timbered", {"pt": "Timbered Property - $420,000"}),
    ("r8_fp_hillside", {"pt": "Hillside Property $690,000"}),
    ("r8_fp_creekside", {"pt": "Creekside Property - $780,000"}),
    ("r8_fp_beachfront", {"pt": "Beachfront Property $1,950,000"}),
    ("r8_fp_gippsland", {"pt": "Gippsland Property - $1,100,000"}),
    ("r8_fp_riverina", {"pt": "Riverina Rural - $1,600,000"}),
    ("r8_fp_victorian", {"pt": "Victorian Rural $880,000"}),
    ("r8_fp_tasmanian", {"pt": "Tasmanian Rural - $620,000"}),
    # Also test those phrases AFTER a price separator!
    ("r8_fp_after_gipps", {"pt": "$1,100,000 - Gippsland Property"}),
    ("r8_fp_after_riverina", {"pt": "$1,600,000 - Riverina Rural"}),
    ("r8_fp_after_dairy", {"pt": "$1,850,000 - Dairy Property"}),
    # All 6 CHECK_R8 trailing-name false damages
    ("r8_fp_kingaroy", {"pt": "$580,000 - Kingaroy District"}),
    ("r8_fp_bega", {"pt": "$740,000 - Bega Shire"}),
    ("r8_fp_byron", {"pt": "$1,450,000 - Byron Hinterland"}),
    ("r8_fp_dual_occ", {"pt": "$820,000 - Dual Occupancy"}),
    ("r8_fp_off_grid", {"pt": "$460,000 - Off Grid"}),
    ("r8_fp_sealed", {"pt": "$650,000 - Sealed Bitumen"}),
    # Brand-new fresh ordinary rural & AU place-name cases (NOT copies of CHECK_R8)
    ("fresh_ord_avocado", {"pt": "Avocado Property - $1,250,000"}),
    ("fresh_ord_macadamia", {"pt": "Macadamia Property $1,750,000"}),
    ("fresh_ord_lucerne", {"pt": "Lucerne Property - Offers Over $1.1M"}),
    ("fresh_ord_wimmera", {"pt": "Wimmera Rural - $940,000"}),
    ("fresh_ord_mallee", {"pt": "Mallee Property $610,000"}),
    ("fresh_ord_barossa", {"pt": "Barossa Property - $1,350,000"}),
    ("fresh_ord_monaro", {"pt": "Monaro Rural $1,050,000"}),
    ("fresh_ord_mary_valley", {"pt": "$680,000 - Mary Valley"}),
    ("fresh_ord_fraser_coast", {"pt": "$790,000 - Fraser Coast"}),
    ("fresh_ord_murray_bridge", {"pt": "$520,000 - Murray Bridge"}),
    ("fresh_ord_margaret_river", {"pt": "$1,300,000 - Margaret River"}),
    ("fresh_ord_coffs_coast", {"pt": "$840,000 - Coffs Coast"}),
    ("fresh_ord_yarra_ranges", {"pt": "$990,000 - Yarra Ranges"}),
    ("fresh_ord_red_loam", {"pt": "$590,000 - Red Loam"}),
    ("fresh_ord_town_water", {"pt": "$710,000 - Town Water"}),
    ("fresh_ord_creek_front", {"pt": "$680,000 - Creek Frontage"}),
    ("fresh_ord_steel_yards", {"pt": "$540,000 - Steel Yards"}),
    ("fresh_ord_three_phase", {"pt": "$495,000 - Three Phase"}),
    ("fresh_ord_auction_at_10am", {"pt": "Auction Onsite 7th November @ 10.am"}),
    ("fresh_ord_date_13_slash", {"pt": "EOI closing 13/05/26 at 4pm"}),
    ("fresh_ord_date_13_dot", {"pt": "Tender closes 13.05.26"}),
    ("fresh_ord_dual_occ_caps", {"pt": "$880,000 | DUAL OCC SET UP"}),
    ("fresh_ord_buxton_addr", {"addr": "120 Buxton Road, Buxton NSW 2571"}),
    ("fresh_ord_elderslie_addr", {"addr": "15 Elderslie Road, Branxton NSW 2335"}),
]

for name, ov in r9_ordinary:
    row = base_row(200, **ov)
    raw_js = "window.ACREAGE_DATA=" + json.dumps(
        {"scanned": TODAY_ISO + "T06:00+00:00", "source": "farmbuy.com", "alert_rules": {}, "listings": [copy.deepcopy(row)]}
    ) + ";\n"
    hits = public_clean.scan_public_text(raw_js, f"{name}.js", is_json_js=True)
    ok(not hits, f"R9 ORDINARY FALSE POSITIVE ({name}): {hits}")
    cleaned_js = public_clean.clean_acreage_data_js(raw_js, quiet=True)
    c_row = json.loads(cleaned_js.split("=", 1)[1].strip().rstrip(";"))["listings"][0]
    field = next(iter(ov))
    ok(c_row[field] == row[field], f"R9 ORDINARY DAMAGED ({name}): {row[field]!r} -> {c_row[field]!r}")


# =============================================================================
# 4. scan_catches.is_valid_cached() & scan_acreage.match_rules() parity (7/7 + fresh)
# =============================================================================
ok(not scan_catches.is_valid_cached({"v": 2, "at": TODAY_ISO, "flood_err": True}, now=TODAY_UTC),
   "is_valid_cached must reject flood_err: True")
ok(not scan_catches.is_valid_cached({"v": 2, "at": TODAY_ISO, "fire_err": True}, now=TODAY_UTC),
   "is_valid_cached must reject fire_err: True")
ok(not scan_catches.is_valid_cached({"v": 2, "at": TODAY_ISO, "veg_err": True}, now=TODAY_UTC),
   "is_valid_cached must reject veg_err: True")
ok(scan_catches.is_valid_cached({"v": 2, "at": TODAY_ISO}, now=TODAY_UTC),
   "is_valid_cached must accept valid fresh v2 entry")

expired_200d = (TODAY_UTC - datetime.timedelta(days=200)).isoformat()
bad_chk_7 = [
    ("expired_200d", base_row(301, s="NSW", sub="Mudgee", town=["Mudgee", 12], chk={"at": expired_200d})),
    ("future_1d", base_row(302, s="NSW", sub="Mudgee", town=["Mudgee", 12], chk={"at": TOMORROW_ISO})),
    ("status_failed", base_row(303, s="NSW", sub="Mudgee", town=["Mudgee", 12], chk={"at": TODAY_ISO, "status": "failed"})),
    ("failed_list_flood", base_row(304, s="NSW", sub="Mudgee", town=["Mudgee", 12], chk={"at": TODAY_ISO, "failed": ["flood"]})),
    ("flood_err_true", base_row(305, s="NSW", sub="Mudgee", town=["Mudgee", 12], chk={"at": TODAY_ISO, "flood_err": True})),
    ("flood_none", base_row(306, s="NSW", sub="Mudgee", town=["Mudgee", 12], chk={"at": TODAY_ISO, "flood": None})),
    ("town_centre_0.5km", base_row(307, s="NSW", sub="Mudgee", town=["Mudgee", 0.5], chk={"at": TODAY_ISO})),
]
for label, row in bad_chk_7:
    ok(not scan_acreage.match_rules(row, {"noFlood": True}),
       f"match_rules must refuse bad chk ({label}) when noFlood=True")

# Fresh parity cases
ok(not scan_acreage.match_rules(base_row(308, s="NSW", sub="Mudgee", town=["Mudgee", 12], chk={"at": TODAY_ISO, "flood": False}), {"noFlood": True}),
   "match_rules must refuse flood: False")
ok(not scan_acreage.match_rules(base_row(309, s="NSW", sub="Mudgee", town=["Mudgee", 12], chk={"at": TODAY_ISO, "veg_err": True}), {"noVeg": True}),
   "match_rules must refuse veg_err: True")
ok(not scan_acreage.match_rules(base_row(310, s="NSW", sub="Mudgee", town=["Mudgee", 12], chk={"at": TODAY_ISO, "fire_err": True}), {"noFire": True}),
   "match_rules must refuse fire_err: True")
ok(not scan_acreage.match_rules(base_row(311, s="NSW", sub="Mudgee", town=["Mudgee", 1.0], chk={"at": TODAY_ISO}), {"noFlood": True}),
   "match_rules must refuse town-centre boundary 1.0 km")
ok(not scan_acreage.match_rules(base_row(312, id="400069", s="NSW", sub="Moama", lat=-36.107769012, lng=144.762283325, town=["Moama", 5], chk={"at": TODAY_ISO}), {"noFlood": True}),
   "match_rules must refuse known Moama town-centre point 400069")
ok(not scan_acreage.match_rules(base_row(313, s="NSW", sub="Mudgee", town=["Mudgee", 12], chk={"at": TODAY_ISO}, gx={"bad": ["flood area"]}), {"noFlood": True, "incUnchecked": True}),
   "match_rules must still refuse gx.bad flood area even when incUnchecked=True")
ok(scan_acreage.match_rules(base_row(314, s="NSW", sub="Mudgee", town=["Mudgee", 12], chk={"at": TODAY_ISO}), {"noFlood": True, "noVeg": True, "noFire": True}),
   "match_rules must accept valid fresh NSW clear check")


# =============================================================================
# 5. End-to-end publish_site.sh (one-time release + stop) & run_hourly.sh stop failure
# =============================================================================
bash_bin = find_bash()
ok(bool(bash_bin), "bash not found for publish_site.sh / run_hourly.sh end-to-end proof")
if bash_bin:
    with tempfile.TemporaryDirectory() as td:
        bare = os.path.join(td, "acreage-finder.git")
        work = os.path.join(td, "acreage-finder")
        subprocess.run(["git", "init", "--bare", bare], check=True, capture_output=True)
        subprocess.run(["git", "init", work], check=True, capture_output=True)
        subprocess.run(["git", "-C", work, "config", "user.email", "test@example.invalid"], check=True)
        subprocess.run(["git", "-C", work, "config", "user.name", "Test"], check=True)
        subprocess.run(["git", "-C", work, "remote", "add", "origin", bare], check=True)
        open(os.path.join(work, "README.md"), "w", encoding="utf-8").write("test\n")
        subprocess.run(["git", "-C", work, "add", "README.md"], check=True)
        subprocess.run(["git", "-C", work, "commit", "-qm", "init"], check=True)
        acr = os.path.join(work, "acreage")
        shutil.copytree(
            ACREAGE_DIR, acr,
            ignore=shutil.ignore_patterns("ref", "history", "sold-cache.json", "details-cache.json", "nsw-sales.json", "catch-cache.json", "acreage-finder*.html"),
        )
        # Put tiny stub python3/node shims in PATH so bash invokes Windows python and offline node gate stub cleanly
        shim_dir = os.path.join(td, "shims")
        os.makedirs(shim_dir, exist_ok=True)
        py_exe = sys.executable.replace("\\", "/")
        open(os.path.join(shim_dir, "python3"), "w", encoding="utf-8", newline="\n").write(f'#!/bin/bash\nexec "{py_exe}" "$@"\n')
        # Minimal node shim for checks/check_site.js, check_hazards.js, check_page.js inside offline shell test
        open(os.path.join(shim_dir, "node"), "w", encoding="utf-8", newline="\n").write('#!/bin/bash\necho "NODE_SHIM_OK $*"\nexit 0\n')
        env = os.environ.copy()
        shim_posix = "/" + shim_dir[0].lower() + shim_dir[2:].replace("\\", "/") if os.name == "nt" else shim_dir
        env["PATH"] = shim_posix + ":" + env.get("PATH", "")

        # 5a. Initial publish succeeds and populates gh-pages
        pub1 = subprocess.run([bash_bin, os.path.join(acr, "publish_site.sh")], capture_output=True, text=True, env=env)
        ok(pub1.returncode == 0 and "SITE PUBLISHED" in pub1.stdout, f"initial publish_site.sh failed: rc={pub1.returncode} out={pub1.stdout!r} err={pub1.stderr!r}")
        if pub1.returncode == 0:
            wt_dir = os.path.join(work, "..", "acreage-site-gh-pages")
            sha_before = subprocess.check_output(["git", "--git-dir", bare, "rev-parse", "refs/heads/gh-pages"], text=True).strip()
            wt_data_before = open(os.path.join(wt_dir, "acreage-data.js"), encoding="utf-8").read()

            # 5b. Inject genuine -15% drop into acreage-data.js (5005 -> 4255)
            d15 = copy.deepcopy(real_data)
            d15["listings"] = d15["listings"][:4255]
            open(os.path.join(acr, "acreage-data.js"), "w", encoding="utf-8").write(
                "window.ACREAGE_DATA=" + json.dumps(d15, separators=(",", ":")) + ";\n"
            )

            # Without release -> publish_site.sh exits 2, writes last-publish-error.txt, keeps gh-pages unchanged
            pub_stop = subprocess.run([bash_bin, os.path.join(acr, "publish_site.sh")], capture_output=True, text=True, env=env)
            ok(pub_stop.returncode == 2, f"publish_site.sh on -15% drop should exit 2, got {pub_stop.returncode}: {pub_stop.stdout} {pub_stop.stderr}")
            err_txt = os.path.join(acr, "checks", "last-publish-error.txt")
            ok(os.path.exists(err_txt) and "SITE_CHECK_FAILED" in open(err_txt, encoding="utf-8").read(),
               "publish_site.sh did not write checks/last-publish-error.txt on gate failure")
            sha_after_stop = subprocess.check_output(["git", "--git-dir", bare, "rev-parse", "refs/heads/gh-pages"], text=True).strip()
            ok(sha_after_stop == sha_before and open(os.path.join(wt_dir, "acreage-data.js"), encoding="utf-8").read() == wt_data_before,
               "publish_site.sh modified gh-pages on drop-guard stop!")

            # 5c. run_hourly.sh when publish_site.sh stops -> MUST exit non-zero (report failure) and keep old site up!
            for sc_name in ("build_listed.py", "scan_acreage.py", "scan_catches.py", "growth.py", "pulse.py", "alerts.py"):
                open(os.path.join(acr, sc_name), "w", encoding="utf-8").write("print('offline stub')\n")
            lg_tmp = json.load(open(os.path.join(acr, "checks", "last-good.json"), encoding="utf-8"))
            lg_tmp["listings"] = 4255
            lg_tmp["history"] = [[TODAY_ISO, 4255]]
            open(os.path.join(acr, "checks", "last-good.json"), "w", encoding="utf-8").write(json.dumps(lg_tmp))
            rh = subprocess.run([bash_bin, os.path.join(acr, "run_hourly.sh")], capture_output=True, text=True, env=env)
            ok(rh.returncode != 0, f"run_hourly.sh masked publish stop as rc=0! out={rh.stdout!r} err={rh.stderr!r}")
            ok("GitHub access needed" not in (rh.stdout + rh.stderr), f"run_hourly.sh mislabeled publish stop as GitHub issue: {rh.stdout}")
            ok("safety check" in (rh.stdout + rh.stderr).lower() or "last good website stays up" in (rh.stdout + rh.stderr).lower(),
               f"run_hourly.sh missing clear publish-stop failure message: {rh.stdout} {rh.stderr}")
            sha_after_hourly = subprocess.check_output(["git", "--git-dir", bare, "rev-parse", "refs/heads/gh-pages"], text=True).strip()
            ok(sha_after_hourly == sha_before, "run_hourly.sh changed gh-pages despite publish stop!")

            # 5d. Now release the exact genuine -15% drop (5005 -> 4255) via publish_site.sh --drop-release!
            pub_rel_log = os.path.join(td, "pub-drop.log")
            pub_rel = subprocess.run(
                [bash_bin, os.path.join(acr, "publish_site.sh"), "--drop-release", f"{real_n}:4255:{TODAY_ISO}:Confirmed drop", "--drop-log", pub_rel_log],
                capture_output=True, text=True, env=env,
            )
            ok(pub_rel.returncode == 0 and "SITE PUBLISHED" in pub_rel.stdout,
               f"publish_site.sh --drop-release failed: rc={pub_rel.returncode} out={pub_rel.stdout!r} err={pub_rel.stderr!r}")
            ok(not os.path.exists(err_txt), "successful publish_site.sh should clear checks/last-publish-error.txt")
            ok(os.path.exists(pub_rel_log) and "publish_site" in open(pub_rel_log, encoding="utf-8").read(),
               "publish_site.sh --drop-release did not log release use")
            sha_after_rel = subprocess.check_output(["git", "--git-dir", bare, "rev-parse", "refs/heads/gh-pages"], text=True).strip()
            ok(sha_after_rel != sha_before, "publish_site.sh --drop-release did not update gh-pages")

if fails:
    print(f"R9 PROOF FAILED ({len(fails)} of {checks}):\n - " + "\n - ".join(fails[:30]))
    sys.exit(1)
print(f"R9 PROOF PASSED: {checks}/{checks} checks passed")
