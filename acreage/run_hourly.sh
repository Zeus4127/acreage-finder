#!/usr/bin/env bash
# Quick hourly refresh (6 am to 9 pm): new listings and price changes from Farmbuy,
# details and checks for new blocks only, re-price, rebuild the page. The heavy jobs stay in run_daily.sh.
set -e
cd "$(dirname "$0")"
python3 -I -u build_listed.py || echo "Listed dates step failed; carrying on"
python3 -I -u scan_acreage.py
python3 -I -u scan_catches.py && python3 -I -u scan_acreage.py --rescore || echo "Catch checks failed; carrying on"
python3 -I -u growth.py || echo "Growth score step failed; carrying on"
python3 -I -u pulse.py || echo "Market pulse step failed; carrying on"
python3 -I -u alerts.py || echo "Alerts step failed; carrying on"
./release.sh "${1:-acreage-finder.html}"   # builds, checks data and page; only a passing build replaces the page
pub_rc=0; ./publish_site.sh || pub_rc=$?
if [ "$pub_rc" -eq 2 ]; then
  echo "SITE: publish stopped by safety check; the last good website stays up" >&2
  exit 1
elif [ "$pub_rc" -ne 0 ]; then
  echo "SITE: not published (GitHub access needed); the checked page is still ready"
fi
