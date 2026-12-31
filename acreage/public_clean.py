#!/usr/bin/env python3
"""Clean public Acreage Finder outputs and stop the build only if a real leak or big listing drop would be published.
   python3 -I public_clean.py --check PATH                    (directory or single built HTML/JS/JSON file)
   python3 -I public_clean.py --clean IN OUT [--drop-release SPEC_OR_FILE]

Safer daily-refresh behaviour:
- Harmless words never stop the build: person/place names that merely contain a banned
  substring as part of a longer word, ordinary English rural/place phrases, and
  cadastral/street digits in an address (e.g. Lot 0412345678, DP 02 9876 5432,
  Lot 11 RP 0746612345, 1300 456 789 Warrego Highway).
- Real agency names, third-party portals, agent person names (only with real name or
  contact evidence), AU phone numbers, emails (including spaced/spelled-out forms),
  copied ad descriptions, banned Farm Property portal listings, and standalone private
  tags are scrubbed or left out per-field / per-listing during cleaning so one dirty ad
  never halts the daily refresh.
- Big-drop guard counts unique valid listings (not raw rows): on full datasets (>= 500
  unique valid listings), losing >= 2% prints a loud WARNING and losing >= 10% stops the
  build (exit 1) so the last good website stays live. A confirmed genuine drop can be
  released once with --drop-release OLD:NEW:YYYY-MM-DD or a JSON file naming exact old,
  new, and today's UTC date (expires after that date, logged, one-time per stage, never
  created automatically).
- After output files are written, assert_public_clean() scans every file that would
  actually be published and stops the whole build (exit 1) if any real violation survives."""
import datetime
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DROP_LOG = os.path.join(HERE, "checks", "drop-releases.log")

STRIP_KEYS = ("ag", "agency", "agent_name", "agent", "realestate", "phone", "email", "contact")
DESC_KEYS = ("desc", "description", "ad_text", "ad_copy", "ad_desc", "blurb", "listing_text", "listing_desc")
RECORD_DESC_KEYS = DESC_KEYS + (
    "summary", "body", "notes", "copy", "marketing", "marketing_text",
    "headline", "tagline", "details_text", "full_text",
)

# Historical refresh drop guard (151 transitions in git history: worst normal day -0.30%, Farm Property drop -7.38%)
DROP_GUARD_MIN_LISTINGS = 500
DROP_WARN_FRAC = 0.02   # >= 2%: loud WARNING, carry on
DROP_STOP_FRAC = 0.10   # >= 10%: stop publishing, keep last good site
MAX_DUP_FRAC = 0.05     # > 5% duplicate listing IDs on a full dataset -> stop

# Phone separator classes:
# - _PSEP allows space, dot, ASCII hyphen, Unicode dashes, and slash
# - _PSEP_13 excludes slash & dot for 6-digit 13 XX XX service numbers so dates (13/05/26, 13.05.26) never match
_PSEP = r"(?:[ \t]*[-\u2010-\u2015/][ \t]*|[\s.])"
_PSEP_13 = r"(?:[ \t]*[-\u2010-\u2015][ \t]*|\s)"

PHONE_RE = re.compile(
    r"(?<![\d$.])(?:"
    rf"(?:(?:\+|00)61{_PSEP}?|61{_PSEP})(?:\(?0\)?{_PSEP}?)?[2378]{_PSEP}?(?:\d{{4}}{_PSEP}?\d{{4}}|\d{{2}}{_PSEP}\d{{2}}{_PSEP}\d{{2}}{_PSEP}\d{{2}})"
    rf"|(?:(?:\+|00)61{_PSEP}?|61{_PSEP})(?:\(?0\)?{_PSEP}?)?4(?:{_PSEP}?\d{{2}}{_PSEP}?\d{{3}}{_PSEP}?\d{{3}}|{_PSEP}?\d{_PSEP}\d{{3}}{_PSEP}\d{{4}}|{_PSEP}\d{{4}}{_PSEP}?\d{{4}}|{_PSEP}?\d{{2}}{_PSEP}\d{{2}}{_PSEP}\d{{2}}{_PSEP}\d{{2}})"
    rf"|\(?0[2378]\)?{_PSEP}?(?:\d{{4}}{_PSEP}?\d{{4}}|\d{{2}}{_PSEP}\d{{2}}{_PSEP}\d{{2}}{_PSEP}\d{{2}})"
    rf"|\(?04\d{{2}}\)?{_PSEP}?(?:\d{{3}}{_PSEP}?\d{{3}}|\d{{2}}{_PSEP}\d{{2}}{_PSEP}\d{{2}})"
    rf"|04(?:\d{_PSEP}\d{{3}}{_PSEP}\d{{4}}|{_PSEP}\d{{4}}{_PSEP}?\d{{4}})"
    rf"|1[38]00{_PSEP}?(?:\d{{3}}{_PSEP}?\d{{3}}|\d{{2}}{_PSEP}\d{{2}}{_PSEP}\d{{2}}|\d{{4}}{_PSEP}\d{{2}}|\d{{2}}{_PSEP}\d{{4}})"
    rf"|13{_PSEP_13}\d{{2}}{_PSEP_13}\d{{2}}"
    r")(?!\d)"
)

_DOT_SEP = r"(?:\.|\s*(?:\[\s*dot\s*\]|\(\s*dot\s*\)|\{\s*dot\s*\})\s*|\s+dot\s+)"
_DOM_LBL = r"[A-Za-z0-9_-]*[A-Za-z][A-Za-z0-9_-]*"
_KNOWN_TLD = r"(?:com|net|org|co|au|realty|property|estate|agency|rural|land|info|biz|io)"

