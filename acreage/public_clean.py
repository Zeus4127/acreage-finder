#!/usr/bin/env python3
"""Clean public Acreage Finder outputs and stop the build only if a real leak would be published.
   python3 -I public_clean.py --check PATH   (directory or single built HTML/JS/JSON file)

Safer daily-refresh behaviour:
- Harmless words never stop the build: person/place names that merely contain a banned
  substring as part of a longer word, ordinary English "farm property" in land/street
  text, and cadastral/street digits in an address (e.g. Lot 0412345678, DP 02 9876 5432,
  1300 456 789 Warrego Highway).
- Real agency names (including in 'pt'), agent person names, phones, emails, copied ad
  descriptions ('desc'), banned Farm Property portal listings, and standalone private tags
  are scrubbed or left out per-field / per-listing during cleaning so one dirty ad never
  halts the daily refresh.
- After output files are written, assert_public_clean() scans every file that would actually
  be published and stops the whole build (exit 1) if any real violation survives."""
import json
import os
import re
import sys

STRIP_KEYS = ("ag", "agency", "agent_name", "agent", "realestate", "phone", "email", "contact")
DESC_KEYS = ("desc", "description", "ad_text")

PHONE_RE = re.compile(
    r"(?<![\d$./-])(?:"
    r"\+?61[\s.-]?(?:\(0\)\s*)?[2378][\s.-]?\d{4}[\s.-]?\d{4}"
    r"|\+?61[\s.-]?4\d{2}[\s.-]?\d{3}[\s.-]?\d{3}"
    r"|\(?0[2378]\)?[\s.-]?\d{4}[\s.-]?\d{4}"
    r"|04\d{2}[\s.-]?\d{3}[\s.-]?\d{3}"
    r"|1[38]00[\s.-]?\d{3}[\s.-]?\d{3}"
    r")(?!\d)"
)
EMAIL_RE = re.compile(
    r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}(?![A-Za-z0-9.])"
)
AG_KEY_RE = re.compile(r'(?<![A-Za-z0-9_])"(?:ag|agency|agent_name|agent|realestate|phone|email|contact)"\s*:')
NONEMPTY_RULES_RE = re.compile(r'"alert_rules"\s*:\s*\{(?!\s*\})')
APK_RE = re.compile(r"AcreageFinder\.apk", re.I)

# Banned Farm Property source/portal (NOT ordinary English "farm property" in land/road prose)
FP_SOURCE_RE = re.compile(
    r"\bfarmproperty(?:\.com(?:\.au)?)?\b"
    r"|\b(?:listed\s+on|source\s*[:=]|from|via|scraped\s+from|powered\s+by|portal\s*[:=])\s*[\"']?farm\s+property\b"
    r"|\bfarm\s+property\s*(?:\.com(?:\.au)?|portal|website|australia)\b",
    re.I,
)
FP_ID_RE = re.compile(r"^fp\d+$", re.I)

# Banned private tag: standalone word, dotted/underscored/hyphenated identifier, or camelCase;
# never matches ordinary names containing those 3 letters as part of a longer word.
PRIVATE_TAG = "".join(map(chr, (122, 97, 99)))
PRIVATE_TAG_RE = re.compile(
    rf"(?i:(?<![A-Za-z]){PRIVATE_TAG}(?![A-Za-z]))"
    rf"|(?<![A-Za-z]){PRIVATE_TAG}(?=[A-Z][a-z])"
    rf"|(?<=[a-z]){PRIVATE_TAG.capitalize()}(?![a-z])"
)

