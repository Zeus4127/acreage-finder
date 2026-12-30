#!/usr/bin/env python3
"""Independent-grade Round 10 regression proof suite.
Verifies all four Round 10 fixes:
  1. public_clean.py cleaner + --check catch all 4 CHECK_R9 serious leak patterns:
     - sentence-ending emails (followed by a full stop)
     - names after honorific titles with a full stop (Mr./Mrs./Ms./Miss/Dr.)
     - phone numbers with spaced hyphens / Unicode dashes / slashes
     - lowercase names after contact verbs
  2. Unlisted Australian towns before Property/Rural/Estates after a dash stay intact,
     while positive person-surname/brand agencies (Abel Property, McIntyre Property) still scrub.
  3. check_data.py --drop-stage allowlist rejects unknown stages (preventing replay bypass),
     and build_page.py / build_site.py use distinct public_clean stage names.
  4. shared_assess.js rejects all _BAD_CHK_STATUS values (error, timeout, fail, failed,
     maintenance, unavailable, denied, limit) matching scan_acreage.py, never showing all-clear.
  5. 50 ordinary Australian rural listing sentences stay 100% unchanged."""
import copy
import datetime
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ACREAGE_DIR = os.path.dirname(HERE)
if ACREAGE_DIR not in sys.path:
    sys.path.insert(0, ACREAGE_DIR)

import public_clean

TODAY_ISO = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
passed = 0


def ok(cond, msg):
    global passed
    if not cond:
        sys.exit("R10 PROOF FAILED: " + msg)
    passed += 1


def base_row(idx, **ov):
    row = {
        "id": str(950000 + idx),
        "s": "QLD",
        "sub": "Gympie",
        "addr": f"{10 + idx} Creek Road, Gympie QLD 4570",
        "a": 45.0,
        "p": 620000,
        "pt": "$620,000",
        "type": "Rural",
        "u": f"https://farmbuy.com/property/{10 + idx}-creek-road-gympie-qld-4570-{950000 + idx}",
        "listed": TODAY_ISO,
        "fair": 700000,
        "gs": 72,
        "gok": True,
        "gstar": 1 if idx < 5 else 0,
        "chk": {"at": TODAY_ISO, "flood": False, "fire": False, "veg": False},
    }
    row.update(ov)
    return row


def wrap_rows(rows):
    return "window.ACREAGE_DATA=" + json.dumps(
        {
            "scanned": TODAY_ISO + "T06:00+00:00",
            "source": "farmbuy.com",
            "alert_rules": {},
            "listings": rows,
        },
        separators=(",", ":"),
    ) + ";\n"


