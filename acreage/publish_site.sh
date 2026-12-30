#!/bin/bash
# Copy the checked site to the public website branch (gh-pages) of the acreage-finder repo and push it.
# Run only after release.sh printed RELEASE PASSED. GitHub Pages serves the branch at
#   https://zeus4127.github.io/acreage-finder/
# Never point this at bargain-finder: that repo serves the caravan Bargain Finder website.
# Optional one-time drop release (manual use only; daily/hourly runs never pass it):
#   ./publish_site.sh --drop-release OLD:NEW:YYYY-MM-DD   (or path to JSON file)
set -eu
cd "$(dirname "$0")"
DROP_RELEASE=""
DROP_LOG=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    --drop-release)
      [ "$#" -ge 2 ] || { echo "SITE: --drop-release requires a file or OLD:NEW:YYYY-MM-DD"; exit 2; }
      DROP_RELEASE="$2"; shift 2;;
    --drop-log)
      [ "$#" -ge 2 ] || { echo "SITE: --drop-log requires a path"; exit 2; }
      DROP_LOG="$2"; shift 2;;
    *)
      echo "SITE: unknown option $1"; exit 2;;
  esac
done
REPO="$(cd .. && pwd)"; WT="$REPO/../acreage-site-gh-pages"
ERR_FILE="$(pwd)/checks/last-publish-error.txt"
case "$(git -C "$REPO" remote get-url origin)" in *acreage-finder*) ;; *) echo "SITE: origin is not acreage-finder; refusing to publish"; exit 1;; esac
if [ ! -e "$WT/.git" ]; then
  git -C "$REPO" worktree prune
  if git -C "$REPO" ls-remote --exit-code --heads origin gh-pages >/dev/null 2>&1; then
    git -C "$REPO" fetch -q --depth 1 origin gh-pages:gh-pages && git -C "$REPO" worktree add -f "$WT" gh-pages
  else
    git -C "$REPO" worktree add -f --detach "$WT" && git -C "$WT" checkout -q --orphan gh-pages && { git -C "$WT" rm -rq --cached . 2>/dev/null || true; }
    find "$WT" -mindepth 1 -maxdepth 1 ! -name .git -exec rm -rf {} +
  fi
else
  # Another computer may have published since this copy was made. Start from the live site, or the push is refused.
  git -C "$WT" fetch -q origin gh-pages && git -C "$WT" reset -q --hard FETCH_HEAD || { echo "SITE: couldn't fetch the live site; the last good website stays up"; exit 1; }
fi
# The website is built from site.html (acreage.html is the phone app's page). A site that fails its check is never published.
NEW="$(mktemp -d)"; trap 'rm -rf "$NEW"' EXIT
BUILD_CMD=(python3 -I build_site.py "$NEW")
CHECK_DATA_CMD=(python3 -I checks/check_data.py "$NEW" --drop-stage publish_site)
if [ -f "$WT/acreage-data.js" ]; then
  CHECK_DATA_CMD+=(--baseline "$WT/acreage-data.js")
fi
if [ -n "$DROP_RELEASE" ]; then
  BUILD_CMD+=(--drop-release "$DROP_RELEASE")
  CHECK_DATA_CMD+=(--drop-release "$DROP_RELEASE")
fi
if [ -n "$DROP_LOG" ]; then
  BUILD_CMD+=(--drop-log "$DROP_LOG")
  CHECK_DATA_CMD+=(--drop-log "$DROP_LOG")
fi
if ! (python3 -I sync_shared.py --check && "${BUILD_CMD[@]}" && python3 -I public_clean.py --check "$NEW" && "${CHECK_DATA_CMD[@]}" && python3 -I checks/check_list.py "$NEW" && node checks/check_site.js "$NEW" && node checks/check_hazards.js "$NEW"); then
  printf 'time=%s\nstatus=SITE_CHECK_FAILED\nmessage=SITE: check failed; the last good website stays up\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$ERR_FILE"
  echo "SITE: check failed; the last good website stays up"
  exit 2
fi
rm -f "$ERR_FILE"
mkdir -p "$WT/media"; cp "$NEW"/*.html "$NEW"/*.js "$NEW"/*.json "$WT/"; cp "$NEW"/media/* "$WT/media/"
# Old Android APK stays off the public website.
rm -f "$WT/AcreageFinder.apk" "$WT/CLAUDE.md" "$WT/HANDOVER.md"
touch "$WT/.nojekyll"
cd "$WT"
git add -A
if git diff --cached --quiet; then echo "SITE: nothing new"; exit 0; fi
git commit -qm "Site update $(date -u +%Y-%m-%dT%H:%M)Z (release checks passed)"
for i in 1 2 3 4; do git push -q -u origin gh-pages && { echo "SITE PUBLISHED: https://zeus4127.github.io/acreage-finder/"; exit 0; }; sleep $((i*3)); done
echo "SITE: push failed"; exit 1