# Contact cues vs cadastral/street cues for address digit disambiguation
CONTACT_CUE_RE = re.compile(
    r"\b(?:call|ph|phone|tel|telephone|mob|mobile|cell|fax|contact|enquir\w*|inquir\w*"
    r"|sms|text|ring|dial|agent|office|direct|freecall|hotline|info)\b",
    re.I,
)
CADASTRAL_PREFIX_RE = re.compile(
    r"\b(?:lot|lots|dp|sp|rp|cp|ps|tp|lp|plan|parcel|title|vol|volume|fol|folio|sec|section"
    r"|allot|allotment|crown|ca|por|portion|parish|blk|block|unit|no\.?|rmb|rsd|pmb|ms"
    r"|km|chainage|po\s*box|locked\s*bag|rural\s*bag|stage|part|pt)\b",
    re.I,
)
ROAD_SUFFIX_RE = re.compile(
    r"^\s+(?:[A-Za-z][A-Za-z'’-]*\s+){0,3}"
    r"(?:road|rd|street|st|lane|ln|highway|hwy|drive|dr|avenue|ave|way|track|trk|court|ct"
    r"|place|pl|crescent|cres|cr|parade|pde|boulevard|bvd|blvd|terrace|tce|close|cl"
    r"|circuit|cct|trail|trl|loop|rise|ridge|view|hill|creek|ck|valley|flat|gully"
    r"|parkway|pkwy|esplanade|esp|freeway|fwy|motorway|mwy|bypass|link|pass|spur"
    r"|crossing|causeway)\b",
    re.I,
)

# Multi-word agency brands & explicit attribution (safe across addresses, suburbs, and HTML:
# will never false-positive on real street names like "McGrath Road" or towns like "Harcourt").
_MULTI_WORD_AGENCIES = (
    r"ray\s+white|nutrien\s+harcourts|nutrien\s+ag|l\.?j\.?\s*hooker|first\s+national"
    r"|raine\s*(?:&|and)\s*horne|century\s*21|re\s*/\s*max|belle\s+property|sotheby'?s|one\s+agency"
    r"|elders\s+(?:rural|real\s+estate|property|ag|realty)|mcgrath\s+(?:real\s+estate|estate|property)"
    r"|stockdale\s*(?:&|and)\s*leggo|barry\s+plant|jellis\s+craig|hocking\s*stuart"
    r"|richardson\s*(?:&|and)\s*wrench|marshall\s+white|kay\s*(?:&|and)\s*burton|rt\s+edgar"
    r"|laing\s*\+?\s*simmons|inglis\s+rural|webster\s+nolan|knight\s+frank"
    r"|prd\s+(?:real\s+estate|nationwide)|professionals\s+real\s+estate|stone\s+real\s+estate"
    r"|landmark\s+(?:harcourts|rural|real\s+estate)|ruralco\s+property|colliers\s+international"
    r"|biggin\s*(?:&|and)\s*scott|nelson\s+alexander|starr\s+partners|place\s+estate\s+agents"
    r"|image\s+property|buxton\s+real\s+estate|meares\s*(?:&|and)\s*associates|mcculloch\s+agencies"
    r"|davidson\s+cameron|garry\s+nash|paine\s*(?:&|and)\s*coates|burgess\s+rawson"
    r"|real\s+estate|estate\s+agents?|pty\.?\s*ltd\.?|listed\s+by|marketed\s+by|presented\s+by"
)
# Additional distinct single-word agency brands for price/contract text ('pt', 'ct', 'desc')
_STRICT_SINGLE_AGENCIES = (
    r"elders|harcourts|nutrien|mcgrath|colliers|cbre|savills|ruralco"
    r"|dijones|woodards|fletchers|bresicwhitney|ljhooker|landmark|realty"
)
AGENCY_ADDR_RE = re.compile(rf"\b(?:{_MULTI_WORD_AGENCIES})\b", re.I)
AGENCY_STRICT_RE = re.compile(rf"\b(?:{_MULTI_WORD_AGENCIES}|{_STRICT_SINGLE_AGENCIES})\b", re.I)