# =============================================================================
# 1. SERIOUS: 4 leak patterns in BOTH cleaner and --check (invented examples only)
# =============================================================================
r10_leaks = [
    # 1a. Sentence-ending emails (followed by a full stop)
    ("email_dot_end", {"pt": "Email sales@acres.com.au."}, ["sales@acres", "acres.com.au"]),
    ("email_dot_mid", {"pt": "Contact john.smith@agency.com.au. Offers over 500k"}, ["john.smith", "agency.com.au"]),
    ("email_dot_short", {"pt": "Send to info@farm.com."}, ["info@farm", "farm.com"]),
    ("email_dot_obf_paren", {"pt": "info(at)farm.com.au."}, ["farm.com.au", "(at)"]),
    ("email_dot_obf_brack", {"pt": "sales [at] bushland [dot] com [dot] au."}, ["bushland", "[at]", "[dot]"]),
    ("email_dot_spelled", {"pt": "Email office at countryacres dot com dot au."}, ["countryacres", "dot com"]),
    ("email_dot_addr", {"addr": "12 Oak Rd, Gympie QLD. enquiries@ruraldemo.com.au."}, ["ruraldemo.com.au"]),
    # 1b. Honorific titles with a full stop (and pairs / Irish / hyphenated / lowercase)
    ("title_mr_dot", {"pt": "Contact Mr. John Smith"}, ["john", "smith"]),
    ("title_mrs_dot", {"pt": "Call Mrs. Sarah Jones"}, ["sarah", "jones"]),
    ("title_ms_dot", {"pt": "Speak with Ms. Kate Brown"}, ["kate", "brown"]),
    ("title_dr_dot", {"pt": "Ask for Dr. Robert Vance"}, ["robert", "vance"]),
    ("title_miss", {"pt": "Enquire with Miss Claire Taylor"}, ["claire", "taylor"]),
    ("title_pair_dot", {"pt": "Contact Mr. John Smith or Mrs. Kate Brown"}, ["john", "smith", "kate", "brown"]),
    ("title_irish", {"pt": "Contact Mr. Liam O'Connor"}, ["liam", "o'connor"]),
    ("title_hyphen", {"pt": "Call Dr. Claire Smith-Jones"}, ["claire", "smith-jones"]),
    ("title_initial", {"pt": "Contact Mr. J. Smith"}, ["smith"]),
    ("title_lower_dot", {"pt": "contact mr. trevor walsh"}, ["trevor", "walsh"]),
    # 1c. Spaced-hyphen / Unicode-dash / slash AU phone numbers
    ("phone_sp_mob", {"pt": "Call 0412 - 345 - 678"}, ["0412", "345", "678"]),
    ("phone_sp_land", {"pt": "Ph (07) - 4661 - 1234"}, ["4661", "1234"]),
    ("phone_sp_endash", {"pt": "0412 \u2013 345 \u2013 678"}, ["0412", "345", "678"]),
    ("phone_sp_emdash", {"pt": "0412 \u2014 345 \u2014 678"}, ["0412", "345", "678"]),
    ("phone_sp_price", {"pt": "$550,000 - Call 0412 - 345 - 678"}, ["0412", "345", "678"]),
    ("phone_sp_nsw", {"pt": "Direct 02 - 9876 - 5432"}, ["9876", "5432"]),
    ("phone_sp_1300", {"pt": "Office 1300 - 123 - 456"}, ["1300", "456"]),
    ("phone_sp_13", {"pt": "Hotline 13 - 18 - 29"}, ["13 - 18", "18 - 29"]),
    ("phone_sp_plus61", {"pt": "Mobile +61 - 412 - 345 - 678"}, ["+61", "412", "678"]),
    ("phone_sp_slash", {"pt": "Ph 0412 / 345 / 678"}, ["0412", "678"]),
    # 1d. Lowercase names after contact verbs
    ("lower_call", {"pt": "call trevor walsh"}, ["trevor", "walsh"]),
    ("lower_contact", {"pt": "contact john smith"}, ["john", "smith"]),
    ("lower_speak_to", {"pt": "speak to sarah jones"}, ["sarah", "jones"]),
    ("lower_speak_with", {"pt": "speak with kate brown"}, ["kate", "brown"]),
    ("lower_talk_to", {"pt": "talk to peter white"}, ["peter", "white"]),
    ("lower_enquire_with", {"pt": "enquire with mark brown"}, ["mark", "brown"]),
    ("lower_email", {"pt": "email peter white"}, ["peter", "white"]),
    ("lower_ring", {"pt": "ring dave wilson"}, ["dave", "wilson"]),
    ("lower_ask_for", {"pt": "ask for clare mitchell"}, ["clare", "mitchell"]),
    ("lower_irish", {"pt": "call liam o'connor"}, ["liam", "o'connor"]),
    ("lower_hyphen", {"pt": "contact claire smith-jones"}, ["claire", "smith-jones"]),
    ("lower_uncommon", {"pt": "call xander zylstra today"}, ["xander", "zylstra"]),
    ("lower_initial", {"pt": "call j. smith"}, ["smith"]),
]

