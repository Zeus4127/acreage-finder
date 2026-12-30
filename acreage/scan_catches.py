#!/usr/bin/env python3
"""Catch checks from free government maps, for blocks with a real map point.

NSW: bushfire prone land, flood planning area, biodiversity values (clearing limits).
VIC: planning overlays (bushfire, flood, vegetation, environment, landscape, erosion, salinity).
QLD: regulated vegetation category, strategic cropping land, floodplain assessment area.
WA:  bushfire prone area.
TAS: threatened native vegetation, bushfires in the last 10 seasons.
Saves catch-cache.json as it goes; scan_acreage.py adds the results to each block.
"""
import datetime, json, math, os, sys, time, urllib.parse, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "catch-cache.json")
CACHE_VERSION = 2
CACHE_MAX_DAYS = 180
SUPPORTED_STATES = ("NSW", "VIC", "QLD", "TAS", "WA")
BAD_STATUS_WORDS = ("error", "fail", "failed", "maintenance", "unavailable", "denied", "limit", "timeout")
LAYER_KEYS = ("flood", "fire", "veg", "burnt", "scl", "ov")
NSW = "https://mapprod3.environment.nsw.gov.au/arcgis/rest/services/ePlanning/"
QLD = "https://spatial-gis.information.qld.gov.au/arcgis/rest/services/Boundaries/AdminBoundariesFramework/MapServer/"
VIC = "https://plan-gis.mapshare.vic.gov.au/arcgis/rest/services/Planning/Vicplan_PlanningSchemeOverlays/MapServer/0"
TAS = "https://services.thelist.tas.gov.au/arcgis/rest/services/Public/"
WA = "https://public-services.slip.wa.gov.au/public/rest/services/SLIP_Public_Services/Bush_Fire_Prone_Areas/MapServer/23"

def _parse_arcgis_payload(raw_bytes, expected_len=None):
    """Validate a raw ArcGIS REST /query JSON response strictly.
    Only a complete, properly formed response with a features list may return attributes;
    empty objects, missing features, exceededTransferLimit, errors, and part answers raise."""
    if not raw_bytes:
        raise RuntimeError("empty response body")
    if expected_len is not None and len(raw_bytes) != expected_len:
        raise RuntimeError(f"truncated body ({len(raw_bytes)} of {expected_len} bytes)")
    j = json.loads(raw_bytes.decode("utf-8"))
    if not isinstance(j, dict) or not j:
        raise RuntimeError("unexpected non-object or empty JSON")
    if "error" in j or "errorMessage" in j or "errors" in j:
        raise RuntimeError(j.get("error") or j.get("errorMessage") or j.get("errors") or "error payload")
    st = j.get("status")
    if st is not None and str(st).strip().lower() not in ("ok", "success"):
        raise RuntimeError(f"non-ok status: {st!r}")
    etl = j.get("exceededTransferLimit")
    if etl is True or (isinstance(etl, str) and etl.strip().lower() == "true"):
        raise RuntimeError("exceededTransferLimit")
    if "features" not in j or not isinstance(j["features"], list):
        raise RuntimeError("missing or non-list features")
    out = []
    for f in j["features"]:
        if not isinstance(f, dict) or not isinstance(f.get("attributes"), dict):
            raise RuntimeError("malformed feature entry")
        out.append(f["attributes"])
    return out

def hits(url, lat, lng, fields="*"):
    q = urllib.parse.urlencode({"geometry": "%s,%s" % (lng, lat), "geometryType": "esriGeometryPoint", "inSR": 4326,
                                "spatialRel": "esriSpatialRelIntersects", "outFields": fields, "returnGeometry": "false", "f": "json"})
    for i in range(3):
        try:
            resp = urllib.request.urlopen(url + "/query?" + q, timeout=60)
            status = getattr(resp, "status", None)
            if status is None and hasattr(resp, "getcode"):
                status = resp.getcode()
            if status is not None and status != 200:
                raise RuntimeError(f"HTTP {status}")
            expected_len = None
            headers = getattr(resp, "headers", None)
            if headers is not None:
                cl = headers.get("Content-Length")
                if cl is not None and str(cl).strip().isdigit():
                    expected_len = int(str(cl).strip())
            raw = resp.read()
            if isinstance(raw, str):
                raw = raw.encode("utf-8")
            return _parse_arcgis_payload(raw, expected_len=expected_len)
        except Exception as e:
            if i == 2: print("  failed", url.split("/")[-3:], e, flush=True); return None
            time.sleep(3 * (i + 1))

def _fmt_season(val):
    if not val: return "the last 10 seasons"
    s = str(val).strip()
    if s.endswith(".0"): s = s[:-2]
    if len(s) == 8 and s.isdigit(): return s[:4] + "–" + s[4:]
    return s

def _today_utc(now=None):
    if now is None:
        return datetime.datetime.now(datetime.timezone.utc).date()
    if isinstance(now, datetime.datetime):
        return now.date()
    return now