# Contact person names ("Contact John Smith", "Call Sarah", "Ask for Bob Brown", "/ Dave & Lisa")
NAMED_CONTACT_RE = re.compile(
    r"\b((?i:contact|call|ring|phone|text|sms|email|ask\s+for|speak\s+to|talk\s+to"
    r"|enquire\s+with|inquire\s+with|sold\s+by|listed\s+by|marketed\s+by|offered\s+by|presented\s+by))"
    r"(\s*[-:–]\s*|\s+)((?i:agent)\s+)?"
    r"([A-Z][\w'’-]*(?:\s+(?:[A-Z][\w'’-]*|or|and|&)){0,5})"
)
SLASH_PAIR_RE = re.compile(r"([/|]\s*)([A-Z][a-z'’-]+)\s+(?:&|and)\s+([A-Z][a-z'’-]+)(\s+[A-Z]{2,4})?\s*$")
NOT_PERSON_WORDS = set("""the a an our us me my agent agents agency office now today tonight for on to at by in of listing vendor vendors
owner owners selling seller sellers enquiries enquiry enquire inquiries inquiry inquire price prices priced pricing road rd
immediately details detail info information offer offers offering auction tender private sale negotiation expressions eoi set
date buyers buyer interested welcome welcomed direct anytime early soon please first more viewing inspection inspections
agents' property land farm acres ac ha with without and or only & guide range plus from over under contract sold leased
team sales sheep cattle horses horse goats stock livestock house home shed sheds water power views dam dams creek river bore fencing yards""".split())

FORBIDDEN_FILENAMES = ("acreagefinder.apk", "claude.md", "handover.md")
TEXT_EXTS = (".html", ".js", ".json", ".md", ".txt", ".css", ".xml", ".svg")
OPTIONAL_TEXT_FIELDS = ("pt", "ct", "addr", "desc", "type", "lga", "region", "zone_name")


def _named_person_match(m):
    """Return (consumed_word_count, replacement_text) if match captures a real person/agency name."""
    key, sep, _ag, run = m.group(1), m.group(2), m.group(3) or "", m.group(4)
    words = run.split()
    took, i = 0, 0

    def is_name_word(w):
        lw = w.lower().strip("'’-")
        return bool(w[:1].isupper() and lw and lw not in NOT_PERSON_WORDS)

    while i < len(words) and took < 3 and is_name_word(words[i]):
        i += 1
        took += 1
    if not took:
        return 0, m.group(0)
    if i + 1 < len(words) and words[i].lower() in ("or", "and", "&") and is_name_word(words[i + 1]):
        i += 2
        while i < len(words) and i < took + 4 and is_name_word(words[i]):
            i += 1
    rest = run.split(None, i)[i] if i < len(words) else ""
    rep = key + (" " if sep.strip() else sep) + ("AGENT" if key.isupper() else "agent") + (" " + rest if rest else "")
    return took, rep


def has_named_contact(text):
    if not text:
        return False
    for m in NAMED_CONTACT_RE.finditer(text):
        took, _ = _named_person_match(m)
        if took:
            return True
    m2 = SLASH_PAIR_RE.search(text)
    if m2 and not ({m2.group(2).lower(), m2.group(3).lower()} & NOT_PERSON_WORDS):
        return True
    return False


def is_harmless_address_digits(text, m):
    """True when a phone-like digit sequence in an address is clearly a lot/DP/plan/street number."""
    tok = m.group(0).lstrip()
    if tok.startswith("+") or tok.startswith("("):
        return False
    before_all = text[max(0, m.start() - 36):m.start()]
    if CONTACT_CUE_RE.search(before_all):
        return False
    # Check only the current address clause (after the last comma/semicolon/dash separator)
    before_clause = re.split(r"[,;]|(?:\s[-–—]\s)", before_all)[-1]
    if CADASTRAL_PREFIX_RE.search(before_clause):
        return True
    after_all = text[m.end():min(len(text), m.end() + 40)]
    after_clause = re.split(r"[,;]|(?:\s[-–—]\s)", after_all)[0]
    if ROAD_SUFFIX_RE.match(after_clause):
        return True
    return False


def find_real_phones(text, is_addr=False):
    """Return list of real phone match objects in text (skipping harmless cadastral/street digits in addr)."""
    out = []
    if not text:
        return out
    for m in PHONE_RE.finditer(text):
        if is_addr and is_harmless_address_digits(text, m):
            continue
        out.append(m)
    return out


