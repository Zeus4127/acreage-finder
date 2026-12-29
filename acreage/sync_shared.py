#!/usr/bin/env python3
"""Sync shared_assess.js into both site.html and acreage.html so risk & price logic can never drift.
   python3 -I sync_shared.py          update both HTML files from shared_assess.js
   python3 -I sync_shared.py --check  exit 1 if either HTML file differs from shared_assess.js"""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
START = "// <AF_SHARED_START>"
END = "// <AF_SHARED_END>"
TARGETS = ("site.html", "acreage.html")

def load_shared(here=HERE):
    return open(os.path.join(here, "shared_assess.js"), encoding="utf-8", newline="").read().replace("\r\n", "\n").strip()

def inject_shared(html, shared_src):
    i = html.find(START)
    j = html.find(END)
    if i < 0 or j < 0 or j < i:
        raise ValueError(f"missing {START} ... {END} markers")
    nl = "\r\n" if "\r\n" in html else "\n"
    body = shared_src.replace("\r\n", "\n").replace("\n", nl)
    return html[:i + len(START)] + nl + body + nl + html[j:]

def main():
    check_only = "--check" in sys.argv
    shared = load_shared()
    drifted = []
    for name in TARGETS:
        p = os.path.join(HERE, name)
        old = open(p, encoding="utf-8", newline="").read()
        new = inject_shared(old, shared)
        if old != new:
            if check_only:
                drifted.append(name)
            else:
                open(p, "w", encoding="utf-8", newline="").write(new)
                print("Synced shared_assess.js ->", name)
    if check_only:
        if drifted:
            sys.exit("SHARED DRIFT: out of sync with shared_assess.js: " + ", ".join(drifted))
        print("SHARED CHECK PASSED: site.html and acreage.html match shared_assess.js")

if __name__ == "__main__":
    main()
