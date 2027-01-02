#!/usr/bin/env python3
"""Tests for the phone alerts (alerts.py), run the way the refresh runs it, on made-up blocks in a temporary folder.
   python3 -I checks/test_alerts.py [ACREAGE_DIR]
Nothing is sent: ACREAGE_NTFY_TOPIC is removed for every run. What would have been sent is read from what alerts.py prints."""
import datetime, json, os, shutil, subprocess, sys, tempfile

SRC = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOW = datetime.datetime.now(datetime.timezone.utc)
day = lambda n: (NOW - datetime.timedelta(days=n)).date().isoformat()
OK = {"at": day(3)}
fails, count = [], 0


def check(good, what):
    global count
    count += 1
    if not good: fails.append(what); print("  FAIL", what)


def block(i, **o):
    """A made-up block that is a Standout unless something is changed. A value of ... leaves that fact out."""
    n = int(i) % 1000
    r = {"id": str(i), "s": "NSW", "sub": "Checktown", "addr": f"{n} Example Road, Checktown NSW 2999", "pc": "2999", "a": 50, "pt": "$400,000", "p": 400000.0, "uo": False,
         "u": "https://farmbuy.com/example-" + str(i), "feats": ["creek"], "flags": [], "lat": -32 - n * .01, "lng": 148 + n * .01, "listed": day(10), "first": day(10), "town": ["Checktown", 9],
         "city": ["Example City", 60], "rain": 800, "fair": 520000.0, "v": "great", "gs": 70, "gx": {"bad": []}, "gok": 1, "gstar": 1, "chk": dict(OK)}
    r.update(o)
    return {k: v for k, v in r.items() if v is not ...}


# one block under offer, never alerted, so NSW is known to have all three maps
SEED = block(900999, gok=0, gstar=0, v="fair", uo=True, chk={**OK, "flood": "Flood area", "fire": "Bushfire prone", "veg": "Protected vegetation"})


class Place:
    """A copy of the alert files in a temporary folder."""
    def __init__(self, told=(), rules=None, feed=()):
        self.d = tempfile.mkdtemp(prefix="af-alerts-")
        for f in os.listdir(SRC):
            if f.endswith((".py", ".js")) and f != "acreage-data.js" and os.path.getsize(os.path.join(SRC, f)) < 5e6: shutil.copy(os.path.join(SRC, f), self.d)
        shutil.copy(os.path.join(SRC, "site.html"), self.d)
        if told is not None: self.write("alerted.json", json.dumps(list(told)))
        self.write("alert-rules.json", json.dumps(rules or {})); self.write("alerts-feed.json", json.dumps({"alerts": list(feed)}))
    def write(self, f, text): open(os.path.join(self.d, f), "w", encoding="utf-8").write(text)
    def read(self, f):
        try: return open(os.path.join(self.d, f), encoding="utf-8").read()
        except FileNotFoundError: return None
    def run(self, *rows, node=True):
        self.write("acreage-data.js", "window.ACREAGE_DATA=" + json.dumps({"scanned": NOW.isoformat(timespec="minutes"), "listings": [SEED, *rows]}) + ";\n")
        env = {k: v for k, v in os.environ.items() if k != "ACREAGE_NTFY_TOPIC"}
        if not node: env["PATH"] = self.d
        r = subprocess.run([sys.executable, "-X", "utf8", "-I", os.path.join(self.d, "alerts.py")], capture_output=True, encoding="utf-8", env=env, cwd=self.d)
        self.rc, self.out = r.returncode, r.stdout + r.stderr
        self.sent = [l.strip() for l in r.stdout.splitlines() if l.startswith("   ")]   # what a phone would have been sent
        try: self.feed = json.loads(self.read("alerts-feed.json"))["alerts"]
        except Exception: self.feed = []
        return self
    def stars(self): return [x for x in self.sent if "Standout" in x]
    def done(self): shutil.rmtree(self.d, ignore_errors=True)


def about(p, i): return [a for a in p.feed if str(a.get("block") or a["id"]) == str(i)]
def title(name): print(name)


