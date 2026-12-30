// Round 8 browser proof: My rules defaults to leaving unchecked blocks out,
// with one clear switch "Include blocks not checked yet" and live count, on BOTH
// the public website (site.html / saved.html) and the phone app page (acreage.html).
// Usage: node checks/check_r8_proof.js SITE_DIR ACREAGE_HTML
const { chromium } = require('playwright');
const http = require('http');
const fs = require('fs');
const path = require('path');

const siteDir = process.argv[2];
const appHtml = process.argv[3];
if (!siteDir || !appHtml) {
  console.error('usage: node check_r8_proof.js SITE_DIR ACREAGE_HTML');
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

    const parseNum = s => {
      const m = String(s || '').match(/([\d,]+)/);
      return m ? parseInt(m[1].replace(/,/g, ''), 10) : -1;
    };

    // 1. Public website (saved.html) at 390 px and 1366 px
    for (const [label, w, h] of [['web-390', 390, 844], ['web-1366', 1366, 768]]) {
      const p = await newPage(w, h);
      await p.goto(base + '/web/saved.html');
      await p.waitForFunction(() => window.ACREAGE_DATA && document.getElementById('rIncUnchecked'));
      await p.evaluate(() => localStorage.clear());
      await p.reload();
      await p.waitForFunction(() => window.ACREAGE_DATA && document.getElementById('rIncUnchecked'));

      const init = await p.evaluate(() => {
        const nf = document.getElementById('rNoFlood').parentElement.textContent.trim();
        const nv = document.getElementById('rNoVeg').parentElement.textContent.trim();
        const nfi = document.getElementById('rNoFire').parentElement.textContent.trim();
        const wrap = document.getElementById('rIncUncheckedWrap');
        const cb = document.getElementById('rIncUnchecked');
        const rect = wrap.getBoundingClientRect();
        return {
          nf, nv, nfi,
          wrapText: wrap.textContent.trim(),
          checked: cb.checked,
          countText: document.getElementById('rIncUncheckedCount').textContent.trim(),
          height: rect.height,
          overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth
        };
      });
      ok(!/includes unchecked/i.test(init.nf + init.nv + init.nfi), `${label}: old '(includes unchecked blocks)' text still present`);
      ok(/Include blocks not checked yet/i.test(init.wrapText), `${label}: switch label missing exact wording: ${init.wrapText}`);
      ok(!init.checked, `${label}: 'Include blocks not checked yet' must default to OFF`);
      ok(parseNum(init.countText) > 2000, `${label}: initial unchecked count expected > 2000, got ${init.countText}`);
      ok(init.height >= 43.5, `${label}: switch touch height ${init.height}px < 44px`);
      ok(!init.overflow, `${label}: horizontal overflow on saved.html`);

      // Test SA NT + noFlood + noFire -> 0 matches by default, exact unchecked count on switch
      await p.fill('#rStates', 'SA NT');
      await p.check('#rNoFlood');
      await p.check('#rNoFire');
      await p.waitForTimeout(100);
      const saStrict = await p.evaluate(() => ({
        rulesCount: document.getElementById('rulesCount').textContent.trim(),
        incCount: document.getElementById('rIncUncheckedCount').textContent.trim(),
        checked: document.getElementById('rIncUnchecked').checked
      }));
      const saUncheckedN = parseNum(saStrict.incCount);
      ok(!saStrict.checked, `${label}: switch should stay unchecked`);
      ok(parseNum(saStrict.rulesCount) === 0, `${label}: SA NT + noFlood + noFire expected 0 matches by default, got ${saStrict.rulesCount}`);
      ok(saUncheckedN >= 300, `${label}: SA NT unchecked count expected >= 300, got ${saStrict.incCount}`);

      // Toggle 'Include blocks not checked yet' ON -> matches equal exact count
      await p.check('#rIncUnchecked');
      await p.waitForTimeout(100);
      const saWith = await p.evaluate(() => ({
        rulesCount: document.getElementById('rulesCount').textContent.trim(),
        incCount: document.getElementById('rIncUncheckedCount').textContent.trim(),
        savedRule: JSON.parse(localStorage.getItem('acreageRules') || '{}')
      }));
      ok(parseNum(saWith.rulesCount) === saUncheckedN,
        `${label}: toggling switch ON expected ${saUncheckedN} matches, got ${saWith.rulesCount}`);
      ok(saWith.savedRule.incUnchecked === true, `${label}: incUnchecked not saved to localStorage`);

      // Reload verifies persistence
      await p.reload();
      await p.waitForFunction(() => window.ACREAGE_DATA && document.getElementById('rIncUnchecked'));
      const afterReload = await p.evaluate(() => ({
        checked: document.getElementById('rIncUnchecked').checked,
        rulesCount: document.getElementById('rulesCount').textContent.trim()
      }));
      ok(afterReload.checked && parseNum(afterReload.rulesCount) === saUncheckedN,
        `${label}: incUnchecked did not persist after reload: ${JSON.stringify(afterReload)}`);

      // Uncheck -> back to 0 matches, and click 'See matches' to verify Search shows 0 cards
      await p.uncheck('#rIncUnchecked');
      await p.waitForTimeout(100);
      const saBackOff = await p.evaluate(() => document.getElementById('rulesCount').textContent.trim());
      ok(parseNum(saBackOff) === 0, `${label}: unchecking switch expected 0 matches, got ${saBackOff}`);

      // Test NSW + noFlood: default > 0 verified flood-clear blocks, switch adds unchecked NSW blocks
      await p.fill('#rStates', 'NSW');
      await p.uncheck('#rNoFire');
      await p.waitForTimeout(100);
      const nswStrict = await p.evaluate(() => ({
        strictN: document.getElementById('rulesCount').textContent.trim(),
        extraN: document.getElementById('rIncUncheckedCount').textContent.trim()
      }));
      const nswBase = parseNum(nswStrict.strictN);
      const nswExtra = parseNum(nswStrict.extraN);
      ok(nswBase > 100, `${label}: NSW + noFlood expected > 100 verified clear blocks, got ${nswStrict.strictN}`);
      ok(nswExtra > 0, `${label}: NSW + noFlood expected > 0 unchecked blocks (approx/town-centre), got ${nswStrict.extraN}`);
      await p.check('#rIncUnchecked');
      await p.waitForTimeout(100);
      const nswTotal = parseNum(await p.evaluate(() => document.getElementById('rulesCount').textContent.trim()));
      ok(nswTotal === nswBase + nswExtra,
        `${label}: NSW strict (${nswBase}) + unchecked (${nswExtra}) != total (${nswTotal})`);

      // Clear rules resets switch to OFF
      await p.click('#rClear');
      await p.waitForTimeout(100);
      const cleared = await p.evaluate(() => ({
        checked: document.getElementById('rIncUnchecked').checked,
        rulesCount: document.getElementById('rulesCount').textContent.trim()
      }));
      ok(!cleared.checked && cleared.rulesCount === '', `${label}: Clear rules did not reset switch: ${JSON.stringify(cleared)}`);

      // Clicking See matches on SA NT + noFlood + noFire (default OFF) shows 0 cards in Search
      await p.fill('#rStates', 'SA NT');
      await p.check('#rNoFlood');
      await p.check('#rNoFire');
      await p.click('#rShow');
      await p.waitForFunction(() => location.pathname.endsWith('search.html') || !document.getElementById('v-search').hidden);
      await p.waitForTimeout(200);
      const searchZero = await p.evaluate(() => document.querySelectorAll('#alist .lc').length);
      ok(searchZero === 0, `${label}: Search 'My rules' for SA NT + noFlood + noFire (default) showed ${searchZero} cards instead of 0`);

      ok(p.errs.length === 0, `${label} pageErrors: ` + p.errs.join(' | '));
      await p.context().close();
    }

    // 2. Phone app page (acreage.html#saved) parity check at 390 px
    {
      const p = await newPage(390, 844);
      await p.goto(base + '/app/' + encodeURIComponent(path.basename(appHtml)) + '#saved');
      await p.waitForFunction(() => window.AF_APP && document.getElementById('rIncUnchecked'));
      await p.evaluate(() => localStorage.clear());
      await p.reload();
      await p.waitForFunction(() => window.AF_APP && document.getElementById('rIncUnchecked'));
      await p.click('#rClear');
      await p.waitForTimeout(100);
      await p.fill('#rStates', 'SA NT');
      await p.check('#rNoFlood');
      await p.check('#rNoFire');
      await p.waitForTimeout(100);
      const appStrict = await p.evaluate(() => ({
        rulesCount: document.getElementById('rulesCount').textContent.trim(),
        incCount: document.getElementById('rIncUncheckedCount').textContent.trim(),
        wrapText: document.getElementById('rIncUncheckedWrap').textContent.trim(),
        checked: document.getElementById('rIncUnchecked').checked
      }));
      const appUnc = parseNum(appStrict.incCount);
      ok(!appStrict.checked && parseNum(appStrict.rulesCount) === 0 && appUnc >= 300,
        `phone app SA NT strict failed: ${JSON.stringify(appStrict)}`);
      ok(/Include blocks not checked yet/i.test(appStrict.wrapText),
        `phone app missing exact switch wording: ${appStrict.wrapText}`);
      await p.check('#rIncUnchecked');
      await p.waitForTimeout(100);
      const appWith = parseNum(await p.evaluate(() => document.getElementById('rulesCount').textContent.trim()));
      ok(appWith === appUnc, `phone app toggle ON expected ${appUnc}, got ${appWith}`);
      ok(p.errs.length === 0, 'phone app pageErrors: ' + p.errs.join(' | '));
      await p.context().close();
    }
  } catch (e) {
    fails.push('stopped: ' + e.message);
  }
  if (b) await b.close();
  srv.close();
  if (fails.length) {
    console.log(`R8 BROWSER PROOF FAILED (${fails.length} of ${checks}):\n - ` + fails.join('\n - '));
    process.exit(1);
  }
  console.log(`R8 BROWSER PROOF PASSED: ${checks}/${checks} checks passed`);
});
