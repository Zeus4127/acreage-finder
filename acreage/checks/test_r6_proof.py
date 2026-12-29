#!/usr/bin/env python3
"""Round 6 static, build-gate, and repo-hygiene tests.
Designed to FAIL on Round 5 (9a5b5b5) and PASS on Round 6 (tower/acreage-r6).
Usage:
  python3 -I checks/test_r6_proof.py REPO_DIR SITE_DIR BUILT_PAGE_HTML
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

repo_dir = os.path.abspath(sys.argv[1])
site_dir = os.path.abspath(sys.argv[2])
built_page = os.path.abspath(sys.argv[3])
acreage_dir = os.path.join(repo_dir, "acreage")

fails = []
checks = 0


def ok(cond, msg):
    global checks
    checks += 1
    if not cond:
        fails.append(msg)


# 1. No agency/agent 'ag' field in built public data (full, light list, single-file page)
for fname in ("acreage-data.js", "acreage-list.js"):
    p = os.path.join(site_dir, fname)
    txt = open(p, encoding="utf-8").read()
    d = json.loads(txt.split("=", 1)[1].strip().rstrip(";"))
    ag_n = sum(1 for r in d.get("listings", []) if "ag" in r)
    ok(ag_n == 0, f"{fname} still has 'ag' key on {ag_n} listings")
    ok('"ag":' not in txt, f"{fname} still contains raw '\"ag\":'")
    ok(not d.get("alert_rules"), f"{fname} still has non-empty alert_rules")

page_txt = open(built_page, encoding="utf-8").read()
ok('"ag":' not in page_txt, "built acreage-finder.html still contains raw '\"ag\":'")
ok("Listed by ${" not in page_txt and "Listed by " not in page_txt, "built acreage-finder.html still renders 'Listed by'")

# 2. No 'Listed by <agency>' or x.ag rendering in templates
for rel in ("site.html", "acreage.html"):
    t = open(os.path.join(acreage_dir, rel), encoding="utf-8").read()
    ok("x.ag" not in t and "o.ag" not in t, f"{rel} still references x.ag or o.ag")
    ok("Listed by ${" not in t, f"{rel} still has 'Listed by' agency line")
    ok("Original listing" in t, f"{rel} does not replace 'Listed by' with an Original listing link")

# 3. No phone numbers, emails, Farm Property, old APK, CLAUDE.md, HANDOVER.md, or disallowed name in public site
PHONE_RE = re.compile(
    r"(?<![\d$./-])(?:\+?61[\s.-]?[23478][\s.-]?\d{4}[\s.-]?\d{4}"
    r"|\(?0[2378]\)?[\s.-]?\d{4}[\s.-]?\d{4}"
    r"|04\d{2}[\s.-]?\d{3}[\s.-]?\d{3}"
    r"|1[38]00[\s.-]?\d{3}[\s.-]?\d{3})(?!\d)"
)
EMAIL_RE = re.compile(r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}(?![A-Za-z0-9.-])")
PRIVATE_TAG = "".join(map(chr, (122, 97, 99)))
PRIVATE_TAG_RE = re.compile(PRIVATE_TAG, re.I)
SAFE_STREET = "an" + PRIVATE_TAG

for root, _, files in os.walk(site_dir):
    for fn in sorted(files):
        full = os.path.join(root, fn)
        rel = os.path.relpath(full, site_dir).replace("\\", "/")
        low = fn.lower()
        ok(not low.endswith(".apk") and low not in ("claude.md", "handover.md"), f"forbidden public file: {rel}")
        if os.path.splitext(low)[1] in (".html", ".js", ".json", ".md", ".txt"):
            s = open(full, encoding="utf-8", errors="replace").read()
            ok(not PHONE_RE.search(s), f"phone number in public file {rel}")
            ok(not EMAIL_RE.search(s), f"email address in public file {rel}")
            ok("farmproperty" not in s.lower() and "farm property" not in s.lower(), f"Farm Property in {rel}")
            tag_hits = [s[max(0, m.start()-8):m.end()+8] for m in PRIVATE_TAG_RE.finditer(s) if SAFE_STREET not in s[max(0, m.start()-8):m.end()+8].lower()]
            ok(not tag_hits, f"disallowed private tag hit in {rel}: {len(tag_hits)}")
            if low.endswith(".html"):
                ok('name="robots" content="noindex, nofollow"' in s, f"missing noindex in {rel}")

# 4. No android/ folder or test_android_update.py or disallowed package name in public repo working tree
ok(not os.path.exists(os.path.join(acreage_dir, "android")), "acreage/android still exists in public branch")
ok(not os.path.exists(os.path.join(acreage_dir, "checks", "test_android_update.py")), "test_android_update.py still exists in public branch")
for root, dirs, files in os.walk(repo_dir):
    dirs[:] = [d for d in dirs if d != ".git"]
    for fn in files:
        full = os.path.join(root, fn)
        rel = os.path.relpath(full, repo_dir).replace("\\", "/")
        ok(PRIVATE_TAG not in rel.lower(), f"disallowed path in public repo: {rel}")
        if os.path.splitext(fn.lower())[1] in (".py", ".js", ".html", ".sh", ".xml", ".java", ".md", ".json"):
            if os.path.getsize(full) > 25_000_000:
                continue
            s = open(full, encoding="utf-8", errors="ignore").read()
            hits = [s[max(0, m.start()-8):m.end()+8] for m in PRIVATE_TAG_RE.finditer(s) if SAFE_STREET not in s[max(0, m.start()-8):m.end()+8].lower()]
            ok(not hits, f"disallowed private tag in repo file {rel}: {len(hits)}")

# 5. Build-time safer clean + hard-stop gate proof:
#    - Dirty listing fields in acreage-data.js are scrubbed/omitted so the build succeeds cleanly with 0 leaks.
#    - Anything bad that would actually be published (e.g. in site.html / acreage.html or uncleaned file) stops the build.
pc_path = os.path.join(acreage_dir, "public_clean.py")
ok(os.path.exists(pc_path), "public_clean.py build gate module missing")
if os.path.exists(pc_path):
    with tempfile.TemporaryDirectory() as td:
        for case_name, mutate_fn in [
            ("injected_phone", lambda s: s.replace('"pt":"', '"pt":"Call 0412 345 678 ', 1)),
            ("injected_email", lambda s: s.replace('"pt":"', '"pt":"sales@agency.com.au ', 1)),
        ]:
            work = os.path.join(td, case_name)
            shutil.copytree(acreage_dir, os.path.join(work, "acreage"),
                            ignore=shutil.ignore_patterns("*.jpg", "ref", "history", "sold-cache.json", "details-cache.json"))
            os.makedirs(os.path.join(work, "acreage", "media"), exist_ok=True)
            for fn in os.listdir(os.path.join(acreage_dir, "media")):
                if fn.endswith((".jpg", ".md")):
                    shutil.copy2(os.path.join(acreage_dir, "media", fn), os.path.join(work, "acreage", "media", fn))
            dp = os.path.join(work, "acreage", "acreage-data.js")
            raw_dp = open(dp, encoding="utf-8").read()
            open(dp, "w", encoding="utf-8").write(mutate_fn(raw_dp))
            out_s = os.path.join(work, "out_site")
            out_p = os.path.join(work, "out_page.html")
            rs = subprocess.run([sys.executable, "-I", os.path.join(work, "acreage", "build_site.py"), out_s], capture_output=True, text=True)
            rp = subprocess.run([sys.executable, "-I", os.path.join(work, "acreage", "build_page.py"), out_p], capture_output=True, text=True)
            ok(rs.returncode == 0, f"build_site.py stopped on scrubbable {case_name}: {rs.stderr}")
            ok(rp.returncode == 0, f"build_page.py stopped on scrubbable {case_name}: {rp.stderr}")
            if rs.returncode == 0:
                built_d = open(os.path.join(out_s, "acreage-data.js"), encoding="utf-8").read()
                ok("0412 345 678" not in built_d and "sales@agency.com.au" not in built_d, f"build_site.py leaked {case_name}")
            if rp.returncode == 0:
                built_h = open(out_p, encoding="utf-8").read()
                ok("0412 345 678" not in built_h and "sales@agency.com.au" not in built_h, f"build_page.py leaked {case_name}")
        # Prove build_site.py and build_page.py STILL stop if a phone/email would really be published in HTML
        for case_name, bad_snippet in [
            ("template_phone", "<span>Call 0412 345 678</span>"),
            ("template_email", "<span>sales@agency.com.au</span>"),
        ]:
            work = os.path.join(td, case_name)
            shutil.copytree(acreage_dir, os.path.join(work, "acreage"),
                            ignore=shutil.ignore_patterns("*.jpg", "ref", "history", "sold-cache.json", "details-cache.json"))
            os.makedirs(os.path.join(work, "acreage", "media"), exist_ok=True)
            for fn in os.listdir(os.path.join(acreage_dir, "media")):
                if fn.endswith((".jpg", ".md")):
                    shutil.copy2(os.path.join(acreage_dir, "media", fn), os.path.join(work, "acreage", "media", fn))
            sp = os.path.join(work, "acreage", "site.html")
            ap = os.path.join(work, "acreage", "acreage.html")
            raw_sp = open(sp, encoding="utf-8").read()
            raw_ap = open(ap, encoding="utf-8").read()
            open(sp, "w", encoding="utf-8").write(raw_sp.replace("</footer>", bad_snippet + "</footer>", 1))
            open(ap, "w", encoding="utf-8").write(raw_ap.replace("</footer>", bad_snippet + "</footer>", 1))
            rs = subprocess.run([sys.executable, "-I", os.path.join(work, "acreage", "build_site.py"), os.path.join(work, "out_site")], capture_output=True, text=True)
            rp = subprocess.run([sys.executable, "-I", os.path.join(work, "acreage", "build_page.py"), os.path.join(work, "out_page.html")], capture_output=True, text=True)
            ok(rs.returncode != 0, f"build_site.py did NOT stop on published {case_name}")
            ok(rp.returncode != 0, f"build_page.py did NOT stop on published {case_name}")
        # Also prove public_clean.py --check stops on raw 'ag' field
        ag_file = os.path.join(td, "dirty-data.js")
        open(ag_file, "w", encoding="utf-8").write('window.ACREAGE_DATA={"listings":[{"id":"1","ag":"Ray White"}]};\n')
        ra = subprocess.run([sys.executable, "-I", pc_path, "--check", ag_file], capture_output=True, text=True)
        ok(ra.returncode != 0, "public_clean.py --check did NOT stop on 'ag' field")

if fails:
    print(f"R6 STATIC/GATE TEST FAILED ({len(fails)} of {checks}):\n - " + "\n - ".join(fails))
    sys.exit(1)
print(f"R6 STATIC/GATE TEST PASSED: {checks}/{checks} checks passed")