def scrub_text(text, is_addr=False):
    """Scrub real phones, emails, agency names, and contact person names from a listing text field."""
    if not text or not isinstance(text, str):
        return text
    u = EMAIL_RE.sub(" ", text)

    def _sub_phone(m):
        if is_addr and is_harmless_address_digits(u, m):
            return m.group(0)
        return " "

    u = PHONE_RE.sub(_sub_phone, u)
    # Remove contact person names ("Contact John Smith" -> "Contact agent")
    u = NAMED_CONTACT_RE.sub(lambda m: _named_person_match(m)[1], u)
    u = SLASH_PAIR_RE.sub(
        lambda m: m.group(1) + "agent" if not ({m.group(2).lower(), m.group(3).lower()} & NOT_PERSON_WORDS) else m.group(0),
        u,
    )
    # Remove real agency brand names (strict in pt/ct, multi-word in addr/sub)
    ag_re = AGENCY_ADDR_RE if is_addr else AGENCY_STRICT_RE
    u = ag_re.sub(" ", u)
    # Clean dangling contact prefixes left empty after scrubbing a phone/email/agency
    u = re.sub(r"\b(?:listed|marketed|presented)\s+by\s*(?:agent\b)?", " ", u, flags=re.I)
    u = re.sub(r"\s*[-–—|/,:;]+\s*$", "", u)
    u = re.sub(r"^\s*[-–—|/,:;]+\s*", "", u)
    u = re.sub(r"\s+([.,])", r"\1", re.sub(r"\s{2,}", " ", u)).strip()
    return u


def _scan_text_field(val, field, label):
    """Check one string field from a structured listing/sold record."""
    if not isinstance(val, str) or not val.strip():
        return []
    is_addr = field in ("addr", "sub", "u")
    strict_agency = field in ("pt", "ct", "desc", "description", "ad_text")
    fails = []
    if field in DESC_KEYS:
        fails.append(f"{label}.{field}: copied ad description present")
    for m in find_real_phones(val, is_addr=is_addr):
        fails.append(f"{label}.{field}: phone number {m.group(0)!r}")
        break
    m_em = EMAIL_RE.search(val)
    if m_em:
        fails.append(f"{label}.{field}: email address {m_em.group(0)!r}")
    ag_re = AGENCY_STRICT_RE if strict_agency else AGENCY_ADDR_RE
    m_ag = ag_re.search(val)
    if m_ag:
        fails.append(f"{label}.{field}: agency name {m_ag.group(0)!r}")
    if field in ("pt", "ct", "addr") and has_named_contact(val):
        fails.append(f"{label}.{field}: agent/contact person name")
    if FP_SOURCE_RE.search(val):
        fails.append(f"{label}.{field}: disallowed Farm Property source reference")
    if APK_RE.search(val):
        fails.append(f"{label}.{field}: disallowed AcreageFinder.apk reference")
    if PRIVATE_TAG_RE.search(val):
        fails.append(f"{label}.{field}: disallowed private identifier")
    return fails


def is_banned_fp_record(rec):
    if not isinstance(rec, dict):
        return False
    if str(rec.get("src") or "").strip().lower() == "fp":
        return True
    if FP_ID_RE.match(str(rec.get("id") or "").strip()):
        return True
    if FP_SOURCE_RE.search(str(rec.get("u") or "")):
        return True
    return False


def scan_record(rec, label):
    """Return list of violations in a single listing or sold dict."""
    fails = []
    if not isinstance(rec, dict):
        return fails
    if is_banned_fp_record(rec):
        fails.append(f"{label}: banned Farm Property listing")
    for k, v in rec.items():
        if k in STRIP_KEYS:
            fails.append(f"{label}.{k}: disallowed agency/contact key")
            continue
        if isinstance(v, str):
            fails.extend(_scan_text_field(v, k, label))
        elif k == "ads" and isinstance(v, list):
            for j, sub_rec in enumerate(v):
                fails.extend(scan_record(sub_rec, f"{label}.ads[{j}]"))
        elif isinstance(v, (dict, list)):
            fails.extend(_scan_nested_generic(v, f"{label}.{k}"))
    return fails


