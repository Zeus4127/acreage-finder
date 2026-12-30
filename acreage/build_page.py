#!/usr/bin/env python3
"""Build a single-file acreage-finder.html with the data inlined (for publishing as one page)."""
import os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from sync_shared import inject_shared, load_shared
from public_clean import assert_public_clean, clean_acreage_data_js
args = sys.argv[1:]
out = None
drop_release = None
drop_log = None
i = 0
while i < len(args):
    if args[i] == "--drop-release" and i + 1 < len(args):
        drop_release = args[i + 1]; i += 2
    elif args[i] == "--drop-log" and i + 1 < len(args):
        drop_log = args[i + 1]; i += 2
    elif not args[i].startswith("-") and out is None:
        out = args[i]; i += 1
    else:
        sys.exit(f"build_page: unknown option {args[i]!r}")
out = out or os.path.join(HERE, "acreage-finder.html")
s = inject_shared(open(os.path.join(HERE, "acreage.html"), encoding="utf-8", newline="").read(), load_shared(HERE))
for f in ("acreage-data.js", "history-data.js", "aus-map.js"):
    body = open(os.path.join(HERE, f), encoding="utf-8", newline="").read()
    if f == "acreage-data.js":
        # Blank personal alert_rules and strip agency/agent names in public single-file copies, matching build_site.py.
        body = clean_acreage_data_js(body, drop_release=drop_release, drop_log_path=drop_log, stage="public_clean_page")
    s = s.replace(f'<script src="{f}"></script>', "<script>" + body.replace("</", "<\\/") + "</script>")
open(out, "w", encoding="utf-8", newline="").write(s)
try:
    assert_public_clean(out)
except SystemExit:
    try: os.remove(out)
    except OSError: pass
    raise
print("Wrote", out, os.path.getsize(out), "bytes")