title("1. No usable price: never a Standout, never a crash, never $0")
good, rest = block(900101), block(900199)
for name, o in [("asking null", {"p": None}), ("asking 0", {"p": 0}), ("asking left out", {"p": ...}), ("asking is words", {"p": "Contact agent"}), ("asking is digits as text", {"p": "400000"}),
                ("asking below zero", {"p": -5}), ("asking not a number", {"p": float("nan")}), ("asking true", {"p": True})]:
    for rules in ({}, {"s": "NSW"}, {"maxPrice": 900000, "minAcres": 10}):
        p = Place(rules=rules).run(good, block(900102, **o), rest); w = f"{name}, rules {rules}"
        check(p.rc == 0, f"{w}: alerts.py stopped: {p.out[-160:]}")
        check(len(p.stars()) == 2, f"{w}: the two good blocks should be sent as Standouts, got {p.sent}")
        check(about(p, 900102) and "Standout" not in about(p, 900102)[0]["title"] and "price on request" in about(p, 900102)[0]["text"], f"{w}: the feed should have it as a plain block, price on request: {about(p, 900102)}")
        check("$0" not in p.out and "$0" not in json.dumps(p.feed), f"{w}: says $0")
        if rules == {"s": "NSW"}: check(any("Matches your rules" in x and "price on request" in x for x in p.sent), f"{w}: the message should say price on request: {p.sent}")
        p.done()
for name, o in [("null", {"fair": None}), ("0", {"fair": 0}), ("left out", {"fair": ...}), ("text", {"fair": "520000"}), ("not a number", {"fair": float("nan")})]:
    p = Place(rules={"s": "NSW"}).run(good, block(900102, **o), rest)
    check(p.rc == 0 and len(p.stars()) == 2 and about(p, 900102) and "likely sale" not in about(p, 900102)[0]["text"], f"likely sale price {name}: {p.out[-200:]} {about(p, 900102)}"); p.done()

title("2. One bad listing doesn't stop the others")
for name, bad in [("no size", block(900102, a=None)), ("no state", block(900102, s=...)), ("no id", block(900102, id=...)), ("not a listing", None), ("price words are a number", block(900102, pt=5)),
                  ("town is words", block(900102, town="Checktown")), ("water list is a number", block(900102, feats=7)), ("map check is words", block(900102, chk="ok"))]:
    p = Place(rules={"s": "NSW", "maxTownKm": 40}).run(good, bad, rest)
    check(p.rc == 0 and len(p.stars()) == 2, f"{name}: the two good blocks should still be sent: rc {p.rc} {p.sent} {p.out[-200:]}"); p.done()
p = Place().run(good, block(900102, a=None)); p.run(good, block(900102))
check(len(p.stars()) == 1, f"a bad listing that is fixed later should be announced then: {p.sent}"); p.done()

title("3. Map checks that finish later")
for name, chk in [("no check yet", None), ("a map server timed out", {**OK, "failed": ["veg"]}), ("check marked as an error", {**OK, "err": "http 500"})]:
    for rules in ({}, {"s": "NSW"}):
        p = Place(rules=rules).run(block(900301, chk=chk)); w = f"{name}, rules {rules}"
        check(not p.stars() and len(about(p, 900301)) == 1, f"{w}: first run shouldn't say Standout: {p.sent}"); seen = {a["id"] for a in p.feed}
        p.run(block(900301)); a = about(p, 900301)
        check(len(p.stars()) == 1, f"{w}: the Standout alert should be sent once the maps pass: {p.sent}")
        check(len(a) == 1 and "Standout" in a[0]["title"] and a[0]["m"]["star"] == 1 and a[0]["def"] == 1, f"{w}: the feed should hold one alert, a Standout: {a}")
        check(a and a[0]["id"] not in seen, f"{w}: the phone skips ids it has seen, so this alert needs a new one")
        p.run(block(900301)); check(not p.sent, f"{w}: sent again on the next run: {p.sent}")
        p.run(block(900301, chk=chk)); check(not p.sent and not any("Standout" in x["title"] for x in p.feed), f"{w}: check fails again: nothing sent, label taken off: {p.sent}")
        p.run(block(900301)); check(not p.sent and len(about(p, 900301)) == 1 and "Standout" in about(p, 900301)[0]["title"], f"{w}: passes again: label back, nothing sent: {p.sent} {about(p, 900301)}")
        p.done()
p = Place().run(block(900302, p=None, pt="Contact agent")); p.run(block(900302)); check(len(p.stars()) == 1, f"a price that is added later: one Standout alert: {p.sent}"); p.done()