EMAIL_RE = re.compile(
    rf"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+"
    rf"(?:\s*@\s*|\s*(?:\[\s*at\s*\]|\(\s*at\s*\)|\{{\s*at\s*\}})\s*)"
    rf"{_DOM_LBL}(?:{_DOT_SEP}[A-Za-z0-9_-]+)*{_DOT_SEP}[A-Za-z]{{2,}}(?![A-Za-z0-9]|\.[A-Za-z0-9])"
    rf"|(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+\s+at\s+"
    rf"{_DOM_LBL}(?:{_DOT_SEP}[A-Za-z0-9_-]+)*{_DOT_SEP}{_KNOWN_TLD}(?:{_DOT_SEP}au)?\b",
    re.I,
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

# Contact cues vs immediate cadastral/street cues for address digit disambiguation
CONTACT_CUE_RE = re.compile(
    r"\b(?:call|ph|phone|tel|telephone|mob|mobile|cell|fax|contact|enquir\w*|inquir\w*"
    r"|sms|text|ring|dial|agent|office|direct|freecall|hotline|info)\b",
    re.I,
)
CADASTRAL_IMMEDIATE_RE = re.compile(
    r"\b(?:lot|lots|dp|sp|rp|cp|ps|tp|lp|plan|parcel|title|vol|volume|fol|folio|sec|section"
    r"|allot|allotment|crown|ca|por|portion|parish|blk|block|unit|no\.?|rmb|rsd|pmb|ms"
    r"|km|chainage|po\s*box|locked\s*bag|rural\s*bag|stage|part|pt)\s*(?:no\.?\s*|#\s*)?$",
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
_ROAD_WORD_LOOKAHEAD = (
    r"(?!\s+(?:road|rd|street|st|lane|ln|highway|hwy|drive|dr|avenue|ave|way|track|trk|court|ct"
    r"|place|pl|crescent|cres|cr|parade|pde|creek|ck|valley|hill|ridge|river|park|beach|bay)\b)"
)

# Multi-word agency brands, third-party portals, and explicit attributions
_MULTI_WORD_AGENCIES = (
    r"ray\s*white|nutrien\s*harcourts|nutrien\s+ag|l\.?j\.?\s*hooker|first\s*national"
    r"|raine\s*(?:&|and)\s*horne|century\s*21|re\s*/?\s*max|belle\s*property|sotheby'?s|one\s*agency"
    r"|elders\s+(?:rural|real\s+estate|property|ag|realty|country)|mcgrath\s+(?:real\s+estate|estate|property|country|rural)"
    r"|stockdale\s*(?:&|and)\s*leggo|barry\s*plant|jellis\s*craig|hocking\s*stuart"
    r"|richardson\s*(?:&|and)\s*wrench|marshall\s+white|kay\s*(?:&|and)\s*burton|rt\s+edgar"
    r"|laing\s*\+?\s*simmons|inglis\s+rural|webster\s+nolan|knight\s+frank"
    r"|prd\s*(?:real\s+estate|nationwide)|professionals\s+(?:real\s+estate|property|rural)|stone\s+(?:real\s+estate|southern\s+tasmania)"
    r"|landmark\s+(?:harcourts|rural|real\s+estate)|ruralco\s+property|colliers\s+international"
    r"|biggin\s*(?:&|and)\s*scott|nelson\s+alexander|starr\s+partners|place\s+estate\s+agents"
    r"|image\s+property|buxton\s+(?:real\s+estate|property|rural|ballarat|bendigo|geelong|group)"
    r"|hodges\s+(?:real\s+estate|property|rural|group)|o'?brien\s+(?:real\s+estate|property|rural)"
    r"|meares\s*(?:&|and)\s*associates|mcculloch\s+agencies|davidson\s+cameron|garry\s+nash"
    r"|paine\s*(?:&|and)\s*coates|burgess\s+rawson|the\s+agency|area\s+specialist|noel\s+jones"
    r"|eview\s+group|cunninghams\s+property|grant\s+daniel\s*(?:&|and)\s*long"
    r"|queensland\s+rural|qld\s+rural|hourn\s*(?:&|and)\s*bishop|r\s*&\s*w"
    r"|explore\s+property|no\s+agent\s+property|minus\s+the\s+agent|property\s+now"
    r"|toop\s*\+\s*toop|delta\s+agribusiness|jll\s+agribusiness|schute\s+bell|bowyer\s*(?:&|and)\s*livermore"
    r"|corcoran\s+parker|webster\s+cavanagh|charles\s+stewart\s*(?:&|and)\s*co|alex\s+scott\s*(?:&|and)\s*staff"
    r"|wellington\s*(?:&|and)\s*reeves|david\s+schnitzerling|mckean\s+mcgregor|morgan\s+sudlow"
    r"|garvin\s*(?:&|and)\s*cousens|halcroft\s*(?:&|and)\s*bennett|hoch\s*(?:&|and)\s*wilkinson"
    r"|aston\s*(?:&|and)\s*joyce|carter\s+lindsay|darmody\s+rayner|forbes\s+stynes|forbes\s+livestock"
    r"|miller\s+whan|purtle\s+plevey|quade\s+moncrieff|wilkinson\s+noble|woodbridge\s+iles"
    r"|stock\s*(?:&|and)\s*station(?:\s+agenc(?:y|ies)|\s+agents?)?"
    r"|livestock\s*(?:&|and)\s*(?:property|rural|agency|real\s+estate)"
    r"|property\s*(?:&|and)\s*livestock|land\s*(?:&|and)\s*livestock|stock\s*(?:&|and)\s*land"
    r"|rural\s+(?:agencies|agency|property\s+agents?|business\s+brokers|land\s+group)"
    r"|real\s+estate|estate\s+agents?|pty\.?\s*ltd\.?|@\s*realty|listed\s+by|marketed\s+by|presented\s+by"
)

# Third-party portal domains banned in listing record fields (kept out of _MULTI_WORD_AGENCIES so UI help text stays intact)
_PORTAL_DOMAINS = r"(?:www\.)?(?:realestate|domain|allhomes|homely|realcommercial|commercialrealestate)\.com\.au"
PORTAL_URL_RE = re.compile(rf"\b{_PORTAL_DOMAINS}\b", re.I)

# Multi-word agency phrases safe specifically in listing pt/ct/desc (not metadata/HTML credits)
_STRICT_MULTI_AGENCIES = (
    r"property\s+(?:group|partners|agents?|office|specialists?|consultants?|services|shop|select|brokers?|co\.?\b|sales)"
    r"|business\s+(?:sales|brokers)|livestock\s+agents?|agribusiness|real\s+property|rural\s+sales"
    r"|agency\s+hq|for\s+sale\s+by\s+owner\s+(?:nsw|qld|vic|sa|wa|tas|nt|australia)"
    r"|oxley\s+capital|harrison\s+agents|homes\s*(?:&|and)\s*acreage|urban\s*(?:&|and)\s*rural\s+partners"
    r"|platinum\s+home\s+sales|wagga\s+regional\s+livestock|ian\s+morgan\s+livestock|sparke\s+helmore"
    r"|compton\s+green|breed\s*(?:&|and)\s*hutchinson"
    rf"|{_PORTAL_DOMAINS}"
)

# Distinct single-word agency brands (safe in pt/ct/desc, and in addr ONLY when parenthesised or after separator/state-comma)
_STRICT_SINGLE_AGENCIES = (
    r"elders|harcourts|nutrien|mcgrath|colliers|cbre|savills|ruralco"
    r"|dijones|woodards|fletchers|bresicwhitney|ljhooker|landmark|realty"
    r"|lawd|professionals|buxton|hodges|obrien|o'brien|prd|remax|coronis"
    r"|hinternoosa|jurds|aquire|topx|fsbo|easyagent|awn|apl|jll|gnf"
    r"|cunninghams|eview|realway|urbnest|prophurst|kellco|santaco|stockplace|marinya"
)

AGENCY_ADDR_COMMA_RE = re.compile(
    rf"(\b(?:NSW|QLD|VIC|SA|WA|TAS|NT|ACT)(?:\s+\d{{4}})?),\s*(?:{_STRICT_SINGLE_AGENCIES})\b[^,]*$",
    re.I,
)
AGENCY_ADDR_RE = re.compile(
    rf"\b(?:{_MULTI_WORD_AGENCIES})\b"
    rf"|(?:\(\s*(?:{_STRICT_SINGLE_AGENCIES})\b[^)]*\))"
    rf"|(?:(?:\s+[-–—|/]\s*|\s*[-–—|/]\s+)(?:{_STRICT_SINGLE_AGENCIES})\b(?:\s+(?:country|rural|group|property|realty|sales|[A-Z][a-z]+))?{_ROAD_WORD_LOOKAHEAD})"
    rf"|(?:(?:\b(?:NSW|QLD|VIC|SA|WA|TAS|NT|ACT)(?:\s+\d{{4}})?),\s*(?:{_STRICT_SINGLE_AGENCIES})\b[^,]*$)",
    re.I,
)

# Unambiguous generic agency suffixes (never matches ordinary "<RuralAdjective/Region> Property|Rural"!)
_NON_AGENCY_ACRONYMS = r"NSW|QLD|VIC|SA|WA|TAS|NT|ACT|SW|NW|NE|SE|EOI|POA|GST|WIWO|4WD|BBQ|LGA|CBD|DA|STCA|AU"
_STRICT_GENERIC_AGENCY_RE = (
    r"\b[A-Z][A-Za-z'’-]{1,22}\s*(?:&|and)\s*(?:Co\.?|Company|Sons|Staff|Associates|Advisory)\b"
    r"|\b[A-Z][A-Za-z'’-]{1,22}(?:\s+[A-Z][A-Za-z'’-]{1,22}){0,2}\s+(?:Agencies|Agency|Auctions|Brokers|Brokerage|Consultants)\b"
    rf"|\b(?!(?:{_NON_AGENCY_ACRONYMS})\b)[A-Z]{{2,5}}\s+(?:Property|Properties|Rural|Livestock|Agencies|Agency)\b"
)
AGENCY_STRICT_RE = re.compile(
    rf"(?i:\b(?:{_MULTI_WORD_AGENCIES}|{_STRICT_MULTI_AGENCIES}|{_STRICT_SINGLE_AGENCIES})\b)|(?:{_STRICT_GENERIC_AGENCY_RE})"
)

# Trailing "<PersonOrSurname> Property/Rural" ONLY when framed after a price + separator
# AND the modifier is a real name/Mc/Mac/O' surname (never an ordinary rural land/region adjective).
_RURAL_OR_REGION_MODIFIERS = set("""farm rural grazing acreage horse equine equestrian lifestyle country investment coastal
riverfront waterfront creekfront beachfront lakefront mountain valley creek hillside creekside riverside lakeside
dairy vineyard orchard irrigated timbered cleared fenced bush pasture cropping cattle sheep mixed hobby farming
working organic productive fertile prime rare large small quality unique secluded peaceful private vacant commercial
residential freehold leasehold titled surveyed approved industrial agricultural horticultural viticultural pastoral
regional inland historic heritage established developed undeveloped improved unimproved off-grid whole entire full
single multi multiple dual two three four one second adjacent adjoining neighbouring neighboring northern southern
eastern western north south east west central upper lower outer inner new old outstanding versatile picturesque
exceptional fantastic amazing superb affordable desirable prestigious boutique income producing high low mid best top
blue green red white black open this the that your our my a an
gippsland riverina mallee wimmera barossa kimberley pilbara wheatbelt atherton darling granite scenic sunshine gold
hunter illawarra shoalhaven monaro snowy murray goulburn yarra bellarine mornington otway flinders eyre yorke fleurieu
victorian tasmanian queensland australian southland midlands highlands tablelands downs plains outback hinterland
byron bega kingaroy gympie warwick dalby mudgee orange dubbo tamworth armidale bellingen casino grafton lismore
ballarat bendigo geelong colac horsham sale benalla wangaratta albany bunbury geraldton katherine darwin hobart""".split())

# General name token: supports Title Case, O'Connor, McDonald, MacLeod, Smith-Jones, ALL-CAPS, and initials
_NAME_WORD_CAP = r"(?:O['’][A-Z][A-Za-z]+|Mc[A-Z][A-Za-z]+|Mac[A-Z][A-Za-z]+|[A-Z][a-z'’]+(?:-[A-Z][a-z'’]+)?|[A-Z]{2,}(?:['’-][A-Z]{2,})*|[A-Z]\.)"
_NAME_WORD_ANY = r"(?:[Oo]['’][A-Za-z]+|Mc[A-Za-z]+|Mac[A-Za-z]+|[A-Za-z]{2,}(?:['’-][A-Za-z]+)*|[A-Za-z]\.)"
_SCOTTISH_IRISH_RE = re.compile(r"^(?:O['’][A-Za-z]{2,}|Mc[A-Z][a-z]{2,}|Mac[A-Z][a-z]{2,})$")
_HYPHEN_SURNAME_RE = re.compile(r"^[A-Z][a-z]{2,}-[A-Z][a-z]{2,}$")
_INITIAL_RE = re.compile(r"^[A-Z]\.?$")

# Contact person names with explicit contact/agent/agency wording
NAMED_CONTACT_RE = re.compile(
    r"\b((?i:contact|call|ring|phone|ph|mob|mobile|text|sms|msg|message|email"
    r"|ask\s+for|speak\s+(?:to|with)|talk\s+(?:to|with)|enquir(?:e|y|ies)(?:\s+(?:with|to))?|inquir(?:e|y|ies)(?:\s+(?:with|to))?"
    r"|direct(?:\s+to)?|inspect(?:ion)?\s+with|view(?:ing)?\s+with"
    r"|listed\s+(?:by|with)|listing\s+(?:agent|with)|sales?\s+agent|selling\s+agent|marketing\s+agent"
    r"|exclusive(?:ly)?\s+(?:to|with|agent)|agent|sold\s+by|marketed\s+by|offered\s+by|presented\s+by"
    r"|handled\s+by|managed\s+by|represented\s+by|attn|attention))"
    r"(\s*[-:–]\s*|\s+)((?:(?i:agent)\s+)?(?:(?i:mr|mrs|ms|miss|dr)\.?\s+)?)?"
    rf"({_NAME_WORD_ANY}(?:\s+(?:(?i:mr|mrs|ms|miss|dr)\.?|{_NAME_WORD_ANY}|or|and|&)){{0,5}})"
)

_EXPLICIT_COLON_KEYS = {
    "agent", "listing agent", "sales agent", "sale agent", "selling agent", "marketing agent",
    "direct", "enquiries", "enquiry", "inquiries", "inquiry", "attn", "attention", "ph", "mob", "mobile",
}
_LOWER_CONTACT_KEYS = {
    "call", "contact", "ring", "phone", "speak to", "speak with",
    "talk to", "talk with", "enquire with", "inquire with", "ask for", "email",
}
_SEP_REQUIRED_KEYS = {"agent", "direct", "enquiries", "enquiry", "inquiries", "inquiry", "attn", "attention", "ph", "mob", "mobile"}

# Words that can NEVER start a person's name after a contact prefix (e.g. "Contact Agent", "Call Today")
NOT_PERSON_WORDS = set("""the a an our us me my agent agents agency office now today tonight for on to at by in of listing vendor vendors
owner owners selling seller sellers enquiries enquiry enquire inquiries inquiry inquire price prices priced pricing road rd
immediately details detail info information offer offers offering auction tender private sale negotiation expressions eoi set
date buyers buyer interested welcome welcomed direct anytime early soon please first more viewing inspection inspections
agents' property land farm acres ac ha with without and or only & guide range plus from over under contract sold leased
team sales sheep cattle horses horse goats stock livestock house home shed sheds water power views dam dams creek river bore fencing yards
access frontage entry deposit finance appointment invited considered presented reduced new best serious motivated must sell
application poa wiwo gst excl incl allocation freehold leasehold vacant rural lifestyle equine grazing bush timber pasture
lot lots title titles block blocks stage option each remaining available closed closing sharp noon prior online openn
monday tuesday wednesday thursday friday saturday sunday mon tue wed thu fri sat sun
january february march april may june july august september october november december jan feb mar apr jun jul aug sep sept oct nov dec
qld nsw vic sa wa tas nt act aest aedt australia australian
north south east west central upper lower inner outer hill hills valley ridge park estate homestead cottage cabin
reasonable all interest treaty expected area around above below firm neg negotiable walk out wanted region
northern southern eastern western rivers coast coastal tablelands highlands downs plains basin gorge ranges forest woods
springs falls point head heads bay beach island lakes lake peninsula gippsland riverina mallee wimmera barossa kimberley
pilbara wheatbelt atherton darling granite belt scenic rim sunshine gold far hunter illawarra shoalhaven monaro snowy
murray goulburn yarra bellarine mornington otway flinders eyre yorke fleurieu adelaide brisbane sydney melbourne perth
hobart darwin canberra district shire hinterland dual occupancy off grid sealed bitumen genuine chattels included
street st lane ln drive dr way track court place avenue ave highway hwy council local reception line lines service
services coverage signal tower connection connected available lock tank tanks barked barking before after back out
up down off here there through about regarding address brochure photos plans maps builder bank solicitor conveyancer
surveyor valuer planner authority authorities desk number mobile landline""".split())

# Words that terminate a surname run AFTER a real first name was already matched (allows surnames like Hill, West, Price, May, King, Wood, White)
_AFTER_NAME_STOP = set("""the a an our us me my agent agents agency office now today tonight for on to at by in of listing vendor vendors
owner owners selling seller sellers enquiries enquiry enquire inquiries inquiry inquire immediately details detail info information
offer offers offering auction tender private negotiation expressions eoi set date buyers buyer interested welcome welcomed direct
anytime early soon please first more viewing inspection inspections with without only guide range plus from over under contract sold
leased poa wiwo gst excl incl neg negotiable online openn sharp noon prior closed closing
road rd street st lane ln highway hwy drive dr avenue ave way track trk court ct place pl crescent cres
creek valley district shire hinterland bay coast river ranges region
monday tuesday wednesday thursday friday saturday sunday mon tue wed thu fri sat sun
qld nsw vic sa wa tas nt act aest aedt australia""".split())

# Words that mean a standalone price-adjacent phrase is a place/rural feature, NOT a person's name
_STANDALONE_NON_PERSON = set("""district shire hinterland valley coast coastal bay beach river rivers creek creeks ranges range
tablelands highlands downs plains basin gorge forest woods springs falls island lake lakes peninsula bridge harbor harbour
town village region area zone suburb parish county mountain mount mt ridge gully flat flats crossing corner
dual occupancy off grid sealed bitumen frontage access block blocks land farm property properties rural acreage lifestyle
grazing equine cattle sheep horse horses house home homestead cottage cabin shed sheds dam dams bore water power solar
fenced cleared vacant freehold leasehold title titles lot lots stage sale auction tender treaty guide offer offers owner
vendor seller estate deceased negotiation negotiable views view road rd street st lane ln highway hwy drive dr way track
set up only plus gst wiwo poa eoi walk in out for from over under by with without and or the a an
northern southern eastern western central upper lower inner outer north south east
nsw qld vic sa wa tas nt act aest aedt australia australian
gippsland riverina mallee wimmera barossa kimberley pilbara wheatbelt atherton darling granite belt scenic rim sunshine gold
hunter illawarra shoalhaven monaro snowy murray goulburn yarra bellarine mornington otway flinders eyre yorke fleurieu
kingaroy bega byron gympie warwick dalby mudgee orange dubbo tamworth armidale bellingen casino grafton lismore
ballarat bendigo geelong colac horsham sale benalla wangaratta albany bunbury geraldton katherine darwin hobart""".split())

# Common Australian given names (positive evidence for standalone names next to a price when no explicit contact word is present)
_COMMON_FIRST_NAMES = set("""aaron abel adam adrian alan alastair alex alexander alice alison allan allen amanda amber amy andrea
andrew angela angus anna anne annie anthony arthur ashleigh ashley barry bec becky belinda ben benjamin bernard beth bianca
bill billy bob bobby brad bradley brenda brett brian bridget brooke bruce bryan caitlin callum cameron carl carol caroline
carolyn casey catherine cathy chad chantel charles charlie charlotte cheryl chloe chris christina christine christopher cindy
claire clare clint colin colleen connor corey courtney craig crystal dale damian damien dan daniel danielle darren daryl dave
david dean deb debbie deborah debra declan denise dennis derek diana diane dom dominic don donald donna doug douglas duncan
dylan ed eddie edward elaine elizabeth ellen elliot emily emma eric erin ethan evan felicity fiona frank gail gareth garry
gary gavin gemma geoff geoffrey george georgia gerry gillian glenn gloria gordon grace graeme graham grant greg gregory hamish
hannah harry hayden hayley heather helen henry holly hugh ian irene isaac isabelle jack jackie jacob jacqui jade jake james
jamie jan jane janet janine jared jasmine jason jay jean jeff jeffrey jen jenna jennifer jenny jeremy jerry jess jessica jill
jim jimmy jo joan joanne jodie jody joe joel john johnny jon jonathan jordan josh joshua joy joyce judith judy julia julian
julie justin karen karl kate katherine kathleen kathryn kathy katie katrina kay kayla keith kelly ken kenneth kerrie kerry
kevin kieran kim kimberley kirsty kristen kristy kyle kylee kylie lachlan lance larry laura lauren leah leanne lee leigh leon
les lesley liam linda lindsay lisa lorraine louise lucas lucy luke lynda lyn lynn lynne maddison madeline malcolm mandy
marcus margaret maria marie marilyn marion mark martin mary matt matthew max megan mel melanie melinda melissa michael
michelle mick mike mitchell molly monica murray nadia naomi natalie natasha nathan neil nick nicola nicole nigel nina noel
oliver olivia owen paige pam pamela pat patricia patrick paul paula pauline penny peter petra phil philip phillip phoebe pip
rachel rachelle ray raymond rebecca renee rhonda rhys richard rick rita rob robert robin robyn rochelle rod rodney roger ron
ronald rose rosemary ross roy russell ruth ryan sally sam samantha sandra sandy sarah scott sean shane sharon shaun shawn
sheree sheryl shirley simon simone sonia sophie stacey steph stephanie stephen steve steven stewart stuart sue susan suzanne
sylvia tamara tanya tara taylor teresa terry theresa thomas tiffany tim timothy tina todd tom tommy toni tony tracey tracy
travis trent trevor trish troy valerie vanessa veronica vicki vicky victor victoria vince warren wayne wendy wesley will
william yvonne zoe""".split())

# Price/sale marker on the other side of a framed standalone name in pt/ct
_PRICE_OR_SALE_RE = re.compile(
    r"(?:\$\s*\d|\b\d+(?:\.\d+)?\s*(?:k|m|mil|million)\b|\boffers?\b|\bguide\b|\bauction\b|\beoi\b|\btender\b|\bpoa\b|\bfor\s+sale\b|\bprice\b)",
    re.I,
)

# Trailing / parenthesised / leading / pair framings in pt/ct (all validated by _looks_like_person_name)
_TRAILING_PT_RE = re.compile(
    rf"(\s*[-–—|/]\s*)({_NAME_WORD_CAP}(?:\s+(?:{_NAME_WORD_CAP}|&|and)){{1,3}})\s*$"
)
_PARENS_PT_RE = re.compile(
    rf"\s*\(\s*({_NAME_WORD_CAP}(?:\s+(?:{_NAME_WORD_CAP}|&|and)){{1,3}})\s*\)"
)
_LEADING_PT_RE = re.compile(
    rf"^\s*({_NAME_WORD_CAP}(?:\s+(?:{_NAME_WORD_CAP}|&|and)){{1,3}})(\s*[-–—|/]\s*)"
)
_TRAILING_NAMED_AGENCY_RE = re.compile(
    r"(\s*[-–—|/]\s*)([A-Z][A-Za-z'’-]{2,22})\s+(Property|Properties|Rural|Estates)\s*$"
)

# Copied marketing/ad wording accidentally pasted into 'pt' or 'ct'
COPIED_AD_PROSE_RE = re.compile(
    r"\b(?:boasting|nestled|tucked\s+away|panoramic\s+views|breathtaking|rare\s+opportunity"
    r"|don'?t\s+miss|won'?t\s+last|stunning\s+\d|sprawling\s+\d|discover\s+this|welcome\s+to\s+this"
    r"|perfect\s+for\s+those|book\s+(?:a|your)\s+(?:private\s+)?(?:inspection|viewing)"
    r"|arrange\s+(?:a|your)\s+(?:private\s+)?(?:inspection|viewing)|inspect\s+today|call\s+today"
    r"|contact\s+us\s+today|open[- ]plan\s+living|gourmet\s+kitchen|wrap[- ]around\s+verandah"
    r"|escape\s+the\s+hustle|your\s+own\s+slice\s+of|move\s+straight\s+in|nothing\s+to\s+do\s+but"
    r"|inspection\s+is\s+a\s+must|must\s+be\s+seen|sensational\s+views|endless\s+potential"
    r"|peaceful\s+retreat|secluded\s+sanctuary|ideal\s+for\s+horses\s+and\s+cattle"
    r"|country\s+living\s+at\s+its\s+finest|step\s+inside|featuring\s+a\s+(?:spacious|modern|large))\b",
    re.I,
)

FORBIDDEN_FILENAMES = ("acreagefinder.apk", "claude.md", "handover.md")
TEXT_EXTS = (".html", ".js", ".json", ".md", ".txt", ".css", ".xml", ".svg")
OPTIONAL_TEXT_FIELDS = ("pt", "ct", "addr", "desc", "type", "lga", "region", "zone_name")


# =============================================================================
# Data validation, unique-listing counting, and one-time drop release
# =============================================================================
def _today_utc(now=None):
    if now is None:
        return datetime.datetime.now(datetime.timezone.utc).date()
    if isinstance(now, datetime.datetime):
        return now.date()
    return now


def is_valid_listing_row(row):
    """True only for a real listing dict with valid id, state, suburb, and positive finite acres."""
    if not isinstance(row, dict):
        return False
    rid = row.get("id")
    if rid is None or isinstance(rid, bool) or not str(rid).strip():
        return False
    st = row.get("s")
    sub = row.get("sub")
    a = row.get("a")
    if not isinstance(st, str) or not st.strip():
        return False
    if not isinstance(sub, str) or not sub.strip():
        return False
    if not isinstance(a, (int, float)) or isinstance(a, bool) or not math.isfinite(a) or a <= 0:
        return False
    return True


def listing_counts(rows):
    """Return (unique_valid, total_rows, invalid_rows, dup_rows) for a listings list."""
    if not isinstance(rows, list):
        return 0, 0, 0, 0
    seen = set()
    invalid = 0
    valid = 0
    for r in rows:
        if not is_valid_listing_row(r):
            invalid += 1
            continue
        valid += 1
        seen.add(str(r["id"]).strip())
    return len(seen), len(rows), invalid, valid - len(seen)


def parse_acreage_data_js(raw_text):
    """Parse window.ACREAGE_DATA=...; strictly; raise ValueError with one plain reason on bad input."""
    if not isinstance(raw_text, str) or not raw_text.strip():
        raise ValueError("data file is empty")
    prefix, sep, rest = raw_text.partition("=")
    if not sep or "ACREAGE_DATA" not in prefix:
        raise ValueError("missing window.ACREAGE_DATA= header")
    payload = rest.strip()
    if not payload:
        raise ValueError("data file is incomplete after '='")
    if payload.endswith(";"):
        payload = payload[:-1].strip()
    try:
        data = json.loads(payload)
    except Exception as exc:
        raise ValueError(f"data file JSON is incomplete or invalid ({exc.msg})") from None
    if not isinstance(data, dict):
        raise ValueError(f"expected top-level JSON object, got {type(data).__name__}")
    if "listings" not in data or not isinstance(data["listings"], list):
        raise ValueError("missing or non-list 'listings' field")
    return prefix, data


def load_drop_release(spec, now=None):
    """Load and validate a one-time drop release from a JSON file path or 'OLD:NEW:YYYY-MM-DD' string.
    Returns dict {old, new, date, reason, spec}. Raises ValueError on bad format or expired/mismatched date."""
    if not spec or not isinstance(spec, str):
        raise ValueError("empty drop release")
    raw_spec = spec.strip()
    reason = ""
    if os.path.isfile(raw_spec):
        try:
            obj = json.load(open(raw_spec, encoding="utf-8"))
        except Exception as exc:
            raise ValueError(f"could not read drop release file {raw_spec}: {exc}") from None
        if not isinstance(obj, dict):
            raise ValueError("drop release file must be a JSON object with old, new, and date")
        old_v, new_v, date_v = obj.get("old"), obj.get("new"), obj.get("date")
        reason = str(obj.get("reason") or "").strip()
    else:
        parts = raw_spec.split(":", 3)
        if len(parts) < 3:
            raise ValueError("drop release must be a JSON file or OLD:NEW:YYYY-MM-DD")
        try:
            old_v, new_v = int(parts[0]), int(parts[1])
        except ValueError:
            raise ValueError("drop release old and new counts must be whole numbers") from None
        date_v = parts[2].strip()
        reason = parts[3].strip() if len(parts) > 3 else ""

    if isinstance(old_v, bool) or isinstance(new_v, bool) or not isinstance(old_v, int) or not isinstance(new_v, int):
        raise ValueError("drop release old and new counts must be integers")
    if old_v <= 0 or new_v <= 0:
        raise ValueError("drop release old and new counts must be positive")
    if not isinstance(date_v, str) or len(date_v.strip()) != 10:
        raise ValueError("drop release date must be YYYY-MM-DD")
    try:
        rel_date = datetime.date.fromisoformat(date_v.strip())
    except ValueError:
        raise ValueError(f"drop release date {date_v!r} is not a valid YYYY-MM-DD date") from None

    today = _today_utc(now)
    if rel_date < today:
        raise ValueError(f"drop release expired ({rel_date.isoformat()} < {today.isoformat()})")
    if rel_date > today:
        raise ValueError(f"drop release date {rel_date.isoformat()} does not match today ({today.isoformat()})")
    return {
        "old": old_v,
        "new": new_v,
        "date": rel_date.isoformat(),
        "reason": reason,
        "spec": raw_spec,
    }


def _drop_release_already_used(rel, stage, log_path):
    if not log_path or not os.path.exists(log_path):
        return None
    try:
        with open(log_path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except Exception:
                    continue
                if (
                    rec.get("stage") == stage
                    and rec.get("old") == rel["old"]
                    and rec.get("new") == rel["new"]
                    and rec.get("date") == rel["date"]
                ):
                    return rec.get("used_at") or "earlier"
    except Exception:
        return None
    return None


def record_drop_release(rel, stage, source_label, log_path=None, now=None):
    """Append one audit entry to the drop-release log (never creates a release file)."""
    lp = log_path or DEFAULT_DROP_LOG
    parent = os.path.dirname(os.path.abspath(lp))
    if parent:
        os.makedirs(parent, exist_ok=True)
    ts = (
        now.isoformat(timespec="seconds")
        if isinstance(now, datetime.datetime)
        else datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    )
    rec = {
        "used_at": ts,
        "stage": stage,
        "old": rel["old"],
        "new": rel["new"],
        "date": rel["date"],
        "source": source_label,
        "reason": rel.get("reason") or "",
    }
    with open(lp, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, separators=(",", ":")) + "\n")
    return rec


def validate_drop_release_for_change(spec, old_count, new_count, stage, log_path=None, now=None, allow_alt_old=None):
    """Validate one-time drop release without logging yet. Returns (rel_dict, None) or (None, plain_reason)."""
    try:
        rel = load_drop_release(spec, now=now)
    except ValueError as exc:
        return None, str(exc)
    if rel["new"] != new_count:
        return None, f"drop release new count {rel['new']:,} does not match actual {new_count:,}"
    old_ok = rel["old"] == old_count or (allow_alt_old is not None and rel["old"] == allow_alt_old)
    if not old_ok:
        return None, f"drop release old count {rel['old']:,} does not match actual {old_count:,}"
    lp = log_path or DEFAULT_DROP_LOG
    prev = _drop_release_already_used(rel, stage, lp)
    if prev:
        return None, f"one-time drop release ({rel['old']:,} -> {rel['new']:,} on {rel['date']}) was already used at {prev}"
    return rel, None


# =============================================================================
# General-rule text cleaner & scanner
# =============================================================================
def _named_person_match(m):
    """Return (consumed_word_count, replacement_text) if match captures a real person/agency name."""
    key, sep, _ag, run = m.group(1), m.group(2), m.group(3) or "", m.group(4)
    key_low = re.sub(r"\s+", " ", key.strip().lower())
    has_punct_sep = any(ch in sep for ch in (":", "-", "–"))
    if key_low in _SEP_REQUIRED_KEYS and not has_punct_sep:
        return 0, m.group(0)
    allow_lower = (key_low in _EXPLICIT_COLON_KEYS and has_punct_sep) or key_low in _LOWER_CONTACT_KEYS
    words = run.split()
    took, i = 0, 0

    def is_first_word(w):
        lw = w.lower().strip("'’.-")
        if not lw or lw in NOT_PERSON_WORDS or lw.isdigit():
            return False
        if w[:1].isupper():
            return True
        return allow_lower and re.sub(r"['’-]", "", lw).isalpha() and (len(lw) >= 2 or w.endswith("."))

    def is_surname_word(w):
        lw = w.lower().strip("'’.-")
        if not lw or lw in _AFTER_NAME_STOP or lw.isdigit():
            return False
        if w[:1].isupper():
            return True
        return allow_lower and re.sub(r"['’-]", "", lw).isalpha() and len(lw) >= 2

    while i < len(words) and took < 3:
        ok_w = is_first_word(words[i]) if took == 0 else is_surname_word(words[i])
        if not ok_w:
            break
        i += 1
        took += 1
    if not took:
        return 0, m.group(0)
    if i + 1 < len(words) and words[i].lower() in ("or", "and", "&") and is_first_word(words[i + 1]):
        i += 2
        extra = 0
        while i < len(words) and extra < 3:
            ok_w = is_first_word(words[i]) if extra == 0 else is_surname_word(words[i])
            if not ok_w:
                break
            i += 1
            extra += 1
    rest = run.split(None, i)[i] if i < len(words) else ""
    rep = key + (" " if sep.strip() else sep) + ("AGENT" if key.isupper() else "agent") + (" " + rest if rest else "")
    return took, rep


def _looks_like_person_name(phrase, has_contact_evidence=False):
    """True only when phrase has real person-name evidence (initial, O'/Mc/Mac, hyphenated surname,
    recognized AU given name, or adjacent phone/email/agency contact evidence) and is NOT a place/rural phrase."""
    if not phrase:
        return False
    raw_words = phrase.split()
    if len(raw_words) < 2 or len(raw_words) > 4:
        return False
    # Handle "Mark & Jenny" / "Mark & Jenny Smith" / "Dave and Lisa"
    if len(raw_words) >= 3 and raw_words[1].lower() in ("&", "and"):
        w1 = raw_words[0].strip("'’.-")
        w2 = raw_words[2].strip("'’.-")
        rest = raw_words[3:]
        lw1, lw2 = w1.lower(), w2.lower()
        if lw1 in _STANDALONE_NON_PERSON or lw2 in _STANDALONE_NON_PERSON:
            return False
        if lw1 in NOT_PERSON_WORDS or lw2 in NOT_PERSON_WORDS:
            return False
        if rest:
            r0 = rest[0].lower().strip("'’.-")
            if r0 in _STANDALONE_NON_PERSON or r0 in _AFTER_NAME_STOP or r0.isdigit():
                return False
        if has_contact_evidence:
            return True
        if lw1 in _COMMON_FIRST_NAMES and lw2 in _COMMON_FIRST_NAMES:
            return True
        if rest and (_SCOTTISH_IRISH_RE.match(rest[0]) or _HYPHEN_SURNAME_RE.match(rest[0])):
            return True
        return False

    if any(w.lower() in ("&", "and", "or") for w in raw_words):
        return False
    if len(raw_words) > 3:
        return False
    first = raw_words[0]
    last = raw_words[-1]
    lfirst = first.lower().strip("'’.-")
    llast = last.lower().strip("'’.-")
    if not lfirst or not llast or lfirst.isdigit() or llast.isdigit():
        return False
    if len(llast) == 1:
        return False
    # Never treat places or ordinary rural feature phrases as a standalone person name
    if lfirst in _STANDALONE_NON_PERSON or llast in _STANDALONE_NON_PERSON:
        return False
    if any(w.lower().strip("'’.-") in _STANDALONE_NON_PERSON for w in raw_words):
        return False
    if lfirst in NOT_PERSON_WORDS and not _INITIAL_RE.match(first):
        return False
    if llast in _AFTER_NAME_STOP:
        return False
    if has_contact_evidence:
        return True
    # Positive person-name evidence: initial, O'/Mc/Mac surname, hyphenated surname, or recognized given name
    if _INITIAL_RE.match(first):
        return llast not in NOT_PERSON_WORDS
    if any(_SCOTTISH_IRISH_RE.match(w) or _HYPHEN_SURNAME_RE.match(w) for w in raw_words[1:]):
        return True
    if lfirst in _COMMON_FIRST_NAMES:
        return True
    return False


def _find_framed_person_span(text, has_contact_evidence=False):
    """Find (start, end, mode) for a framed person name in pt/ct:
    - trailing after separator ('$640,000 - Trevor Walsh', '$640,000 - TREVOR WALSH', '$720,000 - Mark & Jenny Smith')
    - parenthesised ('$640,000 (Trevor Walsh)')
    - leading before separator + price ('Trevor Walsh - $640,000')"""
    if not text:
        return None
    m = _TRAILING_PT_RE.search(text)
    if m:
        before = text[:m.start()].strip()
        if before and _looks_like_person_name(m.group(2), has_contact_evidence=has_contact_evidence):
            return (m.start(), m.end(), "trailing")
    for mp in _PARENS_PT_RE.finditer(text):
        outside = (text[:mp.start()] + " " + text[mp.end():]).strip()
        if outside and (_PRICE_OR_SALE_RE.search(outside) or has_contact_evidence):
            if _looks_like_person_name(mp.group(1), has_contact_evidence=has_contact_evidence):
                return (mp.start(), mp.end(), "parens")
    ml = _LEADING_PT_RE.match(text)
    if ml:
        after = text[ml.end():].strip()
        if after and (_PRICE_OR_SALE_RE.search(after) or has_contact_evidence):
            if _looks_like_person_name(ml.group(1), has_contact_evidence=has_contact_evidence):
                return (ml.start(), ml.end(), "leading")
    return None


def _trailing_named_agency_match(text):
    """Match trailing '$475,000 - Abel Property' / '$820,000 - McIntyre Property' ONLY when framed after a price
    and the modifier is not an ordinary rural land or AU place/region adjective."""
    if not text:
        return None
    m = _TRAILING_NAMED_AGENCY_RE.search(text)
    if not m:
        return None
    before = text[:m.start()].strip()
    if not before or not _PRICE_OR_SALE_RE.search(before):
        return None
    mod = m.group(2)
    lmod = mod.lower().strip("'’.-")
    if lmod in _RURAL_OR_REGION_MODIFIERS or lmod in _STANDALONE_NON_PERSON or lmod in NOT_PERSON_WORDS:
        return None
    if _SCOTTISH_IRISH_RE.match(mod) or _HYPHEN_SURNAME_RE.match(mod) or lmod in _COMMON_FIRST_NAMES:
        return m
    return None


def _has_contact_evidence(text, is_addr=False):
    if not text:
        return False
    if find_real_phones(text, is_addr=is_addr) or EMAIL_RE.search(text):
        return True
    ag_re = AGENCY_ADDR_RE if is_addr else AGENCY_STRICT_RE
    if ag_re.search(text):
        return True
    return False


def has_named_contact(text, allow_trailing_pt=False):
    if not text:
        return False
    for m in NAMED_CONTACT_RE.finditer(text):
        took, _ = _named_person_match(m)
        if took:
            return True
    if allow_trailing_pt:
        ev = _has_contact_evidence(text, is_addr=False)
        if _find_framed_person_span(text, has_contact_evidence=ev):
            return True
    return False


def is_copied_ad_prose(text):
    """True when pt/ct contains a copied ad description paragraph rather than a short price/sale note."""
    if not text or not isinstance(text, str):
        return False
    s = text.strip()
    if len(s) > 130 or len(s.split()) >= 22:
        return True
    if len(s) >= 65 and COPIED_AD_PROSE_RE.search(s):
        return True
    if len(s) >= 75 and len(re.findall(r"[.!?]\s+[A-Z]", s)) >= 2:
        return True
    return False


def is_harmless_address_digits(text, m):
    """True when a phone-like digit sequence in an address is clearly an immediate lot/DP/plan/street number."""
    tok = m.group(0).lstrip()
    if tok.startswith("+") or tok.startswith("("):
        return False
    before_all = text[max(0, m.start() - 36):m.start()]
    if CONTACT_CUE_RE.search(before_all):
        return False
    if m.start() > 0 and text[m.start() - 1] in ("/", "-"):
        return False
    before_clause = re.split(r"[,;]|(?:\s[-–—]\s)", before_all)[-1]
    if CADASTRAL_IMMEDIATE_RE.search(before_clause):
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


_DANGLING_PHONE_PREFIX_RE = re.compile(
    r"\b(?:ph|phone|mob|mobile|tel|telephone|fax|freecall|sms|call|ring|dial)\s*[:.-]?\s*$",
    re.I,
)


# "Heading / First & First" or "Heading / First & First ABC": two first names (and maybe their agency's initials) after a slash.
# Needs two known first names, or one known first name plus trailing agency initials. Sale shorthand (POA, WIWO, EOI...), states,
# places and ordinary rural words never count, so real wording stays.
SLASH_PAIR_RE = re.compile(r"([/|]\s*)([A-Z][a-z'’-]+)\s+(?:&|and)\s+([A-Z][a-z'’-]+)(\s+[A-Z]{2,4})?\s*$")
_NOT_AGENCY_INITIALS = {str(w).upper() for w in _NON_AGENCY_ACRONYMS.split("|")} | set(
    "NSW QLD VIC TAS SA WA NT ACT POA EOI GST WIWO STCA DA DAS ONO SAV NEG USP CPA ESR ISP AUD PA PW OBO TBA TBC HA AC SQM KM".split())
_PLACE_FIRST_NAMES = {"victoria", "mitchell", "roma", "charlotte", "adelaide", "sydney", "alice", "florence", "georgia", "chelsea",
                      "beverley", "warwick", "clifton", "kingsley", "lincoln", "bruce", "clare", "ayr", "logan", "mackay"}


def _slash_pair_match(text):
    """The match when text ends in a slash and two people's first names, else None."""
    m = SLASH_PAIR_RE.search(text or "")
    if not m:
        return None
    a, b = m.group(2).lower(), m.group(3).lower()
    if {a, b} & (NOT_PERSON_WORDS | _RURAL_OR_REGION_MODIFIERS | _STANDALONE_NON_PERSON):
        return None
    if {a, b} <= _PLACE_FIRST_NAMES:
        return None
    known = (a in _COMMON_FIRST_NAMES) + (b in _COMMON_FIRST_NAMES)
    tail = (m.group(4) or "").strip()
    agency_tail = bool(tail) and tail not in _NOT_AGENCY_INITIALS
    if known == 2 or (known == 1 and agency_tail and not {a, b} & _PLACE_FIRST_NAMES):
        return m
    return None


def scrub_text(text, is_addr=False):
    """Scrub real phones, emails, agency names, and contact person names from a listing text field."""
    if not text or not isinstance(text, str):
        return text
    if not is_addr and is_copied_ad_prose(text):
        return ""
    had_ev = _has_contact_evidence(text, is_addr=is_addr)
    u = EMAIL_RE.sub(" ", text)

    # Remove phones (and any immediately preceding phone-only cue like "Mobile " / "Ph: ")
    parts = []
    pos = 0
    for m in PHONE_RE.finditer(u):
        if is_addr and is_harmless_address_digits(u, m):
            continue
        prefix = u[pos:m.start()]
        prefix = _DANGLING_PHONE_PREFIX_RE.sub("", prefix)
        parts.append(prefix)
        parts.append(" ")
        pos = m.end()
    parts.append(u[pos:])
    u = "".join(parts)

    # Remove contact person names after explicit contact/agent wording
    u = NAMED_CONTACT_RE.sub(lambda m: _named_person_match(m)[1], u)

    # Two first names after a slash become "agent" (listing 379807, 31 Dec 2026)
    if not is_addr:
        msp = _slash_pair_match(u)
        if msp:
            u = u[:msp.start()] + msp.group(1) + "agent"

    # Remove framed person names & framed named agencies in pt/ct
    if not is_addr:
        for _ in range(3):
            sp = _find_framed_person_span(u, has_contact_evidence=had_ev)
            if not sp:
                break
            u = u[:sp[0]] + " " + u[sp[1]:]
        ma = _trailing_named_agency_match(u)
        if ma:
            u = u[:ma.start()]

    # Remove real agency brand names (strict in pt/ct, multi-word + framed + portal domains in addr/sub)
    if is_addr:
        u = AGENCY_ADDR_COMMA_RE.sub(r"\1", u)
        u = PORTAL_URL_RE.sub(" ", u)
    ag_re = AGENCY_ADDR_RE if is_addr else AGENCY_STRICT_RE
    u = ag_re.sub(" ", u)

    if not is_addr:
        for _ in range(2):
            sp = _find_framed_person_span(u, has_contact_evidence=had_ev)
            if not sp:
                break
            u = u[:sp[0]] + " " + u[sp[1]:]
        ma = _trailing_named_agency_match(u)
        if ma:
            u = u[:ma.start()]

    # Clean dangling contact prefixes left empty after scrubbing a phone/email/agency/name
    u = re.sub(
        r"\b(?:listed|marketed|presented|offered|handled|managed|represented)\s+(?:by|with)\s*(?:agent\b)?",
        " ",
        u,
        flags=re.I,
    )
    u = re.sub(
        r"\b(?:listing\s+agent|sales?\s+agent|selling\s+agent|marketing\s+agent|agent|direct|enquir(?:e|y|ies)|inquir(?:e|y|ies)|attn|attention)\s*[:–-]\s*(?:agent\b)?",
        " ",
        u,
        flags=re.I,
    )
    u = re.sub(r"\(\s*\)", " ", u)
    u = re.sub(r"\s*[-–—|/,:;]+\s*$", "", u)
    u = re.sub(r"^\s*[-–—|/,:;]+\s*", "", u)
    u = re.sub(r"\s+([.,])", r"\1", re.sub(r"\s{2,}", " ", u)).strip()
    return u


def _scan_text_field(val, field, label, in_record=False):
    """Check one string field from a structured listing/sold record."""
    if not isinstance(val, str) or not val.strip():
        return []
    is_url = field == "u"
    is_addr = field in ("addr", "sub", "u")
    strict_agency = field in ("pt", "ct") or field in RECORD_DESC_KEYS
    desc_set = RECORD_DESC_KEYS if in_record else DESC_KEYS
    fails = []
    if field in desc_set:
        fails.append(f"{label}.{field}: copied ad description present")
    if field in ("pt", "ct") and is_copied_ad_prose(val):
        fails.append(f"{label}.{field}: copied ad wording in {field}")
    for m in find_real_phones(val, is_addr=is_addr):
        fails.append(f"{label}.{field}: phone number {m.group(0)!r}")
        break
    m_em = EMAIL_RE.search(val)
    if m_em:
        fails.append(f"{label}.{field}: email address {m_em.group(0)!r}")
    if not is_url:
        ag_re = AGENCY_STRICT_RE if strict_agency else AGENCY_ADDR_RE
        m_ag = ag_re.search(val)
        if m_ag:
            fails.append(f"{label}.{field}: agency name {m_ag.group(0)!r}")
        elif in_record and PORTAL_URL_RE.search(val):
            m_pu = PORTAL_URL_RE.search(val)
            fails.append(f"{label}.{field}: third-party portal domain {m_pu.group(0)!r}")
        elif strict_agency and _trailing_named_agency_match(val):
            ma = _trailing_named_agency_match(val)
            fails.append(f"{label}.{field}: agency name {ma.group(0).strip()!r}")
    if field in ("pt", "ct") and _slash_pair_match(val):
        fails.append(f"{label}.{field}: agent/contact person name")
    elif field in ("pt", "ct", "addr") and has_named_contact(val, allow_trailing_pt=(field in ("pt", "ct"))):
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
            fails.extend(_scan_text_field(v, k, label, in_record=True))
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
                hits.extend(_scan_text_field(v, k, path, in_record=False))
            elif isinstance(v, (dict, list)):
                _scan_nested_generic(v, f"{path}.{k}", hits)
            if len(hits) >= 20:
                return hits
    elif isinstance(obj, list):
        for i, item in enumerate(obj):
            if isinstance(item, str):
                hits.extend(_scan_text_field(item, "item", f"{path}[{i}]", in_record=False))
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
    # Never publish copied ad descriptions (desc or alternative prose keys)
    for dk in RECORD_DESC_KEYS:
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
        before_hits = _scan_text_field(val, fk, rid, in_record=True)
        if not before_hits:
            continue
        cleaned = scrub_text(val, is_addr=is_addr)
        after_hits = _scan_text_field(cleaned, fk, rid, in_record=True)
        if after_hits or (not cleaned and val.strip()):
            rec[fk] = ""
            report["omitted_fields"].append((rid, fk, after_hits[0] if after_hits else before_hits[0]))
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
    raw_rows = data.get("listings") if isinstance(data.get("listings"), list) else []
    raw_unique, raw_total, raw_invalid, raw_dups = listing_counts(raw_rows)
    for key in ("listings", "sold"):
        rows = data.get(key)
        if isinstance(rows, list):
            kept = []
            for r in rows:
                cr = _clean_record(r, report)
                if cr is not None:
                    kept.append(cr)
            data[key] = kept
    clean_rows = data.get("listings") if isinstance(data.get("listings"), list) else []
    clean_unique, clean_total, clean_invalid, clean_dups = listing_counts(clean_rows)
    report["listings_before"] = raw_unique
    report["listings_after"] = clean_unique
    report["listings_dropped"] = max(0, raw_unique - clean_unique)
    report["rows_before"] = raw_total
    report["rows_after"] = clean_total
    report["invalid_rows"] = raw_invalid
    report["dup_rows"] = clean_dups
    return data, report


def check_drop_guard(before_count, after_count, label="public_clean", quiet=False,
                     warn_frac=DROP_WARN_FRAC, stop_frac=DROP_STOP_FRAC,
                     min_listings=DROP_GUARD_MIN_LISTINGS, allow_big_drop=False,
                     drop_release=None, drop_log_path=None, stage="public_clean", now=None):
    """Enforce the historical drop guard on unique valid listings: loud WARNING on smaller drops (>= 2%),
    hard stop (exit 1) on big drops (>= 10%) so the last good website stays live.
    A genuine drop may be released once with drop_release (exact old, new, today's UTC date).
    Returns status: 'ok', 'warn', 'released', or raises SystemExit on 'stop'."""
    if before_count < min_listings or after_count >= before_count:
        return "ok"
    dropped = before_count - after_count
    frac = dropped / before_count
    pct = frac * 100.0
    if frac >= stop_frac and not allow_big_drop:
        if drop_release:
            rel, err = validate_drop_release_for_change(
                drop_release, before_count, after_count, stage=stage, log_path=drop_log_path, now=now
            )
            if rel is not None:
                record_drop_release(rel, stage=stage, source_label=label, log_path=drop_log_path, now=now)
                if not quiet:
                    print(
                        f"WARNING: one-time drop release used for {label} "
                        f"({before_count:,} -> {after_count:,}, -{pct:.1f}%, date {rel['date']})"
                        + (f" — {rel['reason']}" if rel.get("reason") else ""),
                        file=sys.stderr,
                    )
                return "released"
            msg = (
                f"PUBLIC BUILD STOPPED (drop release refused): {err}. "
                f"{label} lost {dropped:,} of {before_count:,} unique listings "
                f"(-{pct:.1f}%, {before_count:,} -> {after_count:,}). Keeping the last good site."
            )
            print(msg, file=sys.stderr)
            raise SystemExit(msg)
        msg = (
            f"PUBLIC BUILD STOPPED (big listing drop): {label} lost {dropped:,} of {before_count:,} "
            f"unique listings (-{pct:.1f}%, {before_count:,} -> {after_count:,}; stop limit {stop_frac * 100:.0f}%). "
            f"Keeping the last good site."
        )
        print(msg, file=sys.stderr)
        raise SystemExit(msg)
    if frac >= warn_frac:
        if not quiet:
            print(
                f"WARNING: {label} lost {dropped:,} of {before_count:,} unique listings "
                f"(-{pct:.1f}%, {before_count:,} -> {after_count:,}; warn at {warn_frac * 100:.0f}%, "
                f"stop at {stop_frac * 100:.0f}%)",
                file=sys.stderr,
            )
        return "warn"
    return "ok"


def clean_acreage_data_js(raw_text, report=None, quiet=False, allow_big_drop=False,
                          drop_release=None, drop_log_path=None, stage="public_clean", now=None):
    """Return window.ACREAGE_DATA=...; with alert_rules blanked, agency/contact fields stripped,
    wrong-shape/empty/duplicate payloads refused cleanly, any single doubtful field or listing
    safely scrubbed or omitted, and a loud warning / hard stop if a large share of unique listings is lost."""
    try:
        prefix, data = parse_acreage_data_js(raw_text)
    except ValueError as exc:
        msg = f"PUBLIC BUILD STOPPED (invalid data file): {exc}"
        print(msg, file=sys.stderr)
        raise SystemExit(msg) from None

    raw_unique, raw_total, raw_invalid, raw_dups = listing_counts(data["listings"])
    if raw_invalid > 0:
        msg = f"PUBLIC BUILD STOPPED (invalid data file): {raw_invalid:,} of {raw_total:,} listing rows are invalid or missing required fields"
        print(msg, file=sys.stderr)
        raise SystemExit(msg)
    if raw_total >= DROP_GUARD_MIN_LISTINGS and raw_dups / raw_total > MAX_DUP_FRAC:
        msg = (
            f"PUBLIC BUILD STOPPED (duplicate listings): {raw_dups:,} duplicate IDs in {raw_total:,} rows "
            f"(only {raw_unique:,} unique valid listings; limit {MAX_DUP_FRAC * 100:.0f}% duplicates). Keeping the last good site."
        )
        print(msg, file=sys.stderr)
        raise SystemExit(msg)

    data, rep = clean_acreage_data(data, report=report)
    before_n = rep.get("listings_before", 0)
    after_n = rep.get("listings_after", 0)
    if not quiet and (rep["scrubbed_fields"] or rep["omitted_fields"] or rep["dropped_listings"]):
        print(
            f"public_clean: scrubbed {len(rep['scrubbed_fields'])} field(s), "
            f"omitted {len(rep['omitted_fields'])} doubtful field(s), "
            f"dropped {len(rep['dropped_listings'])} doubtful listing(s)",
            file=sys.stderr,
        )
    check_drop_guard(
        before_n,
        after_n,
        label="public_clean",
        quiet=quiet,
        allow_big_drop=allow_big_drop,
        drop_release=drop_release,
        drop_log_path=drop_log_path,
        stage=stage,
        now=now,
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
                fails.extend(_scan_text_field(v, k, label, in_record=False))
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
                fails.extend(_scan_text_field(item, "item", f"{label}[{idx}]", in_record=False))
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
        if is_json_js and not body:
            fails.append(f"{label}: empty JSON/JS data file")
            return fails
        return _scan_raw_non_data_text(text, label)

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
    if not os.path.exists(target_path):
        return [f"{target_path}: file or directory not found"]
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
    args = sys.argv[1:]
    mode = None
    paths = []
    drop_release = None
    drop_log = None
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--check":
            mode = "check"
            i += 1
        elif a == "--clean":
            mode = "clean"
            i += 1
        elif a == "--drop-release" and i + 1 < len(args):
            drop_release = args[i + 1]
            i += 2
        elif a == "--drop-log" and i + 1 < len(args):
            drop_log = args[i + 1]
            i += 2
        elif not a.startswith("-"):
            paths.append(a)
            i += 1
        else:
            sys.exit(f"usage: python3 -I public_clean.py --check PATH | --clean IN OUT [--drop-release SPEC]")
    if mode == "clean":
        if len(paths) != 2:
            sys.exit("usage: python3 -I public_clean.py --clean IN OUT [--drop-release SPEC]")
        src, dst = paths
        try:
            raw = open(src, encoding="utf-8").read()
        except Exception as exc:
            sys.exit(f"PUBLIC BUILD STOPPED (could not read {src}): {exc}")
        cleaned = clean_acreage_data_js(raw, drop_release=drop_release, drop_log_path=drop_log)
        open(dst, "w", encoding="utf-8", newline="").write(cleaned)
        assert_public_clean(dst)
        print("PUBLIC CLEAN PASSED:", dst)
        return
    if not paths:
        sys.exit("usage: python3 -I public_clean.py --check PATH")
    for p in paths:
        assert_public_clean(p)
        print("PUBLIC CLEAN PASSED:", p)


if __name__ == "__main__":
    main()
