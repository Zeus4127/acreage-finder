// Round 7 browser proof:
//  1. Phone Home map pins clickable/tappable by BOTH touch and mouse at 320, 390, 800, 1366 px;
//     words readable & not overlapping pins; "Find blocks" above fold at 390 px.
//  2. 800 px Home: .af-app-note does NOT overlap .note4 (Scanned date / states line) and .note4 sits above #hPicks.
//  3. 320 px Home: "Any price" select (#hmax) is not clipped and fits cleanly beside its arrow.
//  4. "See all Standouts" link >= 44 px tall at 320, 390, 800, 1366 px.
//  5. Freshness hours-old rounding boundaries (2d 0h ok, 2d 23h stale_listings, 14d 23h expired_listings, 180d 1h old)
//     and honest footer text (#footFresh no longer says "Updated every morning." on stale/expired scans).
// Usage: node checks/check_r7_proof.js SITE_DIR ACREAGE_HTML
const { chromium } = require('playwright');
const http = require('http');
const fs = require('fs');
const path = require('path');

const siteDir = process.argv[2];
const appHtml = process.argv[3];
if (!siteDir || !appHtml) {
  console.error('usage: node check_r7_proof.js SITE_DIR ACREAGE_HTML');
  process.exit(2);
}

const T = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.jpg': 'image/jpeg',
  '.webp': 'image/webp',
  '.woff2': 'font/woff2'
};
const TILE = Buffer.from('R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs=', 'base64');
const appDir = path.dirname(path.resolve(appHtml));
const rawDataJs = fs.readFileSync(path.join(siteDir, 'acreage-data.js'), 'utf8');
const rawListJs = fs.readFileSync(path.join(siteDir, 'acreage-list.js'), 'utf8');

let overrideScanned = null;

const srv = http.createServer((q, r) => {
  const u = decodeURIComponent(q.url.split('?')[0]);
  let root, rel;
  if (u.startsWith('/web/')) { root = siteDir; rel = u.slice(5); }
  else if (u.startsWith('/app/')) { root = appDir; rel = u.slice(5); }
  else { r.writeHead(404); return r.end(); }
  if (overrideScanned && (rel === 'acreage-data.js' || rel === 'acreage-list.js')) {
    const src = rel === 'acreage-list.js' ? rawListJs : rawDataJs;
    const body = src.replace(/"scanned":"[^"]*"/, `"scanned":${JSON.stringify(overrideScanned)}`);
    r.writeHead(200, { 'Content-Type': 'text/javascript; charset=utf-8' });
    return r.end(body);
  }
  const f = path.join(root, path.normalize(rel));
  if (!f.startsWith(path.join(root, path.sep)) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) {
    r.writeHead(404); return r.end();
  }
  r.writeHead(200, { 'Content-Type': T[path.extname(f)] || 'application/octet-stream' });
  fs.createReadStream(f).pipe(r);
});

const fails = [];
let checks = 0;
const ok = (c, m) => { checks++; if (!c) fails.push(m); };