for idx, (name, ov, forbidden_parts) in enumerate(r10_leaks):
    raw_js = wrap_rows([base_row(idx, **ov)])
    hits = public_clean.scan_public_text(raw_js, f"{name}.js", is_json_js=True)
    ok(bool(hits), f"R10 LEAK MISSED by scan_public_text ({name}): {ov}")
    cleaned_js = public_clean.clean_acreage_data_js(raw_js, quiet=True)
    after_hits = public_clean.scan_public_text(cleaned_js, f"{name}_clean.js", is_json_js=True)
    ok(not after_hits, f"R10 LEAK SURVIVED scan after clean ({name}): {after_hits}")
    parsed = json.loads(cleaned_js.split("=", 1)[1].strip().rstrip(";"))
    c_row = parsed["listings"][0]
    field = next(iter(ov))
    c_val = (c_row.get(field) or "").lower()
    for part in forbidden_parts:
        ok(part.lower() not in c_val, f"R10 PARTIAL LEAK ({name}): {part!r} survived in {field}={c_row.get(field)!r}")

# Also prove CLI `public_clean.py --check` fails before clean and passes after clean for all 4 patterns
with tempfile.TemporaryDirectory() as td:
    cli_cases = [
        ("cli_email_dot", {"pt": "Email sales@acres.com.au."}),
        ("cli_mr_dot", {"pt": "Contact Mr. John Smith"}),
        ("cli_phone_sp", {"pt": "Call 0412 - 345 - 678"}),
        ("cli_lower_verb", {"pt": "call trevor walsh"}),
    ]
    for idx, (name, ov) in enumerate(cli_cases):
        src = os.path.join(td, f"{name}_raw.js")
        dst = os.path.join(td, f"{name}_clean.js")
        open(src, "w", encoding="utf-8").write(wrap_rows([base_row(100 + idx, **ov)]))
        r_bad = subprocess.run(
            [sys.executable, "-I", os.path.join(ACREAGE_DIR, "public_clean.py"), "--check", src],
            capture_output=True, text=True,
        )
        ok(r_bad.returncode != 0, f"CLI --check missed {name}: rc=0 out={r_bad.stdout!r}")
        r_cln = subprocess.run(
            [sys.executable, "-I", os.path.join(ACREAGE_DIR, "public_clean.py"), "--clean", src, dst],
            capture_output=True, text=True,
        )
        ok(r_cln.returncode == 0, f"CLI --clean failed {name}: err={r_cln.stderr!r}")
        r_ok = subprocess.run(
            [sys.executable, "-I", os.path.join(ACREAGE_DIR, "public_clean.py"), "--check", dst],
            capture_output=True, text=True,
        )
        ok(r_ok.returncode == 0, f"CLI --check failed after clean {name}: err={r_ok.stderr!r}")


# =============================================================================
# 2. Unlisted AU towns before Property/Rural/Estates after a dash stay intact
# =============================================================================
au_town_cases = [
    "$820,000 - Lockyer Property",
    "$550,000 - Toowoomba Property",
    "$640,000 - Bundaberg Property",
    "$720,000 - Maleny Property",
    "$890,000 - Bowral Property",
    "$510,000 - Braidwood Property",
    "$460,000 - Cooma Property",
    "$780,000 - Yass Rural",
    "$610,000 - Tumut Rural",
    "$520,000 - Kempsey Property",
    "$680,000 - Narrabri Property",
    "$910,000 - Goondiwindi Property",
    "$540,000 - Stanthorpe Rural",
    "$830,000 - Echuca Property",
    "$760,000 - Bairnsdale Rural",
    "$695,000 - Esperance Property",
    "$590,000 - Launceston Rural",
]
for idx, pt in enumerate(au_town_cases):
    raw_js = wrap_rows([base_row(200 + idx, pt=pt)])
    hits = public_clean.scan_public_text(raw_js, f"town_{idx}.js", is_json_js=True)
    ok(not hits, f"Unlisted AU town falsely flagged: {pt!r} -> {hits}")
    cleaned_js = public_clean.clean_acreage_data_js(raw_js, quiet=True)
    got = json.loads(cleaned_js.split("=", 1)[1].strip().rstrip(";"))["listings"][0]["pt"]
    ok(got == pt, f"Unlisted AU town damaged: {pt!r} -> {got!r}")

