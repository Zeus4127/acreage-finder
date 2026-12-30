#!/usr/bin/env python3
"""Round 8 proof suite (standalone, offline, zero external requests):
1. Big-drop guard & git-history proof:
   - Proves 0 normal refreshes across all past refreshes in git history are blocked or warned
   - Proves smaller drops (3%, 5%, 7.4%) print a loud WARNING and continue
   - Proves big drops (10%, 15%, 35%, 60%) stop publishing (exit 1) in both public_clean.py
     and checks/check_data.py (including --baseline), keeping the last good site intact
2. 150 made-up ordinary/harmless cases (0 false positives, 0 damage to real place/road/property names)
   + 150 made-up hidden-contact / leak cases (150/150 caught by scan_public_text AND 150/150
   cleaned to 0 leaks by clean_acreage_data_js)
3. scan_acreage.py --rescore stale hazard carry-over proof (invalid/expired/future/failed/missing
   carried-over r['chk'] entries are dropped; only valid fresh v2 cache entries survive)
4. scan_acreage.py match_rules() excludes unchecked blocks by default unless incUnchecked=True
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

TAG = public_clean.PRIVATE_TAG
TAG_CAP = TAG.capitalize()

fails = []
checks = 0


def ok(cond, msg):
    global checks
    checks += 1
    if not cond:
        fails.append(msg)


def base_row(idx, **overrides):
    r = {
        "id": str(800000 + idx),
        "s": "QLD",
        "sub": "Gympie",
        "addr": f"{10 + idx} Creek Road, Gympie QLD 4570",
        "pc": "4570",
        "a": 42.5,
        "pt": "$485,000",
        "p": 485000,
        "uo": False,
        "ct": "For Sale",
        "type": "Rural",
        "u": f"https://farmbuy.com/property/{10 + idx}-creek-road-gympie-qld-4570-{800000 + idx}",
        "bed": 3,
        "feats": ["dam", "fenced"],
        "flags": [],
        "desc": "",
        "lat": -26.19,
        "lng": 152.66,
    }
    r.update(overrides)
    return r


# =============================================================================
# 1. Big-drop guard: normal days never blocked, smaller drops warn, big drops stop
# =============================================================================
# 1a. Verify every historical transition in git history (if .git exists)
git_dir = os.path.join(REPO_DIR, ".git")
hist_transitions = 0
hist_normal_warns = 0
hist_stops = 0
if os.path.exists(git_dir):
    out = subprocess.check_output(
        ["git", "-C", REPO_DIR, "log", "--reverse", "--format=%H %s", "--", "acreage/checks/last-good.json"],
        text=True,
    )
    prev_n = None
    for line in out.strip().splitlines():
        if not line.strip():
            continue
        sha, subj = line.split(" ", 1)
        blob = subprocess.check_output(["git", "-C", REPO_DIR, "show", f"{sha}:acreage/checks/last-good.json"], text=True)
        n = json.loads(blob).get("listings", 0)
        if prev_n is not None and prev_n >= public_clean.DROP_GUARD_MIN_LISTINGS:
            hist_transitions += 1
            try:
                st = public_clean.check_drop_guard(prev_n, n, label=f"hist:{sha[:7]}", quiet=True)
            except SystemExit:
                hist_stops += 1
                st = "stop"
            if st == "warn" and (prev_n - n) / prev_n < 0.05:
                hist_normal_warns += 1
        prev_n = n
    ok(hist_transitions >= 100, f"expected >= 100 historical last-good.json transitions, got {hist_transitions}")
    ok(hist_stops == 0, f"drop guard blocked {hist_stops} historical refresh(es)!")
    ok(hist_normal_warns == 0, f"drop guard warned on {hist_normal_warns} normal historical refresh(es)!")

# 1b. Synthetic drop-guard boundary tests on 5,005-row real-sized dataset
real_raw = open(os.path.join(ACREAGE_DIR, "acreage-data.js"), encoding="utf-8").read()
real_data = json.loads(real_raw.split("=", 1)[1].strip().rstrip(";"))
real_n = len(real_data["listings"])
ok(real_n >= 4000, f"expected >= 4000 live listings, got {real_n}")

# Normal drops (0%, 0.3%, 1.5%) -> ok, no warning, no stop
for drop_n in (0, 15, 75):
    st = public_clean.check_drop_guard(real_n, real_n - drop_n, label="normal-test", quiet=True)
    ok(st == "ok", f"normal drop {drop_n}/{real_n} expected 'ok', got {st}")

# Smaller drops (3%, 5%, 7.4%) -> loud WARNING to stderr, does NOT stop
for frac_label, drop_n in [("3%", int(real_n * 0.03)), ("5%", int(real_n * 0.05)), ("7.4%", int(real_n * 0.074))]:
    d_copy = copy.deepcopy(real_data)
    for idx in range(drop_n):
        d_copy["listings"][idx]["u"] = "https://farmproperty.com.au/listing/" + str(idx)
    raw_s = "window.ACREAGE_DATA=" + json.dumps(d_copy, separators=(",", ":")) + ";\n"
    with tempfile.TemporaryDirectory() as td:
        p_in = os.path.join(td, "in.js")
        open(p_in, "w", encoding="utf-8").write(raw_s)
        proc = subprocess.run(
            [sys.executable, "-I", "-c",
             f"import sys; sys.path.insert(0, {ACREAGE_DIR!r}); import public_clean; "
             f"public_clean.clean_acreage_data_js(open({p_in!r}, encoding='utf-8').read())"],
            capture_output=True, text=True,
        )
        ok(proc.returncode == 0, f"smaller drop {frac_label} should warn and continue, got rc={proc.returncode}: {proc.stderr}")
        ok("WARNING:" in proc.stderr, f"smaller drop {frac_label} did not print loud WARNING: stderr={proc.stderr!r}")

# Big drops (10%, 15%, 35%, 60%) -> STOP publishing (exit 1) in public_clean.py
for frac_label, drop_n in [
    ("10%", (real_n + 9) // 10),
    ("15%", int(real_n * 0.15)),
    ("35%", int(real_n * 0.35)),
    ("60%", int(real_n * 0.60)),
]:
    d_copy = copy.deepcopy(real_data)
    for idx in range(drop_n):
        d_copy["listings"][idx]["u"] = "https://farmproperty.com.au/listing/" + str(idx)
    raw_s = "window.ACREAGE_DATA=" + json.dumps(d_copy, separators=(",", ":")) + ";\n"
    with tempfile.TemporaryDirectory() as td:
        p_in = os.path.join(td, "in.js")
        open(p_in, "w", encoding="utf-8").write(raw_s)
        proc = subprocess.run(
            [sys.executable, "-I", "-c",
             f"import sys; sys.path.insert(0, {ACREAGE_DIR!r}); import public_clean; "
             f"public_clean.clean_acreage_data_js(open({p_in!r}, encoding='utf-8').read())"],
            capture_output=True, text=True,
        )
        ok(proc.returncode != 0, f"big drop {frac_label} ({drop_n}/{real_n}) did NOT stop public_clean!")
        ok("STOPPED" in proc.stderr and "last good site" in proc.stderr.lower(),
           f"big drop {frac_label} missing clear stop reason in log: {proc.stderr!r}")

# 1c. check_data.py with --baseline: normal passes, 5% warns, 15% stops and keeps last good site
with tempfile.TemporaryDirectory() as td:
    base_js = os.path.join(td, "base.js")
    open(base_js, "w", encoding="utf-8").write(real_raw)

    # 5% drop in data file itself -> WARNING, rc=0
    d5 = copy.deepcopy(real_data)
    d5["listings"] = d5["listings"][int(real_n * 0.05):]
    p5 = os.path.join(td, "drop5.js")
    open(p5, "w", encoding="utf-8").write("window.ACREAGE_DATA=" + json.dumps(d5, separators=(",", ":")) + ";\n")
    r5 = subprocess.run([sys.executable, "-I", os.path.join(HERE, "check_data.py"), p5, "--baseline", base_js], capture_output=True, text=True)
    ok(r5.returncode == 0, f"check_data.py 5% drop should warn and pass, got rc={r5.returncode}: {r5.stdout} {r5.stderr}")
    ok("WARNING:" in (r5.stdout + r5.stderr), f"check_data.py 5% drop missing WARNING: {r5.stdout!r}")

    # 15% drop in data file itself -> FAIL (rc=1)
    d15 = copy.deepcopy(real_data)
    d15["listings"] = d15["listings"][int(real_n * 0.15):]
    p15 = os.path.join(td, "drop15.js")
    open(p15, "w", encoding="utf-8").write("window.ACREAGE_DATA=" + json.dumps(d15, separators=(",", ":")) + ";\n")
    r15 = subprocess.run([sys.executable, "-I", os.path.join(HERE, "check_data.py"), p15, "--baseline", base_js], capture_output=True, text=True)
    ok(r15.returncode != 0, f"check_data.py 15% drop did NOT fail: {r15.stdout}")
    ok("keeping the last good site" in r15.stdout.lower(), f"check_data.py 15% drop missing reason: {r15.stdout!r}")

# 1d. Verify publish_site.sh invokes checks/check_data.py with --baseline before touching $WT
pub_src = open(os.path.join(ACREAGE_DIR, "publish_site.sh"), encoding="utf-8").read()
ok("checks/check_data.py" in pub_src and "--baseline" in pub_src,
   "publish_site.sh does not run checks/check_data.py with --baseline before publishing")


# =============================================================================
# 2a. 150 MADE-UP ORDINARY / HARMLESS CASES (must NEVER trigger or be damaged)
# =============================================================================
ordinary_cases = []

# Group A (35): Real-style Australian rural roads, suburbs, regions, and property names
road_addrs = [
    "18 McGrath Road, Stanhope VIC 3623",
    "45 Elder Road, Keith SA 5267",
    "120 Buxton Road, Buxton NSW 2571",
    "88 Hodges Lane, Ballarat VIC 3350",
    "14 Hooker Creek Road, Kalkarindji NT 0852",
    "92 White Hill Road, Murray Bridge SA 5253",
    "304 Harcourt North Road, Harcourt VIC 3453",
    "77 Smith Road, Warwick QLD 4370",
    "19 OBrien Creek Road, Georgetown QLD 4871",
    "510 Cunningham Highway, Aratula QLD 4309",
    "22 Jones Road, Bega NSW 2550",
    "64 Stewart Creek Road, Daintree QLD 4873",
    "33 Scott Lane, Tumut NSW 2720",
    "105 Nash Road, Gympie QLD 4570",
    "48 Lawson Road, Mudgee NSW 2850",
    "12 Bellinger River Road, Bellingen NSW 2454",
    "600 Northern Rivers Way, Casino NSW 2470",
    "74 Hunter Valley Road, Singleton NSW 2330",
    "215 Scenic Rim Drive, Boonah QLD 4310",
    "89 Granite Belt Road, Stanthorpe QLD 4380",
    "140 Darling Downs Road, Dalby QLD 4405",
    "310 Colliers Lane, Braidwood NSW 2622",
    "55 Landmark Drive, Dubbo NSW 2830",
    "420 Savills Creek Road, Armidale NSW 2350",
    "16 Fletchers Road, Wagga Wagga NSW 2650",
    "270 Woodards Lane, Shepparton VIC 3630",
    "95 Coronis Street, Childers QLD 4660",
    "180 Jurds Creek Road, Cessnock NSW 2325",
    "410 Rayner Road, Cowra NSW 2794",
    "68 Miller Road, Tamworth NSW 2340",
    "230 Parker Lane, Orange NSW 2800",
    "195 Cavanagh Road, Toowoomba QLD 4350",
    "370 McGregor Road, Bendigo VIC 3550",
    "840 Wilkinson Road, Grafton NSW 2460",
    "52 Wellington Road, Albany WA 6330",
]
for i, addr in enumerate(road_addrs):
    ordinary_cases.append((f"ord_road_{i+1:02d}", base_row(i + 1, addr=addr)))

# Group B (35): Cadastral / Lot / DP / RP / Plan / Street numbers & NT/slug URLs
cadastral_rows = [
    {"addr": "Lot 0412345678, Gympie QLD 4570"},
    {"addr": "DP 02 9876 5432, Mudgee NSW 2850"},
    {"addr": "Lot 11 RP 0746612345, Warwick QLD 4370"},
    {"addr": "1300 456 789 Warrego Highway, Dalby QLD 4405"},
    {"addr": "Plan 0746612345, Kingaroy QLD 4610"},
    {"addr": "Portion 0412345678, Tenterfield NSW 2372"},
    {"addr": "RMB 0298765432, Wagga Wagga NSW 2650"},
    {"addr": "Lot 0428776543 New England Highway, Armidale NSW 2350"},
    {"addr": "Crown Allotment 0354321987, Bendigo VIC 3550"},
    {"addr": "SP 0287654321, Bega NSW 2550"},
    {"addr": "CP 0734567890, Bundaberg QLD 4670"},
    {"addr": "PS 0398765432, Colac VIC 3250"},
    {"addr": "Title 0887654321, Mount Gambier SA 5290"},
    {"addr": "Vol 0891234567 Fol 12, Albany WA 6330"},
    {"addr": "Sec 0265432198, Dubbo NSW 2830"},
    {"addr": "Block 0411223344, Deloraine TAS 7304"},
    {"addr": "Parcel 0755443322, Emerald QLD 4720"},
    {"addr": "RSD 0355667788, Horsham VIC 3400"},
    {"addr": "PMB 0889123456, Katherine NT 0850"},
    {"addr": "MS 0741234567, Maryborough QLD 4650"},
    {"addr": "1800 222 333 Bruce Highway, Bowen QLD 4805"},
    {"addr": "0412 345 678 Princes Highway, Bairnsdale VIC 3875"},
    {"addr": "02 9876 5432 Pacific Highway, Kempsey NSW 2440"},
    {"addr": "07 4661 2345 Burnett Highway, Monto QLD 4630"},
    {"addr": "Lot No. 0499887766, Narrabri NSW 2390"},
    {"addr": "Plan #0387654321, Ararat VIC 3377"},
    {"addr": "Stage 0455667788, Beaudesert QLD 4285"},
    {"addr": "Allot 0351234567, Sale VIC 3850"},
    {"addr": "CA 0352345678, Benalla VIC 3672"},
    {"addr": "Parish 0267891234, Inverell NSW 2360"},
    {"addr": "12 Buxton Road, Buxton NSW 2571", "u": "https://farmbuy.com/property/12-buxton-road-buxton-nsw-2571-423001"},
    {"addr": "18 McGrath Road, Stanhope VIC 3623", "u": "https://farmbuy.com/property/18-mcgrath-road-stanhope-vic-3623-345045"},
    {"addr": "55 Hodges Lane, Ballarat VIC 3350", "u": "https://farmbuy.com/property/55-hodges-lane-ballarat-vic-3350-428607"},
    {"addr": "Lot 9 Stuart Highway, Katherine NT 0852", "u": "https://farmbuy.com/property/lot-9-stuart-highway-katherine-nt-0852-430406"},
    {"addr": "Lot 2 Arnhem Highway, Humpty Doo NT 0836", "u": "https://farmbuy.com/property/lot-2-arnhem-highway-humpty-doo-nt-0836-425343"},
]
for i, ov in enumerate(cadastral_rows):
    ordinary_cases.append((f"ord_cad_{i+1:02d}", base_row(40 + i, **ov)))

# Group C (40): Real Farmbuy price text / rural phrases (never mistaken for agencies/names/copied ads)
harmless_pts = [
    "Contact Agent",
    "Call Agent",
    "Call for price",
    "Phone Enquiries Welcome",
    "Enquiries Welcome",
    "Direct Access - $520,000",
    "Direct from Owner $490,000",
    "For Sale By Owner",
    "Offers Over $2,350,000 - Walk In/Walk Out",
    "Equestrian Properties Wanted -SW Region",
    "Expressions of Interest closing 15 March 2027",
    "EOI closing Thursday 28th January, 2027 at 5:00pm",
    "For Sale by Private Treaty (Price on Application)",
    "POA",
    "WIWO $1,450,000",
    "$720,000 - $790,000 I 11 Acres of Rural Lifestyle",
    "$2,700,000-$2,900,000 I Equine & Income-producing",
    "REDUCED! $2,900,000 + GST (excl water allocation)",
    "New Price Guide - Offers Around $990,000 + Water",
    "Motivated Seller! All Reasonable Offers Considered",
    "Deceased Estate - Offers Over $650,000",
    "Private Farm Property - $890,000",
    "Grazing Property $1.2M - $1.35M",
    "Rural Property - Offers Invited",
    "Acreage Property $580,000 Negotiable",
    "Horse Property - $760,000",
    "Country Property $640,000",
    "Offers over $500k - Northern Rivers",
    "$750,000 - Hunter Valley",
    "$1,150,000 - Darling Downs",
    "$690,000 - Granite Belt",
    "$820,000 - Scenic Rim",
    "$950,000 - Atherton Tablelands",
    "Auction 14 May 2027 at 11am",
    "Tender Closing 30 June 2027",
    "20000L tank & 4000 sqm shed - $620,000",
    "1000m river frontage - $1,300,000",
    "Call agent for inspection - $550,000",
    "Agent Enquiries Welcome - $710,000",
    "For Sale by Online Auction via Openn Negotiation",
]
for i, pt in enumerate(harmless_pts):
    ordinary_cases.append((f"ord_pt_{i+1:02d}", base_row(80 + i, pt=pt)))

# Group D (20): Legitimate "farm property" prose in addr/sub/pt
fp_prose_rows = [
    {"addr": "22 Farm Property Lane, Gympie QLD 4570"},
    {"addr": "Lot 3 Old Farm Property Road, Warwick QLD 4370"},
    {"pt": "Prime Farm Property - $780,000"},
    {"pt": "Fertile Farm Property $1.4M"},
    {"pt": "Hobby Farm Property - Offers Over $600k"},
    {"pt": "Mixed Farm Property $1.8M + GST"},
    {"pt": "Cattle Farm Property $2.1M"},
    {"pt": "Sheep Farm Property $1.6M"},
    {"pt": "Lifestyle Farm Property $850,000"},
    {"pt": "Coastal Farm Property $1.9M"},
    {"pt": "Vacant Farm Property $440,000"},
    {"pt": "Cleared Farm Property $530,000"},
    {"pt": "Fenced Farm Property $610,000"},
    {"pt": "Private Farm Property $720,000"},
    {"pt": "Family Farm Property $995,000"},
    {"pt": "Working Farm Property $1.75M"},
    {"pt": "Organic Farm Property $1.1M"},
    {"pt": "Productive Farm Property $2.4M"},
    {"pt": "Historic Farm Property $1.5M"},
    {"pt": "Established Farm Property $920,000"},
]
for i, ov in enumerate(fp_prose_rows):
    ordinary_cases.append((f"ord_fp_prose_{i+1:02d}", base_row(130 + i, **ov)))

# Group E (20): Harmless names/places containing the 3-letter private substring (built dynamically like test_r7_proof.py)
sub_words = [
    f"12 An{TAG} Parade, Tamworth NSW 2340",
    "44 Isaac River Road, Moranbah QLD 4744",
    f"19 {TAG_CAP}hariah Creek Road, Gympie QLD 4570",
    f"88 Bu{TAG}ott Street, Rockhampton QLD 4700",
    f"5 An{TAG} Avenue, Warwick QLD 4370",
    "310 Isaac Road, Clermont QLD 4721",
    f"72 An{TAG} Highway, Adelaide SA 5000",
    f"16 {TAG_CAP}hary Lane, Orange NSW 2800",
    "90 Penzance Road, Albany WA 6330",
    f"14 Ma{TAG} Creek Road, Tenterfield NSW 2372",
    f"250 An{TAG} Terrace, Geraldton WA 6530",
    "18 Isaac Street, Toowoomba QLD 4350",
    f"61 An{TAG} Drive, Kalgoorlie WA 6430",
    f"400 {TAG_CAP}harias Road, Bega NSW 2550",
    f"29 An{TAG} Way, Devonport TAS 7310",
    f"83 An{TAG} Close, Dubbo NSW 2830",
    "150 Isaac Plains Road, Dysart QLD 4745",
    f"7 An{TAG} Court, Mildura VIC 3500",
    f"104 An{TAG} Street, Chinchilla QLD 4413",
    f"58 Bu{TAG}ott Road, Emerald QLD 4720",
]
for i, addr in enumerate(sub_words):
    ordinary_cases.append((f"ord_sub_{i+1:02d}", base_row(160 + i, addr=addr)))

assert len(ordinary_cases) == 150, f"expected 150 ordinary cases, got {len(ordinary_cases)}"

for name, row in ordinary_cases:
    raw_js = "window.ACREAGE_DATA=" + json.dumps(
        {"scanned": "2026-12-30T06:00+00:00", "source": "farmbuy.com", "alert_rules": {}, "listings": [copy.deepcopy(row)]}
    ) + ";\n"
    hits = public_clean.scan_public_text(raw_js, f"{name}.js", is_json_js=True)
    ok(not hits, f"ORDINARY CASE FALSE POSITIVE ({name}): {hits}")
    cleaned_js = public_clean.clean_acreage_data_js(raw_js, quiet=True)
    parsed = json.loads(cleaned_js.split("=", 1)[1].strip().rstrip(";"))
    ok(len(parsed["listings"]) == 1, f"ORDINARY CASE DROPPED ({name})")
    if parsed["listings"]:
        c = parsed["listings"][0]
        ok(c["addr"] == row["addr"] and c["pt"] == row["pt"] and c["sub"] == row["sub"],
           f"ORDINARY CASE DAMAGED ({name}): addr {row['addr']!r}->{c['addr']!r}, pt {row['pt']!r}->{c['pt']!r}")


# =============================================================================
# 2b. 150 MADE-UP HIDDEN-CONTACT / LEAK CASES (must ALL be caught & cleaned)
# =============================================================================
leak_cases = []

# Group 1 (45): Missed agency names (pt + framed addr + multi-word + single-word + rural networks)
agency_leaks = [
    {"pt": "$590,000 - PRDnationwide Northern Rivers"},
    {"pt": "Offers over $720,000 - LAWD"},
    {"pt": "$495,000 - Professionals Gympie"},
    {"pt": "$880,000 | The Agency Central Queensland"},
    {"pt": "$650,000 - Buxton Ballarat"},
    {"pt": "$740,000 - Hodges"},
    {"pt": "$1.1M - Noel Jones"},
    {"pt": "$520,000 - OBrien Real Estate"},
    {"pt": "$610,000 - Eview Group"},
    {"pt": "$890,000 - Cunninghams Property"},
    {"pt": "$1.3M - Grant Daniel & Long"},
    {"pt": "$950,000 - Queensland Rural"},
    {"pt": "$780,000 - Hourn & Bishop"},
    {"pt": "$640,000 - R&W"},
    {"pt": "$530,000 - Area Specialist"},
    {"pt": "$695,000 - REMAX Precision"},
    {"pt": "$1.2M - APL Birch Rural"},
    {"pt": "$840,000 - AWN Livestock & Property NSW"},
    {"pt": "$475,000 - Abel Property"},
    {"pt": "$560,000 - Abra Agencies"},
    {"pt": "$710,000 - Alchin Ag Agency"},
    {"pt": "$630,000 - Alex Scott and Staff Sale"},
    {"pt": "$820,000 - McIntyre Property"},
    {"pt": "$910,000 - Charles Stewart & Co Colac"},
    {"pt": "$1.4M - Toop + Toop Rural"},
    {"pt": "$1.8M - Delta Agribusiness"},
    {"pt": "$2.2M - JLL Agribusiness"},
    {"pt": "$1.5M - Schute Bell Badgery Lumby"},
    {"pt": "$540,000 - Coronis Childers"},
    {"pt": "$790,000 - Hinternoosa"},
    {"pt": "$670,000 - Jurds"},
    {"pt": "$1.6M - TopX Australia"},
    {"pt": "$580,000 - Webster Cavanagh Rural"},
    {"pt": "$620,000 - Bowyer & Livermore"},
    {"pt": "$730,000 - Corcoran Parker"},
    {"pt": "$510,000 - Explore Property Mareeba"},
    {"pt": "$490,000 - @Realty"},
    {"pt": "$555,000 - Ray White Rural"},
    {"pt": "$615,000 - Elders Real Estate"},
    {"pt": "$685,000 - Nutrien Harcourts"},
    {"addr": "Lot 7 Hill Rd, Dalby QLD (Elders)"},
    {"addr": "18 Bush Rd, Bega NSW - McGrath Country"},
    {"addr": "12 Oak St, Gympie QLD | Buxton"},
    {"addr": "40 Pine Rd, Orange NSW - Harcourts"},
    {"addr": "22 River Rd, Warwick QLD (Professionals)"},
]
for i, ov in enumerate(agency_leaks):
    leak_cases.append((f"leak_agency_{i+1:02d}", base_row(300 + i, **ov)))

# Group 2 (30): Missed & varied AU phone formats
phone_leaks = [
    {"pt": "Offers over $550,000 +61 (0)428 776 543"},
    {"pt": "Call +61 (0) 428 776 543"},
    {"pt": "Ph +61 4 2877 6543"},
    {"pt": "Ph +61 (0) 4 2877 6543"},
    {"pt": "$520,000 - 04 2877 6543"},
    {"pt": "$520,000 - 0428 77 65 43"},
    {"pt": "Office 1300 78 94 56"},
    {"pt": "Freecall 1800 45 67 89"},
    {"pt": "$500k-0428 776 543"},
    {"pt": "$500k/0428776543"},
    {"addr": "88 River Rd/0428776543, Gympie QLD 4570"},
    {"addr": "Lot 5 0428 776 543, Warwick QLD 4370"},
    {"addr": "Lot 12 0412-345-678, Dubbo NSW 2830"},
    {"pt": "Call (07) 46 61 23 45"},
    {"pt": "Ring 02 98 76 54 32"},
    {"pt": "Tel +61 (0)2 9876 5432"},
    {"pt": "Tel +61 (0)7 4661 2345"},
    {"pt": "Mobile 0428.776.543"},
    {"pt": "Mobile 0428-77-65-43"},
    {"pt": "$600k-0419876543"},
    {"pt": "$600k/0746612345"},
    {"addr": "45 Creek Rd - Call 0412 345 678, Bega NSW 2550"},
    {"addr": "Lot 9, Dalby QLD Ph 07 4662 1234"},
    {"addr": "10 Hill Rd, Orange NSW +61 428 776 543"},
    {"pt": "1300-78-94-56 for details"},
    {"pt": "1800.123.456"},
    {"ct": "For Sale - 0428 776 543"},
    {"pt": "SMS 04 3911 2233"},
    {"pt": "Direct 03 54 32 10 98"},
    {"pt": "After hours 08 87 65 43 21"},
]
for i, ov in enumerate(phone_leaks):
    leak_cases.append((f"leak_phone_{i+1:02d}", base_row(360 + i, **ov)))

# Group 3 (30): Missed 'Agent:', 'Enquiries:', 'Direct:', 'Inspect with', trailing names, etc.
name_leaks = [
    {"pt": "Agent: Sarah Mitchell"},
    {"pt": "Listing agent: Mark Taylor"},
    {"pt": "Sales agent: David Henderson"},
    {"pt": "Selling agent: Rachel Cooper"},
    {"pt": "Enquiries: Bob Brown"},
    {"pt": "Enquiries to Jane Smith"},
    {"pt": "Enquiry: Peter Walsh"},
    {"pt": "Inquiries: Lisa Morgan"},
    {"pt": "Direct: Trevor Walsh"},
    {"pt": "Direct to Karen Lee"},
    {"pt": "Inspect with Sam O'Brien"},
    {"pt": "Inspection with Paul Kelly"},
    {"pt": "View with Emma Clarke"},
    {"pt": "Listed with Tom Wilson"},
    {"pt": "Exclusive to Greg Evans"},
    {"pt": "Exclusively with Helen Reid"},
    {"pt": "Handled by Chris Doyle"},
    {"pt": "Managed by Nicole Ward"},
    {"pt": "Attn: Darren Hughes"},
    {"pt": "$640,000 - Trevor Walsh"},
    {"pt": "Offers Over $550,000 | Sarah Mitchell"},
    {"pt": "$890,000 - J. Henderson"},
    {"pt": "$720,000 / Mark & Jenny Smith"},
    {"pt": "$510,000 / Dave & Lisa"},
    {"pt": "Call John Smith today"},
    {"pt": "Contact Agent Kylee Seeds"},
    {"pt": "Ask for Yvonne Bradley"},
    {"pt": "Speak to Adrian Whelan"},
    {"addr": "12 Oak Rd, Gympie QLD - Agent: Trevor Walsh"},
    {"ct": "For Sale - Direct: Sarah Mitchell"},
]
for i, ov in enumerate(name_leaks):
    leak_cases.append((f"leak_name_{i+1:02d}", base_row(400 + i, **ov)))

# Group 4 (25): Copied ad descriptions in pt/ct AND alternative JSON keys
copied_leaks = [
    {"pt": "Boasting panoramic views across the valley, this rare opportunity features four bedrooms, wrap-around verandah and dam."},
    {"pt": "Nestled in a peaceful pocket, discover this stunning 40 acre retreat with open plan living and gourmet kitchen."},
    {"pt": "Tucked away at the end of a quiet lane, move straight in and escape the hustle with nothing to do but enjoy."},
    {"pt": "Rare opportunity! Won't last long. Book your private inspection today to appreciate this spacious family home."},
    {"pt": "Welcome to this sprawling 50 acre farm. Inspection is a must. Arrange a private viewing with us today."},
    {"pt": "$650,000. Beautiful rolling hills with permanent creek. Four bedroom brick home with large shed. Fully fenced into six paddocks."},
    {"pt": "This exceptional rural holding offers rich volcanic soils, spring fed dams, steel cattle yards, machinery shed, comfortable three bedroom homestead and school bus at the gate for growing families."},
    {"pt": "Country living at its finest on 85 acres featuring a spacious modern homestead, bore water, solar power and fertile grazing flats."},
    {"pt": "Don't miss your own slice of paradise! Ideal for horses and cattle with sensational views and endless potential."},
    {"pt": "Must be seen to be appreciated! Secluded sanctuary with breathtaking views, three dams, timber cabin and off-grid solar."},
    {"desc": "A stunning 45 acre rural retreat with panoramic views."},
    {"description": "Copied listing description from portal."},
    {"ad_text": "Full copied marketing ad text."},
    {"summary": "Copied marketing summary paragraph from agent."},
    {"body": "Copied body text describing the house and paddocks."},
    {"blurb": "Agent blurb about this lifestyle acreage."},
    {"notes": "Copied agent marketing notes about inspections."},
    {"copy": "Copied ad copy from listing page."},
    {"ad_copy": "Another copied ad copy field."},
    {"ad_desc": "Copied ad_desc field."},
    {"listing_text": "Copied listing_text field."},
    {"listing_desc": "Copied listing_desc field."},
    {"marketing": "Copied marketing text."},
    {"marketing_text": "Copied marketing_text."},
    {"headline": "STUNNING TREE CHANGE DREAM - WON'T LAST!"},
]
for i, ov in enumerate(copied_leaks):
    leak_cases.append((f"leak_copied_{i+1:02d}", base_row(440 + i, **ov)))

# Group 5 (15): Emails (standard, underscore-in-domain, obfuscated)
email_leaks = [
    {"pt": "Email sales@ruralagency.com.au"},
    {"pt": "peter_jones@rural_sales.com.au"},
    {"pt": "sales [at] ruralagency.com.au"},
    {"pt": "info(at)farm.com.au"},
    {"pt": "agent {at} countryland.com.au"},
    {"pt": "enquiries [at] rural [dot] com.au"},
    {"pt": "contact(at)acreage(dot)com.au"},
    {"pt": "sales at ruralagency.com.au"},
    {"pt": "john.smith at farmbrokers.com.au"},
    {"addr": "10 Hill Rd, Bega NSW sales@agency.com.au"},
    {"addr": "Lot 4 Oak Rd, Gympie QLD info [at] rural_sales.com.au"},
    {"ct": "For Sale - agent@country_property.com.au"},
    {"pt": "$500k - jane_doe@north_coast.net.au"},
    {"pt": "Offers to bob@bush_blocks.org.au"},
    {"pt": "Direct: admin [at] land_group.com.au"},
]
for i, ov in enumerate(email_leaks):
    leak_cases.append((f"leak_email_{i+1:02d}", base_row(480 + i, **ov)))

# Group 6 (5): Farm Property portal records & standalone private tags
extra_leaks = [
    {"id": "fp998877", "src": "fp"},
    {"u": "https://www.farmproperty.com.au/listing/123456"},
    {"pt": "Listed on Farm Property Australia"},
    {"pt": f"Prepared by {TAG_CAP} - $500,000"},
    {"ag": "Hidden Agency Key"},
]
for i, ov in enumerate(extra_leaks):
    leak_cases.append((f"leak_extra_{i+1:02d}", base_row(510 + i, **ov)))

assert len(leak_cases) == 150, f"expected 150 leak cases, got {len(leak_cases)}"

for name, row in leak_cases:
    raw_js = "window.ACREAGE_DATA=" + json.dumps(
        {"scanned": "2026-12-30T06:00+00:00", "source": "farmbuy.com", "alert_rules": {}, "listings": [copy.deepcopy(row)]}
    ) + ";\n"
    hits = public_clean.scan_public_text(raw_js, f"{name}.js", is_json_js=True)
    ok(bool(hits), f"LEAK CASE MISSED by scan_public_text ({name}): row={row}")
    cleaned_js = public_clean.clean_acreage_data_js(raw_js, quiet=True)
    after_hits = public_clean.scan_public_text(cleaned_js, f"{name}_cleaned.js", is_json_js=True)
    ok(not after_hits, f"LEAK CASE SURVIVED clean_acreage_data_js ({name}): {after_hits}")

# Also verify scan_acreage.strip_contacts() catches the R8 gap patterns directly
for raw_pt, forbidden in [
    ("$590,000 - PRDnationwide Northern Rivers", "prd"),
    ("Offers over $720,000 - LAWD", "lawd"),
    ("Call +61 (0)428 776 543", "428"),
    ("$500k/0428776543", "0428776543"),
    ("Agent: Sarah Mitchell", "sarah"),
    ("Enquiries: Bob Brown", "brown"),
    ("Direct: Trevor Walsh", "walsh"),
    ("$640,000 - Trevor Walsh", "walsh"),
    ("sales [at] ruralagency.com.au", "ruralagency"),
    ("Boasting panoramic views across the valley, this rare opportunity features four bedrooms, wrap-around verandah and dam.", "boasting"),
]:
    c_pt = scan_acreage.strip_contacts(raw_pt)
    ok(forbidden not in c_pt.lower(), f"scan_acreage.strip_contacts missed {forbidden!r} in {raw_pt!r} -> {c_pt!r}")


# =============================================================================
# 3. scan_acreage.py --rescore: carried-over stale/invalid r['chk'] MUST be dropped
# =============================================================================
with tempfile.TemporaryDirectory() as td:
    today_iso = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    future_iso = (datetime.datetime.now(datetime.timezone.utc).date() + datetime.timedelta(days=5)).isoformat()
    old_iso = (datetime.datetime.now(datetime.timezone.utc).date() - datetime.timedelta(days=200)).isoformat()
    fake_cache = {
        "980001": {"v": 1, "fire": "Legacy v1"},
        "980002": {"v": 2, "at": old_iso, "flood": "Expired 200d"},
        "980003": {"v": 2, "at": future_iso, "veg": "Future check"},
        "980004": {"v": 2, "at": today_iso, "failed": True},
        # 980005 intentionally missing from catch-cache.json!
        "980006": {"v": 2, "at": today_iso, "fire": "Fresh valid v2 Bushfire"},
    }
    open(os.path.join(td, "catch-cache.json"), "w", encoding="utf-8").write(json.dumps(fake_cache))
    open(os.path.join(td, "suburb-centroids.json"), "w", encoding="utf-8").write("{}")
    open(os.path.join(td, "listed-curve.json"), "w", encoding="utf-8").write("[]")
    open(os.path.join(td, "listings-history.json"), "w", encoding="utf-8").write("{}")
    open(os.path.join(td, "sold-cache.json"), "w", encoding="utf-8").write("{}")
    open(os.path.join(td, "nsw-sales.json"), "w", encoding="utf-8").write("[]")
    open(os.path.join(td, "alert-rules.json"), "w", encoding="utf-8").write("{}")

    # Every row STARTS with a pre-existing carried-over r['chk'] (exactly as --rescore loads from acreage-data.js)
    rescore_rows = [
        base_row(601 + i, id=str(980001 + i), chk={"at": old_iso, "flood": "Old carried-over flood"})
        for i in range(6)
    ]
    old_here = scan_acreage.HERE
    old_allow = os.environ.get("ACREAGE_ALLOW_NO_NSW")
    try:
        os.environ["ACREAGE_ALLOW_NO_NSW"] = "1"
        scan_acreage.HERE = td
        scan_acreage.finish(rescore_rows, today_iso + "T06:00+00:00", keep_prev=False)
    finally:
        scan_acreage.HERE = old_here
        if old_allow is None:
            os.environ.pop("ACREAGE_ALLOW_NO_NSW", None)
        else:
            os.environ["ACREAGE_ALLOW_NO_NSW"] = old_allow
    out_d = json.loads(open(os.path.join(td, "acreage-data.js"), encoding="utf-8").read().split("=", 1)[1].strip().rstrip(";"))
    out_by_id = {str(r["id"]): r for r in out_d["listings"]}
    for stale_id in ("980001", "980002", "980003", "980004", "980005"):
        ok("chk" not in out_by_id[stale_id],
           f"--rescore kept stale carried-over chk on {stale_id}: {out_by_id[stale_id].get('chk')}")
    ok(out_by_id["980006"].get("chk", {}).get("fire") == "Fresh valid v2 Bushfire"
       and "flood" not in out_by_id["980006"].get("chk", {}),
       f"--rescore did not replace carried-over chk with fresh valid v2 entry on 980006: {out_by_id['980006'].get('chk')}")


# =============================================================================
# 4. scan_acreage.match_rules(): default excludes unchecked blocks unless incUnchecked=True
# =============================================================================
sa_unchecked = base_row(701, s="SA", sub="Strathalbyn")
nt_unchecked = base_row(702, s="NT", sub="Katherine")
nsw_checked_clear = base_row(703, s="NSW", sub="Mudgee", chk={"at": "2026-12-30"})
nsw_approx = base_row(704, s="NSW", sub="Mudgee", approx=True, chk={"at": "2026-12-30"})
nsw_flood = base_row(705, s="NSW", sub="Lismore", chk={"at": "2026-12-30", "flood": "Flood planning area"})

rule_strict = {"noFlood": True, "noFire": True}
rule_inc = {"noFlood": True, "noFire": True, "incUnchecked": True}

ok(not scan_acreage.match_rules(sa_unchecked, rule_strict), "match_rules should exclude unchecked SA block by default")
ok(not scan_acreage.match_rules(nt_unchecked, rule_strict), "match_rules should exclude unchecked NT block by default")
ok(not scan_acreage.match_rules(nsw_approx, rule_strict), "match_rules should exclude approx-point NSW block by default")
ok(scan_acreage.match_rules(nsw_checked_clear, rule_strict), "match_rules should keep verified clear NSW block")
ok(not scan_acreage.match_rules(nsw_flood, rule_strict), "match_rules should exclude flood-flagged NSW block")
ok(scan_acreage.match_rules(sa_unchecked, rule_inc), "match_rules should include unchecked SA block when incUnchecked=True")
ok(scan_acreage.match_rules(nt_unchecked, rule_inc), "match_rules should include unchecked NT block when incUnchecked=True")
ok(not scan_acreage.match_rules(nsw_flood, rule_inc), "match_rules must STILL exclude flood-flagged block even when incUnchecked=True")

if fails:
    print(f"R8 PROOF FAILED ({len(fails)} of {checks}):\n - " + "\n - ".join(fails[:30]))
    sys.exit(1)
print(f"R8 PROOF PASSED: {checks}/{checks} checks passed (drop guard + {hist_transitions} git transitions + 150 ordinary + 150 leaks + --rescore chk drop + match_rules)")