def _scan_nested_generic(obj, path, hits=None):
    if hits is None:
        hits = []
    if len(hits) >= 20:
        return hits
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in STRIP_KEYS:
                hits.append(f"{path}.{k}: disallowed agency/contact key")
            elif k in DESC_KEYS and isinstance(v, str) and v.strip():
                hits.append(f"{path}.{k}: copied ad description present")
            elif isinstance(v, str):
                hits.extend(_scan_text_field(v, k, path))
            elif isinstance(v, (dict, list)):
                _scan_nested_generic(v, f"{path}.{k}", hits)
            if len(hits) >= 20:
                return hits
    elif isinstance(obj, list):
        for i, item in enumerate(obj):
            if isinstance(item, str):
                hits.extend(_scan_text_field(item, "item", f"{path}[{i}]"))
            elif isinstance(item, (dict, list)):
                _scan_nested_generic(item, f"{path}[{i}]", hits)
            if len(hits) >= 20:
                return hits
    return hits


def strip_agent_fields(obj):
    """Recursively remove agency/agent/contact keys from JSON-like dicts and lists in place."""
    if isinstance(obj, dict):
        for k in STRIP_KEYS:
            obj.pop(k, None)
        for v in obj.values():
            if isinstance(v, (dict, list)):
                strip_agent_fields(v)
    elif isinstance(obj, list):
        for item in obj:
            if isinstance(item, (dict, list)):
                strip_agent_fields(item)
    return obj


def _clean_record(rec, report):
    """Safely clean one listing or sold entry.
    Leaves out a single doubtful field when possible; returns None to drop the whole record
    only if the record is from the banned Farm Property source or still cannot be made clean."""
    if not isinstance(rec, dict):
        return rec
    if is_banned_fp_record(rec):
        report["dropped_listings"].append((str(rec.get("id") or "?"), "banned Farm Property source"))
        return None
    strip_agent_fields(rec)
    rid = str(rec.get("id") or "?")
    # Never publish copied ad descriptions
    for dk in DESC_KEYS:
        if dk in rec:
            if isinstance(rec[dk], str) and rec[dk].strip():
                report["scrubbed_fields"].append((rid, dk, "copied ad text"))
            if dk == "desc":
                rec["desc"] = ""
            else:
                rec.pop(dk, None)
    # Clean nested merged twin ads if present
    if isinstance(rec.get("ads"), list):
        cleaned_ads = []
        for sub in rec["ads"]:
            cs = _clean_record(sub, report)
            if cs is not None:
                cleaned_ads.append(cs)
        rec["ads"] = cleaned_ads
    # Scrub text fields; if a non-core field still looks doubtful after scrubbing, leave out that one field
    for fk in OPTIONAL_TEXT_FIELDS:
        if fk == "desc":
            continue
        val = rec.get(fk)
        if not isinstance(val, str) or not val:
            continue
        is_addr = fk == "addr"
        before_hits = _scan_text_field(val, fk, rid)
        if not before_hits:
            continue
        cleaned = scrub_text(val, is_addr=is_addr)
        after_hits = _scan_text_field(cleaned, fk, rid)
        if after_hits:
            # Safer behaviour: leave out the one doubtful field and carry on
            rec[fk] = ""
            report["omitted_fields"].append((rid, fk, after_hits[0]))
        else:
            rec[fk] = cleaned
            report["scrubbed_fields"].append((rid, fk, before_hits[0]))
    # Final check on the cleaned record: if a core field (id/u/sub/nested) still violates, drop just this listing
    rem = scan_record(rec, rid)
    if rem:
        report["dropped_listings"].append((rid, rem[0]))
        return None
    return rec


def clean_acreage_data(data, report=None):
    """Clean parsed ACREAGE_DATA dict in place; returns (data, report)."""
    if report is None:
        report = {"scrubbed_fields": [], "omitted_fields": [], "dropped_listings": []}
    if not isinstance(data, dict):
        return data, report
    if "alert_rules" in data:
        data["alert_rules"] = {}
    strip_agent_fields(data)
    for key in ("listings", "sold"):
        rows = data.get(key)
        if isinstance(rows, list):
            kept = []
            for r in rows:
                cr = _clean_record(r, report)
                if cr is not None:
                    kept.append(cr)
            data[key] = kept
    return data, report


