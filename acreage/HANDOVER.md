# Acreage Finder: handover to a new session

Updated 9 Dec 2026. The project runs by itself; this is what a new session needs to take it over.

## Links (current)
- Public website: https://zeus4127.github.io/acreage-finder/
- Android app download: https://zeus4127.github.io/acreage-finder/AcreageFinder.apk (version 3.4, versionCode 24, package au.zac.acreagefinder)
- Private live page (claude.ai): https://claude.ai/artifact/8MPdWAJGMGGWvUNDMK8AF8 (share from its Share menu)
- Code and data: https://github.com/Zeus4127/acreage-finder (branch main, folder acreage/)
- Data the app reads: https://raw.githubusercontent.com/Zeus4127/acreage-finder/main/acreage/acreage-data.js

## State on 9 Dec 2026
- About 5,440 blocks of 10+ acres (Farmbuy and Farm Property), 1,465 picks tracked, 49 of them sold so far.
- Every run since late Nov has passed release checks. Market pulse is still "Learning" (25 days of data; daily signals start at about a month).
  NSW sale prices per acre are down 9% over 6 months.
- Daily runs now take 40-80 minutes. Wait with a background loop up to 2 hours (7200000 ms).
- Weekend runs record few or no new sales (normal). Weekdays record 20-30.

## Moving to a new session: do these in order
1. **Save the signing key first.** It lives only in the old session at /tmp/claude-0/keys/ (acreage.jks and acreage.pass), never in the repo.
   Without it, app updates can't be signed and phones would need the app removed and reinstalled. Keep a copy on the owner's own drive.
2. Start the new session with repo Zeus4127/acreage-finder. Read acreage/CLAUDE.md and this file.
3. Put the key back outside the repo (for example ~/keys/) and build with
   `cd acreage/android && ACREAGE_KEYSTORE=~/keys/acreage.jks ACREAGE_KSPASS="$(cat ~/keys/acreage.pass)" bash build.sh`
   Bump versionCode and versionName in AndroidManifest.xml for every build.
4. Re-point the two scheduled tasks. They fire into session_018H8UUA2PVZm6rSG4DDuejH and use that session's scratchpad path.
   In the new session, update (do NOT delete) the tasks: change the scratchpad path in both prompts and point them at the new session.
   Deleting a scheduled task also deletes the sessions it started.
   - Daily refresh, 3:40 am Brisbane: trig_0199juShroQL7VokXtFRJZrt
   - Midday + evening refresh, weekdays 12:07 and 5:07 pm: trig_014n5R1f6mVeJN2v7kYTqh6s
5. The private claude.ai page can be updated from the new session by passing its URL (read it first). The public website and app
   keep working without it: publish_site.sh pushes to gh-pages after every RELEASE PASSED.

## How a refresh runs
From acreage/: `setsid nohup ./run_daily.sh <scratchpad>/acreage-finder.html > daily.log 2>&1 < /dev/null &` (or run_hourly.sh > hourly.log).
Wait with one background until-loop. Only on "RELEASE PASSED": republish the page, then commit
("Daily refresh YYYY-MM-DD" / "Quick refresh YYYY-MM-DD midday|evening") and push to origin main.
Don't commit while a run is going (files are half-written).

## Known weak spots (optional fixes, ask the owner first)
- SA likely-sale estimates were often off (fixed 16 Dec: likely sale learns from real sales; SA capped at "good"). Garbled place names cleaned 16 Dec.
- Some "great" deals have likely-sale estimates far above asking (40-80%); always flag these as possible pricing mistakes.
- A monthly accuracy line (how close likely-sale was to real sales) could be added to the reports.
- Price accuracy can't go much higher without paid sales data; coverage is limited because Domain and realestate.com.au are off-limits.

## Still to do by the owner
- Phone alerts: set the ntfy topic on the phone only. Never store it in a file.

---

## Earlier notes (17 Nov 2026)
## Where things are
- Website: one page, `acreage/acreage.html`. It's built by `build_page.py` and released only through `./release.sh <out.html>`, which runs
  `checks/check_data.py` and `checks/check_page.js` (phone and desktop).