def is_valid_cached(entry, now=None):
    """Return True only for a complete, fresh v2 cache entry with a valid non-future check date."""
    if not isinstance(entry, dict):
        return False
    if entry.get("v") != CACHE_VERSION:
        return False
    if any(k in entry for k in ("failed", "err", "error", "stale")) or str(entry.get("status") or "").lower() in BAD_STATUS_WORDS:
        return False
    if any(isinstance(k, str) and k.endswith("_err") and entry[k] for k in entry):
        return False
    for k in LAYER_KEYS:
        if k in entry and (entry[k] is None or entry[k] is False):
            return False
    at = entry.get("at")
    if not isinstance(at, str) or len(at) != 10:
        return False
    try:
        dt = datetime.date.fromisoformat(at)
    except ValueError:
        return False
    today = _today_utc(now)
    if dt > today:
        return False
    if (today - dt).days > CACHE_MAX_DAYS:
        return False
    return True

def load_cache(path=CACHE, now=None):
    """Load catch-cache.json and drop any old, malformed, pre-v2, undated, future, or expired entries
    so bad saved answers can never be reused as 'none found'."""
    if not os.path.exists(path):
        return {}
    try:
        raw = json.load(open(path, encoding="utf-8"))
    except Exception:
        return {}
    if not isinstance(raw, dict):
        return {}
    return {str(k): v for k, v in raw.items() if is_valid_cached(v, now=now)}

def save_cache(c, path=CACHE):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(c, f)
    os.replace(tmp, path)

def check(r, now=None):
    s = r.get("s")
    lat, lng = r.get("lat"), r.get("lng")
    if s not in SUPPORTED_STATES or r.get("approx"):
        return None
    if not isinstance(lat, (int, float)) or not isinstance(lng, (int, float)) or isinstance(lat, bool) or isinstance(lng, bool):
        return None
    if not (math.isfinite(lat) and math.isfinite(lng)):
        return None
    c = {}
    if s == "NSW":
        f = hits(NSW + "Planning_Portal_Hazard/MapServer/229", lat, lng, "d_Category")
        if f is None: return None
        if f: c["fire"] = f[0].get("d_Category") or "yes"
        f = hits(NSW + "Planning_Portal_Hazard/MapServer/230", lat, lng, "LAY_CLASS")
        if f is None: return None
        if f: c["flood"] = f[0].get("LAY_CLASS") or "yes"
        f = hits(NSW + "BiodiversityValuesMap/MapServer/1", lat, lng, "OBJECTID")
        if f is None: return None
        if f: c["veg"] = "Biodiversity values map"
    elif s == "VIC":
        f = hits(VIC, lat, lng, "ZONE_CODE")
        if f is None: return None
        c["ov"] = sorted({a.get("ZONE_CODE") for a in f if a.get("ZONE_CODE")})
        codes = " ".join(c["ov"])
        if "BMO" in codes: c["fire"] = "Bushfire Management Overlay"
        if any(k in codes for k in ("LSIO", "FO", "RFO", "SBO")): c["flood"] = "Flood overlay"
        if "VPO" in codes: c["veg"] = "Vegetation Protection Overlay"
    elif s == "QLD":
        f = hits(QLD + "102", lat, lng, "rvm_cat")
        if f is None: return None
        cats = {a.get("rvm_cat") for a in f}
        if "B" in cats: c["veg"] = "Category B: remnant vegetation, clearing mostly not allowed"
        elif "C" in cats: c["veg"] = "Category C: high-value regrowth, clearing limited"
        elif "R" in cats: c["veg"] = "Category R: reef regrowth near watercourses, clearing limited"
        f = hits(QLD + "106", lat, lng, "zone")
        if f is None: return None
        if f: c["scl"] = f[0].get("zone") or "yes"
        f = hits(QLD + "15", lat, lng, "objectid")
        if f is None: return None
        if f: c["flood"] = "Floodplain assessment area"
    elif s == "TAS":
        f = hits(TAS + "NaturalEnvironmentV2/MapServer/12", lat, lng, "SCHED_NAME")
        if f is None: return None
        if f: c["veg"] = "Threatened vegetation: " + (f[0].get("SCHED_NAME") or "listed community")
        f = hits(TAS + "EmergencyManagementPublic/MapServer/14", lat, lng, "FIRE_TYPE,IGN_SEASON")
        if f is None: return None
        b = [a for a in f if "bush" in (a.get("FIRE_TYPE") or "").lower()]
        if b: c["burnt"] = "Bushfire in " + _fmt_season(b[0].get("IGN_SEASON"))
    elif s == "WA":
        f = hits(WA, lat, lng, "designation")
        if f is None: return None
        if f: c["fire"] = "Bushfire prone area"
    c["v"] = CACHE_VERSION
    c["at"] = _today_utc(now).isoformat()
    return c

def main():
    c = load_cache(CACHE)
    d = json.loads(open(os.path.join(HERE, "acreage-data.js"), encoding="utf-8").read().split("=", 1)[1].strip().rstrip(";"))
    todo = [r for r in d["listings"] if r.get("s") in SUPPORTED_STATES and r.get("lat") and not r.get("approx") and str(r["id"]) not in c]
    print("catch checks to do:", len(todo), flush=True)
    # four at a time: each government map server sees about one request a second or less
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(4) as ex:
        for i, (r, got) in enumerate(zip(todo, ex.map(check, todo)), 1):
            if got: c[str(r["id"])] = got
            if i % 50 == 0:
                save_cache(c, CACHE); print("  %d/%d" % (i, len(todo)), flush=True)
    save_cache(c, CACHE)
    print("Wrote catch-cache.json:", len(c), flush=True)

if __name__ == "__main__":
    main()