def clean_acreage_data_js(raw_text, report=None, quiet=False):
    """Return window.ACREAGE_DATA=...; with alert_rules blanked, agency/contact fields stripped,
    and any single doubtful field or listing safely scrubbed or omitted."""
    prefix, sep, rest = raw_text.partition("=")
    if not sep or "ACREAGE_DATA" not in prefix:
        raise ValueError("expected window.ACREAGE_DATA=... assignment")
    payload = rest.strip()
    if payload.endswith(";"):
        payload = payload[:-1]
    data = json.loads(payload)
    data, rep = clean_acreage_data(data, report=report)
    if not quiet and (rep["scrubbed_fields"] or rep["omitted_fields"] or rep["dropped_listings"]):
        print(
            f"public_clean: scrubbed {len(rep['scrubbed_fields'])} field(s), "
            f"omitted {len(rep['omitted_fields'])} doubtful field(s), "
            f"dropped {len(rep['dropped_listings'])} doubtful listing(s)",
            file=sys.stderr,
        )
    return prefix + "=" + json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + ";\n"


def _scan_structured_payload(parsed, label):
    """Field-aware scan of parsed JSON/JS data payloads."""
    fails = []
    if isinstance(parsed, dict):
        if parsed.get("alert_rules"):
            fails.append(f"{label}: non-empty personal alert_rules")
        if FP_SOURCE_RE.search(str(parsed.get("source") or "")):
            fails.append(f"{label}: disallowed Farm Property source")
        for k, v in parsed.items():
            if k in STRIP_KEYS:
                fails.append(f"{label}.{k}: disallowed agency/contact key")
            elif k in ("listings", "sold") and isinstance(v, list):
                for idx, rec in enumerate(v):
                    rid = rec.get("id", idx) if isinstance(rec, dict) else idx
                    fails.extend(scan_record(rec, f"{label}.{k}[{rid}]"))
                    if len(fails) >= 30:
                        return fails
            elif isinstance(v, str):
                fails.extend(_scan_text_field(v, k, label))
            elif isinstance(v, (dict, list)):
                fails.extend(_scan_nested_generic(v, f"{label}.{k}"))
            if len(fails) >= 30:
                return fails
    elif isinstance(parsed, list):
        for idx, item in enumerate(parsed):
            if isinstance(item, dict) and ("id" in item or "addr" in item or "pt" in item):
                fails.extend(scan_record(item, f"{label}[{item.get('id', idx)}]"))
            elif isinstance(item, (dict, list)):
                fails.extend(_scan_nested_generic(item, f"{label}[{idx}]"))
            elif isinstance(item, str):
                fails.extend(_scan_text_field(item, "item", f"{label}[{idx}]"))
            if len(fails) >= 30:
                return fails
    return fails


def _scan_raw_non_data_text(text, label):
    """Scan non-JSON/HTML/JS/CSS/MD text that would actually be published."""
    fails = []
    for m in AG_KEY_RE.finditer(text):
        fails.append(f"{label}: disallowed agency/agent key {m.group(0).strip()} at offset {m.start()}")
        break
    if NONEMPTY_RULES_RE.search(text):
        fails.append(f"{label}: non-empty personal alert_rules")
    for m in PHONE_RE.finditer(text):
        fails.append(f"{label}: phone number {m.group(0)!r} at offset {m.start()}")
        if len(fails) >= 25:
            break
    for m in EMAIL_RE.finditer(text):
        fails.append(f"{label}: email address {m.group(0)!r} at offset {m.start()}")
        if len(fails) >= 25:
            break
    m_ag = AGENCY_ADDR_RE.search(text)
    if m_ag:
        fails.append(f"{label}: disallowed agency name {m_ag.group(0)!r} at offset {m_ag.start()}")
    if APK_RE.search(text):
        fails.append(f"{label}: disallowed AcreageFinder.apk reference")
    if FP_SOURCE_RE.search(text):
        fails.append(f"{label}: disallowed Farm Property source reference")
    m_priv = PRIVATE_TAG_RE.search(text)
    if m_priv:
        fails.append(f"{label}: disallowed private identifier at offset {m_priv.start()}")
    return fails