# Named agency patterns with positive person/surname evidence still get scrubbed
named_agency_cases = [
    ("$475,000 - Abel Property", "abel"),
    ("$820,000 - McIntyre Property", "mcintyre"),
    ("$700,000 - Smith-Jones Property", "smith-jones"),
    ("$640,000 - O'Brien Rural", "o'brien"),
]
for idx, (pt, tok) in enumerate(named_agency_cases):
    raw_js = wrap_rows([base_row(250 + idx, pt=pt)])
    hits = public_clean.scan_public_text(raw_js, f"ag_{idx}.js", is_json_js=True)
    ok(bool(hits), f"Named agency missed: {pt!r}")
    cleaned_js = public_clean.clean_acreage_data_js(raw_js, quiet=True)
    got = json.loads(cleaned_js.split("=", 1)[1].strip().rstrip(";"))["listings"][0]["pt"]
    ok(tok not in got.lower(), f"Named agency survived clean: {pt!r} -> {got!r}")


# =============================================================================
# 3. check_data.py --drop-stage allowlist & distinct build_page / build_site stages
# =============================================================================
with tempfile.TemporaryDirectory() as td:
    real_raw = open(os.path.join(ACREAGE_DIR, "acreage-data.js"), encoding="utf-8").read()
    real_data = json.loads(real_raw.split("=", 1)[1].strip().rstrip(";"))
    real_n = len(real_data["listings"])
    drop_n = int(real_n * 0.80)  # -20% drop

    lg_path = os.path.join(td, "last-good.json")
    log_path = os.path.join(td, "drop-releases.log")
    full_path = os.path.join(td, "full.js")
    drop_path = os.path.join(td, "drop.js")

    open(full_path, "w", encoding="utf-8").write(real_raw)
    d_drop = copy.deepcopy(real_data)
    d_drop["listings"] = d_drop["listings"][:drop_n]
    open(drop_path, "w", encoding="utf-8").write("window.ACREAGE_DATA=" + json.dumps(d_drop, separators=(",", ":")) + ";\n")

    # Seed last-good.json at real_n
    r_seed = subprocess.run(
        [sys.executable, "-I", os.path.join(HERE, "check_data.py"), full_path, "--accept", "--last-good", lg_path],
        capture_output=True, text=True,
    )
    ok(r_seed.returncode == 0, f"seed failed: {r_seed.stdout}")

    rel_spec = f"{real_n}:{drop_n}:{TODAY_ISO}:R10 stage test"

    # 3a. Disallowed --drop-stage values must be refused immediately (no bypass, no traceback)
    for bad_stage in ("custom_bypass", "public_clean", "evil_stage", "../bypass"):
        r_bad = subprocess.run(
            [
                sys.executable, "-I", os.path.join(HERE, "check_data.py"), drop_path,
                "--last-good", lg_path, "--drop-release", rel_spec, "--drop-log", log_path,
                "--drop-stage", bad_stage,
            ],
            capture_output=True, text=True,
        )
        ok(
            r_bad.returncode != 0 and "DATA CHECK FAILED:" in r_bad.stdout and "Traceback" not in (r_bad.stdout + r_bad.stderr),
            f"--drop-stage {bad_stage!r} should fail plainly: rc={r_bad.returncode} out={r_bad.stdout!r}",
        )

    # 3b. Allowed stages succeed once and refuse replay (and cannot be bypassed with a custom stage)
    r_ok1 = subprocess.run(
        [
            sys.executable, "-I", os.path.join(HERE, "check_data.py"), drop_path,
            "--last-good", lg_path, "--drop-release", rel_spec, "--drop-log", log_path,
            "--drop-stage", "check_data",
        ],
        capture_output=True, text=True,
    )
    ok(r_ok1.returncode == 0, f"allowed stage check_data failed: {r_ok1.stdout} {r_ok1.stderr}")

    r_rep = subprocess.run(
        [
            sys.executable, "-I", os.path.join(HERE, "check_data.py"), drop_path,
            "--last-good", lg_path, "--drop-release", rel_spec, "--drop-log", log_path,
            "--drop-stage", "check_data",
        ],
        capture_output=True, text=True,
    )
    ok(r_rep.returncode != 0 and "already used" in r_rep.stdout, f"replay on check_data should fail: {r_rep.stdout}")

    r_bypass = subprocess.run(
        [
            sys.executable, "-I", os.path.join(HERE, "check_data.py"), drop_path,
            "--last-good", lg_path, "--drop-release", rel_spec, "--drop-log", log_path,
            "--drop-stage", "check_data_2",
        ],
        capture_output=True, text=True,
    )
    ok(r_bypass.returncode != 0 and "unknown --drop-stage" in r_bypass.stdout, f"bypass stage should fail: {r_bypass.stdout}")

    # 3c. Distinct public_clean stages for build_page vs build_site
    bp_src = open(os.path.join(ACREAGE_DIR, "build_page.py"), encoding="utf-8").read()
    bs_src = open(os.path.join(ACREAGE_DIR, "build_site.py"), encoding="utf-8").read()
    ok('stage="public_clean_page"' in bp_src, "build_page.py must pass stage='public_clean_page'")
    ok('stage="public_clean_site"' in bs_src, "build_site.py must pass stage='public_clean_site'")

    # Simulate a genuine >=10% drop inside public_clean (15% Farm Property rows dropped)
    d_fp = copy.deepcopy(real_data)
    fp_drop_n = int(real_n * 0.15)
    for idx in range(fp_drop_n):
        d_fp["listings"][idx]["u"] = f"https://farmproperty.com.au/listing/{idx}"
    fp_raw = "window.ACREAGE_DATA=" + json.dumps(d_fp, separators=(",", ":")) + ";\n"
    pc_spec = f"{real_n}:{real_n - fp_drop_n}:{TODAY_ISO}:Genuine public_clean drop"
    pc_log = os.path.join(td, "pc-drop.log")

    out_page = public_clean.clean_acreage_data_js(fp_raw, quiet=True, drop_release=pc_spec, drop_log_path=pc_log, stage="public_clean_page")
    ok(bool(out_page), "public_clean_page release failed")
    out_site = public_clean.clean_acreage_data_js(fp_raw, quiet=True, drop_release=pc_spec, drop_log_path=pc_log, stage="public_clean_site")
    ok(bool(out_site), "public_clean_site release failed after public_clean_page")

    # Verify both distinct stages were logged and replaying either stage is refused
    logged = [json.loads(line)["stage"] for line in open(pc_log, encoding="utf-8") if line.strip()]
    ok(logged == ["public_clean_page", "public_clean_site"], f"unexpected logged stages: {logged}")
    for st in ("public_clean_page", "public_clean_site"):
        threw = False
        try:
            public_clean.clean_acreage_data_js(fp_raw, quiet=True, drop_release=pc_spec, drop_log_path=pc_log, stage=st)
        except SystemExit as exc:
            threw = "already used" in str(exc)
        ok(threw, f"replay on {st} must be refused")


