#!/usr/bin/env python3
"""Mocked unit tests for scan_catches.py (zero live network requests).
Proves:
  - Only a complete, properly formed ArcGIS answer counts as 'none found' (with v=2 and today's 'at' date).
  - Empty {}, missing features, features:null, exceededTransferLimit, error text, maintenance JSON,
    HTTP errors, truncated Content-Length, truncated JSON, timeouts, and 2nd/3rd query part failures
    all return None ('not checked').
  - Old bad saved answers in catch-cache.json (v:1, missing/broken/future/expired 'at', failed/err/error/stale,
    None/False layer values, corrupt JSON) are dropped and never reused.
"""
import datetime, io, json, os, sys, tempfile, urllib.error

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import scan_catches as sc

TODAY = datetime.date(2026, 12, 30)


class FakeResp:
    def __init__(self, body, status=200, content_length=None):
        self._body = body if isinstance(body, bytes) else body.encode("utf-8")
        self.status = status
        self.headers = {} if content_length is None else {"Content-Length": str(content_length)}

    def read(self):
        return self._body

    def getcode(self):
        return self.status


def run_mocked_check(row, responses):
    """Run sc.check(row) with a sequence of mocked responses (bytes/str/FakeResp/Exception)."""
    it = iter(responses)
    orig_open = sc.urllib.request.urlopen
    orig_sleep = sc.time.sleep

    def fake_open(url, timeout=60):
        item = next(it)
        if isinstance(item, Exception):
            raise item
        if isinstance(item, FakeResp):
            return item
        return FakeResp(item)

    sc.urllib.request.urlopen = fake_open
    sc.time.sleep = lambda _s: None
    try:
        return sc.check(row, now=TODAY)
    finally:
        sc.urllib.request.urlopen = orig_open
        sc.time.sleep = orig_sleep


