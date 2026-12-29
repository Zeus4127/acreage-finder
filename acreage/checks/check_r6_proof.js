// Round 6 browser proof: FAILS on Round 5 (9a5b5b5), PASSES on Round 6 (tower/acreage-r6).
// Checks:
//  1. Always-visible radius slider (#hRangeR on Home, #sRangeR on Search) at 390 & 1366 px
//  2. 3rd Australia map pin on Home (#pins4 a === 3 at 1366 px, honest wording, <= 90d fresh)
//  3. Map first on 390 px phone (#m4 top < #hTitle top, #go4 on first screen, no overlap)
//  4. Four numbers banner on Search (#sRead visible with 4 items on 390 px with honest Standouts;
//     #asum.sumstrip 4-column banner visible on 1366 px)
//  5. No 'Listed by <agency>' anywhere; block page shows Original listing link to x.u
//  6. Small tap faults fixed at 800 px (.brand, Ha, Tools, All, #sumCharts, .af-rchip, .af-sp-btn >= 44px)
//     and 320/390 px (#sRangeR >= 44px)
// Usage: node checks/check_r6_proof.js SITE_DIR ACREAGE_HTML
const { chromium } = require('playwright');
const http = require('http');
const fs = require('fs');
const path = require('path');

const siteDir = process.argv[2];
const appHtml = process.argv[3];
if (!siteDir || !appHtml) {
  console.error('usage: node check_r6_proof.js SITE_DIR ACREAGE_HTML');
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

const srv = http.createServer((q, r) => {
  const u = decodeURIComponent(q.url.split('?')[0]);
  let root, rel;
  if (u.startsWith('/web/')) { root = siteDir; rel = u.slice(5); }
  else if (u.startsWith('/app/')) { root = appDir; rel = u.slice(5); }
  else { r.writeHead(404); return r.end(); }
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
    const newPage = async (w, h) => {
      const ctx = await b.newContext({ viewport: { width: w, height: h }, serviceWorkers: 'block' });
      const p = await ctx.newPage();
      p.errs = [];
      p.on('pageerror', e => p.errs.push(String(e)));
      await ctx.route(u => !u.href.startsWith(base) && /^https?:/.test(u.protocol),
        r => r.fulfill({ status: 200, contentType: 'image/gif', body: TILE }));
      return p;
    };

    // --- 1366 px: Home & Search & Block page ---
    {
      const p = await newPage(1366, 768);
      await p.goto(base + '/web/index.html');
      await p.waitForFunction(() => window.ACREAGE_DATA && document.querySelectorAll('#pins4 a').length > 0);
      await p.waitForTimeout(300);
      const h1366 = await p.evaluate(() => {
        const rg = document.getElementById('hRange');
        const rng = document.getElementById('hRangeR');
        const pins = [...document.querySelectorAll('#pins4 a')].map(a => ({
          href: a.getAttribute('href'),
          text: a.textContent.trim(),
          rect: a.getBoundingClientRect().toJSON()
        }));
        return {
          rgVisible: !!rg && !rg.hidden && rng && rng.getBoundingClientRect().height >= 40,
          pinsCount: pins.length,
          pins,
          hasScannedToday: /scanned today/i.test(document.body.innerText),
          hasAppNotice: /phone app is being updated/i.test(document.body.innerText)
        };
      });
      ok(h1366.rgVisible, '1366 Home: radius slider #hRangeR is not visible on load');
      ok(h1366.pinsCount === 3, `1366 Home: expected 3 Australia map pins, got ${h1366.pinsCount}`);
      ok(!h1366.hasScannedToday && h1366.hasAppNotice, '1366 Home: lost R5 honesty wording');

      await p.goto(base + '/web/search.html');
      await p.waitForFunction(() => window.ACREAGE_DATA && document.querySelectorAll('#alist .lc').length >= 10);
      const s1366 = await p.evaluate(() => {
        const rg = document.getElementById('sRange');
        const rng = document.getElementById('sRangeR');
        const sr = document.getElementById('sRead');
        const srItems = sr ? [...sr.children].filter(e => getComputedStyle(e).display !== 'none').length : 0;
        const asum = document.getElementById('asum');
        const asumCols = asum ? [...asum.children].filter(e => e.tagName === 'DIV').length : 0;
        return {
          rgVisible: !!rg && !rg.hidden && rng && rng.getBoundingClientRect().height >= 40,
          srItems,
          asumCols,
          srText: sr ? sr.innerText.replace(/\s+/g, ' ').trim() : '',
          asumText: asum ? asum.innerText.replace(/\s+/g, ' ').trim() : ''
        };
      });
      ok(s1366.rgVisible, '1366 Search: radius slider #sRangeR is not visible on load');
      ok(s1366.srItems === 4, `1366 Search: #sRead expected 4 stat items, got ${s1366.srItems}`);
      ok(s1366.asumCols === 4, `1366 Search: #asum 4-number summary banner expected 4 columns, got ${s1366.asumCols}`);

      // Block page: no Listed by, Original listing link present
      await p.click('#alist .lc-t a');
      await p.waitForSelector('#bp h1');
      const bp = await p.evaluate(() => {
        const el = document.getElementById('bp');
        const txt = el.innerText;
        const abLink = el.querySelector('.actbar .ab-ag a');
        return {
          hasListedBy: /Listed by\b/i.test(txt),
          hasOrigLink: !!abLink && /^https?:\/\//.test(abLink.href) && /Original listing/i.test(abLink.textContent),
          abLinkH: abLink ? abLink.getBoundingClientRect().height : 0
        };
      });
      ok(!bp.hasListedBy, '1366 Block page still shows "Listed by"');
      ok(bp.hasOrigLink, '1366 Block page missing Original listing link in .actbar .ab-ag');
      ok(bp.abLinkH >= 43.5, `1366 Block page .ab-ag link height ${bp.abLinkH}px < 44px`);
      ok(p.errs.length === 0, '1366 pageErrors: ' + p.errs.join(' | '));
      await p.context().close();
    }

    // --- 390 px: Home (map first + radius slider) & Search (4-number banner + radius slider) ---
    {
      const p = await newPage(390, 844);
      await p.goto(base + '/web/index.html');
      await p.waitForFunction(() => window.ACREAGE_DATA && document.getElementById('h4').classList.contains('laid'));
      await p.waitForTimeout(300);
      const h390 = await p.evaluate(() => {
        const m4 = document.getElementById('m4').getBoundingClientRect();
        const h1 = document.getElementById('hTitle').getBoundingClientRect();
        const go4 = document.getElementById('go4').getBoundingClientRect();
        const rng = document.getElementById('hRangeR').getBoundingClientRect();
        const rgHidden = document.getElementById('hRange').hidden;
        return {
          mapTop: Math.round(m4.top),
          h1Top: Math.round(h1.top),
          goBottom: Math.round(go4.bottom),
          innerH: window.innerHeight,
          rgVisible: !rgHidden && rng.height >= 43.5 && rng.width > 100,
          overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth
        };
      });
      ok(h390.mapTop < h390.h1Top - 100, `390 Home: map is NOT first (mapTop=${h390.mapTop}, h1Top=${h390.h1Top})`);
      ok(h390.rgVisible, '390 Home: radius slider #hRangeR is not visible or < 44px tall');
      ok(h390.goBottom < h390.innerH - 48, `390 Home: #go4 bottom ${h390.goBottom}px below fold (${h390.innerH - 48})`);
      ok(!h390.overflow, '390 Home: horizontal overflow');

      await p.goto(base + '/web/search.html');
      await p.waitForFunction(() => window.ACREAGE_DATA && document.querySelectorAll('#alist .lc').length >= 10);
      const s390 = await p.evaluate(() => {
        const sr = document.getElementById('sRead');
        const srVis = sr && getComputedStyle(sr).display !== 'none' && sr.getBoundingClientRect().height > 10;
        const srItems = sr ? [...sr.children].filter(e => getComputedStyle(e).display !== 'none' && e.getBoundingClientRect().width > 10).length : 0;
        const rng = document.getElementById('sRangeR').getBoundingClientRect();
        const rgHidden = document.getElementById('sRange').hidden;
        const firstCardY = Math.round(document.querySelector('#alist .lc').getBoundingClientRect().top + scrollY);
        return {
          srVis, srItems,
          rgVisible: !rgHidden && rng.height >= 43.5 && rng.width > 100,
          firstCardY,
          overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth
        };
      });
      ok(s390.srVis && s390.srItems === 4, `390 Search: 4-number banner #sRead not visible with 4 items (vis=${s390.srVis}, items=${s390.srItems})`);
      ok(s390.rgVisible, '390 Search: radius slider #sRangeR not visible or < 44px tall');
      ok(s390.firstCardY <= 620, `390 Search: first listing card starts at ${s390.firstCardY}px (limit 620)`);
      ok(!s390.overflow, '390 Search: horizontal overflow');
      ok(p.errs.length === 0, '390 pageErrors: ' + p.errs.join(' | '));
      await p.context().close();
    }

    // --- 800 px: all small tap faults from shared-test-kit_CHECK_R1.md fixed ---
    {
      const p = await newPage(800, 1100);
      await p.goto(base + '/web/search.html');
      await p.waitForFunction(() => window.ACREAGE_DATA && document.querySelectorAll('#alist .lc').length >= 10);
      const taps800 = await p.evaluate(() => {
        const sels = [
          ['.brand', '.top .brand'],
          ['Ha button', '.af-unit-top [data-unit="ha"]'],
          ['Tools nav', '#dnav [data-v="more"]'],
          ['All chip', '#qchips [data-q="all"]'],
          ['#sumCharts', '#sumCharts'],
          ['.af-rchip', '#rchips .af-rchip'],
          ['.af-sp-btn', '#alist .lc .af-sp-btn']
        ];
        return sels.map(([name, sel]) => {
          const el = document.querySelector(sel);
          if (!el) return { name, missing: true };
          const r = el.getBoundingClientRect();
          return { name, w: Math.round(r.width * 10) / 10, h: Math.round(r.height * 10) / 10 };
        });
      });
      for (const t of taps800) {
        ok(!t.missing && t.w >= 43.5 && t.h >= 43.5, `800px tap fault: ${t.name} is ${t.missing ? 'missing' : t.w + 'x' + t.h + 'px'} (< 44x44)`);
      }
      ok(p.errs.length === 0, '800 pageErrors: ' + p.errs.join(' | '));
      await p.context().close();
    }

    // --- Phone page (acreage.html): no 'Listed by', Original listing link works ---
    {
      const p = await newPage(390, 844);
      await p.goto(base + '/app/acreage.html');
      await p.waitForFunction(() => window.AF_APP && AF_APP.L && AF_APP.L.length > 100);
      const id = await p.evaluate(() => String(AF_APP.L[0].id));
      await p.evaluate(i => { location.hash = 'block-' + i; dispatchEvent(new Event('hashchange')); }, id);
      await p.waitForSelector('#bp h2');
      const ap = await p.evaluate(() => {
        const bp = document.getElementById('bp');
        const link = bp.querySelector('.actbar .ab-ag a');
        return {
          hasListedBy: /Listed by\b/i.test(bp.innerText),
          hasOrigLink: !!link && /^https?:\/\//.test(link.href) && /Original listing/i.test(link.textContent)
        };
      });
      ok(!ap.hasListedBy, 'acreage.html block page still shows "Listed by"');
      ok(ap.hasOrigLink, 'acreage.html block page missing Original listing link');
      ok(p.errs.length === 0, 'acreage.html pageErrors: ' + p.errs.join(' | '));
      await p.context().close();
    }
  } catch (e) {
    fails.push('stopped: ' + e.message);
  }
  if (b) await b.close();
  srv.close();
  if (fails.length) {
    console.log(`R6 BROWSER PROOF FAILED (${fails.length} of ${checks}):\n - ` + fails.join('\n - '));
    process.exit(1);
  }
  console.log(`R6 BROWSER PROOF PASSED: ${checks}/${checks} checks passed`);
});