# =============================================================================
# 4. shared_assess.js bad c.status parity with scan_acreage.py
# =============================================================================
r_sync = subprocess.run([sys.executable, "-I", os.path.join(ACREAGE_DIR, "sync_shared.py"), "--check"], capture_output=True, text=True)
ok(r_sync.returncode == 0, f"sync_shared.py --check failed: {r_sync.stdout} {r_sync.stderr}")

js_test = r"""
const fs = require('fs');
const vm = require('vm');
const code = fs.readFileSync(process.argv[1], 'utf8');
const today = process.argv[2];
const statuses = ['failed', 'fail', 'error', 'maintenance', 'unavailable', 'denied', 'limit', 'timeout', 'ERROR', ' Timeout ', 'ok', ''];
const scannedIso = new Date(Date.now() - 3600 * 1000).toISOString();
const listings = [
  // Verified seed block in NSW so STATE_CHK.NSW has flood/fire/veg
  {id:'seed', s:'NSW', sub:'Bega', addr:'1 Seed Rd, Bega NSW', a:50, p:500000, pt:'$500,000', lat:-36.67, lng:149.84,
   chk:{at:scannedIso, flood:'Mapped flood', fire:'Bushfire prone', veg:'Protected veg'}},
];
statuses.forEach((st, i) => {
  const chk = {at: scannedIso};
  if (st !== '') chk.status = st;
  listings.push({
    id: 'st_' + i, s: 'NSW', sub: 'Bega', addr: (10 + i) + ' Test Rd, Bega NSW', a: 40, p: 600000, pt: '$600,000',
    lat: -36.60 - i * 0.01, lng: 149.80 + i * 0.01, chk
  });
});
const sandbox = { window: {}, Date, Math, Set, Array, Object, String, Number, RegExp, isNaN, isFinite, parseFloat };
vm.runInNewContext(code, sandbox);
const core = sandbox.window.AF_CORE({ scanned: scannedIso, listings });
const out = {};
statuses.forEach((st, i) => {
  const b = core.L.find(r => r.id === 'st_' + i);
  const a = core.assessBlock(b);
  out[st || '<empty>'] = { clear: a.clear, notChecked: a.notChecked };
});
console.log(JSON.stringify(out));
"""
r_js = subprocess.run(
    ["node", "-e", js_test, os.path.join(ACREAGE_DIR, "shared_assess.js"), TODAY_ISO],
    capture_output=True, text=True,
)
ok(r_js.returncode == 0, f"node shared_assess.js test failed: {r_js.stderr}")
js_res = json.loads(r_js.stdout)
for bad_st in ("failed", "fail", "error", "maintenance", "unavailable", "denied", "limit", "timeout", "ERROR", " Timeout "):
    st_out = js_res[bad_st]
    ok(st_out["clear"] is False and st_out["notChecked"] == ["flood", "bushfire", "vegetation"],
       f"shared_assess.js bad status {bad_st!r} gave wrong result: {st_out}")
