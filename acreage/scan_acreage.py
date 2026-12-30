#!/usr/bin/env python3
"""Acreage Finder scanner.

Pulls every rural listing of 100+ acres (up to a price cap) from farmbuy.com for each
state, opens the detail page of the cheaper ones to read features, prices each block
against similar blocks, and writes acreage-data.js for acreage.html.

Run:  python3 scan_acreage.py            (full scan, ~10-20 min, polite 1.1s between requests)
      python3 scan_acreage.py --no-details   (faster, skips detail pages)
Optional deal alerts: set the ACREAGE_NTFY_TOPIC environment variable to an ntfy topic (never put it in a file).
"""
import json, re, sys, time, html, os, math, statistics, urllib.request, urllib.parse
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
UA = "Mozilla/5.0 (AcreageFinder personal scanner)"
DELAY = 1.1          # farmbuy robots.txt asks for 1s between requests
MIN_ACRES = int(os.environ.get("ACREAGE_MIN_ACRES", "10"))   # smallest block to collect
MAX_PRICE = 3_000_000  # pricier listings are kept only as comparisons
DETAIL_MAX = 3_000_000  # open detail pages for every priced block (features + bush/farm/house)
STATES = {"QLD": "Queensland", "NSW": "New South Wales", "VIC": "Victoria", "SA": "South Australia",
          "WA": "Western Australia", "TAS": "Tasmania", "NT": "Northern Territory"}

_last = [0.0]
def get(url):
    wait = DELAY - (time.time() - _last[0])
    if wait > 0: time.sleep(wait)
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                _last[0] = time.time()
                return r.read().decode("utf-8", "replace")
        except Exception as e:
            _last[0] = time.time()
            if attempt == 2: print("  failed:", url, e, file=sys.stderr); return ""
            time.sleep(3 * (attempt + 1))

CARD = re.compile(r'<script type="application/json">\s*(\{"address".*?\})\s*</script>', re.S)

def search_state(code):
    out, page = [], 1
    while True:
        q = urllib.parse.urlencode({"ac": "state:" + STATES[code], "radius": 0, "max": MAX_PRICE,
                                    "landarea": MIN_ACRES, "searchtype": 1, "orderby": "priceasc", "page": page})
        s = get("https://farmbuy.com/find-rural-property?" + q)
        cards = []
        for m in CARD.finditer(s):
            try: cards.append(json.loads(m.group(1)))
            except ValueError: pass
        if not cards: break
        new = [c for c in cards if c.get("id") not in {o.get("id") for o in out}]
        if not new: break
        out += new
        print(f"  {code} page {page}: {len(cards)} cards")
        page += 1
        if page > 60: break
    return out

NUM = r"\$?\s*(\d[\d,]*(?:\.\d+)?)\s*(k|m|mil|million)?\b"
# "High $1m", "Low to mid $2m", "Mid $800,000's", "the $900k's": a rough band, not a price. "High $1m" means close to
# $2m, so reading it as $1,000,000 made dear blocks look like great deals.
ROUGH = re.compile(r"\b(?:high|upper|mid|middle|low|lower|early|late)\b[\s-]*(?:end\s+of\s+)?(?:the\s+)?(?:\$\s*\d|\d[\d,.]*\s*(?:k|m|mil|million)(?:['’]?s)?\b|\d{3},?\d{3}\b)"
                   r"|\$?\d[\d,.]*\s*(?:k|m|mil|million)?['’]s\b|\$?\d[\d,.]*\s*(?:k|m|mil|million)s\b", re.I)
def rough_price(t):
    """True when the ad only gives a rough price band, so there is no clear figure to read."""
    return bool(ROUGH.search(html.unescape(t or "")))

# Closing dates and times ("Set Date: 18 January 2027, 5pm", "EOI by 2/10/2026, 2pm") are not prices: "2027," was read
# as $2,027,000 through the "$2,100,00" typo rule.
DATE = re.compile(r"\b\d{1,2}\s*/\s*\d{1,2}\s*/\s*\d{2,4}\b"
                  r"|\b\d{1,2}(?:st|nd|rd|th)?\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?,?\s+(?:19|20)\d\d\b"
                  r"|\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{1,2}(?:st|nd|rd|th)?,?\s+(?:19|20)\d\d\b"
                  r"|\b\d{1,2}(?::\d\d)?\s*(?:am|pm)\b", re.I)
# "Lot A $1,150,000 / Lot B $495,000", "$675,000 & $395,000", "OPTION A ... OPTION B", "7 x $50,000": several prices, not a
# range. Taking the lowest put one lot's price on the whole block and made false bargains.
# Phone numbers in price text ("PLS CALL 07 4xxx xxxx", "Contact Sam 04xx xxx xxx") are not prices.
PHONE = re.compile(r"(?<![\d$])(?:\(?0[2378]\)?[\s.-]?\d{4}[\s.-]?\d{4}|04\d{2}[\s.-]?\d{3}[\s.-]?\d{3}|1[38]00[\s.-]?\d{3}[\s.-]?\d{3}|\+?61[\s.-]?[2-478][\s.-]?\d{4}[\s.-]?\d{4})(?!\d)")
FIG = re.compile(r"\$\s*\d[\d,.]*\s*(?:k|million|mil|m)?\b\+?", re.I)
RANGE = re.compile(r"^\s*(?:-|to|to\s*-)\s*$", re.I)
def phone_values(t):
    """Figures an older reader took from phone numbers in these price words (an eight-digit figure from "07 4xxx xxxx"), so
    history points holding them can be left out. The saved history file is not changed."""
    out = set()
    for m in PHONE.finditer(html.unescape(t or "")):
        runs = re.findall(r"\d+", m.group(0))
        out.update(float(x) for x in runs + ["".join(runs)])
    return out

def several_prices(t):
    """True when the ad lists two or more prices that are not a range, so no single figure fits the whole block."""
    if re.search(r"\b\d+\s*x\s*\$", t): return True
    f = list(FIG.finditer(t))
    return any(not RANGE.match(t[a.end():b.start()]) for a, b in zip(f, f[1:]))

# Agents' phone numbers and email addresses are kept out of every saved and public file, and so is the ads' own
# wording: only what the finder reads from an ad (features, catches, how many titles) is kept.
# Sources that forbid reuse stay permanently excluded.
USE_LEGACY_PORTAL = False
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# "Contact NAME", "Contact - NAME", "SOLD by NAME", "Contact Agent NAME", "Call NAME or NAME": a person's name in the price words.
# Ordinary words after the keyword ("Phone Enquiries Welcome", "Contact Price $500,000", "Ring Road Frontage") are kept.
NAMED = re.compile(r"\b((?i:contact|call|ring|phone|text|sms|email|ask\s+for|speak\s+to|talk\s+to|enquire\s+with|inquire\s+with"
                   r"|sold\s+by|listed\s+by|marketed\s+by|offered\s+by|presented\s+by))(\s*[-:–]\s*|\s+)((?i:agent)\s+)?"
                   r"([A-Z][\w'’-]*(?:\s+(?:[A-Z][\w'’-]*|or|and|&)){0,5})")
NOT_NAME = set("""the a an our us me my agent agents agency office now today tonight for on to at by in of listing vendor vendors
owner owners selling seller sellers enquiries enquiry enquire inquiries inquiry inquire price prices priced pricing road rd
immediately details detail info information offer offers offering auction tender private sale negotiation expressions eoi set
date buyers buyer interested welcome welcomed direct anytime early soon please first more viewing inspection inspections
agents' property land farm acres ac ha with without and or only or & guide range plus from over under contract sold leased
team sales sheep cattle horses horse goats stock livestock house home shed sheds water power views dam dams creek river bore fencing yards""".split())
AGENCY_PT_RE = re.compile(
    r"\b(?:ray\s+white|nutrien\s+harcourts|nutrien\s+ag|l\.?j\.?\s*hooker|first\s+national"
    r"|raine\s*(?:&|and)\s*horne|century\s*21|re\s*/\s*max|belle\s+property|sotheby'?s|one\s+agency"
    r"|stockdale\s*(?:&|and)\s*leggo|barry\s+plant|jellis\s+craig|hocking\s*stuart"
    r"|richardson\s*(?:&|and)\s*wrench|marshall\s+white|kay\s*(?:&|and)\s*burton|rt\s+edgar"
    r"|laing\s*\+?\s*simmons|inglis\s+rural|webster\s+nolan|knight\s+frank"
    r"|prd\s+(?:real\s+estate|nationwide)|professionals\s+real\s+estate|stone\s+real\s+estate"
    r"|landmark\s+(?:harcourts|rural|real\s+estate)|ruralco\s+property|colliers\s+international"
    r"|biggin\s*(?:&|and)\s*scott|nelson\s+alexander|starr\s+partners|place\s+estate\s+agents"
    r"|image\s+property|buxton\s+real\s+estate|meares\s*(?:&|and)\s*associates|mcculloch\s+agencies"
    r"|davidson\s+cameron|garry\s+nash|paine\s*(?:&|and)\s*coates|burgess\s+rawson"
    r"|real\s+estate|estate\s+agents?|pty\.?\s*ltd\.?|elders|harcourts|nutrien|mcgrath"
    r"|colliers|cbre|savills|ruralco|dijones|woodards|fletchers|bresicwhitney|ljhooker|landmark|realty)\b",
    re.I,
)
SLASH_PAIR = re.compile(r"([/|]\s*)([A-Z][a-z'’-]+)\s+(?:&|and)\s+([A-Z][a-z'’-]+)(\s+[A-Z]{2,4})?\s*$")
def _named(m):
    key, sep, ag, run = m.group(1), m.group(2), m.group(3) or "", m.group(4)
    words, took, i = run.split(), 0, 0
    def name_word(w): return w[:1].isupper() and w.lower().strip("'’-") not in NOT_NAME
    while i < len(words) and took < 3 and name_word(words[i]): i += 1; took += 1
    if not took: return m.group(0)
    if i + 1 < len(words) and words[i].lower() in ("or", "and", "&") and name_word(words[i + 1]):   # "NAME or NAME"
        i += 2
        while i < len(words) and i < took + 4 and name_word(words[i]): i += 1
    rest = run.split(None, i)[i] if i < len(words) else ""
    return key + (" " if sep.strip() else sep) + ("AGENT" if key.isupper() else "agent") + (" " + rest if rest else "")
