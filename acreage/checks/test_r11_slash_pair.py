#!/usr/bin/env python3
"""Two first names after a slash must never be published (listing 379807, 31 Dec 2026)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import public_clean as pc

LEAKS = {
    "DA Approved Subdivision / Emma & David XYZ": "DA Approved Subdivision / agent",
    "DA Approved Subdivision / Emma & David": "DA Approved Subdivision / agent",
    "Offers | Sarah and Michael": "Offers | agent",
}
KEEP = ["DA Approved Subdivision / agent", "Cropping / Grazing", "Lifestyle / Horses & Cattle", "Rural / Sheep & Cattle NSW",
        "Offers / House & Sheds", "Auction / Creek & Dam", "Grazing / Bush & Timber", "Offers / Shops & Offices NSW",
        "L2 - O/O $375,000 & L3 - O/O $1,200,000 Considered", "Contact Agent", "$620,000"]
for t, want in LEAKS.items():
    got = pc.scrub_text(t)
    if got != want: sys.exit(f"R11 FAILED: {t!r} -> {got!r}")
    if not pc._scan_text_field(t, "pt", "x", in_record=True): sys.exit(f"R11 FAILED: gate missed {t!r}")
    if pc._scan_text_field(got, "pt", "x", in_record=True): sys.exit(f"R11 FAILED: cleaned text still refused {got!r}")
for t in KEEP:
    if pc.scrub_text(t) != t: sys.exit(f"R11 FAILED: changed ordinary wording {t!r} -> {pc.scrub_text(t)!r}")
    if pc._scan_text_field(t, "pt", "x", in_record=True): sys.exit(f"R11 FAILED: refused ordinary wording {t!r}")
print("R11 slash-pair proof passed:", len(LEAKS) + len(KEEP))