for ok_st in ("ok", "<empty>"):
    st_out = js_res[ok_st]
    ok(st_out["clear"] is True and st_out["notChecked"] == [],
       f"shared_assess.js valid status {ok_st!r} gave wrong result: {st_out}")


# =============================================================================
# 5. 50 ordinary listing sentences that MUST stay 100% unchanged
# =============================================================================
ordinary_50 = [
    ("ord_01", {"pt": "Offers Over $595,000"}),
    ("ord_02", {"pt": "Price Guide $650,000 - $700,000"}),
    ("ord_03", {"pt": "Auction Saturday 18 July at 11am"}),
    ("ord_04", {"pt": "Expressions of Interest closing 14 August 2026"}),
    ("ord_05", {"pt": "For Sale by Tender - $1.2M Guide"}),
    ("ord_06", {"pt": "Contact Agent for Price"}),
    ("ord_07", {"pt": "Contact Owner Directly"}),
    ("ord_08", {"pt": "Call for price and inspection times"}),
    ("ord_09", {"pt": "Phone to inquire"}),
    ("ord_10", {"pt": "Email enquiries only"}),
    ("ord_11", {"pt": "Contact us for details"}),
    ("ord_12", {"pt": "Speak to council regarding subdivision"}),
    ("ord_13", {"pt": "Contact local council for zoning"}),
    ("ord_14", {"pt": "Call before inspecting the paddocks"}),
    ("ord_15", {"pt": "Good phone reception across the ridge"}),
    ("ord_16", {"pt": "Phone line and power at the boundary"}),
    ("ord_17", {"pt": "Ring lock fencing on all boundaries"}),
    ("ord_18", {"pt": "New ring tank and bore equipped"}),
    ("ord_19", {"addr": "15 Ring Street, Gympie QLD 4570"}),
    ("ord_20", {"addr": "42 Ring Road, Warwick QLD 4370"}),
    ("ord_21", {"addr": "8 Ring Drive, Bega NSW 2550"}),
    ("ord_22", {"addr": "15 Ring Dr, Casino NSW 2470"}),
    ("ord_23", {"pt": "$550,000 - Toowoomba Property"}),
    ("ord_24", {"pt": "$780,000 - Yass Rural"}),
    ("ord_25", {"pt": "$640,000 - Bundaberg Property"}),
    ("ord_26", {"pt": "$720,000 - Maleny Property"}),
    ("ord_27", {"pt": "$890,000 - Bowral Property"}),
    ("ord_28", {"pt": "$510,000 - Braidwood Property"}),
    ("ord_29", {"pt": "$460,000 - Cooma Property"}),
    ("ord_30", {"pt": "$610,000 - Tumut Rural"}),
    ("ord_31", {"pt": "$520,000 - Kempsey Property"}),
    ("ord_32", {"pt": "$680,000 - Narrabri Property"}),
    ("ord_33", {"pt": "$820,000 - Lockyer Property"}),
    ("ord_34", {"pt": "Dairy Property - $1,850,000"}),
    ("ord_35", {"pt": "Riverina Rural - $1,400,000"}),
    ("ord_36", {"pt": "Offers from $490,000 + GST (WIWO)"}),
    ("ord_37", {"pt": "Reduced to $425,000 - Motivated Vendor"}),
    ("ord_38", {"pt": "New Listing - $875,000 Negotiable"}),
    ("ord_39", {"pt": "Under Contract - $540,000"}),
    ("ord_40", {"pt": "Auction 13/05/26 on site at 10.30am"}),
    ("ord_41", {"pt": "EOI closes 20.09.26 at 4pm AEST"}),
    ("ord_42", {"pt": "2 titles - $980,000 for both lots"}),
    ("ord_43", {"pt": "$740,000 - Dual Occupancy Potential"}),
    ("ord_44", {"pt": "$460,000 - Off Grid Solar Setup"}),
    ("ord_45", {"pt": "$650,000 - Sealed Bitumen Frontage"}),
    ("ord_46", {"pt": "Ask for contract and survey plans"}),
    ("ord_47", {"pt": "Talk to builder about house pad site"}),
    ("ord_48", {"addr": "Lot 0412345678 Warrego Highway, Dalby QLD 4405"}),
    ("ord_49", {"addr": "DP 02 9876 5432, Armidale NSW 2350"}),
    ("ord_50", {"pt": "Private farm property - $790,000 freehold"}),
]
ok(len(ordinary_50) >= 40, "expected at least 40 ordinary listing sentences")
for idx, (name, ov) in enumerate(ordinary_50):
    raw_js = wrap_rows([base_row(300 + idx, **ov)])
    hits = public_clean.scan_public_text(raw_js, f"{name}.js", is_json_js=True)
    ok(not hits, f"Ordinary sentence falsely flagged ({name}): {ov} -> {hits}")
    cleaned_js = public_clean.clean_acreage_data_js(raw_js, quiet=True)
    field = next(iter(ov))
    got = json.loads(cleaned_js.split("=", 1)[1].strip().rstrip(";"))["listings"][0][field]
    ok(got == ov[field], f"Ordinary sentence changed ({name}): {ov[field]!r} -> {got!r}")

print(f"R10 PROOF PASSED: {passed}/{passed} checks passed (4 leak patterns + AU towns + drop-stage allowlist/stages + shared_assess.js status parity + {len(ordinary_50)} ordinary sentences)")