def strip_contacts(t):
    """The same words without phone numbers, email addresses, agency names, copied prose, or a person's name ("Contact NAME" becomes "Contact agent")."""
    if not t: return t
    try:
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        from public_clean import scrub_text as _pc_scrub_text
        return _pc_scrub_text(t, is_addr=False)
    except Exception:
        pass
    u = EMAIL.sub(" ", PHONE.sub(" ", t))
    u = NAMED.sub(_named, u)
    u = SLASH_PAIR.sub(lambda m: m.group(1) + "agent" if not ({m.group(2).lower(), m.group(3).lower()} & NOT_NAME) else m.group(0), u)
    u = AGENCY_PT_RE.sub(" ", u)
    u = re.sub(r"\s*[-–—|/,:;]+\s*$", "", u)
    return t if u == t else re.sub(r"\s+([.,])", r"\1", re.sub(r"\s{2,}", " ", u)).strip()

TITLES = re.compile(r"\b(two|three|four|[234])\s+(?:separate\s+|freehold\s+)?titles\b", re.I)
def title_count(desc):
    """2, 3 or 4 when the ad says the block is on that many titles (the website notes it beside a range price)."""
    m = TITLES.search(desc or "")
    return {"two": 2, "three": 3, "four": 4}.get(m.group(1).lower(), None) if m and not m.group(1).isdigit() else (int(m.group(1)) if m else None)

def fp_read(desc):
    """Features, catches and title count from a legacy listing description (read once, then the words are dropped)."""
    low = (desc or "").lower()
    flag_low = strip_negated_flags(low)
    feats = [k for k, _, rx, _ in FEATURES if re.search(rx, low)]
    flags = [k for k, _, rx, _ in FLAGS if re.search(rx, flag_low)]
    if "power" in feats and re.search(r"no power|no electricity", low): feats.remove("power")
    return feats, flags, title_count(desc)

def clean_fp_entry(r):
    """Drop a legacy cache entry's description, agent name and contact details, keeping what was read from them."""
    if r.get("desc"):
        r["feats"], r["flags"], nt = fp_read(r["desc"])
        if nt: r["nt"] = nt
    r.pop("desc", None); r.pop("agent", None)
    if r.get("pt"): r["pt"] = strip_contacts(r["pt"])
    if r.get("prices"): r["prices"] = [[d, strip_contacts(t)] for d, t in r["prices"]]
    return r

def clean_saved_files():
    """One-off and safe to repeat: take contact details and ad wording out of the caches already saved, and take out of
    the price history the figures that were really phone numbers (read from the last saved price words)."""
    fp_path = os.path.join(HERE, "fp-sale-cache.json")
    try: fp = json.load(open(fp_path))
    except Exception: fp = None
    if fp and any("desc" in r or "agent" in r or PHONE.search(r.get("pt") or "") or EMAIL.search(r.get("pt") or "") for r in fp.values()):
        for r in fp.values(): clean_fp_entry(r)
        json.dump(fp, open(fp_path, "w"), separators=(",", ":")); print("Cleaned fp-sale-cache.json")
    dp = os.path.join(HERE, "details-cache.json")
    try: det = json.load(open(dp))
    except Exception: det = None
    if det and any(d.get("desc") for d in det.values()):
        for d in det.values():
            if d.get("desc"):
                nt = title_count(d["desc"])
                if nt: d["nt"] = nt
                d["desc"] = ""
        json.dump(det, open(dp, "w")); print("Cleaned details-cache.json")
    hp, pth = os.path.join(HERE, "listings-history.json"), os.path.join(HERE, "acreage-data.js")
    try: hist = json.load(open(hp)); old = json.loads(open(pth).read().split("=", 1)[1].rstrip().rstrip(";"))["listings"]
    except Exception: return
    n, n_yr, fp_gone = 0, 0, False
    pt_by_id = {str(r["id"]): (r.get("pt") or "") for r in old}
    for r in old:
        bad = phone_values(r.get("pt")); h = hist.get(str(r["id"]))
        if not bad or not h: continue
        keep = [e for e in h.get("prices", []) if e[1] not in bad]
        if len(keep) != len(h.get("prices", [])): h["prices"] = keep; n += 1
        if h.get("ask") in bad: h.pop("ask", None); h.pop("cfair", None); h.pop("lfair", None)
    for lid, h in hist.items():
        pt = pt_by_id.get(str(lid), "")
        keep = [e for e in h.get("prices", []) if not is_closing_year_price(e[1], pt)]
        if len(keep) != len(h.get("prices", [])): h["prices"] = keep; n_yr += 1
        if h.get("ask") and is_closing_year_price(h["ask"], pt): h.pop("ask", None); h.pop("cfair", None); h.pop("lfair", None)
    if not USE_LEGACY_PORTAL and any(k.startswith("fp") for k in hist):
        hist = {k: v for k, v in hist.items() if not k.startswith("fp")}; fp_gone = True
        pp = os.path.join(HERE, "picks.json")
        try:
            pk = json.load(open(pp))
            if any(k.startswith("fp") for k in pk):
                json.dump({k: v for k, v in pk.items() if not k.startswith("fp")}, open(pp, "w"), separators=(",", ":")); print("Removed legacy blocks from picks.json")
        except Exception: pass
        print("Removed legacy blocks from the price history")
    if n: print("Took phone numbers out of the price history of", n, "blocks")
    if n_yr: print("Took closing-date years out of the price history of", n_yr, "blocks")
    if n or n_yr or fp_gone: json.dump(hist, open(hp, "w"))

def parse_price(t, rough_ok=False):
    """Lowest sensible dollar figure in a price string, or None (also None for a rough band, see ROUGH)."""
    if not t: return None
    if not rough_ok and rough_price(t): return None
    t = html.unescape(t).lower().replace("–", "-")
    if several_prices(t): return None
    t = PHONE.sub(" ", t)
    t = DATE.sub(" ", t)
    t = re.sub(r"(\d),(?=\s|$)", r"\1 ", t)   # "2027, 5pm": a trailing comma is punctuation, not a thousands group
    if re.search(r"\b(priced from|from \$|lots? from|per lot|each|per block|lots? \d+\s*(?:&|and|,)\s*\d+|\blot\s*\d+[a-z]?\s*[:\-–]?\s*\$)", t): return None
    if re.search(r"\bper\s*(acre|ac|ha|hectare)\b|/\s*(ac|acre|ha)\b|per week|/wk|p\.?w\b", t): return None
    vals = []
    for m in re.finditer(NUM, t):
        raw = m.group(1); n = float(raw.replace(",", "")); u = m.group(2)
        parts = raw.split(".")[0].split(",")
        if len(parts) > 1 and len(parts[-1]) < 3: n *= 10 ** (3 - len(parts[-1]))   # "$2,100,00" typo
        if u == "k": n *= 1e3
        elif u: n *= 1e6
        if 20_000 <= n <= 60_000_000: vals.append(n)
    return min(vals) if vals else None

def acres_of(c):
    m = re.match(r"([\d.,]+)\s*(ac|ha)", (c.get("landArea") or "").replace(",", ""))
    if not m: return None
    v = float(m.group(1)); return v * 2.471 if m.group(2) == "ha" else v

# ---- detail page features -------------------------------------------------
FEATURES = [  # key, label, regex, quality points
    ("house",   "House or cabin", r"\b(\d\s*bed(room)?s?|homestead|dwelling|residence|cottage|cabin|farmhouse|home\b|house\b|shack|hut\b)", 14),
    ("dam",     "Dam(s)",        r"\bdams?\b", 6),
    ("bore",    "Bore",          r"\bbores?\b|\bwell\b", 6),
    ("creek",   "Creek or river", r"\bcreek|river frontage|\briver\b|spring[- ]fed|permanent water|waterhole", 7),
    ("power",   "Power",         r"\bpower (is )?(connected|on site|available|to (the )?boundary)|mains power|grid power|power to|electricity (connected|available)", 7),
    ("solar",   "Solar",         r"\bsolar\b", 3),
    ("shed",    "Shed",          r"\bshed\b|machinery shed|workshop", 4),
    ("fenced",  "Fenced",        r"\b(fully|boundary|well|stock)[- ]fenced|\bfencing\b", 3),
    ("bitumen", "Sealed road",   r"\bbitumen|sealed road|highway frontage|all[- ]weather (road|access)", 4),
    ("rain",    "Good rainfall", r"\b(7|8|9|1[0-9])\d\d ?mm\b", 3),
    ("bush",    "Bush block",    r"bush ?block|bushland|\bscrub\b|timbered|uncleared|native (bush|vegetation|forest)|\bmallee\b|untouched|wilderness", 0),
    ("titles",  "More than one title", r"\b(two|three|four|five|six|2|3|4|5|6|multiple|several|separate|individual) (separate |freehold |individual )?titles\b|\btitles? (can be|could be) sold separately|sold (as|on) (separate|individual) titles", 0),
    ("subdiv",  "Subdivision potential", r"subdivision (potential|approv|opportunit|possible)|potential (to|for) subdivi|approved (for )?subdivision|da approved|development approval|subdivide|rezon", 0),
    ("vendor",  "Vendor finance", r"vendor finance|terms available|deposit and|owner finance", 0),
]
FLAGS = [  # key, label, regex, quality penalty
    ("covenant", "Covenant / conservation agreement", r"covenant|heritage agreement|conservation agreement|trust for nature|biodiversity (stewardship|conservation)|land for wildlife agreement", 15),
    ("nobuild",  "No house allowed / no building entitlement", r"no (dwelling|building|house) (entitlement|rights|permit)|not (eligible|permitted) for a dwelling|cannot build|no ability to build", 20),
    ("lease",    "Leasehold, not freehold", r"leasehold|western lands lease|pastoral lease|perpetual lease|term lease|mining tenement|mining lease", 12),
    ("access",   "Access needs checking", r"no legal access|access via neighbou?r|via (a )?neighbou?r|unformed road|paper road|4wd only|four wheel drive only|right of way", 10),
    ("flood",    "Flood-prone", r"flood[- ]prone|subject to flood|floods? (regularly|occasionally)|flood ?plain", 6),
    ("remote",   "Very remote / off-grid", r"off[- ]grid|no services|no power|no electricity", 4),
    ("gas",      "Gas wells / CSG", r"gas well|csg|coal seam|petroleum lease", 4),
]

NEGATE_FLAGS = re.compile(
    r"\b(?:no|not|nil|without|free\s+of|free\s+from|not\s+subject\s+to)\s+"
    r"(?:any\s+|a\s+)?(?:(?:restrictions?|easements?|encumbrances?)\s*(?:/|or|and)\s*)?(?:(?:building|restrictive|registered|title|land)\s+){0,2}"
    r"(?:covenants?|heritage\s+agreements?|conservation\s+agreements?|leasehold|flood(?:ing|-prone)?|legal\s+access\s+issues?)\b"
    r"|\b(?:covenant|flood)[- ]free\b",
    re.I,
)
def strip_negated_flags(low):
    """Remove negated catch phrases ('no building covenant', 'no restrictions or covenants', 'covenant free',
    'not flood prone') before matching FLAGS."""
    return NEGATE_FLAGS.sub(" ", low or "")