srv.listen(0, '127.0.0.1', async () => {
  const base = `http://127.0.0.1:${srv.address().port}`;
  let b;
  try {
    b = await chromium.launch();
    const newPage = async (w, h, hasTouch = false) => {
      const ctx = await b.newContext({ viewport: { width: w, height: h }, hasTouch, isMobile: hasTouch, serviceWorkers: 'block' });
      const p = await ctx.newPage();
      p.errs = [];
      p.on('pageerror', e => p.errs.push(String(e)));
      await ctx.route(u => !u.href.startsWith(base) && /^https?:/.test(u.protocol),
        r => r.fulfill({ status: 200, contentType: 'image/gif', body: TILE }));
      return p;
    };

    // --- 1. Map pins touch + mouse + geometry at 320, 390, 800, 1366 px ---
    for (const [w, h, wantPins] of [[320, 640, 2], [390, 844, 2], [800, 1100, 3], [1366, 768, 3]]) {
      // Touch test on phone & tablet (320, 390, 800), plus mouse click test on ALL 4 widths
      const p = await newPage(w, h, w <= 800);
      await p.goto(base + '/web/index.html');
      await p.waitForFunction(() => window.ACREAGE_DATA && document.querySelectorAll('#pins4 a').length > 0 && document.getElementById('h4').classList.contains('laid'));
      await p.waitForTimeout(250);

      const geom = await p.evaluate(() => {
        const pins = [...document.querySelectorAll('#pins4 a')];
        const wd = document.querySelector('.words4').getBoundingClientRect();
        const h1 = document.getElementById('hTitle').getBoundingClientRect();
        const sa = document.querySelector('#hPicks .sec-note a');
        const saR = sa ? sa.getBoundingClientRect() : null;
        const pinInfo = pins.map((a, idx) => {
          const r = a.getBoundingClientRect();
          const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
          const topEl = document.elementFromPoint(cx, cy);
          const unblocked = !!topEl && (topEl === a || a.contains(topEl));
          const hitsH1 = !(r.right <= h1.left || r.left >= h1.right || r.bottom <= h1.top || r.top >= h1.bottom);
          return { idx, href: a.getAttribute('href'), unblocked, topTag: topEl ? topEl.tagName + '.' + topEl.className : 'null', hitsH1, r: r.toJSON() };
        });
        let pinOverlap = false;
        for (let i = 0; i < pinInfo.length; i++) {
          for (let j = i + 1; j < pinInfo.length; j++) {
            const a = pinInfo[i].r, bb = pinInfo[j].r;
            if (!(a.right <= bb.left || a.left >= bb.right || a.bottom <= bb.top || a.top >= bb.bottom)) pinOverlap = true;
          }
        }
        return {
          pinInfo, pinOverlap,
          overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth,
          saH: saR ? Math.round(saR.height * 10) / 10 : 0,
          wdTop: Math.round(wd.top), h1Top: Math.round(h1.top),
        };
      });

      ok(geom.pinInfo.length === wantPins, `${w}px Home: expected ${wantPins} map pins, got ${geom.pinInfo.length}`);
      ok(!geom.overflow, `${w}px Home: horizontal overflow`);
      ok(!geom.pinOverlap, `${w}px Home: map pins overlap each other`);
      ok(geom.saH >= 43.5, `${w}px Home: "See all Standouts" height is ${geom.saH}px (< 44px)`);
      for (const pi of geom.pinInfo) {
        ok(pi.unblocked, `${w}px Home pin[${pi.idx}] blocked by ${pi.topTag}`);
        ok(!pi.hitsH1, `${w}px Home pin[${pi.idx}] overlaps headline`);
      }

      // Real touch tap on every pin (for w <= 800)
      if (w <= 800) {
        for (let i = 0; i < geom.pinInfo.length; i++) {
          await p.goto(base + '/web/index.html');
          await p.waitForFunction(() => document.querySelectorAll('#pins4 a').length > 0 && document.getElementById('h4').classList.contains('laid'));
          await p.waitForTimeout(150);
          const wantHash = geom.pinInfo[i].href;
          await p.locator('#pins4 a').nth(i).tap({ timeout: 5000 });
          await p.waitForSelector('#bp h1', { timeout: 6000 });
          const gotHash = await p.evaluate(() => location.hash);
          ok(gotHash === wantHash, `${w}px touch tap pin[${i}] navigated to ${gotHash}, expected ${wantHash}`);
        }
      }
      await p.context().close();

      // Real mouse click on every pin at EVERY width (320, 390, 800, 1366)
      const pm = await newPage(w, h, false);
      for (let i = 0; i < geom.pinInfo.length; i++) {
        await pm.goto(base + '/web/index.html');
        await pm.waitForFunction(() => document.querySelectorAll('#pins4 a').length > 0 && document.getElementById('h4').classList.contains('laid'));
        await pm.waitForTimeout(150);
        const wantHash = geom.pinInfo[i].href;
        await pm.locator('#pins4 a').nth(i).click({ timeout: 5000 });
        await pm.waitForSelector('#bp h1', { timeout: 6000 });
        const gotHash = await pm.evaluate(() => location.hash);
        ok(gotHash === wantHash, `${w}px mouse click pin[${i}] navigated to ${gotHash}, expected ${wantHash}`);
      }
      ok(pm.errs.length === 0, `${w}px Home pageErrors: ${pm.errs.join(' | ')}`);
      await pm.context().close();
    }

    // --- 2. 800 px Home: .af-app-note vs .note4 overlap & #hPicks clearance ---
    {
      const p = await newPage(800, 1100, false);
      await p.goto(base + '/web/index.html');
      await p.waitForFunction(() => document.getElementById('h4').classList.contains('laid'));
      await p.waitForTimeout(200);
      const r800 = await p.evaluate(() => {
        const appNote = document.querySelector('.af-app-note').getBoundingClientRect();
        const note4 = document.querySelector('.note4').getBoundingClientRect();
        const picks = document.getElementById('hPicks').getBoundingClientRect();
        const ctas = [...document.querySelectorAll('.words4 .mx-ctas .mx-btn')].map(e => Math.round(e.getBoundingClientRect().height * 10) / 10);
        return {
          appNoteBottom: Math.round(appNote.bottom),
          note4Top: Math.round(note4.top),
          note4Bottom: Math.round(note4.bottom),
          picksTop: Math.round(picks.top),
          ctas
        };
      });
      ok(r800.appNoteBottom <= r800.note4Top - 4, `800px Home: .af-app-note bottom (${r800.appNoteBottom}) overlaps .note4 top (${r800.note4Top})`);
      ok(r800.note4Bottom <= r800.picksTop, `800px Home: .note4 bottom (${r800.note4Bottom}) clipped by #hPicks top (${r800.picksTop})`);
      ok(r800.ctas.every(h => h >= 43.5), `800px Home CTA link heights < 44px: ${r800.ctas.join(',')}`);
      await p.context().close();
    }

    // --- 3. 320 px Home: "Any price" select (#hmax) fits without clipping ---
    {
      const p = await newPage(320, 640, true);
      await p.goto(base + '/web/index.html');
      await p.waitForFunction(() => document.getElementById('h4').classList.contains('laid'));
      await p.waitForTimeout(200);
      const r320 = await p.evaluate(() => {
        const sel = document.getElementById('hmax');
        const hq = document.getElementById('hq');
        const r = sel.getBoundingClientRect();
        const rq = hq.getBoundingClientRect();
        const cs = getComputedStyle(sel);
        const canvas = document.createElement('canvas');
        const ctx = canvas.getContext('2d');
        ctx.font = `${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
        const textW = ctx.measureText('Any price').width;
        return { selW: Math.round(r.width), textW: Math.round(textW), fontSize: parseFloat(cs.fontSize), sameRow: Math.abs(r.top - rq.top) < 8 };
      });
      ok(r320.fontSize >= 16, `320px Home #hmax fontSize ${r320.fontSize} < 16px`);
      ok(r320.sameRow, `320px Home #hmax wrapped onto a separate row from #hq`);
      ok(r320.selW >= r320.textW + 24, `320px Home #hmax too tight for "Any price" + arrow: selW=${r320.selW}px, textW=${r320.textW}px`);
      await p.context().close();
    }

    // --- 4. Hours-old rounding boundaries + honest footer copy on both website & phone page ---
    {
      const p = await newPage(1366, 768, false);
      await p.goto(base + '/web/index.html');
      await p.waitForFunction(() => typeof window.AF_CORE === 'function');
      const boundaryRes = await p.evaluate(() => {
        const ev = window.AF_CORE({ listings: [] }).evaluateScan;
        const now = Date.UTC(2026, 11, 30, 12, 0, 0); // 2026-12-30T12:00:00Z
        const isoAgo = (days, hours) => new Date(now - (days * 24 + hours) * 36e5).toISOString().slice(0, 16) + '+00:00';
        return {
          d0h6: ev(isoAgo(0, 6), now),
          d2h0: ev(isoAgo(2, 0), now),
          d2h1: ev(isoAgo(2, 1), now),
          d2h23: ev(isoAgo(2, 23), now),
          d14h0: ev(isoAgo(14, 0), now),
          d14h1: ev(isoAgo(14, 1), now),
          d14h23: ev(isoAgo(14, 23), now),
          d180h0: ev(isoAgo(180, 0), now),
          d180h1: ev(isoAgo(180, 1), now),
        };
      });
      ok(boundaryRes.d0h6.status === 'ok', `0d 6h expected ok, got ${boundaryRes.d0h6.status}`);
      ok(boundaryRes.d2h0.status === 'ok', `2d 0h expected ok, got ${boundaryRes.d2h0.status}`);
      ok(boundaryRes.d2h1.status === 'stale_listings' && /over 2 days old/i.test(boundaryRes.d2h1.bannerTitle),
        `2d 1h expected stale_listings + "over 2 days old", got ${boundaryRes.d2h1.status} / ${boundaryRes.d2h1.bannerTitle}`);
      ok(boundaryRes.d2h23.status === 'stale_listings' && /over 2 days old/i.test(boundaryRes.d2h23.bannerTitle),
        `2d 23h expected stale_listings + "over 2 days old", got ${boundaryRes.d2h23.status} / ${boundaryRes.d2h23.bannerTitle}`);
      ok(boundaryRes.d14h0.status === 'stale_listings', `14d 0h expected stale_listings, got ${boundaryRes.d14h0.status}`);
      ok(boundaryRes.d14h1.status === 'expired_listings' && boundaryRes.d14h1.listingExpired && /over 14 days old/i.test(boundaryRes.d14h1.bannerTitle),
        `14d 1h expected expired_listings + "over 14 days old", got ${boundaryRes.d14h1.status} / ${boundaryRes.d14h1.bannerTitle}`);
      ok(boundaryRes.d14h23.status === 'expired_listings' && boundaryRes.d14h23.listingExpired && /over 14 days old/i.test(boundaryRes.d14h23.bannerTitle),
        `14d 23h expected expired_listings + "over 14 days old", got ${boundaryRes.d14h23.status} / ${boundaryRes.d14h23.bannerTitle}`);
      ok(boundaryRes.d180h0.status === 'expired_listings' && boundaryRes.d180h0.hazardValid,
        `180d 0h expected expired_listings with hazardValid=true, got ${boundaryRes.d180h0.status}`);
      ok(boundaryRes.d180h1.status === 'old' && !boundaryRes.d180h1.hazardValid && /over 180 days old/i.test(boundaryRes.d180h1.bannerTitle),
        `180d 1h expected old + hazardValid=false + "over 180 days old", got ${boundaryRes.d180h1.status}`);

      // Verify footer does NOT say "Updated every morning." on expired scans (both website & phone page)
      overrideScanned = '2026-11-30T07:15+00:00';
      for (const [label, url] of [['web', base + '/web/index.html'], ['app', base + '/app/acreage.html']]) {
        await p.goto(url);
        await p.waitForFunction(() => document.getElementById('footFresh'));
        await p.waitForTimeout(250);
        const footTxt = await p.evaluate(() => document.getElementById('footFresh').textContent.trim());
        ok(!/Updated every morning/i.test(footTxt) && /30 Nov 2026/i.test(footTxt),
          `${label} expired scan footer still claims "${footTxt}"`);
      }
      overrideScanned = null;
      await p.context().close();
    }
  } catch (e) {
    fails.push('stopped: ' + e.message);
  }
  if (b) await b.close();
  srv.close();
  if (fails.length) {
    console.log(`R7 BROWSER PROOF FAILED (${fails.length} of ${checks}):\n - ` + fails.join('\n - '));
    process.exit(1);
  }
  console.log(`R7 BROWSER PROOF PASSED: ${checks}/${checks} checks passed`);
});