- Live page: claude.ai artifact https://claude.ai/artifact/8MPdWAJGMGGWvUNDMK8AF8. It's private: share it from its Share menu.
- Android app: `acreage/android/`, now version 3.4 (versionCode 24). Bump both for every build.
- Daily data: `run_daily.sh` (full scan, about 40 min) and `run_hourly.sh` (quick refresh). Both end with release.sh.
- Methods and test results: `acreage/README.md`.

## Done
- About 5,460 blocks of 10+ acres from Farmbuy and Farm Property, scanned daily, with price cuts and sales tracked.
- Growth score, tested on 25 years of sales; likely sale price, tested on newest sales (within 20% about 4 in 10).
- Drive times, water, rain, slope, flood/fire, zoning, planning and growth paths, population forecasts.
- Search, map, compare, saved blocks, my rules, alerts feed, Market pulse, Insights, Check any listing.
- Design: Home rebuilt in the owner's Mega Electrics site structure (navy and gold land theme). It goes simple at the top, charts in the
  middle ("Look closer"), and workings at the bottom ("How it works"). It has charts on Home, the block page, Search, Saved and Insights.
- 17 Nov price test: 60 variants were tried and none beat the current method on the newest sales, so it was kept (see README).

## State on 17 Nov 2026 (after the Fable pass)
- Website version 54 and app 3.0 (versionCode 20). Every screen now has the same business structure: a dark page header with key
  numbers, then content. Search has a filter sidebar on desktop. The block page has a sticky side card (asking, likely sale, offer,
  walk-away, buttons) on desktop.
- Fixed: Home said "5,008 new in 3 days" (it counted the day tracking began; now 44). The data check panel now says "Asking price shown 70%"
  and "Likely sale price 99%" (it used to label the 70% as "Priced"). The growth rank no longer says "higher than 100%".
- `run_daily.sh` and `run_hourly.sh` call `publish_site.sh` after RELEASE PASSED. It does nothing until `acreage/site-repo.txt` exists.

## DANGER: never publish into bargain-finder
`bargain-finder` main serves the caravan **Bargain Finder** website with GitHub Pages. Acreage Finder has its own repo now; keep it that way.

## Home of the project (from 17 Nov 2026)
- Repo: **Zeus4127/acreage-finder**, branch **main**, folder `acreage/`. Work in `/home/user/acreage-finder`. Pushes work there.
- The old copy on `bargain-finder` branch `ccr-37547555-829az5` is frozen (pushes to it are refused). Don't use it.
- The app (3.2 and later) reads fresh data from `raw.githubusercontent.com/Zeus4127/acreage-finder/main/acreage/acreage-data.js`,
  so every pushed refresh reaches installed apps.
- Public website: `publish_site.sh` pushes the checked page to the `gh-pages` branch of acreage-finder after each RELEASE PASSED.
  Owner turns it on once: repo Settings → Pages → Deploy from a branch → gh-pages, / (root). Address: https://zeus4127.github.io/acreage-finder/

## Still to do (all need the owner)
1. Turn on GitHub Pages as above.
2. Install app 3.2 (older apps look at the old repo and won't get fresh data).
3. Phone alerts: set the ntfy topic on the phone only. Never store it in a file.
4. Can't reach 85/100 within the rules: price accuracy (needs paid sales data) and coverage (Domain and realestate.com.au are off-limits).

## Scheduled tasks (already running)
- "Acreage Finder daily refresh", 3:40 am Brisbane, and "midday + evening refresh (weekdays)", 12:07 and 5:07 pm. Both fire into
  session_018H8UUA2PVZm6rSG4DDuejH, which holds the signing key (outside the repo) and the scratchpad page. If that session is ever lost,
  re-create them for a new session, change the scratchpad path in their prompts, and note that a new signing key means reinstalling the app.

## Standing rules from the owner
Free tools only. Never scrape Facebook, Gumtree, Domain or realestate.com.au; never get around bot checks. No keys, passwords or ntfy topics
in any file. Light theme, no purple or pink. Plain, simple words. Don't waste usage.

## App download
The website links to https://zeus4127.github.io/acreage-finder/AcreageFinder.apk. publish_site.sh copies android/out/AcreageFinder.apk there each run, so after building a new version, the next refresh (or ./publish_site.sh) puts it on the site. Inside the app the download links are hidden.