# Price words that are only "Sold", "Leased", "Under Contract!" or "U/Contract": the block is gone. Words that name one lot
# ("Best Offers ($595k - $635k) - A23 U/CONTRACT") are not matched: the other lots are still for sale.
GONE_PT = re.compile(r"^\s*(?:sold|leased|under\s+(?:contract|offer)|u\s*/\s*contract)\s*!*\s*$", re.I)
DATE_YEAR_PT = re.compile(r"(?:/\s*2[4-9]\b|\b202[4-9]\b)")
def is_closing_year_price(p, pt=""):
    """True when a numeric figure is an old closing-date year misread as a price ($2,026k/$2,027k, or $27k with /27)."""
    if not isinstance(p, (int, float)): return False
    if pt and parse_price(pt) == p: return False   # the ad's own price today, so a real price
    iv = int(round(p))
    if abs(p - iv) > 0.01: return False
    if 2_024_000 <= iv <= 2_029_000 and iv % 1000 == 0: return True
    if 24_000 <= iv <= 29_000 and iv % 1000 == 0 and DATE_YEAR_PT.search(pt or ""): return True
    return False

STATE_NORM = {**{v.lower(): k for k, v in STATES.items()}, **{k.lower(): k for k in STATES}}
def norm_state(s):
    """Normalize full or mixed-case state names ('New South Wales', 'Vic', 'sa') to standard abbreviations."""
    return STATE_NORM.get((s or "").strip().lower(), s)

MULTI_TITLE_RANGE = re.compile(
    r"\d\s*(?:-|–|to)\s*\$?\d[\d,]*(?:\.\d+)?(?:\s*(?:k|m|mil|million)\b)?(?!\d|\s*(?:acres?|ac\b|ha\b|hectares?))",
    re.I,
)
MULTI_TITLE_WHOLE_IDS = {"439050", "365578"}

def detail(url):
    s = get(url)
    if not s: return None
    t = re.search(r"<title>(.*?)</title>", s, re.S)
    title = html.unescape(t.group(1)) if t else ""
    sold = bool(re.search(r"\bSold\b", title.split("|")[0]))
    uo = bool(re.search(r"under (offer|contract)", title, re.I)) or 'class="propertyPage-banner underoffer' in s
    i = s.find("propertyPage-title"); j = s.find("propertyPage-contact", i)
    seg = s[i:j if j > i else i + 80000] if i > 0 else ""
    seg = re.sub(r"<script.*?</script>|<style.*?</style>", " ", seg, flags=re.S)
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", seg))).strip()
    low = text.lower()
    flag_low = strip_negated_flags(low)
    feats = [k for k, _, rx, _ in FEATURES if re.search(rx, low)]
    flags = [k for k, _, rx, _ in FLAGS if re.search(rx, flag_low)]
    if "power" in feats and re.search(r"no power|no electricity", low): feats.remove("power")
    if "house" in feats and re.search(r"house site|building site|build your|no house|vacant", low) and not re.search(r"\d\s*bed|homestead|cottage|cabin|dwelling (on|with)|existing (home|house|dwelling)", low):
        feats.remove("house")
    m = re.search(r"user-content[^>]*>(.*?)</div>", s, re.S)
    desc = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", m.group(1)))).strip() if m else ""
    la = re.search(r'data-lat="(-?[\d.]+)"', s); lo = re.search(r'data-lng="(-?[\d.]+)"', s)
    rg = re.search(r'"property":\{"address":\{[^}]*"region":(null|"[^"]*")', s)
    region = json.loads(rg.group(1)) if rg else None
    return {"feats": feats, "flags": flags, "desc": "", "nt": title_count(desc), "sold": sold, "uo2": uo, "v": 2,
            "lat": float(la.group(1)) if la else None, "lng": float(lo.group(1)) if lo else None, "region": region}

# ---- NSW planning: zoning and minimum lot size --------------------------------
NSW_PLAN = "https://mapprod3.environment.nsw.gov.au/arcgis/rest/services/ePlanning/Planning_Portal_Principal_Planning/MapServer"
def nsw_planning(lat, lng):
    out = {}
    q = urllib.parse.urlencode({"geometry": f"{lng},{lat}", "geometryType": "esriGeometryPoint", "inSR": 4326,
                                "spatialRel": "esriSpatialRelIntersects", "outFields": "*", "returnGeometry": "false", "f": "json"})
    for layer, kind in ((19, "zone"), (22, "lot")):
        try:
            with urllib.request.urlopen(urllib.request.Request(f"{NSW_PLAN}/{layer}/query?{q}", headers={"User-Agent": UA}), timeout=30) as r:
                feats = json.loads(r.read().decode()).get("features") or []
        except Exception:
            continue
        if not feats: continue
        a = feats[0]["attributes"]
        if kind == "zone":
            out.update(zone=a.get("SYM_CODE") or a.get("LABEL"), zone_name=a.get("LAY_CLASS"), lga=(a.get("LGA_NAME") or "").title())
        elif a.get("LOT_SIZE"):
            v = float(a["LOT_SIZE"]); u = (a.get("UNITS") or "").lower()
            out["minlot_ha"] = round(v / 10000 if "m" in u and "ha" not in u else v, 3)
        time.sleep(0.3)
    return out

# ---- VIC planning: zone from VicPlan; minimum lot = the state default for that zone ----
VIC_PLAN = "https://plan-gis.mapshare.vic.gov.au/arcgis/rest/services/Planning/Vicplan_PlanningSchemeZones/MapServer/0/query"
VIC_DEFAULT_HA = {"FZ": 40, "RCZ": 40, "GWZ": 40, "GWAZ": 8, "RAZ": 40, "RLZ": 8, "LDRZ": 0.4}
def vic_planning(lat, lng):
    q = urllib.parse.urlencode({"geometry": f"{lng},{lat}", "geometryType": "esriGeometryPoint", "inSR": 4326,
                                "spatialRel": "esriSpatialRelIntersects", "outFields": "ZONE_CODE,ZONE_DESCRIPTION,LGA",
                                "returnGeometry": "false", "f": "json"})
    try:
        with urllib.request.urlopen(urllib.request.Request(f"{VIC_PLAN}?{q}", headers={"User-Agent": UA}), timeout=30) as r:
            feats = json.loads(r.read().decode()).get("features") or []
    except Exception:
        return {}
    time.sleep(0.3)
    if not feats: return {}
    a = feats[0]["attributes"]; code = a.get("ZONE_CODE") or ""
    out = {"zone": code, "zone_name": (a.get("ZONE_DESCRIPTION") or "").title(), "lga": (a.get("LGA") or "").title()}
    base = re.match(r"[A-Z]+", code)
    if base and base.group(0) in VIC_DEFAULT_HA:
        out["minlot_ha"] = VIC_DEFAULT_HA[base.group(0)]; out["minsrc"] = "vicdefault"
    return out

