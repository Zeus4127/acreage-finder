#!/bin/bash
# Build the page and only release it if every check passes. A failed build never replaces the last good one.
#   ./release.sh /path/acreage-finder.html     (the file to publish; the last good copy is kept next to it as *.good.html)
# Prints RELEASE PASSED (publish OUT) or RELEASE FAILED (publish nothing; the last good page stays live).
set -u
cd "$(dirname "$0")"
OUT="acreage-finder.html"
DROP_RELEASE=""
DROP_LOG=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    --drop-release)
      [ "$#" -ge 2 ] || { echo "RELEASE FAILED: --drop-release requires a file or OLD:NEW:YYYY-MM-DD"; exit 1; }
      DROP_RELEASE="$2"; shift 2;;
    --drop-log)
      [ "$#" -ge 2 ] || { echo "RELEASE FAILED: --drop-log requires a path"; exit 1; }
      DROP_LOG="$2"; shift 2;;
    *)
      OUT="$1"; shift;;
  esac
done
TRY="${OUT%.html}.try.html"; GOOD="${OUT%.html}.good.html"
BUILD_CMD=(python3 -I build_page.py "$TRY")
CHECK_CMD=(python3 -I checks/check_data.py)
ACCEPT_CMD=(python3 -I checks/check_data.py --accept)
if [ -n "$DROP_RELEASE" ]; then
  BUILD_CMD+=(--drop-release "$DROP_RELEASE")
  CHECK_CMD+=(--drop-release "$DROP_RELEASE")
  ACCEPT_CMD+=(--drop-release "$DROP_RELEASE")
fi
if [ -n "$DROP_LOG" ]; then
  BUILD_CMD+=(--drop-log "$DROP_LOG")
  CHECK_CMD+=(--drop-log "$DROP_LOG")
  ACCEPT_CMD+=(--drop-log "$DROP_LOG")
fi
python3 -I sync_shared.py --check || { echo "RELEASE FAILED: shared core out of sync"; exit 1; }
"${BUILD_CMD[@]}" || { echo "RELEASE FAILED: page build"; exit 1; }
python3 -I public_clean.py --check "$TRY" || { rm -f "$TRY"; echo "RELEASE FAILED: privacy/contact gate"; exit 1; }
if "${CHECK_CMD[@]}" && node checks/check_page.js "$TRY"; then
  "${ACCEPT_CMD[@]}" >/dev/null
  cp "$TRY" "$OUT"; cp "$TRY" "$GOOD"; rm -f "$TRY"
  echo "RELEASE PASSED: $OUT is ready to publish"
else
  rm -f "$TRY"; [ -f "$GOOD" ] && cp "$GOOD" "$OUT"
  echo "RELEASE FAILED: not publishing; $OUT is still the last good version"; exit 1
fi