title("4. Blocks already announced before this change")
many = [block(900400 + i) for i in range(30)]; ids = [r["id"] for r in many]
p = Place(told=ids).run(*many); check(p.rc == 0 and not p.sent and not p.feed, f"30 old Standouts must not alert again: {p.sent}")
p.run(*many); check(not p.sent, f"nor on the run after: {p.sent}")
p.run(*many, block(900450)); check(len(p.sent) == 1, f"a new one still does: {p.sent}"); p.done()
was = {"id": "900401", "when": NOW.isoformat(), "title": "⭐ Standout: Checktown NSW", "text": "", "url": "https://farmbuy.com/x", "def": 1, "m": {"star": 1}}
p = Place(told=ids, feed=[was]).run(block(900401, chk=None)); p.run(block(900401)); check(not p.sent, f"announced as a Standout before, maps lost then back: {p.sent}"); p.done()
p = Place(told=["431811"]).run(block(431811, chk=None)); p.run(block(431811)); check(not p.sent, f"431811 was announced as a Standout on 15 Nov 2026 and has left the feed: {p.sent}"); p.done()
p = Place(told=ids).run(block(900402, chk=None)); p.run(block(900402)); check(len(p.stars()) == 1, f"an old block still waiting on its maps gets its Standout alert once: {p.sent}"); p.done()

title("5. Node missing, or the rules broken")
for name, break_it in [("no Node", None), ("no rules file", ("standout_rules.js", None)), ("rules file damaged", ("standout_rules.js", "const x=(;")), ("rules file stops", ("standout_rules.js", "throw new Error('x')")),
                       ("rules file prints rubbish", ("standout_rules.js", "console.log('hello')")), ("rules file prints half an answer", ("standout_rules.js", "console.log('{\"maps\":[]}')")),
                       ("no shared rules", ("shared_assess.js", None)), ("shared rules damaged", ("shared_assess.js", "window.AF_CORE=function(D){")), ("shared rules stop", ("shared_assess.js", "window.AF_CORE=function(D){throw new Error('x')}"))]:
    for rules in ({}, {"s": "NSW"}):
        p = Place(told=["900599"], rules=rules); old = [p.read("alerted.json"), p.read("alerts-feed.json")]; rows = [block(900501), block(900502, gstar=0), block(900599)]; w = f"{name}, rules {rules}"
        if break_it:
            keep = p.read(break_it[0])
            if break_it[1] is None: os.remove(os.path.join(p.d, break_it[0]))
            else: p.write(*break_it)
        p.run(*rows, node=bool(break_it))
        check(p.rc != 0, f"{w}: must exit with a failure code, got {p.rc}")
        check("STOPPED" in p.out and "nothing was marked as sent" in p.out and "Traceback" not in p.out, f"{w}: must say so plainly: {p.out[-200:]}")
        check([p.read("alerted.json"), p.read("alerts-feed.json")] == old, f"{w}: must not change the alert files")
        if break_it: p.write(break_it[0], keep or "")
        p.run(*rows); check(p.rc == 0 and len(p.stars()) == 1 and about(p, 900501) and about(p, 900502), f"{w}: the next good run should catch up: {p.sent}"); p.done()

title("6. One block advertised twice")
twin = dict(addr="55 Twin Gum Road, Checktown NSW 2888")
A, B = block(900601, bed=3, **twin), block(900602, bed=0, **twin)
for rules in ({}, {"s": "NSW"}):
    w = f"rules {rules}"
    for order in ((A, B), (B, A)):
        p = Place(rules=rules).run(*order); check(len(p.feed) == 1 and len(p.sent) == 1 and p.stars(), f"{w}: both ads at once: one alert: {p.sent} {len(p.feed)}"); p.run(*order); check(not p.sent and len(p.feed) == 1, f"{w}: and none next time: {p.sent}"); p.done()
    for x, y in ((A, B), (B, A)):
        p = Place(rules=rules).run(x); check(len(p.sent) == 1, f"{w}: first ad: {p.sent}")
        p.run(x, y); check(not p.sent and len(p.feed) == 1, f"{w}: the second ad turns up later: no second alert: {p.sent} {len(p.feed)}"); p.done()
        p = Place(rules=rules).run(x); p.run(y); check(not p.sent and len(p.feed) == 1 and "Standout" in p.feed[0]["title"], f"{w}: the first ad is gone when the second turns up: {p.sent} {[a['title'] for a in p.feed]}")
        p.run(x, y); check(not p.sent and len(p.feed) == 1, f"{w}: then the first comes back: {p.sent}"); p.done()
        p = Place(rules=rules).run(x, y); p.run(y); check(not p.sent and len(p.feed) == 1, f"{w}: the first ad is taken down: {p.sent}"); p.done()
    wait = [dict(x, chk=None) for x in (A, B)]
    p = Place(rules=rules).run(*wait); check(len(p.feed) == 1 and not p.stars(), f"{w}: waiting on maps: one plain alert: {len(p.feed)}")
    p.run(A, B); check(len(p.stars()) == 1 and len(p.sent) == 1 and len(p.feed) == 1, f"{w}: maps pass: one Standout alert: {p.sent} {len(p.feed)}"); p.run(B); check(not p.sent, f"{w}: then one ad goes: {p.sent}"); p.done()
    p = Place(rules=rules).run(wait[0]); p.run(B); check(len(p.stars()) == 1 and len(p.feed) == 1, f"{w}: first ad waiting and then gone, second ad passes: one Standout alert: {p.sent} {len(p.feed)}"); p.done()
