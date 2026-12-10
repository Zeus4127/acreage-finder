#!/usr/bin/env python3
"""Copy the Level 5 sources (vendor/leaflet + src/l5.css + src/l5.js) into acreage.html, between the L5 markers.
Safe to run again and again: it replaces what is between the markers. acreage.html stays one self-contained page."""
import os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
rd = lambda *p: open(os.path.join(HERE, *p), encoding="utf-8").read()
page = rd("acreage.html")
css = rd("vendor", "leaflet", "leaflet.css")
# the page draws its own pins and layer switch, so Leaflet's picture files are not needed
css = re.sub(r"url\(images/[^)]*\)", "none", css)
js = rd("vendor", "leaflet", "leaflet.js")
for name, text in (("leaflet.js", js), ("l5.js", rd("src", "l5.js"))):
    if "</script" in text.lower():
        sys.exit(f"build_l5: {name} contains </script, refusing to inline it")
blocks = {
    "L5CSS": "<style>/* Leaflet 1.9.4 (BSD-2-Clause, see vendor/leaflet/LICENSE) */\n" + css + "\n" + rd("src", "l5.css") + "</style>",
    "L5JS": "<script>" + js + "</script>\n<script>" + rd("src", "l5.js") + "</script>",
}
for key, body in blocks.items():
    a, b = f"<!--{key}-->", f"<!--/{key}-->"
    if page.count(a) != 1 or page.count(b) != 1:
        sys.exit(f"build_l5: marker {a} ... {b} must be in acreage.html exactly once")
    i, j = page.index(a) + len(a), page.index(b)
    page = page[:i] + "\n" + body + "\n" + page[j:]
open(os.path.join(HERE, "acreage.html"), "w", encoding="utf-8").write(page)
print("build_l5: acreage.html updated,", len(page), "bytes")
