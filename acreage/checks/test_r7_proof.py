#!/usr/bin/env python3
"""Round 7 proof suite:
  1. 100 made-up harmless cases (must NOT false-positive or stop the build)
  2. 100 made-up real-leak cases (must be caught by scan_public_text AND safely scrubbed/omitted per-field/per-listing by clean_acreage_data_js)
  3. Safer daily-refresh build proof (mixed harmless + bad listings carry on cleanly with 0 leaks published,
     while any leak that would really be published stops the build)
  4. scan_acreage.py agency-in-'pt' gap fix & scan_catches.load_cache() proof (no raw catch-cache.json read)

Usage:
  python3 -I checks/test_r7_proof.py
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
sys.path.insert(0, ACREAGE_DIR)

import public_clean
import scan_acreage

TAG = "".join(map(chr, (122, 97, 99)))
TAG_CAP = TAG.capitalize()
TAG_UP = TAG.upper()

fails = []
checks = 0


def ok(cond, msg):
    global checks
    checks += 1
    if not cond:
        fails.append(msg)


def base_row(idx, **overrides):
    r = {
        "id": str(950000 + idx),
        "s": "NSW",
        "sub": "Casino",
        "addr": f"{10 + idx} River Road, Casino NSW 2470",
        "pc": "2470",
        "a": 50.0,
        "pt": "$450,000",
        "p": 450000,
        "uo": False,
        "ct": "For Sale",
        "type": "Rural",
        "u": f"https://www.farmbuy.com/listing/sample-block-{950000 + idx}",
        "bed": 0,
        "feats": [],
        "flags": [],
        "desc": "",
        "lat": -28.86,
        "lng": 153.05,
    }
    r.update(overrides)
    return r


# =============================================================================
# 1. Build 100 made-up HARMLESS cases
# =============================================================================
harmless_cases = []

# 1a. 35 person/place names merely containing the 3-letter substring
harmless_names = [
    f"{TAG_CAP}hary", f"{TAG_CAP}hariah", f"{TAG_CAP}chaeus", f"{TAG_CAP}caria",
    f"{TAG_CAP}k", f"An{TAG}", f"Bu{TAG}ott", f"Bal{TAG}",
    f"Ko{TAG}", f"Pi{TAG}alla", f"Ma{TAG}", f"Ka{TAG}",
    f"Ta{TAG}", f"Mu{TAG}", f"Pro{TAG}", f"La{TAG}",
    f"Co{TAG}", f"Po{TAG}", f"Ro{TAG}", f"Va{TAG}",
    f"Mc{TAG_CAP}hary", f"{TAG_UP}HARY", f"AN{TAG_UP}", f"BU{TAG_UP}OTT",
    f"{TAG_CAP}k's Creek", f"{TAG_CAP}apa", f"{TAG_CAP}cone", f"{TAG_CAP}caro",
    f"{TAG_CAP}zek", f"{TAG_CAP}aria", f"{TAG_CAP}card", f"{TAG_CAP}cheo",
    f"{TAG_CAP}coni", f"Be{TAG}", f"De{TAG}",
]
assert len(harmless_names) == 35
for i, nm in enumerate(harmless_names):
    field_mode = i % 3
    if field_mode == 0:
        row = base_row(i + 1, addr=f"{12 + i} {nm} Lane, Gympie QLD 4570", s="QLD", sub="Gympie", pc="4570")
    elif field_mode == 1:
        row = base_row(i + 1, sub=f"{nm} Creek", addr=f"Lot {i + 1} Old Road, {nm} Creek NSW 2470")
    else:
        row = base_row(i + 1, pt=f"Offers over $420,000 ({nm} Valley block)", addr=f"10 {nm} Drive, Casino NSW 2470")
    harmless_cases.append((f"harmless_name_{i + 1:02d}", row))

# 1b. 30 ordinary English 'farm property' phrases in land/street/price descriptions
fp_phrases = [
    ("addr", "Lot 2 Farm Property Lane, Gympie QLD 4570"),
    ("addr", "45 Farm Property Road, Casino NSW 2470"),
    ("addr", "18 Old Farm Property Track, Colac VIC 3250"),
    ("addr", "Lot 9 North Farm Property Drive, Dalby QLD 4405"),
    ("addr", "300 Farm Property Creek Road, Bega NSW 2550"),
    ("pt", "Offers over $500,000 for this farm property"),
    ("pt", "$650,000 - ideal rural farm property"),
    ("pt", "Great farm property, $495,000"),
    ("pt", "Mixed farm property - $820,000"),
    ("pt", "Grazing farm property $1,100,000"),
    ("pt", "120 acre farm property, offers above $750k"),
    ("pt", "Hobby farm property - $390,000"),
    ("pt", "Quiet farm property near town, $540,000"),
    ("pt", "Fertile farm property $920,000 neg"),
    ("pt", "Lifestyle farm property - Price guide $600k-$650k"),
    ("pt", "Well-watered farm property $780,000"),
    ("pt", "Family farm property, $580,000"),
    ("pt", "Cropping farm property - $1.4M"),
    ("pt", "Cattle farm property $1,250,000"),
    ("pt", "Timbered farm property $310,000"),
    ("pt", "Elevated farm property with views $670,000"),
    ("pt", "Off-grid farm property $360,000"),
    ("pt", "Freehold farm property $490,000"),
    ("pt", "Creek-front farm property $845,000"),
    ("pt", "Private farm property $515,000"),
    ("pt", "Productive farm property $1.05M"),
    ("pt", "Small farm property $410,000"),
    ("pt", "Coastal farm property $995,000"),
    ("type", "Farm Property, Grazing"),
    ("type", "Mixed Farm Property"),
]
assert len(fp_phrases) == 30
for i, (fk, val) in enumerate(fp_phrases):
    harmless_cases.append((f"harmless_fp_phrase_{i + 1:02d}", base_row(40 + i, **{fk: val})))

# 1c. 35 phone-like digit sequences in addresses (cadastral/lot/DP/street numbers) + legitimate road names
addr_digit_cases = [
    "Lot 0412345678 Bruxner Highway, Casino NSW 2470",
    "DP 0412 345 678, Old Northern Road, Wisemans Ferry NSW 2775",
    "Lot 1 / DP 02 9876 5432, Crown Road, Lithgow NSW 2790",
    "SP 07 4123 4567, Bruce Highway, Gympie QLD 4570",
    "RP 08 8234 5678, Stuart Highway, Alice Springs NT 0870",
    "CP 03 5234 5678, Princes Highway, Colac VIC 3250",
    "PS 03 5762 4455, Midland Highway, Benalla VIC 3672",
    "Plan 1300 456 789, Newell Highway, Moree NSW 2400",
    "Parcel 1800 123 456, Midlands Highway, Campbell Town TAS 7210",
    "Title 0423-456-789, Warrego Highway, Dalby QLD 4405",
    "Section 0411.222.333, Pacific Highway, Grafton NSW 2460",
    "Crown Allotment 0741234567, Burnett Highway, Biloela QLD 4715",
    "Portion 0298765432, Hume Highway, Yass NSW 2582",
    "RMB 0412 345 678, Wagga Wagga NSW 2650",
    "RSD 03 5432 1098, Bendigo VIC 3550",
    "PMB 08 8952 1234, Katherine NT 0850",
    "1300 456 789 Warrego Highway, Dalby QLD 4405",
    "1800 234 567 Princes Road, Colac VIC 3250",
    "0412345678 Old Creek Road, Tamworth NSW 2340",
    "02 9876 5432 Bells Line of Road, Kurrajong NSW 2758",
    "07 4661 2345 New England Highway, Warwick QLD 4370",
    "Lot 1 / DP 0455 667 788, Glen Innes NSW 2370",
    "Block 0400 111 222, Young NSW 2594",
    "Vol 03 5123 4567, Sale VIC 3850",
    "Folio 07 4922 3344, Rockhampton QLD 4700",
    "Unit 0499 888 777, Bega NSW 2550",
    "CA 03 5331 2233, Ballarat VIC 3350",
    "TP 02 6583 1122, Port Macquarie NSW 2444",
    "LP 03 5721 9988, Wangaratta VIC 3677",
    "MS 1300 987 654, Kingaroy QLD 4610",
    "Chainage 1800 654 321, Flinders Highway, Charters Towers QLD 4820",
    "Stage 0488 777 666, Goulburn NSW 2580",
    "Lot 3 McGrath Road, Stanhope VIC 3623",
    "15 Elderslie Road, Branxton NSW 2335",
    "0412 345 678 Scenic Drive, Maleny QLD 4552",
]
assert len(addr_digit_cases) == 35
for i, addr in enumerate(addr_digit_cases):
    harmless_cases.append((f"harmless_addr_digits_{i + 1:02d}", base_row(80 + i, addr=addr)))

assert len(harmless_cases) == 100

for name, row in harmless_cases:
    raw_js = "window.ACREAGE_DATA=" + json.dumps({"scanned": "2026-12-30T06:00+00:00", "source": "farmbuy.com", "alert_rules": {}, "listings": [copy.deepcopy(row)]}) + ";\n"
    # 1. Must have 0 violations when scanned directly
    hits = public_clean.scan_public_text(raw_js, f"{name}.js", is_json_js=True)
    ok(not hits, f"HARMLESS FALSE POSITIVE in scan_public_text ({name}): {hits}")
    # 2. Must survive clean_acreage_data_js intact (0 scrubbed, 0 omitted, 0 dropped)
    rep = {"scrubbed_fields": [], "omitted_fields": [], "dropped_listings": []}
    cleaned_js = public_clean.clean_acreage_data_js(raw_js, report=rep, quiet=True)
    ok(not rep["scrubbed_fields"] and not rep["omitted_fields"] and not rep["dropped_listings"],
       f"HARMLESS OVER-CLEANED ({name}): {rep}")
    cleaned_data = json.loads(cleaned_js.split("=", 1)[1].strip().rstrip(";"))
    ok(len(cleaned_data["listings"]) == 1 and cleaned_data["listings"][0]["addr"] == row["addr"] and cleaned_data["listings"][0]["pt"] == row["pt"],
       f"HARMLESS DATA ALTERED ({name})")


# =============================================================================
# 2. Build 100 made-up REAL-LEAK / BAD cases
# =============================================================================
bad_cases = []

# 2a. 20 real agency names in pt (including the R6 NOT_NAME gap), ct, and addr
agency_leaks = [
    ("pt", "Contact Ray White Rural"),
    ("pt", "Offers over $500,000 - Elders Real Estate"),
    ("pt", "Call Nutrien Harcourts for price"),
    ("pt", "Marketed by LJ Hooker Rural"),
    ("pt", "First National Real Estate $600,000"),
    ("pt", "$450,000 - Raine & Horne Rural"),
    ("pt", "Century 21 Rural $520,000"),
    ("pt", "$710,000 RE/MAX Country"),
    ("pt", "Belle Property Country - $890,000"),
    ("pt", "Sotheby's International Realty $1.2M"),
    ("pt", "$430,000 One Agency Country"),
    ("pt", "McGrath Estate Agents $950,000"),
    ("pt", "Stockdale & Leggo $540,000"),
    ("pt", "Barry Plant Rural $680,000"),
    ("pt", "Colliers Agribusiness - EOI"),
    ("pt", "CBRE Agribusiness $2.1M"),
    ("pt", "Inglis Rural Property $1.8M"),
    ("pt", "Landmark Harcourts $475,000"),
    ("pt", "Smith Rural Pty Ltd $510,000"),
    ("addr", "12 Creek Rd, Casino NSW - Ray White Rural"),
]
assert len(agency_leaks) == 20
for i, (fk, val) in enumerate(agency_leaks):
    bad_cases.append((f"bad_agency_{i + 1:02d}", base_row(200 + i, **{fk: val}), "scrub_or_omit"))

# 2b. 20 real phone numbers across pt, ct, and addr
phone_leaks = [
    ("pt", "Offers over $500,000 - Call 0412 345 678"),
    ("pt", "$420,000 Ph 07 4123 4567"),
    ("pt", "Price guide $600k (02) 9876 5432"),
    ("pt", "$550,000 +61 412 345 678"),
    ("pt", "Call +61 2 9876 5432 for details"),
    ("pt", "$395,000 - 0412-345-678"),
    ("pt", "$480k 0412.345.678"),
    ("pt", "$525,000 0412345678"),
    ("pt", "Enquire 1300 456 789"),
    ("pt", "Freecall 1800 123 456"),
    ("pt", "$700,000 (03) 5234 5678"),
    ("pt", "$640,000 (08) 8234 5678"),
    ("pt", "+61 (0)7 4661 2345"),
    ("ct", "For Sale - call 0499 111 222"),
    ("addr", "12 Creek Road, Casino NSW, Call 0412 345 678"),
    ("addr", "12 Creek Road, Casino NSW - Ph: 07 4123 4567"),
    ("addr", "12 Creek Road, Casino NSW (02) 9876 5432"),
    ("addr", "12 Creek Road, Casino NSW +61 412 345 678"),
    ("addr", "12 Creek Road, Casino NSW, 0412 345 678"),
    ("addr", "Lot 1 Creek Road, Gympie QLD, 07 5482 1234"),
]
assert len(phone_leaks) == 20
for i, (fk, val) in enumerate(phone_leaks):
    bad_cases.append((f"bad_phone_{i + 1:02d}", base_row(230 + i, **{fk: val}), "scrub_or_omit"))

# 2c. 15 real email addresses across pt, ct, addr, u
email_leaks = [
    ("pt", "Email sales@ruralagency.com.au for price"),
    ("pt", "$500,000 - john.smith@agency.com.au"),
    ("pt", "Offers to team@countryrealty.net.au"),
    ("pt", "enquiries@propertygroup.com"),
    ("pt", "admin+rural@broker.au"),
    ("pt", "info@farmagents.com.au $620k"),
    ("pt", "bob_brown@land.com.au"),
    ("pt", "office@rural-sales.org.au"),
    ("pt", "agent1@bushblocks.co"),
    ("ct", "For Sale - contact@agency.com.au"),
    ("addr", "12 Creek Rd, sales@agency.com.au"),
    ("addr", "Lot 5 Main St (info@re.com.au)"),
    ("u", "https://www.farmbuy.com/listing/email-sales@agency.com.au-99"),
    ("pt", "jane.doe@elders-mock.com.au"),
    ("pt", "Direct: mark@ruralbroker.com.au"),
]
assert len(email_leaks) == 15
for i, (fk, val) in enumerate(email_leaks):
    bad_cases.append((f"bad_email_{i + 1:02d}", base_row(260 + i, **{fk: val}), "scrub_or_omit"))

# 2d. 15 real agent/contact person names in pt, ct, addr
person_leaks = [
    ("pt", "Contact John Smith for price"),
    ("pt", "Call Sarah Jones today"),
    ("pt", "Ask for Bob Brown"),
    ("pt", "Speak to Mary Wilson"),
    ("pt", "Phone David Lee or Emma Taylor"),
    ("pt", "Listed by Peter Adams"),
    ("pt", "Enquire with Kate White"),
    ("pt", "Talk to Michael Clarke"),
    ("pt", "SMS Greg Harris"),
    ("pt", "Ring Andrew Walker"),
    ("pt", "Contact Agent Julie Roberts"),
    ("pt", "Offers over $500k | Tom & Jerry"),
    ("pt", "$450,000 / Dave and Lisa"),
    ("ct", "Contact Mark Evans"),
    ("addr", "12 Creek Rd, Casino NSW - Contact Brian Kelly"),
]
assert len(person_leaks) == 15
for i, (fk, val) in enumerate(person_leaks):
    bad_cases.append((f"bad_person_{i + 1:02d}", base_row(280 + i, **{fk: val}), "scrub_or_omit"))

# 2e. 10 copied ad descriptions
for i in range(10):
    if i < 6:
        row = base_row(300 + i, desc=f"Stunning {50 + i * 10} acre rolling hills with creek frontage and panoramic views. Inspect today!")
    elif i < 8:
        row = base_row(300 + i, description="Rare opportunity to secure prime grazing country with two dams and power.")
    else:
        row = base_row(300 + i, ad_text="Nestled in a quiet valley, this lifestyle block offers privacy and fertile soils.")
    bad_cases.append((f"bad_desc_{i + 1:02d}", row, "scrub_or_omit"))

# 2f. 10 agency/contact JSON keys & non-empty alert_rules
key_leaks = [
    {"ag": "Ray White Rural Casino"},
    {"ag": "Elders Real Estate Gympie"},
    {"agency": "Nutrien Harcourts"},
    {"agent_name": "John Smith"},
    {"agent": "Sarah Jones"},
    {"realestate": "LJ Hooker Rural"},
    {"phone": "0412 345 678"},
    {"email": "sales@agency.com.au"},
    {"contact": "Bob Brown"},
    {"ads": [{"id": "999999", "ag": "Nested Agency Name"}]},
]
assert len(key_leaks) == 10
for i, extra in enumerate(key_leaks):
    bad_cases.append((f"bad_key_{i + 1:02d}", base_row(320 + i, **extra), "scrub_or_omit"))

# 2g. 5 banned Farm Property source records
fp_leaks = [
    base_row(340, src="fp"),
    base_row(341, id="fp987654"),
    base_row(342, u="https://www.farmproperty.com.au/listing/12345"),
    base_row(343, pt="Listed on Farm Property - $500,000"),
    base_row(344, pt="Source: Farm Property Australia"),
]
for i, row in enumerate(fp_leaks):
    bad_cases.append((f"bad_fp_source_{i + 1:02d}", row, "scrub_or_omit"))

# 2h. 5 banned standalone/identifier/camelCase private tag leaks
priv_leaks = [
    base_row(350, pt=f"Contact {TAG_CAP} for details"),
    base_row(351, addr=f"12 Creek Rd, {TAG_CAP}'s Farm"),
    base_row(352, u=f"https://www.farmbuy.com/listing/au.{TAG}.acreagefinder"),
    base_row(353, pt=f"$500k ({TAG}App)"),
    base_row(354, sub=f"get{TAG_CAP}"),
]
for i, row in enumerate(priv_leaks):
    bad_cases.append((f"bad_private_tag_{i + 1:02d}", row, "scrub_or_omit"))

assert len(bad_cases) == 100

for name, row, _mode in bad_cases:
    raw_js = "window.ACREAGE_DATA=" + json.dumps({"scanned": "2026-12-30T06:00+00:00", "source": "farmbuy.com", "alert_rules": {}, "listings": [copy.deepcopy(row)]}) + ";\n"
    # 1. MUST be caught by scan_public_text if uncleaned
    hits = public_clean.scan_public_text(raw_js, f"{name}.js", is_json_js=True)
    ok(bool(hits), f"BAD CASE MISSED by scan_public_text ({name})")
    # 2. MUST be safely cleaned by clean_acreage_data_js so post-clean scan has 0 violations
    cleaned_js = public_clean.clean_acreage_data_js(raw_js, quiet=True)
    after_hits = public_clean.scan_public_text(cleaned_js, f"{name}_cleaned.js", is_json_js=True)
    ok(not after_hits, f"BAD CASE STILL LEAKED after clean_acreage_data_js ({name}): {after_hits}")


# =============================================================================
# 3. Safer behaviour proof: mixed 100 harmless + 100 bad listings in one file
#    carries on cleanly, keeps all 100 harmless listings intact, publishes 0 leaks,
#    AND public_clean.py --check stops the whole build if a real leak survives!
# =============================================================================
mixed_listings = [copy.deepcopy(r) for _, r in harmless_cases] + [copy.deepcopy(r) for _, r, _ in bad_cases]
mixed_raw = "window.ACREAGE_DATA=" + json.dumps({
    "scanned": "2026-12-30T06:00+00:00",
    "source": "farmbuy.com",
    "alert_rules": {"maxPrice": 500000},
    "listings": mixed_listings,
}) + ";\n"
rep_mixed = {"scrubbed_fields": [], "omitted_fields": [], "dropped_listings": []}
mixed_cleaned = public_clean.clean_acreage_data_js(mixed_raw, report=rep_mixed, quiet=True)
mixed_after_hits = public_clean.scan_public_text(mixed_cleaned, "mixed.js", is_json_js=True)
ok(not mixed_after_hits, f"Mixed 200-case cleaned file still had violations: {mixed_after_hits[:5]}")
parsed_mixed = json.loads(mixed_cleaned.split("=", 1)[1].strip().rstrip(";"))
by_id_mixed = {str(r["id"]): r for r in parsed_mixed["listings"]}
harmless_kept = sum(1 for _, r in harmless_cases if str(r["id"]) in by_id_mixed and by_id_mixed[str(r["id"])]["addr"] == r["addr"] and by_id_mixed[str(r["id"])]["pt"] == r["pt"])
ok(harmless_kept == 100, f"Expected all 100 harmless listings preserved intact, got {harmless_kept}/100")
ok(parsed_mixed["alert_rules"] == {}, "Mixed clean did not blank alert_rules")
ok(len(rep_mixed["dropped_listings"]) >= 5, f"Expected >=5 unrecoverable bad listings dropped (fp + bad core u/sub), got {len(rep_mixed['dropped_listings'])}")
ok(len(rep_mixed["scrubbed_fields"]) + len(rep_mixed["omitted_fields"]) >= 50,
   f"Expected >=50 doubtful fields scrubbed/omitted while carrying on, got {len(rep_mixed['scrubbed_fields']) + len(rep_mixed['omitted_fields'])}")

# Prove --check STILL stops the whole build when a real leak would really be published
with tempfile.TemporaryDirectory() as td:
    for fname, body in [
        ("phone.html", "<html><body>Call 0412 345 678</body></html>"),
        ("email.html", "<html><body>sales@agency.com.au</body></html>"),
        ("agency.html", "<html><body>Listed by Ray White Rural</body></html>"),
        ("desc.js", 'window.ACREAGE_DATA={"listings":[{"id":"1","desc":"Copied ad description"}]};\n'),
        ("fp.js", 'window.ACREAGE_DATA={"listings":[{"id":"fp123","src":"fp"}]};\n'),
        ("priv.html", f"<html><body>Built by {TAG_CAP}</body></html>"),
        ("apk.html", '<html><body><a href="AcreageFinder.apk">Get app</a></body></html>'),
    ]:
        p = os.path.join(td, fname)
        open(p, "w", encoding="utf-8").write(body)
        r = subprocess.run([sys.executable, "-I", os.path.join(ACREAGE_DIR, "public_clean.py"), "--check", p], capture_output=True, text=True)
        ok(r.returncode != 0, f"public_clean.py --check did NOT stop on published leak {fname}")

    # Prove harmless HTML/JS with embedded address digits, 'farm property' prose, and longer names PASSES --check
    safe_html = os.path.join(td, "safe-page.html")
    safe_data = "window.ACREAGE_DATA=" + json.dumps({
        "scanned": "2026-12-30T06:00+00:00",
        "source": "farmbuy.com",
        "alert_rules": {},
        "listings": [copy.deepcopy(r) for _, r in harmless_cases],
    }) + ";\n"
    open(safe_html, "w", encoding="utf-8").write(f"<!doctype html><html><body><p>Lot 2 Farm Property Lane</p><script>{safe_data}</script></body></html>")
    r_safe = subprocess.run([sys.executable, "-I", os.path.join(ACREAGE_DIR, "public_clean.py"), "--check", safe_html], capture_output=True, text=True)
    ok(r_safe.returncode == 0, f"public_clean.py --check stopped on harmless embedded page: {r_safe.stderr}")


# =============================================================================
# 4. scan_acreage.py fixes: agency-in-'pt' gap & scan_catches.load_cache()
# =============================================================================
for raw_pt, forbidden in [
    ("Contact Ray White Rural", "ray white"),
    ("Offers over $500,000 - Elders Real Estate", "elders"),
    ("Call Nutrien Harcourts", "harcourts"),
    ("Marketed by LJ Hooker Rural", "hooker"),
    ("First National Real Estate $600k", "first national"),
    ("Landmark Harcourts $450k", "landmark"),
]:
    cleaned_pt = scan_acreage.strip_contacts(raw_pt)
    ok(forbidden not in cleaned_pt.lower(), f"scan_acreage.strip_contacts missed agency {forbidden!r} in {raw_pt!r} -> {cleaned_pt!r}")

# Prove scan_acreage.py uses scan_catches.load_cache() (no raw json.load of catch-cache.json)
scan_src = open(os.path.join(ACREAGE_DIR, "scan_acreage.py"), encoding="utf-8").read()
ok("json.load(open(os.path.join(HERE, \"catch-cache.json\")))" not in scan_src,
   "scan_acreage.py still reads catch-cache.json with raw json.load()")
ok("load_cache" in scan_src and "scan_catches" in scan_src,
   "scan_acreage.py does not use scan_catches.load_cache()")

# Functional proof of catch-cache validation via scan_acreage.finish() in an isolated temp copy
with tempfile.TemporaryDirectory() as td:
    today_iso = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    future_iso = (datetime.datetime.now(datetime.timezone.utc).date() + datetime.timedelta(days=5)).isoformat()
    old_iso = (datetime.datetime.now(datetime.timezone.utc).date() - datetime.timedelta(days=200)).isoformat()
    fake_cache = {
        "990001": {"v": 1, "fire": "Legacy v1 entry"},
        "990002": {"v": 2, "at": old_iso, "flood": "Expired entry"},
        "990003": {"v": 2, "at": future_iso, "veg": "Future entry"},
        "990004": {"v": 2, "at": today_iso, "failed": True},
        "990005": {"v": 2, "at": today_iso, "fire": "Valid v2 Bushfire"},
    }
    open(os.path.join(td, "catch-cache.json"), "w", encoding="utf-8").write(json.dumps(fake_cache))
    open(os.path.join(td, "suburb-centroids.json"), "w", encoding="utf-8").write("{}")
    open(os.path.join(td, "listed-curve.json"), "w", encoding="utf-8").write("[]")
    open(os.path.join(td, "listings-history.json"), "w", encoding="utf-8").write("{}")
    open(os.path.join(td, "sold-cache.json"), "w", encoding="utf-8").write("{}")
    open(os.path.join(td, "nsw-sales.json"), "w", encoding="utf-8").write("[]")
    open(os.path.join(td, "alert-rules.json"), "w", encoding="utf-8").write("{}")
    test_rows = [base_row(40001 + i, id=str(990001 + i)) for i in range(5)]
    old_here = scan_acreage.HERE
    old_allow = os.environ.get("ACREAGE_ALLOW_NO_NSW")
    try:
        os.environ["ACREAGE_ALLOW_NO_NSW"] = "1"
        scan_acreage.HERE = td
        scan_acreage.finish(test_rows, today_iso + "T06:00+00:00", keep_prev=False)
    finally:
        scan_acreage.HERE = old_here
        if old_allow is None:
            os.environ.pop("ACREAGE_ALLOW_NO_NSW", None)
        else:
            os.environ["ACREAGE_ALLOW_NO_NSW"] = old_allow
    out_d = json.loads(open(os.path.join(td, "acreage-data.js"), encoding="utf-8").read().split("=", 1)[1].strip().rstrip(";"))
    out_by_id = {str(r["id"]): r for r in out_d["listings"]}
    for bad_id in ("990001", "990002", "990003", "990004"):
        ok("chk" not in out_by_id[bad_id], f"scan_acreage.finish() copied invalid catch-cache entry {bad_id}: {out_by_id[bad_id].get('chk')}")
    ok(out_by_id["990005"].get("chk", {}).get("fire") == "Valid v2 Bushfire" and out_by_id["990005"]["chk"].get("at") == today_iso,
       f"scan_acreage.finish() did not attach valid v2 catch-cache entry: {out_by_id['990005'].get('chk')}")

if fails:
    print(f"R7 PROOF FAILED ({len(fails)} of {checks}):\n - " + "\n - ".join(fails[:30]))
    sys.exit(1)
print(f"R7 PROOF PASSED: {checks}/{checks} checks passed (100 harmless + 100 bad cases + safer clean + scan_acreage fixes)")