p = Place(told=["900601"]).run(A, B); check(not p.sent and not p.feed, f"first ad announced before this change, second ad is new: {p.sent}"); p.done()
p = Place().run(A); low = dict(p=380000.0, pt="$380,000"); p.run(dict(A, **low)); p.run(dict(B, **low)); check(not p.sent, f"price cut, then the other ad replaces it: {p.sent}"); p.done()
p = Place().run(A, block(900603, addr="57 Twin Gum Road, Checktown NSW 2888")); check(len(p.stars()) == 2, f"the block next door is a different block: {p.sent}"); p.done()
p = Place().run(block(900604, addr="Twin Gum Road, Checktown NSW"), block(900605, addr="Twin Gum Road, Checktown NSW")); check(len(p.stars()) == 2, f"no street number: can't tell, so both, as on the page: {p.sent}"); p.done()

title("7. Sold or under offer")
for name, o in [("sold", {"sold": True}), ("under offer", {"uo": True}), ("price words say Sold", {"pt": "Sold"})]:
    for rules in ({}, {"s": "NSW"}):
        p = Place(rules=rules).run(block(900701, **o), block(900702, gstar=0, **o), good); check(p.rc == 0 and len(p.feed) == 1 and len(p.sent) == 1, f"{name}, rules {rules}: no alert for it: {p.sent} {len(p.feed)}"); p.done()

title("8. alerted.json or the feed missing or damaged")
for name, text in [("missing", None), ("empty", ""), ("cut short", '["900801", "9008'), ("not a list", "{}"), ("null", "null"), ("a list of nothing useful", "[null, {}]"), ("rubbish", "\x00\x00")]:
    p = Place(told=None); rows = [block(900801), block(900802), block(900803, chk=None)]
    if text is not None: p.write("alerted.json", text)
    p.run(*rows); check(p.rc == 0 and not p.sent and not p.feed, f"alerted.json {name}: remember today's blocks, send nothing: rc {p.rc} {p.sent} {len(p.feed)}")
    if text is not None: check("damaged" in p.out, f"alerted.json {name}: should say it is damaged: {p.out[-160:]}")
    p.run(*rows); check(not p.sent and not p.feed, f"alerted.json {name}: nothing on the next run either: {p.sent}")
    p.run(*rows, block(900804)); check(len(p.stars()) == 1 and len(p.feed) == 1, f"alerted.json {name}: a new block after that is announced: {p.sent}")
    p.run(block(900803)); check(len(p.stars()) == 1, f"alerted.json {name}: a block that was waiting on its maps still gets its Standout alert: {p.sent}"); p.done()
for name, text in [("missing", None), ("cut short", '{"alerts": [{'), ("a list", "[]"), ("no alerts in it", "{}"), ("one bad line", '{"alerts": [null, {"id": "1"}]}')]:
    p = Place()
    if text is None: os.remove(os.path.join(p.d, "alerts-feed.json"))
    else: p.write("alerts-feed.json", text)
    p.run(good); check(p.rc == 0 and len(p.stars()) == 1 and len(about(p, 900101)) == 1, f"alerts-feed.json {name}: {p.rc} {p.out[-160:]}"); p.done()

print()
if fails: sys.exit(f"ALERTS TEST FAILED: {len(fails)} of {count} checks")
print(f"ALERTS TEST PASSED: {count} checks, nothing sent")