_INLINE_DATA_RE = re.compile(r"(<script>)(window\.(?:ACREAGE_DATA|HISTORY_DATA)=.*?;?\s*)(</script>)", re.S)


def scan_public_text(text, label, is_json_js=False):
    """Return list of human-readable violation strings for one public file's text."""
    fails = []
    body = text.strip()
    if is_json_js or body.startswith(("window.ACREAGE_DATA=", "window.HISTORY_DATA=")):
        if body.startswith("window.") and "=" in body:
            body = body.split("=", 1)[1].strip().rstrip(";")
        if body.startswith("{") or body.startswith("["):
            try:
                parsed = json.loads(body)
            except Exception as exc:
                fails.append(f"{label}: invalid JSON payload ({exc})")
                fails.extend(_scan_raw_non_data_text(text, label))
            else:
                fails.extend(_scan_structured_payload(parsed, label))
            return fails
        return _scan_raw_non_data_text(text, label)

    # For HTML files with inlined window.ACREAGE_DATA=...; (e.g. single-file acreage-finder.html),
    # scan the inlined JSON payload with field-awareness and scan the surrounding HTML/JS separately.
    if "window.ACREAGE_DATA=" in text or "window.HISTORY_DATA=" in text:
        outside_parts = []
        pos = 0
        for m in _INLINE_DATA_RE.finditer(text):
            outside_parts.append(text[pos:m.start()])
            pos = m.end()
            script_body = m.group(2).replace("<\\/", "</")
            fails.extend(scan_public_text(script_body, f"{label}(inline-data)", is_json_js=True))
        outside_parts.append(text[pos:])
        fails.extend(_scan_raw_non_data_text("".join(outside_parts), label))
        return fails

    return _scan_raw_non_data_text(text, label)


def scan_public_target(target_path):
    """Scan a built public directory or single public file and return all violations."""
    fails = []
    if os.path.isdir(target_path):
        for root, dirs, files in os.walk(target_path):
            dirs.sort()
            for fname in sorted(files):
                full = os.path.join(root, fname)
                rel = os.path.relpath(full, target_path).replace("\\", "/")
                low = fname.lower()
                if low in FORBIDDEN_FILENAMES or low.endswith(".apk"):
                    fails.append(f"{rel}: forbidden public file")
                if PRIVATE_TAG_RE.search(rel):
                    fails.append(f"{rel}: forbidden filename")
                ext = os.path.splitext(low)[1]
                if ext not in TEXT_EXTS:
                    continue
                text = open(full, encoding="utf-8", errors="replace").read()
                is_json_js = ext == ".json" or low in ("acreage-data.js", "acreage-list.js", "history-data.js")
                fails.extend(scan_public_text(text, rel, is_json_js=is_json_js))
    else:
        rel = os.path.basename(target_path)
        low = rel.lower()
        if low in FORBIDDEN_FILENAMES or low.endswith(".apk"):
            fails.append(f"{rel}: forbidden public file")
        if PRIVATE_TAG_RE.search(rel):
            fails.append(f"{rel}: forbidden filename")
        text = open(target_path, encoding="utf-8", errors="replace").read()
        ext = os.path.splitext(low)[1]
        is_json_js = ext == ".json" or low in ("acreage-data.js", "acreage-list.js", "history-data.js")
        fails.extend(scan_public_text(text, rel, is_json_js=is_json_js))
    return fails


def assert_public_clean(target_path):
    fails = scan_public_target(target_path)
    if fails:
        msg = "PUBLIC BUILD STOPPED (privacy/contact gate failed):\n - " + "\n - ".join(fails[:30])
        if len(fails) > 30:
            msg += f"\n - ...and {len(fails) - 30} more"
        raise SystemExit(msg)


def main():
    args = [a for a in sys.argv[1:] if a != "--check"]
    if not args:
        sys.exit("usage: python3 -I public_clean.py --check PATH")
    for p in args:
        assert_public_clean(p)
        print("PUBLIC CLEAN PASSED:", p)


if __name__ == "__main__":
    main()