def _arc_point(url, lat, lng, fields):
    q = urllib.parse.urlencode({"geometry": f"{lng},{lat}", "geometryType": "esriGeometryPoint", "inSR": 4326,
                                "spatialRel": "esriSpatialRelIntersects", "outFields": fields, "returnGeometry": "false", "f": "json"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(f"{url}/query?{q}", headers={"User-Agent": UA}), timeout=30) as r:
                d = json.loads(r.read().decode())
            if "error" in d: raise ValueError(d["error"])
            feats = d.get("features") or []
            time.sleep(0.3)
            return feats[0]["attributes"] if feats else None
        except Exception:
            time.sleep(2 * (attempt + 1))
    return None

# ---- TAS: Tasmanian Planning Scheme zone; lot size from the State Planning Provisions ----
TAS_PLAN = "https://services.thelist.tas.gov.au/arcgis/rest/services/Public/PlanningOnline/MapServer/13"
def tas_planning(lat, lng):
    a = _arc_point(TAS_PLAN, lat, lng, "LPS,ZONE,ZONESUBGRP")
    if not a: return {}
    z = (a.get("ZONE") or "").strip()
    out = {"zone": z, "zone_name": z, "lga": re.sub(r"\s*Local Provisions? Schedule", "", a.get("LPS") or "").strip()}
    rl = re.match(r"Rural Living\s*(?:Zone)?\s*([ABCD])", z + " " + (a.get("ZONESUBGRP") or ""), re.I)
    if rl: out.update(minlot_ha={"A": 1, "B": 2, "C": 5, "D": 10}[rl.group(1).upper()], minsrc="tasdefault")
    elif re.match(r"Rural\b", z): out.update(minlot_ha=40, minsrc="tasdefault")
    elif z.startswith("Landscape Conservation"): out.update(minlot_ha=50, minsrc="tasdefault")
    elif z.startswith("Agricultur"): out["nosplit"] = "Agriculture zone: Tasmania only allows subdivision here in special cases."
    return out

# ---- WA: local planning scheme zone; WA policy is against splitting farmland ----
WA_PLAN = "https://public-services.slip.wa.gov.au/public/rest/services/SLIP_Public_Services/Property_and_Planning/MapServer/112"
def wa_planning(lat, lng):
    a = _arc_point(WA_PLAN, lat, lng, "zone,lga,scheme_nam")
    if not a: return {}
    z = (a.get("zone") or "").strip()
    out = {"zone": z, "zone_name": z, "lga": (a.get("lga") or "").strip()}
    zl = z.lower()
    if "smallholding" in zl: out.update(minlot_ha=4, minsrc="waguide")
    elif "rural residential" in zl or "rural living" in zl: out.update(minlot_ha=1, minsrc="waguide")
    elif re.search(r"rural|farm|agricult|general farming", zl):
        out["nosplit"] = "WA planning policy is against splitting rural and farming land into smaller lots."
    return out

# ---- fair-price model --------------------------------------------------------
def _tuned_k():
    try: return str(json.load(open(os.path.join(HERE, "backtest.json"))).get("tuned_k") or "0.82")
    except Exception: return "0.82"
ASK_TO_SALE = float(os.environ.get("ACREAGE_ASK_TO_SALE") or _tuned_k())   # learned weekly by backtest.py --tune
def _tuned_blend():
    """How much the block's own asking price counts in the likely sale price (w), and how far under its last
    asking blocks really sell (r). Learned weekly by backtest.py --tune from blocks we watched until they sold."""
    try: b = json.load(open(os.path.join(HERE, "backtest.json"))).get("blend") or {}
    except Exception: b = {}
    return float(b.get("w") or 0.0), float(b.get("r") or 1.0)
ASK_W, ASK_R = _tuned_blend()
def _weak_states():
    """States where the price test finds under a quarter of sales within 20% (SA so far): too few good comparisons
    to call a block "great", so it shows as "good". Re-checked weekly by backtest.py."""
    try:
        t = json.load(open(os.path.join(HERE, "backtest.json")))["tests"][-1]["by_state"]
        return {s for s, v in t.items() if v and v["n"] >= 30 and v["within20"] < 0.25}
    except Exception: return set()
WEAK_STATES = _weak_states()
STATION_ACRES = 20_000   # bigger holdings are mostly pastoral stations: priced as their own market

def solve(XtX, Xty):
    n = len(Xty); M = [row[:] + [Xty[i]] for i, row in enumerate(XtX)]
    for i in range(n):
        piv = max(range(i, n), key=lambda r: abs(M[r][i]))
        M[i], M[piv] = M[piv], M[i]
        d = M[i][i] or 1e-9
        for j in range(i, n + 1): M[i][j] /= d
        for r in range(n):
            if r != i and M[r][i]:
                f = M[r][i]
                for j in range(i, n + 1): M[r][j] -= f * M[i][j]
    return [M[i][n] for i in range(n)]

def fit(rows):
    """Size and house effects estimated WITHIN districts (3-digit postcode), so location
    doesn't distort them: log(price) ~ b*log(acres) + h*house after removing each district's mean."""
    rows = [r for r in rows if r["a"] < STATION_ACRES]
    g = {}
    for r in rows: g.setdefault(r["pc"][:3], []).append(r)
    sxx = sxh = shh = sxy = shy = 0.0
    for rs in g.values():
        if len(rs) < 2: continue
        mx = statistics.fmean(math.log(r["a"]) for r in rs); mh = statistics.fmean(1.0 if r["house"] else 0.0 for r in rs)
        my = statistics.fmean(math.log(r["p"]) for r in rs)
        for r in rs:
            x = math.log(r["a"]) - mx; h = (1.0 if r["house"] else 0.0) - mh; y = math.log(r["p"]) - my
            sxx += x * x; sxh += x * h; shh += h * h; sxy += x * y; shy += h * y
    det = sxx * shh - sxh * sxh or 1e-9
    bb = (sxy * shh - shy * sxh) / det; hh = (shy * sxx - sxy * sxh) / det
    return {"b": max(0.3, min(0.95, bb)), "h": max(0.1, min(1.2, hh))}

FARM_TYPES = ("Cropping", "Livestock", "Mixed Farming", "Dairy", "Horticulture", "Viticulture", "Specialist")
def kind(r):
    """house = has a home; bush = bare bush/scrub; farm = working farmland; life = other bare lifestyle land."""
    if r.get("house") is True: return "house"
    farm = any(t in (r.get("type") or "") for t in FARM_TYPES)
    if "bush" in (r.get("feats") or []) and not farm: return "bush"
    return "farm" if farm else "life"

def km(a, b):
    """Distance in km between two blocks with coordinates, else None."""
    if not (a.get("lat") and b.get("lat")): return None
    la1, lo1, la2, lo2 = map(math.radians, (a["lat"], a["lng"], b["lat"], b["lng"]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))

def comps_for(subj, pool, model, k=12):
    """Most similar priced blocks: nearest first (by distance when both have map points,
    else by postcode district), then wider rings, then the state."""
    a = subj["a"]
    def ring(d_max, pc_len):
        def test(c):
            d = km(subj, c)
            if d is not None: return d <= d_max
            return pc_len and c["pc"][:pc_len] == subj["pc"][:pc_len]
        return test
    if subj.get("lat"):
        levels = [("near50", ring(50, 0), 1 / 3, 3), ("near120", ring(120, 3), 1 / 3, 3),
                  ("near250", ring(250, 2), 1 / 4, 4), ("state", lambda c: c["s"] == subj["s"], 1 / 4, 4)]
    else:
        levels = [("district", lambda c: c["pc"][:3] == subj["pc"][:3], 1 / 3, 3),
                  ("area", lambda c: c["pc"][:2] == subj["pc"][:2], 1 / 4, 4),
                  ("state", lambda c: c["s"] == subj["s"], 1 / 4, 4)]
    sk = kind(subj)
    for name, test, lo, hi in levels:
        cs = [c for c in pool if c["id"] != subj["id"] and lo <= c["a"] / a <= hi and test(c)]
        # NSW government sales don't say what kind of block they are (house, farm, bush), so they count as the same kind;
        # before 27 Dec 2026 they were all taken as bare lifestyle land and left out of 138 NSW blocks' comparisons
        same = [c for c in cs if kind(c) == sk or c.get("src") == "nsw"]
        use = same if len(same) >= 4 else cs
        if len(use) >= 4 or name == "state":
            def key(c):  # nearest in size and distance, same house status and kind, sales count more
                d = km(subj, c)
                far = (d / 150) if d is not None else (0 if c["pc"][:3] == subj["pc"][:3] else 0.3)
                return abs(math.log(c["a"] / a)) + (0 if c["house"] == subj.get("house") else 0.4) + min(far, 1) + \
                       (0 if kind(c) == sk else 0.25 if c.get("src") == "nsw" else 0.5) - (0.15 if c.get("is_sold") else 0)
            # the same block listed twice (two agents) is not a comparison
            use = [c for c in use if not (c["p"] == subj.get("p") and abs(c["a"] - a) < 0.5 and c["pc"] == subj["pc"])]
            return sorted(use, key=key)[:k], name
    return [], "state"

def pctl(v, q):
    v = sorted(v); i = (len(v) - 1) * q; lo = int(i); hi = min(lo + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (i - lo)

def price_one(r, model, pool):
    if r["a"] >= STATION_ACRES: return None, [], ""
    cs, level = comps_for(r, pool, model)
    if len(cs) < 3: return None, [], level
    hv = r.get("house"); hs = 0.5 if hv == 0.5 else (1.0 if hv else 0.0)   # 0.5 = not known (NSW government sales)
    # asking prices sit above what blocks sell for; scale them down (tuned with backtest.py)
    # a NSW government sale doesn't say if it had a house (0.5). For a home it is not raised for a house it may already
    # have had (raising it by about a third softened the warning on dear homes); for farm and bush blocks it is still cut.
    def house_adj(c):
        if hs == 1.0 and c.get("src") == "nsw": return 1.0
        return math.exp(model["h"] * (hs - float(c["house"])))
    implied = [c["p"] * (1.0 if c.get("is_sold") else ASK_TO_SALE) * (r["a"] / c["a"]) ** model["b"] * house_adj(c) for c in cs]
    fair = statistics.median(implied)
    r["_lo"], r["_hi"] = pctl(implied, 0.25), pctl(implied, 0.75)
    f = set(r.get("feats", [])); g = set(r.get("flags", []))
    mult = 1.0
    if "creek" in f: mult *= 1.05
    if "power" in f: mult *= 1.04
    if "covenant" in g: mult *= 0.75
    if "nobuild" in g: mult *= 0.70
    if "lease" in g: mult *= 0.80
    if "access" in g: mult *= 0.85
    if "flood" in g: mult *= 0.93
    r["_lo"] *= mult; r["_hi"] *= mult
    return fair * mult, cs, level

def load_sold():
    """Recent sales from sold-cache.json (scan_sold.py), shaped like listings so they can be comparisons."""
    try: cache = json.load(open(os.path.join(HERE, "sold-cache.json")))
    except Exception: return []
    out = []
    for x in cache.values():
        if x.get("bad") or not x.get("p") or not x.get("a") or not x.get("s"): continue
        tags = " ".join(x.get("tags") or []).lower()
        out.append({"id": "s" + str(x["id"]), "s": x["s"], "pc": x.get("pc") or "000", "sub": x.get("sub"), "region": x.get("region"),
                    "a": x["a"], "p": x["p"], "house": (x.get("bed") or 0) > 0, "bush": "bush" in tags,
                    "feats": ["bush"] if "bush" in tags and not (x.get("bed") or 0) else [], "type": x.get("type") or "",
                    "sold": x.get("sold"), "is_sold": True, "u": x.get("u"), "lat": x.get("lat"), "lng": x.get("lng")})
    # Legacy portal sales permanently disabled; keep Farmbuy + NSW government sales only
    fp = {}
    seen = {(o["pc"], round(o["a"]), round(o["p"], -4)) for o in out}
    for x in fp.values():
        if not x.get("price") or not x.get("acres") or not x.get("state"): continue
        key = (x.get("postcode") or "000", round(x["acres"]), round(x["price"], -4))
        if key in seen: continue
        seen.add(key)
        ty = (x.get("type") or "").strip()
        ty = {"Grazing": "Livestock", "Mixed": "Mixed Farming", "Irrigation": "Cropping", "Specialty": "Specialist"}.get(ty, ty)
        out.append({"id": "f" + x["id"], "s": x["state"], "pc": x.get("postcode") or "000",
                    "sub": re.sub(r"^.*?\b(?:road|rd|lane|ln|highway|hwy|street|st|drive|dr|track|way)\b\s*", "", x.get("address") or "", flags=re.I).strip() or x.get("address"),
                    "region": None, "a": x["acres"], "p": x["price"], "house": (x.get("bed") or 0) > 0, "bush": False,
                    "feats": [], "type": ty, "sold": x.get("date"), "is_sold": True, "u": x["url"], "src": "fp",
                    "lat": x.get("lat"), "lng": x.get("lng")})
    # NSW government sales (fetch_nsw_map.py + import_nsw_vg.py): the last two years only
    try: nsw = json.load(open(os.path.join(HERE, "nsw-sales.json")))
    except Exception: nsw = []
    # nsw-sales.json is not in git (it lives on the computer that runs the refresh). Without it about 2,200 NSW sales
    # drop out of the comparisons and many NSW verdicts change, so stop rather than write wrong prices (26 Dec 2026).
    if not nsw and not os.environ.get("ACREAGE_ALLOW_NO_NSW"):
        sys.exit("STOP: nsw-sales.json is missing or unreadable, so NSW blocks would be priced without their real sales. acreage-data.js was not written. "
                 "Run this on the computer that holds it, or rebuild it first (fetch_nsw_map.py, then import_nsw_vg.py).")
    cut = (datetime.now(timezone.utc).date() - timedelta(days=730)).isoformat()
    seen = {(o["pc"], round(o["a"]), round(o["p"], -4)) for o in out}
    n_nsw = 0
    # the government list includes non-market sales (family transfers, part shares): drop prices far outside the
    # council's normal $/acre for that size of block (honest backtest: NSW sales were priced 35% too high before this)
    def nb(a): return 0 if a < 50 else 1 if a < 200 else 2
    grp = {}
    for x in nsw:
        if x["date"] >= cut and x.get("p") and x.get("a"): grp.setdefault((x.get("lga") or x.get("region"), nb(x["a"])), []).append(x["p"] / x["a"])
    grp = {k: statistics.median(v) for k, v in grp.items() if len(v) >= 8}
    for x in nsw:
        if x["date"] < cut or not x.get("lat"): continue
        m = grp.get((x.get("lga") or x.get("region"), nb(x["a"])))
        if m and not (0.3 * m <= x["p"] / x["a"] <= 5 * m): continue
        key = (x["pc"], round(x["a"]), round(x["p"], -4))
        if key in seen: continue
        seen.add(key)
        n_nsw += 1
        out.append({"id": "n" + x["pid"], "s": "NSW", "pc": x["pc"], "sub": x["sub"], "region": x.get("region"), "lga": x.get("lga"),
                    "a": x["a"], "p": x["p"], "house": 0.5, "bush": False, "feats": [], "type": "", "sold": x["date"], "is_sold": True,
                    "u": "", "src": "nsw", "addr": x.get("addr"), "lat": x["lat"], "lng": x["lng"]})
    # a file that is there but cut short or out of date: about 2,200 sales from the last two years is normal
    if n_nsw < 1000 and not os.environ.get("ACREAGE_ALLOW_NO_NSW"):
        sys.exit("STOP: nsw-sales.json gave only %d NSW sales from the last two years (about 2,200 is normal), so it looks cut "
                 "short or out of date. acreage-data.js was not written. Rebuild it (fetch_nsw_map.py, then import_nsw_vg.py)." % n_nsw)
    return out

# Farmbuy region -> Bendigo Bank farmland report region, used when a block has no council growth figure
FB_TO_BR = {
    "NSW": {"Hunter": "Hunter", "Riverina": "Riverina Murray", "South West Slopes": "Riverina Murray",
            "Central Tablelands": "Central West", "Central West Slopes & Plains": "Central West",
            "Mid North Coast": "North Coast", "Northern Rivers": "North Coast", "Southern Tablelands": "South East",
            "South Coast": "South East", "Snowy Mountains": "South East", "Upper Western": "Far West", "Lower Western": "Far West"},
    "VIC": {"Central": "Central", "East Gippsland": "East Gippsland", "Mallee": "Mallee", "South West": "South West",
            "Wimmera": "Wimmera", "North East": "Ovens Murray", "Northern Country": "Goulburn"},
    "SA": {"Eastern Eyre Peninsula": "Eyre Peninsula", "Lower Eyre Peninsula": "Eyre Peninsula", "West Coast": "Eyre Peninsula",
           "Kangaroo Island": "Kangaroo Island", "Lower South East": "Lower South East", "Murraylands": "Murray & Mallee",
           "Riverland": "Murray & Mallee", "Mid North": "Yorke & Mid-North", "Yorke Peninsula": "Yorke & Mid-North",
           "Mount Lofty Ranges": "Adelaide & Fleurieu", "Flinders": "North", "North East Pastoral": "North"},
    "WA": {"Great Southern": "Great Southern", "South West": "South West", "Lower West": "South West"},
    "TAS": {"North West Coast": "North West", "Western": "North West", "Central North": "Northern", "North East": "Northern",
            "Midlands": "Northern", "South East": "South", "Upper Derwent Valley": "South"},
}
LGA_SUFFIX = re.compile(r"\s+(Regional|City|Shire|Aboriginal Shire|Town|Council)$", re.I)

_GL = None
def growth_lga(state, name):
    """The council's name as the Bendigo Bank farmland report spells it, or None if the report doesn't list it."""
    global _GL
    if _GL is None:
        try:
            h = json.loads(open(os.path.join(HERE, "history-data.js")).read().split("=", 1)[1].strip().rstrip(";"))
            _GL = {(l["state"], l["lga"].upper()): l["lga"] for l in h["lgas"]}
        except Exception: _GL = {}
    n = name.upper()
    for c in (n, re.sub(r"^GREATER\s+", "", n), n.replace("LATROBE", "LA TROBE"), n.replace("MID COAST", "MID-COAST")):
        if (state, c) in _GL: return _GL[(state, c)]
    return None

def band_of(a):
    return "10-50" if a < 50 else "50-200" if a < 200 else "200+"

def fill_areas(rows, sold, scanned):
    """Give each block its council and region, then work out how busy each area's market is."""
    # postcode -> Farmbuy region, from every block and sale that has one
    pc_reg = {}
    for x in list(rows) + list(sold):
        if x.get("region"): pc_reg.setdefault((x["s"], x["pc"]), {}).setdefault(x["region"], 0); pc_reg[(x["s"], x["pc"])][x["region"]] += 1
    pc_reg = {k: max(v, key=v.get) for k, v in pc_reg.items()}
    # suburb -> council, from blocks with a planning lookup, plus the QLD government locality list
    sub_lga = {}
    for r in rows:
        if r.get("lga"): sub_lga.setdefault((r["s"], (r.get("sub") or "").upper()), r["lga"])
    try: qld = json.load(open(os.path.join(HERE, "qld-localities.json")))
    except Exception: qld = {}
    try: abs_lga = json.load(open(os.path.join(HERE, "lga-cache.json")))   # council from the map point (lga_lookup.py, ABS boundaries)
    except Exception: abs_lga = {}
    for r in rows:
        if not r.get("region"): r["region"] = pc_reg.get((r["s"], r["pc"]))
        if not r.get("lga"):
            g = sub_lga.get((r["s"], (r.get("sub") or "").upper()))
            if not g and r["s"] == "QLD": g = qld.get((r.get("sub") or "").upper())
            if not g and r.get("lat"): g = abs_lga.get(f"{round(r['lat'], 3)},{round(r['lng'], 3)}") or None
            if g: r["lga"] = g
        if r.get("lga"):
            r["lga"] = LGA_SUFFIX.sub("", re.sub(r"^(Shire|City|Town|Municipality) of\s+", "", r["lga"])).strip()
            g = growth_lga(r["s"], r["lga"])
            if g: r["lga_g"] = g
        br = FB_TO_BR.get(r["s"], {}).get(r.get("region") or "")
        if br: r["br"] = br
    # market numbers per region
    end = scanned[:10]
    def days(d):
        try: return (datetime.fromisoformat(end) - datetime.fromisoformat(d[:10])).days
        except Exception: return None
    fp = {}
    sc = {}
    try: sc = json.load(open(os.path.join(HERE, "sold-cache.json")))
    except Exception: pass
    A = {}
    def area(s, reg):
        s = norm_state(s)
        return A.setdefault(s + "|" + reg, {"s": s, "region": reg, "forsale": 0, "fs_band": {}, "sold90": 0, "s90_band": {},
                                             "months": {}, "years": {}, "fp_sold": 0, "cuts": 0, "_ask": {}, "_sold": {}})
    for r in rows:
        if not r.get("region"): continue
        a = area(r["s"], r["region"]); b = band_of(r["a"])
        a["forsale"] += 1; a["fs_band"][b] = a["fs_band"].get(b, 0) + 1
        if r.get("drop"): a["cuts"] += 1
        if r.get("p") and r["a"] < STATION_ACRES: a["_ask"].setdefault(b, []).append(r["p"] / r["a"])
    for x in sc.values():   # Farmbuy sales: every one has the date it was marked sold
        if not x.get("region") or not x.get("a") or x["a"] < MIN_ACRES or not x.get("sold"): continue
        a = area(x["s"], x["region"]); dd = days(x["sold"]); b = band_of(x["a"])
        a["months"][x["sold"][:7]] = a["months"].get(x["sold"][:7], 0) + 1
        if dd is not None and 0 <= dd <= 90: a["sold90"] += 1; a["s90_band"][b] = a["s90_band"].get(b, 0) + 1
        if x.get("p") and x["a"] < STATION_ACRES: a["_sold"].setdefault(b, []).append(x["p"] / x["a"])
    for x in fp.values():   # legacy sales (disabled)
        reg = pc_reg.get((x.get("state"), x.get("postcode")))
        if not reg or (x.get("acres") or 0) < MIN_ACRES: continue
        a = area(x["state"], reg); a["fp_sold"] += 1
        if x.get("date"): a["years"][x["date"][:4]] = a["years"].get(x["date"][:4], 0) + 1
        if x.get("price") and x["acres"] < STATION_ACRES: a["_sold"].setdefault(band_of(x["acres"]), []).append(x["price"] / x["acres"])
    for a in A.values():
        per_month = a["sold90"] / 3
        a["supply"] = round(a["forsale"] / per_month, 1) if a["sold90"] >= 3 else None
        a["pace"] = None if a["supply"] is None else "busy" if a["supply"] <= 6 else "normal" if a["supply"] <= 12 else "slow"
        gaps, w = 0.0, 0
        for b in a["_ask"]:
            if len(a["_ask"][b]) >= 5 and len(a["_sold"].get(b, [])) >= 5:
                n = min(len(a["_ask"][b]), len(a["_sold"][b]))
                gaps += n * statistics.median(a["_sold"][b]) / statistics.median(a["_ask"][b]); w += n
        a["sold_vs_ask"] = round(gaps / w, 2) if w else None
        a["months"] = dict(sorted(a["months"].items()))
        a["years"] = dict(sorted(a["years"].items()))
        del a["_ask"], a["_sold"]
    return A

def fp_listings(rows):
    """Legacy dropped portal listings stay permanently disabled."""
    return []
    try: fp = json.load(open(os.path.join(HERE, "fp-sale-cache.json")))
    except Exception: return []
    have = {}
    for r in rows: have.setdefault(r["pc"], []).append(r["a"])
    out = []
    for x in fp.values():
        if not x.get("live") or not x.get("acres") or x["acres"] < MIN_ACRES or x.get("state") not in STATES: continue
        pc = x.get("postcode") or "000"
        if any(abs(a - x["acres"]) <= max(1.0, 0.03 * a) for a in have.get(pc, [])): continue
        desc = x.get("desc") or ""
        if "feats" in x: feats, flags, nt = x["feats"], x.get("flags") or [], x.get("nt")
        else: feats, flags, nt = fp_read(desc)
        read = bool(desc) or "feats" in x
        ty = (x.get("type") or "").strip()
        ty = {"Grazing": "Livestock", "Mixed": "Mixed Farming", "Irrigation": "Cropping", "Specialty": "Specialist"}.get(ty, ty)
        addr = x.get("address") or ""
        sub = re.sub(r"^.*?\b(?:road|rd|lane|ln|highway|hwy|street|st|drive|dr|track|way|avenue|ave)\b\.?\s*", "", addr, flags=re.I).strip() or addr
        pt = x.get("pt") or ""
        status = (x.get("status") or "").lower()
        out.append({"id": "fp" + x["id"], "s": x["state"], "sub": sub.title() if sub.isupper() else sub, "addr": f"{addr} {x['state']} {pc}",
                    "pc": pc, "a": round(x["acres"], 1), "pt": pt, "p": parse_price(pt),
                    "uo": "under" in status or "under offer" in pt.lower() or "under contract" in pt.lower(),
                    "ct": x.get("status") or "", "type": ty, "u": x["url"], "bed": x.get("bed") or 0,
                    "feats": feats, "flags": flags, "desc": "" if read else None, "nt": nt, "sold": "sold" in status,
                    "lat": x.get("lat"), "lng": x.get("lng"), "src": "fp"})
        have.setdefault(pc, []).append(x["acres"])
    return out

def track_history(rows, scanned, sold_by_id):
    """Keep first-seen date, price changes and gone-from-market dates across daily scans."""
    hp = os.path.join(HERE, "listings-history.json")
    try: hist = json.load(open(hp))
    except Exception: hist = {}
    today = scanned[:10]; seen = set()
    for r in rows:
        h = hist.setdefault(r["id"], {"first": today, "prices": []})
        h["last"] = today; h.pop("gone", None); seen.add(r["id"])
        if rough_price(r.get("pt")):   # an older scan read "High $1m" as $1,000,000: take that figure out again
            wrong = parse_price(r["pt"], rough_ok=True)
            h["prices"] = [e for e in h["prices"] if e[1] != wrong]
            if h.get("ask") == wrong: h.pop("ask", None)
        if r["p"] and (not h["prices"] or h["prices"][-1][1] != r["p"]): h["prices"].append([today, r["p"]])
        h.update(sub=r["sub"], s=r["s"], a=r["a"], u=r["u"])
        if r["p"] and r.get("cfair"): h.update(ask=r["p"], cfair=r["cfair"], lfair=r.get("fair"))   # kept so later sales can teach the price model
        r["first"] = h["first"]
        if len(h["prices"]) > 1 and h["prices"][-1][1] < h["prices"][-2][1]:
            r["drop"] = [h["prices"][-2][1], h["prices"][-1][1], h["prices"][-1][0]]
    for pid, h in hist.items():
        if pid not in seen and "gone" not in h: h["gone"] = today
        sx = sold_by_id.get("s" + pid)
        if sx: h["sold_price"] = sx["p"]; h["sold_date"] = sx.get("sold")
    json.dump(hist, open(hp, "w"))

def quality(r):
    q = 50
    for k, _, _, pts in FEATURES:
        if k in r.get("feats", []): q += pts
    for k, _, _, pen in FLAGS:
        if k in r.get("flags", []): q -= pen
    if r["a"] >= 500: q += 3
    return max(5, min(100, q))

def verdict(p, lo, hi):
    """Judge the asking price against the normal range (middle half) of similar blocks."""
    if p < lo * 0.5: return "why"
    if p <= lo * 0.85: return "great"
    if p <= lo: return "good"
    if p <= hi: return "fair"
    if p <= hi * 1.2: return "high"
    return "over"

def main():
    clean_saved_files()
    details = "--no-details" not in sys.argv
    pth = os.path.join(HERE, "acreage-data.js")
    if "--rescore" in sys.argv:
        old = json.loads(open(pth).read().split("=", 1)[1].rstrip().rstrip(";"))
        rows = [r for r in old["listings"] if not str(r["id"]).startswith("fp")]
        for r in rows:
            for k in ("fair", "cfair", "ratio", "v", "offer", "walk", "comps", "cids", "lvl", "lo", "hi", "nsold", "drop"): r.pop(k, None)
            r["flags"] = [f for f in r.get("flags") or [] if f != "station"]
            if r.get("pt"):
                r["p"] = parse_price(r["pt"])
                if GONE_PT.search(r["pt"]): r["uo"] = True
            if rough_price(r.get("pt")): r.pop("hist", None)
            low = strip_negated_flags(((r.get("desc") or "") + " " + (r.get("pt") or "")).lower())   # pick up flag rules added since the scan
            for k, _, rx, _ in FLAGS:
                if re.search(rx, low) and k not in r["flags"]: r["flags"].append(k)
        return finish(rows, old["scanned"], keep_prev=False)
    raw = []
    for code in STATES:
        print("Searching", code)
        for c in search_state(code):
            c["_s"] = code; raw.append(c)
    rows, seen = [], set()
    for c in raw:
        if c.get("id") in seen: continue
        seen.add(c.get("id"))
        a = acres_of(c)
        if not a or a < MIN_ACRES: continue
        ad = c.get("address", {})
        st = ad.get("state") or c["_s"]
        if st not in STATES: st = c["_s"]
        rows.append({
            "id": c.get("id"), "s": st, "sub": html.unescape(ad.get("suburb") or "").strip().title(),
            "addr": html.unescape(ad.get("full") or "").replace("&comma;", ","), "pc": ad.get("postcode") or "000",
            "a": round(a, 1), "pt": html.unescape(c.get("priceText") or "").strip(), "p": parse_price(c.get("priceText")),
            "uo": bool(c.get("underOffer")) or "under offer" in (c.get("priceText") or "").lower() or "under contract" in (c.get("contractText") or "").lower() or bool(GONE_PT.search(html.unescape(c.get("priceText") or "").strip())),
            "ct": c.get("contractText") or "", "type": ", ".join(c.get("types") or []),
            "u": c.get("url"),
            "bed": int(float((c.get("meta") or {}).get("bed") or 0)),
        })
    print(len(rows), "listings over", MIN_ACRES, "acres;", sum(1 for r in rows if r["p"]), "with a price")
    if details:
        cp = os.path.join(HERE, "details-cache.json")
        try: cache = json.load(open(cp))
        except Exception: cache = {}
        todo = [r for r in rows if (r["p"] or (rough_price(r["pt"]) and parse_price(r["pt"], rough_ok=True)) or DETAIL_MAX + 1) <= DETAIL_MAX]
        print("Reading", len(todo), "detail pages (", sum(1 for r in todo if r["id"] in cache), "cached )")
        for i, r in enumerate(todo, 1):
            d = cache.get(r["id"])
            if not d or d.get("v") != 2: d = detail(r["u"])
            if d: cache[r["id"]] = d
            if d:
                r.update({k: v for k, v in d.items() if k not in ("uo2", "v")})
                if d.get("uo2"): r["uo"] = True
            if i % 25 == 0: print(f"  {i}/{len(todo)}", flush=True); json.dump(cache, open(cp, "w"))
        json.dump(cache, open(cp, "w"))
        extra = fp_listings(rows)
        rows += extra
        pp = os.path.join(HERE, "planning-cache.json")
        try: plan = json.load(open(pp))
        except Exception: plan = {}
        look = {"NSW": nsw_planning, "VIC": vic_planning, "TAS": tas_planning, "WA": wa_planning}
        todo_p = [r for r in rows if r["s"] in look and r.get("lat") and not r.get("approx")]
        print("Planning lookups (NSW, VIC, TAS, WA):", sum(1 for r in todo_p if not plan.get(r["id"])), "new", flush=True)
        for r in todo_p:
            if not plan.get(r["id"]):
                got = look[r["s"]](r["lat"], r["lng"])
                if got: plan[r["id"]] = got
            r.update(plan.get(r["id"]) or {})
        json.dump(plan, open(pp, "w"))
    return finish(rows, datetime.now(timezone.utc).isoformat(timespec="minutes"))

_BAD_CHK_STATUS = {"failed", "fail", "error", "maintenance", "unavailable", "denied", "limit", "timeout"}
_TOWN_CENTRE_SEEN = {"400069": "-36.107769012,144.762283325"}
_HAZARD_MAX_DAYS = 180


def _chk_date_ok(c, now=None):
    """Mirror shared_assess.js chkDateOk: reject broken, future, or >180-day-old check dates."""
    ts = None
    for k in ("at", "ts", "date", "checked"):
        if k in c and c[k] is not None:
            ts = c[k]
            break
    if ts is None:
        return True
    now_dt = now if isinstance(now, datetime) else datetime.now(timezone.utc)
    if now_dt.tzinfo is None:
        now_dt = now_dt.replace(tzinfo=timezone.utc)
    today_utc = now_dt.date()
    if isinstance(ts, (int, float)) and not isinstance(ts, bool):
        if not math.isfinite(ts):
            return False
        sec = ts / 1000.0 if ts >= 1e12 else float(ts)
        try:
            dt = datetime.fromtimestamp(sec, tz=timezone.utc)
        except Exception:
            return False
        if not (2000 <= dt.year <= 2100):
            return False
        if (dt - now_dt).total_seconds() > 15 * 60:
            return False
        return (now_dt - dt).total_seconds() <= _HAZARD_MAX_DAYS * 86400
    if not isinstance(ts, str):
        return False
    s = ts.strip()
    if not s:
        return False
    if len(s) == 10:
        try:
            d = datetime.fromisoformat(s).date()
        except ValueError:
            return False
        if not (2000 <= d.year <= 2100):
            return False
        if d > today_utc:
            return False
        return (today_utc - d).days <= _HAZARD_MAX_DAYS
    try:
        iso = s[:-1] + "+00:00" if s.endswith(("Z", "z")) else s
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return False
    if not (2000 <= dt.year <= 2100):
        return False
    if (dt - now_dt).total_seconds() > 15 * 60:
        return False
    return (now_dt - dt).total_seconds() <= _HAZARD_MAX_DAYS * 86400


def match_rules(x, r, now=None):
    """Same rules as the page's "My rules" panel (alert-rules.json), mirroring shared_assess.js."""
    f = x.get("feats") or []
    raw_c = x.get("chk")
    c = raw_c if isinstance(raw_c, dict) else {}
    bad_list = (x.get("gx") or {}).get("bad") or []
    flags = x.get("flags") or []
    if r.get("maxPrice") and not (x.get("p") and x["p"] <= r["maxPrice"]): return False
    if r.get("minAcres") and x["a"] < r["minAcres"]: return False
    if r.get("maxAcres") and x["a"] > r["maxAcres"]: return False
    if r.get("maxTownKm") and not (x.get("town") and x["town"][1] * 1.3 <= r["maxTownKm"]): return False
    if r.get("maxCityKm") and not (x.get("city") and x["city"][1] * 1.3 <= r["maxCityKm"]): return False
    if r.get("minRain") and not (x.get("rain") and x["rain"] >= r["minRain"]): return False
    if r.get("states") and x["s"] not in r["states"].split(): return False
    if r.get("house") == "yes" and not x.get("house"): return False
    if r.get("house") == "no" and x.get("house"): return False
    if r.get("deal") == "good" and x.get("v") not in ("good", "great"): return False
    if r.get("deal") == "great" and x.get("v") != "great": return False
    if r.get("water") and not any(k in f for k in ("creek", "river", "dam", "bore")): return False
    inc_unchk = bool(r.get("incUnchecked"))
    town = x.get("town")
    town_centre = bool(isinstance(town, (list, tuple)) and len(town) >= 2 and town[1] is not None and town[1] <= 1)
    coord_key = f"{x.get('lat')},{x.get('lng')}" if x.get("lat") is not None and x.get("lng") is not None else ""
    seen_town = _TOWN_CENTRE_SEEN.get(str(x.get("id") or "")) == coord_key
    spot_uncertain = bool(x.get("approx") or x.get("_pt") or town_centre or seen_town)
    chk_status = str(c.get("status") or "").strip().lower()
    lot_chk_ok = (
        bool(c)
        and not spot_uncertain
        and not c.get("stale")
        and c.get("failed") is not True
        and not c.get("err")
        and not c.get("error")
        and chk_status not in _BAD_CHK_STATUS
        and _chk_date_ok(c, now=now)
    )
    def layer_err(k):
        failed = c.get("failed")
        return bool(
            (isinstance(failed, (list, tuple, set)) and k in failed)
            or c.get(f"{k}_err")
            or (k in c and (c[k] is None or c[k] is False))
        )
    st = x.get("s") or ""
    if r.get("noFlood"):
        if c.get("flood") or "flood" in flags or "flood area" in bad_list: return False
        if not inc_unchk and not (lot_chk_ok and not layer_err("flood") and st in ("NSW", "VIC", "QLD")): return False
    if r.get("noVeg"):
        if c.get("veg") or "protected vegetation" in bad_list: return False
        if not inc_unchk and not (lot_chk_ok and not layer_err("veg") and st in ("NSW", "VIC", "QLD", "TAS")): return False
    if r.get("noFire"):
        if c.get("fire") or c.get("burnt") or "bushfire prone" in bad_list: return False
        if not inc_unchk and not (lot_chk_ok and not layer_err("fire") and st in ("NSW", "VIC", "WA")): return False
    if r.get("stay") and not x.get("stay"): return False
    if r.get("split") and not (x.get("lots") or 0) >= 2: return False
    return True

ROADS = r"road|rd|street|st|boulevard|close|place|pl|lane|ln|court|ct|drive|dr|highway|hwy|avenue|ave|track|way|crescent"
_KNOWN = None
def known_places(cent):
    """Clean locality names: Farmbuy's suburb field (sales and NSW government sales), QLD's official list, and
    map points whose name looks like a plain locality."""
    global _KNOWN
    if _KNOWN is None:
        _KNOWN = set()
        def add(st, name):
            if st and name: _KNOWN.add("%s|%s" % (st, name.strip().upper()))
        try:
            for x in json.load(open(os.path.join(HERE, "sold-cache.json"))).values(): add(x.get("s"), x.get("sub"))
        except Exception: pass
        try:
            for x in json.load(open(os.path.join(HERE, "nsw-sales.json"))).get("sales", []): add("NSW", x.get("sub"))
        except Exception: pass
        try:
            for n in json.load(open(os.path.join(HERE, "qld-localities.json"))): add("QLD", n)
        except Exception: pass
        for k in cent:
            st, name = k.split("|", 1)
            if re.fullmatch(r"[A-Z][A-Z' -]{1,30}", name) and len(name.split()) <= 3 and not re.search(r"\b(%s|lot|via)\b" % ROADS, name, re.I):
                _KNOWN.add(k)
    return _KNOWN

def clean_sub(sub, st, cent):
    """Some listings put road names or notes in the place name ("Lot 603 Wellington Boulevard Collie",
    ", Boonanarring Gingin", "Tresco,"). Keep the real locality when one is in there."""
    sub = (sub or "").strip()
    known = known_places(cent)
    if not sub or "%s|%s" % (st, sub.upper()) in known: return sub
    if not re.search(r"\d|[,()'\".&]|\s[-\u2013]\s|\b(%s|lot|via|or)\b" % ROADS.replace("|st|", "|"), sub, re.I) and len(sub.split()) <= 3:
        return sub   # looks like a normal place name, even if it isn't in our list ("St Helens", "Ensay North")
    sub = re.split(r"\bvia\b", sub, flags=re.I)[0].strip() if re.match(r"[,\s]*[A-Za-z]", sub) and re.search(r"[A-Za-z]{3}.*\bvia\b", sub, re.I) else sub
    words = re.findall(r"[A-Za-z']+(?:-[A-Za-z']+)*", sub)
    for n in range(min(4, len(words)), 0, -1):
        for i in range(len(words) - n, -1, -1):
            name = " ".join(words[i:i + n])
            if "%s|%s" % (st, name.upper()) in known: return name.title() if name.isupper() or name.islower() else name
    t = re.split(r"\b(?:%s)\b|,|\(|\bvia\b|\s[-\u2013]\s" % ROADS, sub, flags=re.I)   # unknown: text after the last road word or comma
    t = [x.strip(" ,.&'()-\u2013") for x in t if re.search(r"[A-Za-z]{3}", x or "")]
    name = (t[-1] if t else sub).strip()
    name = re.sub(r"^\d+\s+", "", name); name = re.sub(r"\b(\w+)(\s+\1\b)+", r"\1", name, flags=re.I)   # "Beaufort Beaufort"
    return (name.title() if name.isupper() else name) or sub

def finish(rows, scanned, keep_prev=True):
    try: cent = json.load(open(os.path.join(HERE, "suburb-centroids.json")))
    except Exception: cent = {}
    try:
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        from scan_catches import load_cache as load_catch_cache
        catches = load_catch_cache(os.path.join(HERE, "catch-cache.json"))
    except Exception:
        catches = {}
    for r in rows:
        ck = catches.get(str(r["id"]))
        if ck:
            cleaned_ck = {k: v for k, v in ck.items() if k != "v" and v}
            if cleaned_ck:
                r["chk"] = cleaned_ck
            else:
                r.pop("chk", None)
        else:
            r.pop("chk", None)
    # roughly when each Farmbuy block was listed (build_listed.py), and how many times its price was cut
    try: curve = json.load(open(os.path.join(HERE, "listed-curve.json")))
    except Exception: curve = []
    try: hist = json.load(open(os.path.join(HERE, "listings-history.json")))
    except Exception: hist = {}
    fps = {}
    import bisect
    cids = [c[0] for c in curve]
    today = scanned[:10]
    for r in rows:
        sid = str(r["id"]); listed = None
        if sid.isdigit() and cids:
            i = bisect.bisect_left(cids, int(sid))
            if i < len(curve): listed = curve[i][1]
        elif sid.startswith("fp"):
            listed = (fps.get(sid[2:]) or {}).get("first")
        h = hist.get(sid) or {}
        if h.get("first") and (not listed or h["first"] < listed): listed = h["first"]
        if listed:
            r["listed"] = listed
            try: r["dom"] = (datetime.fromisoformat(today) - datetime.fromisoformat(listed)).days
            except Exception: pass
        bad = phone_values(r.get("pt"))
        pr = [p for _, p in (h.get("prices") or []) if p not in bad and not is_closing_year_price(p, r.get("pt") or "")]
        fpp = (fps.get(sid[2:]) or {}).get("prices") if sid.startswith("fp") else None
        r["cuts"] = sum(1 for a, b in zip(pr, pr[1:]) if b < a) + (len(fpp) if fpp else 0)
    # price history: asking-price changes we have seen, plus earlier sales of the same address
    # (NSW government sales and Farmbuy sold lists), when the land size roughly matches
    AB = {"road": "rd", "street": "st", "lane": "ln", "drive": "dr", "avenue": "ave", "highway": "hwy", "court": "ct",
          "place": "pl", "close": "cl", "crescent": "cres", "parade": "pde", "terrace": "tce", "track": "trk"}
    def anorm(a):
        a = re.sub(r"[^a-z0-9 ]", " ", (a or "").lower().split(",")[0])
        return " ".join(AB.get(w, w) for w in a.split())
    past = {}
    try:
        for x in json.load(open(os.path.join(HERE, "nsw-sales.json"))):
            if x.get("addr"): past.setdefault((anorm(x["addr"]), x["sub"].upper()), []).append((x["date"], x["p"], x["a"], "NSW government sales record"))
    except Exception: pass
    try:
        for x in json.load(open(os.path.join(HERE, "sold-cache.json"))).values():
            if x.get("p") and x.get("addr") and x.get("sold"):
                past.setdefault((anorm(x["addr"]), (x.get("sub") or "").upper()), []).append((x["sold"], x["p"], x.get("a") or 0, "Farmbuy sold"))
    except Exception: pass
    for r in rows:
        hs = []
        h = hist.get(str(r["id"])) or {}
        bad = phone_values(r.get("pt"))
        for d, p in (h.get("prices") or []):
            if p not in bad and not is_closing_year_price(p, r.get("pt") or ""): hs.append([d, p, "asking"])
        if str(r["id"]).startswith("fp"):
            for d, pt in ((fps.get(str(r["id"])[2:]) or {}).get("prices") or []):
                v = parse_price(pt)
                if v: hs.append([d, v, "asking"])
        for d, p, a, src in past.get((anorm(r.get("addr")), (r.get("sub") or "").upper()), []):
            if a and r["a"] and 0.7 <= a / r["a"] <= 1.4 and p:
                hs.append([d, p, "sold (" + src + ")"])
        if hs:
            seen, out = set(), []
            for e in sorted(hs):
                k = (e[0][:7], round(e[1], -3), e[2][:4])
                if k not in seen: seen.add(k); out.append(e)
            r["hist"] = out
        else:
            r.pop("hist", None)
    for r in rows:   # no map point on the listing: use the suburb's centre, marked as approximate
        if not r.get("lat") or r.get("approx"):
            c = cent.get("%s|%s" % (r["s"], (r.get("sub") or "").upper()))
            if c: r["lat"], r["lng"], r["approx"] = c[0], c[1], 1
    # nearest town of 1,000+ people, nearest city of 100,000+, nearest power substation (straight line)
    try: places = json.load(open(os.path.join(HERE, "ref", "places.json")))
    except Exception: places = {}
    def nearest(r, pts):
        best = None
        for p in pts:
            if abs(p[0] - r["lat"]) > 3 or abs(p[1] - r["lng"]) > 3.5: continue
            d = km(r, {"lat": p[0], "lng": p[1]})
            if best is None or d < best[0]: best = (d, p)
        return best
    if places:
        cities = [t for t in places["town"] if t[3]]
        for r in rows:
            if not r.get("lat"): continue
            t = nearest(r, places["town"])
            if t: r["town"] = [t[1][2], round(t[0])]
            c = min(((km(r, {"lat": p[0], "lng": p[1]}), p) for p in cities), key=lambda x: x[0])
            r["city"] = [c[1][2], round(c[0])]
            sb = nearest(r, places.get("sub") or [])
            if sb: r["subst"] = [sb[1][2], round(sb[0], 1), sb[1][3]]
    # average yearly rainfall (Bureau of Meteorology 1991-2020 grid, ref/bom-rainfall-annual.zip)
    try:
        import zipfile
        z = zipfile.ZipFile(os.path.join(HERE, "ref", "bom-rainfall-annual.zip"))
        lines = z.read(z.namelist()[0]).decode("latin-1").splitlines()
        hd = {l.split()[0].lower(): float(l.split()[1]) for l in lines[:6]}
        grid = lines[6:]
        for r in rows:
            if not r.get("lat"): continue
            col = round((r["lng"] - hd["xllcenter"]) / hd["cellsize"]); row = int(hd["nrows"]) - 1 - round((r["lat"] - hd["yllcenter"]) / hd["cellsize"])
            if 0 <= row < len(grid):
                vals = grid[row].split()
                if 0 <= col < len(vals) and float(vals[col]) < hd["nodata_value"] - 1: r["rain"] = round(float(vals[col]))
    except Exception as e: print("rainfall grid:", e)
    # income evidence: short stays nearby (Inside Airbnb) and house rents by postcode (state bond data)
    try: bnb = json.load(open(os.path.join(HERE, "ref", "airbnb.json")))["rows"]
    except Exception: bnb = []
    try: rents = json.load(open(os.path.join(HERE, "ref", "rents.json")))["rents"]
    except Exception: rents = {}
    cells = {}
    for b in bnb: cells.setdefault((round(b[0]), round(b[1])), []).append(b)
    for r in rows:
        rt = rents.get("%s|%s" % (r["s"], r["pc"]))
        if rt: r["rent"] = rt
        if not r.get("lat") or not bnb: continue
        near = []
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                for b in cells.get((round(r["lat"]) + dy, round(r["lng"]) + dx), []):
                    d = km(r, {"lat": b[0], "lng": b[1]})
                    if d <= 40: near.append((d, b))
        rural = [b for d, b in near if b[5]]
        use, kind = (rural, "cabins, cottages and farm stays") if len(rural) >= 5 else ([b for d, b in near if d <= 25], "whole homes")
        booked = [b for b in use if b[3] > 0]
        if len(use) >= 5 and len(booked) >= 3:
            r["stay"] = {"n": len(use), "kind": kind, "night": round(statistics.median(b[2] for b in use)),
                         "nights": round(statistics.median(b[3] for b in booked)), "rev": round(statistics.median(b[4] for b in booked), -2),
                         "top": round(pctl(sorted(b[4] for b in booked), 0.75), -2)}
    for r in rows:
        r["sub"] = clean_sub(r.get("sub"), r["s"], cent)
        r["house"] = r.get("bed", 0) > 0
        if r["house"] and "house" not in r.setdefault("feats", []): r["feats"].insert(0, "house")
        if not r["house"] and "house" in r.get("feats", []): r["feats"].remove("house")
        if r["a"] >= STATION_ACRES: r.setdefault("flags", []).append("station")
        if r.get("minlot_ha"):
            lots = int((r["a"] / 2.471) // r["minlot_ha"])
            r["lots"] = lots if lots >= 2 else 0
    for r in rows:   # the page says "rough price only" instead of showing a figure
        if rough_price(r.get("pt")): r["rough"] = 1
        else: r.pop("rough", None)
    priced = [r for r in rows if r["p"]]
    model = fit(priced)
    sold = load_sold()
    pool = [r for r in priced if r["a"] < STATION_ACRES and not r.get("sold")] + \
           [x for x in sold if x["a"] >= MIN_ACRES * 0.5 and x["a"] < STATION_ACRES]
    for r in rows:
        fair, cs, level = price_one(r, model, pool)
        r["fair"] = round(fair, -3) if fair else None; r["comps"] = len(cs); r["lvl"] = level
        r["cfair"] = r["fair"]   # what similar blocks point to; the deal verdict uses this
        r["cids"] = [c["id"] for c in cs[:6]]; r["q"] = quality(r)
        r["nsold"] = sum(1 for c in cs if c.get("is_sold"))
        if r["p"] and fair:
            # fair = likely sale price. The verdict compares asking with what similar blocks usually ASK
            k = ASK_TO_SALE
            ratio = r["p"] * k / fair
            r["ratio"] = round(ratio, 3); r["v"] = verdict(r["p"] * k, r["_lo"], r["_hi"])
            r["lo"] = round(r["_lo"] / k, -3); r["hi"] = round(r["_hi"] / k, -3)
            if level == "state" and r["v"] == "great": r["v"] = "good"   # few nearby comparisons: soften
            if r["s"] in WEAK_STATES and r["v"] == "great": r["v"] = "good"   # prices hard to call in this state: soften
            if ASK_W > 0:   # likely sale: mix in the block's own asking price, as real sales showed (backtest.py --tune)
                fair = (r["p"] * ASK_R) ** ASK_W * fair ** (1 - ASK_W); r["fair"] = round(fair, -3)
            r["offer"] = round(min(r["p"], fair) * 0.93, -3)
            r["walk"] = round(min(r["p"], fair * 1.08), -3)
        r["ppa"] = round(r["p"] / r["a"]) if r["p"] else None
        r.pop("_lo", None); r.pop("_hi", None)
    track_history(rows, scanned, {x["id"]: x for x in sold})
    areas = fill_areas(rows, [x for x in sold if x.get("src") != "nsw"], scanned)
    used = {c for r in rows for c in r.get("cids") or []}
    # state medians for the guide
    guide = {}
    for s in STATES:
        rs = [r for r in priced if r["s"] == s]
        if rs:
            guide[s] = {"n": len(rs), "med_ppa": round(statistics.median(r["p"] / r["a"] for r in rs)),
                        "med_price": round(statistics.median(r["p"] for r in rs), -3),
                        "under300": sum(1 for r in rs if r["p"] <= 300_000)}
    data = {"scanned": scanned, "source": "farmbuy.com",
            "min_acres": MIN_ACRES, "ask_to_sale": ASK_TO_SALE, "max_price": MAX_PRICE, "guide": guide,
            "model": {"b": round(model["b"], 4), "h": round(model["h"], 4)}, "areas": areas,
            "alert_rules": (json.load(open(os.path.join(HERE, "alert-rules.json"))) if os.path.exists(os.path.join(HERE, "alert-rules.json")) else {}),
            "latest": (json.load(open(os.path.join(HERE, "latest-values.json"))) if os.path.exists(os.path.join(HERE, "latest-values.json")) else {}),
            "nsw": (json.load(open(os.path.join(HERE, "nsw-growth.json"))) if os.path.exists(os.path.join(HERE, "nsw-growth.json")) else {}),
            "qbig": (json.load(open(os.path.join(HERE, "qld-big-sales.json")))["sales"] if os.path.exists(os.path.join(HERE, "qld-big-sales.json")) else []),
            "sold": [{k: x.get(k) for k in ("id", "sub", "s", "pc", "region", "a", "p", "house", "bush", "sold", "u", "lat", "lng", "src", "addr")} for x in sold
                     if x["a"] >= MIN_ACRES and (x.get("src") != "nsw" or x["id"] in used)],
            "listings": rows}
    try:
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        from public_clean import scrub_text as _scrub_public_text
    except Exception:
        _scrub_public_text = None
    for r in rows:
        if r.get("pt"): r["pt"] = strip_contacts(r["pt"])
        if r.get("ct"): r["ct"] = strip_contacts(r["ct"])
        if r.get("addr") and _scrub_public_text: r["addr"] = _scrub_public_text(r["addr"], is_addr=True)
        if r.get("pt") and GONE_PT.search(r["pt"]):
            r["uo"] = True
            r.pop("v", None)
        if r.get("desc"):
            if not r.get("nt"): r["nt"] = title_count(r["desc"])
            r["desc"] = ""
        if not r.get("nt"): r.pop("nt", None)
        if (r.get("nt") or 0) >= 2 and r.get("p") and MULTI_TITLE_RANGE.search(r.get("pt") or "") and str(r["id"]) not in MULTI_TITLE_WHOLE_IDS:
            r["mt_warn"] = 1
        else:
            r.pop("mt_warn", None)
        r.pop("ag", None)
    prev_ids = set()
    pth = os.path.join(HERE, "acreage-data.js")
    if os.path.exists(pth):
        try: prev_ids = {l["id"] for l in json.loads(open(pth).read().split("=", 1)[1].rstrip().rstrip(";"))["listings"]}
        except Exception: pass
    with open(pth, "w") as f:
        f.write("window.ACREAGE_DATA=" + json.dumps(data, separators=(",", ":")) + ";\n")
    print("Wrote", pth)
    # optional ntfy alerts for new great/good deals under $350k
    topic = os.environ.get("ACREAGE_NTFY_TOPIC", "").strip()
    try: rules = json.load(open(os.path.join(HERE, "alert-rules.json")))   # "My rules" from the page (no secrets)
    except Exception: rules = {}
    if False and keep_prev and prev_ids and topic:   # replaced by alerts.py (Standouts and rule matches)
        for r in rows:
            if r["id"] not in prev_ids and (match_rules(r, rules) if rules else (r.get("v") in ("great", "good") and r["p"] and r["p"] <= 350_000)) and not r["uo"]:
                msg = f"{r['a']:.0f} ac {r['sub']} {r['s']} ${r['p']:,.0f} ({r['v']} deal)"
                try:
                    urllib.request.urlopen(urllib.request.Request("https://ntfy.sh/" + topic, data=msg.encode(),
                                           headers={"Title": "New acreage bargain", "Click": r["u"]}), timeout=15)
                except Exception as e: print("alert failed", e)

if __name__ == "__main__":
    main()