def main():
    fails = []
    n = 0

    def ok(cond, msg):
        nonlocal n
        n += 1
        if not cond:
            fails.append(msg)

    nsw = {"id": "100", "s": "NSW", "lat": -33.5, "lng": 150.1}
    vic = {"id": "101", "s": "VIC", "lat": -37.2, "lng": 144.5}
    qld = {"id": "102", "s": "QLD", "lat": -27.5, "lng": 151.9}
    tas = {"id": "103", "s": "TAS", "lat": -42.1, "lng": 147.2}
    wa = {"id": "104", "s": "WA", "lat": -31.9, "lng": 116.1}
    clear_json = '{"features": []}'

    # 1. Valid complete answers succeed with v=2 and 'at'
    r = run_mocked_check(nsw, [clear_json, clear_json, clear_json])
    ok(r == {"v": 2, "at": "2026-12-30"}, f"valid clear NSW got {r!r}")

    r = run_mocked_check(nsw, [
        '{"features":[{"attributes":{"d_Category":"Category 1"}}]}',
        '{"features":[{"attributes":{"LAY_CLASS":"Flood planning area"}}]}',
        '{"features":[{"attributes":{"OBJECTID":1}}]}',
    ])
    ok(r == {"fire": "Category 1", "flood": "Flood planning area", "veg": "Biodiversity values map", "v": 2, "at": "2026-12-30"}, f"valid NSW hazards got {r!r}")

    r = run_mocked_check(tas, [
        clear_json,
        '{"features":[{"attributes":{"FIRE_TYPE":"Bushfire","IGN_SEASON":20252026.0}}]}',
    ])
    ok(r == {"burnt": "Bushfire in 2025–2026", "v": 2, "at": "2026-12-30"}, f"TAS float season got {r!r}")

    r = run_mocked_check(vic, ['{"features":[{"attributes":{"ZONE_CODE":"BMO1"}},{"attributes":{"ZONE_CODE":"LSIO"}}]}'])
    ok(r and r.get("fire") and r.get("flood") and r.get("v") == 2 and r.get("at") == "2026-12-30", f"VIC overlays got {r!r}")

    # 2. Every bad / incomplete / error / truncated / exceededTransferLimit payload MUST return None
    bad_single_payloads = [
        ("empty object {}", "{}"),
        ("missing features key", '{"displayFieldName":"NAME"}'),
        ("maintenance JSON without error/features", '{"status":"maintenance","message":"Back soon"}'),
        ("non-ok status with features", '{"status":"error","features":[]}'),
        ("features is null", '{"features":null}'),
        ("features is dict", '{"features":{}}'),
        ("exceededTransferLimit true", '{"exceededTransferLimit":true,"features":[]}'),
        ("exceededTransferLimit string true", '{"exceededTransferLimit":"true","features":[]}'),
        ("ArcGIS error dict", '{"error":{"code":500,"message":"Service unavailable"}}'),
        ("errorMessage field", '{"errorMessage":"timeout","features":[]}'),
        ("empty body", ""),
        ("HTML 502 error page", "<html><body>502 Bad Gateway</body></html>"),
        ("truncated JSON", '{"features":[{"attributes":{"ZONE_CODE":'),
        ("non-dict JSON array", "[]"),
        ("non-dict JSON null", "null"),
        ("feature missing attributes", '{"features":[{"id":1}]}'),
        ("feature attributes null", '{"features":[{"attributes":null}]}'),
        ("HTTP 500 status", FakeResp(clear_json, status=500)),
        ("HTTP 503 status", FakeResp(clear_json, status=503)),
        ("truncated Content-Length", FakeResp(clear_json, status=200, content_length=len(clear_json) + 50)),
        ("timeout exception", TimeoutError("timed out")),
        ("URLError", urllib.error.URLError("dns fail")),
        ("ConnectionResetError", ConnectionResetError("reset")),
    ]
    for label, payload in bad_single_payloads:
        res = run_mocked_check(wa, [payload, payload, payload])
        ok(res is None, f"WA bad payload ({label}) returned {res!r} instead of None")

    # 3. Part answers: 1st query ok, 2nd or 3rd fails -> None (never cached as clear!)
    ok(run_mocked_check(nsw, [clear_json, "{}", "{}", "{}"]) is None, "NSW query 2 empty {} should return None")
    ok(run_mocked_check(nsw, [clear_json, clear_json, '{"exceededTransferLimit":true,"features":[]}', '{"exceededTransferLimit":true,"features":[]}', '{"exceededTransferLimit":true,"features":[]}']) is None, "NSW query 3 exceededTransferLimit should return None")
    ok(run_mocked_check(qld, [clear_json, TimeoutError("t"), TimeoutError("t"), TimeoutError("t")]) is None, "QLD query 2 timeout should return None")
    ok(run_mocked_check(qld, [clear_json, clear_json, '{"error":"down"}', '{"error":"down"}', '{"error":"down"}']) is None, "QLD query 3 error should return None")
    ok(run_mocked_check(tas, [clear_json, ConnectionResetError(), ConnectionResetError(), ConnectionResetError()]) is None, "TAS query 2 reset should return None")

    # 4. Unsupported state or approx or missing coords -> None
    ok(sc.check({"id": "200", "s": "SA", "lat": -34.9, "lng": 138.6}, now=TODAY) is None, "SA unsupported state should return None")
    ok(sc.check({"id": "201", "s": "NSW", "lat": -33.5, "lng": 150.1, "approx": True}, now=TODAY) is None, "approx block should return None")
    ok(sc.check({"id": "202", "s": "NSW", "lat": None, "lng": 150.1}, now=TODAY) is None, "missing lat should return None")

    # 5. Old bad saved answers in catch-cache.json MUST NOT be reused
    with tempfile.TemporaryDirectory() as td:
        cpath = os.path.join(td, "catch-cache.json")
        mixed = {
            "good_fresh": {"v": 2, "at": "2026-12-20"},
            "good_hazard": {"flood": "Flood overlay", "v": 2, "at": "2026-07-10"},
            "old_v1_clear": {"v": 1},
            "old_v1_with_date": {"v": 1, "at": "2026-12-20"},
            "missing_at": {"v": 2},
            "broken_at": {"v": 2, "at": "2026-02-30"},
            "future_at": {"v": 2, "at": "2027-01-15"},
            "expired_181d": {"v": 2, "at": "2026-07-01"},  # 182 days before 2026-12-30
            "failed_flag": {"v": 2, "at": "2026-12-20", "failed": True},
            "err_key": {"v": 2, "at": "2026-12-20", "err": "timeout"},
            "error_key": {"v": 2, "at": "2026-12-20", "error": "500"},
            "stale_key": {"v": 2, "at": "2026-12-20", "stale": True},
            "status_failed": {"v": 2, "at": "2026-12-20", "status": "failed"},
            "null_layer": {"v": 2, "at": "2026-12-20", "flood": None},
            "false_layer": {"v": 2, "at": "2026-12-20", "veg": False},
            "non_dict": "bad",
        }
        with open(cpath, "w", encoding="utf-8") as f:
            json.dump(mixed, f)
        loaded = sc.load_cache(cpath, now=TODAY)
        ok(set(loaded.keys()) == {"good_fresh", "good_hazard"}, f"load_cache kept wrong keys: {sorted(loaded.keys())}")

        # Corrupt JSON cache file returns {} safely
        with open(cpath, "w", encoding="utf-8") as f:
            f.write("{corrupt json")
        ok(sc.load_cache(cpath, now=TODAY) == {}, "corrupt cache file should return {}")

    if fails:
        print(f"SCAN CATCHES TEST FAILED ({len(fails)}):\n - " + "\n - ".join(fails))
        sys.exit(1)
    print(f"SCAN CATCHES TEST PASSED: {n} checks passed")


if __name__ == "__main__":
    main()
