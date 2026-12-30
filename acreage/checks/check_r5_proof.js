// Comprehensive R5 proof over all 4,928 blocks for BOTH website and phone page:
//   - Normal, old (>180d), expired listings (30d), undated, broken date, future date (+1d & +6m),
//     partly missing / per-block failure, failed HTTP 500, and cut-off 50KB JSON data
//   - Fix 3 (no SCANNED TODAY, no hardcoded checks passed, no crash on failed/cut-off data)
//   - Fix 4 (0 AcreageFinder.apk links, plain update note + existing-user warning)
//   - Fix 6 (0 'the Track Edge way', blank alert_rules in built single-file page & site)
// One hidden Chromium browser at a time, below-normal priority, all external hosts blocked.
//   node checks/check_r5_proof.js SITE_DIR ACREAGE_HTML BUILT_PAGE_HTML
const os = require('os');
try { os.setPriority(os.constants.priority.PRIORITY_BELOW_NORMAL); } catch (e) {}
const { chromium } = require('playwright');
const http = require('http');
const fs = require('fs');
const path = require('path');

const siteDir = process.argv[2];
const appHtml = process.argv[3];
const builtPage = process.argv[4];
if (!siteDir || !appHtml || !builtPage) {
  console.error('usage: node check_r5_proof.js SITE_DIR ACREAGE_HTML BUILT_PAGE_HTML');
  process.exit(2);
}

const TYPES = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.jpg': 'image/jpeg',
  '.webp': 'image/webp',
  '.woff2': 'font/woff2'
};
const TILE = Buffer.from('R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs=', 'base64');

const acreageDir = path.dirname(path.resolve(appHtml));
const rawDataJs = fs.readFileSync(path.join(siteDir, 'acreage-data.js'), 'utf8');
const rawListJs = fs.readFileSync(path.join(siteDir, 'acreage-list.js'), 'utf8');
const rawAppHtml = fs.readFileSync(appHtml, 'utf8');
const rawSiteHtml = fs.readFileSync(path.join(siteDir, 'index.html'), 'utf8');
const rawBuiltPage = fs.readFileSync(builtPage, 'utf8');

// Expected block count and dates come from the data being tested (counted here on its own, not by the page).
const DATA = JSON.parse(rawDataJs.replace(/^[^{]*/, '').replace(/;\s*$/, ''));
const nameKey = t => String(t || '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
const WANT_N = new Set(DATA.listings.map(x => { const a = nameKey(x.addr); return /^(lot )?\d/.test(a) ? [a, x.a, x.p || nameKey(x.pt), !!x.uo].join('|') : 'id' + x.id; })).size;
const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'June?', 'July?', 'Aug', 'Sept?', 'Oct', 'Nov', 'Dec'];
const sydneyIso = ms => new Intl.DateTimeFormat('en-CA', { timeZone: 'Australia/Sydney' }).format(new Date(ms));
const plainRe = iso => `${+iso.slice(8, 10)} ${MON[+iso.slice(5, 7) - 1]} ${iso.slice(0, 4)}`;
const SCANNED_RE = new RegExp(plainRe(sydneyIso(Date.parse(DATA.scanned.replace(/T(\d\d:\d\d)\+/, 'T$1:00+')))));
const TOMORROW = sydneyIso(Date.now() + 864e5);

let mode = 'normal'; // normal | old577 | old30 | undated | broken_cal | broken_str | future_far | future_1d | partial_state | failed_500 | cutoff_50k

function mutateScanned(jsText, newVal) {
  if (newVal === null) return jsText.replace(/"scanned":"[^"]*",?/, '');
  return jsText.replace(/"scanned":"[^"]*"/, `"scanned":${JSON.stringify(newVal)}`);
}

function makePartialStateJs() {
  // 2 NSW blocks: 1 flood hit only, 1 clean block (0 fire/veg hits in state -> fire & veg must be not checked)
  const d = {
    scanned: '2026-12-29T07:15+00:00',
    alert_rules: {},
    guide: {},
    model: { b: 0.3, h: 0.2 },
    sold: [],
    listings: [
      { id: '900001', s: 'NSW', sub: 'Floodtown', addr: '1 River Rd', pc: '2480', a: 50, p: 400000, ppa: 8000, pt: '$400,000', lat: -28.81, lng: 153.21, chk: { flood: 'Flood planning area', at: '2026-12-28' }, feats: [], flags: [], gs: 55, fair: 450000, ratio: 0.88, v: 'good' },
      { id: '900002', s: 'NSW', sub: 'Dryhill', addr: '2 Hill Rd', pc: '2480', a: 50, p: 400000, ppa: 8000, pt: '$400,000', lat: -28.91, lng: 153.31, chk: { at: '2026-12-28' }, feats: [], flags: [], gs: 60, fair: 450000, ratio: 0.88, v: 'good' }
    ]
  };
  return 'window.ACREAGE_DATA=' + JSON.stringify(d) + ';\n';
}

function serveData(isList, reqPath) {
  const baseText = isList ? rawListJs : rawDataJs;
  if (mode === 'normal') return { status: 200, body: baseText };
  if (mode === 'failed_500') return { status: 500, body: 'Internal Server Error' };
  if (mode === 'cutoff_50k') return { status: 200, body: baseText.slice(0, 50000) };
  if (mode === 'old577') return { status: 200, body: mutateScanned(baseText, '2025-06-01T07:15+00:00') };
  if (mode === 'old30') return { status: 200, body: mutateScanned(baseText, '2026-11-30T07:15+00:00') };
  if (mode === 'undated') return { status: 200, body: mutateScanned(baseText, '') };
  if (mode === 'broken_cal') return { status: 200, body: mutateScanned(baseText, '2026-02-30') };
  if (mode === 'broken_str') return { status: 200, body: mutateScanned(baseText, 'not-a-date') };
  if (mode === 'future_far') return { status: 200, body: mutateScanned(baseText, '2027-06-01T07:15+00:00') };
  if (mode === 'future_1d') return { status: 200, body: mutateScanned(baseText, TOMORROW) };
  if (mode === 'partial_state') return { status: 200, body: makePartialStateJs() };
  return { status: 200, body: baseText };
}

// Serve both /web/* (built siteDir) and /app/* (acreageDir with acreage.html)
const srv = http.createServer((q, r) => {
  const u = decodeURIComponent(q.url.split('?')[0]);
  let root, rel;
  if (u.startsWith('/web/')) { root = siteDir; rel = u.slice(5); }
  else if (u.startsWith('/app/')) { root = acreageDir; rel = u.slice(5); }
  else { r.writeHead(404); return r.end(); }

  if (rel === 'acreage-data.js' || rel === 'acreage-list.js') {
    const res = serveData(rel === 'acreage-list.js', rel);
    r.writeHead(res.status, { 'Content-Type': 'text/javascript; charset=utf-8' });
    return r.end(res.body);
  }
  const f = path.join(root, path.normalize(rel));
  if (!f.startsWith(path.join(root, path.sep)) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) {
    r.writeHead(404); return r.end();
  }
  r.writeHead(200, { 'Content-Type': TYPES[path.extname(f)] || 'application/octet-stream' });
  fs.createReadStream(f).pipe(r);
});

const fails = [];
let checks = 0;
const ok = (cond, msg) => { checks++; if (!cond) fails.push(msg); };

srv.listen(0, '127.0.0.1', async () => {
  const base = `http://127.0.0.1:${srv.address().port}`;
  let b;
  try {
    // =========================================================================
    // 1. Static checks: Fix 3, Fix 4, Fix 6
    // =========================================================================
    ok(!/AcreageFinder\.apk/i.test(rawSiteHtml), 'site index.html still contains AcreageFinder.apk link');
    ok(!/AcreageFinder\.apk/i.test(rawAppHtml), 'acreage.html still contains AcreageFinder.apk link');
    ok(!/AcreageFinder\.apk/i.test(rawBuiltPage), 'built acreage-finder.html still contains AcreageFinder.apk link');
    ok(/phone app is being updated/i.test(rawSiteHtml) && /do not rely on its warnings/i.test(rawSiteHtml), 'site missing app-update note or existing-user warning');
    ok(/phone app is being updated/i.test(rawAppHtml) && /do not rely on its warnings/i.test(rawAppHtml), 'acreage.html missing app-update note or existing-user warning');
    ok(!/Scanned today/i.test(rawAppHtml), 'acreage.html still contains hardcoded Scanned today');
    ok(!/Page checks.*passed/i.test(rawAppHtml), 'acreage.html still contains hardcoded Page checks passed');
    ok(!/Page checks.*passed/i.test(rawSiteHtml), 'site.html still contains hardcoded Page checks passed');
    ok(!/Track Edge/i.test(rawAppHtml), 'acreage.html still contains Track Edge');
    ok(!/Track Edge/i.test(rawSiteHtml), 'site.html still contains Track Edge');
    ok(/"alert_rules":\{\}/.test(rawBuiltPage) && !/"maxPrice":500000/.test(rawBuiltPage), 'built acreage-finder.html did not blank alert_rules');
    ok(/"alert_rules":\{\}/.test(rawDataJs) && !/"maxPrice":500000/.test(rawDataJs), 'site acreage-data.js did not blank alert_rules');
    ok(/"alert_rules":\{\}/.test(rawListJs) && !/"maxPrice":500000/.test(rawListJs), 'site acreage-list.js did not blank alert_rules');

    b = await chromium.launch();
    const ctx = await b.newContext({ viewport: { width: 1366, height: 820 } });
    await ctx.route(u => !u.href.startsWith(base) && /^https?:/.test(u.protocol),
      r => r.fulfill({ status: 200, contentType: 'image/gif', body: TILE }));
    const p = await ctx.newPage();

    async function auditTarget(target, targetMode) {
      mode = targetMode;
      const pageErrs = [];
      const onErr = e => pageErrs.push(String(e));
      p.on('pageerror', onErr);
      const url = target === 'web' ? `${base}/web/index.html` : `${base}/app/acreage.html`;
      await p.goto('about:blank');
      await p.goto(url, { waitUntil: 'domcontentloaded' });
      if (targetMode === 'failed_500' || targetMode === 'cutoff_50k') {
        await p.waitForTimeout(800);
      } else {
        await p.waitForFunction((isWeb) => window.ACREAGE_DATA && (isWeb ? window.L5 && L5.app : window.AF_APP),
          target === 'web', { timeout: 25000 }).catch(() => {});
        await p.waitForTimeout(350);
      }

      const info = await p.evaluate((isWeb) => {
        const app = isWeb ? (window.L5 && L5.app) : window.AF_APP;
        const bar = document.getElementById('stateBar');
        const hChecked = (document.getElementById('hChecked') || {}).textContent || '';
        const scanned = (document.getElementById('scanned') || {}).textContent || '';
        const dpWhen = (document.getElementById('dpWhen') || {}).textContent || '';
        const dpList = (document.getElementById('dpList') || {}).textContent || '';
        const bodyText = document.body.innerText || '';
        const out = {
          hasApp: !!app,
          n: app && app.L ? app.L.length : 0,
          barShown: !!(bar && !bar.hidden),
          barText: bar ? bar.textContent.trim() : '',
          hChecked: hChecked.trim(),
          scanned: scanned.trim(),
          dpWhen: dpWhen.trim(),
          dpList: dpList.trim(),
          hasScannedToday: /scanned today/i.test(bodyText),
          hasInvalidDate: /invalid date/i.test(bodyText),
          hasPageChecksPassed: /page checks\s*passed/i.test(dpList),
          apkLinks: document.querySelectorAll('a[href*="AcreageFinder.apk"]').length
        };
        if (app && app.L && app.L.length) {
          let clearN = 0, ncAllN = 0, falseClear = 0, dealCount = 0, standouts = 0;
          for (const x of app.L) {
            const a = app.assessBlock(x);
            if (a.clear) clearN++;
            if (a.notChecked.length > 0) ncAllN++;
            if (x.v === 'great' || x.v === 'good') dealCount++;
            if (x.gstar) standouts++;
            if (a.clear && (x.approx || x._pt || !x.chk || a.problems.length > 0 || a.notChecked.length > 0)) falseClear++;
          }
          const probe = app.byId['350030'] || app.byId['900002'] || app.L[0];
          out.probeId = probe ? String(probe.id) : null;
          out.clearN = clearN;
          out.ncAllN = ncAllN;
          out.falseClear = falseClear;
          out.dealCount = dealCount;
          out.standouts = standouts;
        }
        return out;
      }, target === 'web');

      if (info.probeId && targetMode !== 'failed_500' && targetMode !== 'cutoff_50k') {
        await p.evaluate((pid) => {
          history.replaceState(null, '', '#block-' + pid);
          dispatchEvent(new Event('hashchange'));
        }, info.probeId);
        await p.waitForFunction(() => document.querySelector('#bp .bsec') && document.querySelector('#afDdBrief .af-dd-chips'), { timeout: 20000 }).catch(() => {});
        const probeDom = await p.evaluate(() => {
          const bp = document.getElementById('bp');
          if (!bp) return {};
          const risksSec = [...bp.querySelectorAll('.bsec')].find(e => /Risks to check/.test((e.querySelector('h3') || {}).textContent || ''));
          const ddChips = bp.querySelector('#afDdBrief .af-dd-chips');
          return {
            probeRisks: risksSec ? risksSec.textContent.replace(/\s+/g, ' ').trim() : '',
            probeRisksOkBox: !!(risksSec && risksSec.querySelector('.okbox')),
            probeDd: ddChips ? ddChips.textContent.replace(/\s+/g, ' ').trim() : '',
            probeDdOk: !!(ddChips && ddChips.querySelector('.af-dd-chip.ok'))
          };
        });
        Object.assign(info, probeDom);
      }
      p.off('pageerror', onErr);
      return { info, pageErrs };
    }

    // =========================================================================
    // 2. Run ALL scenarios on BOTH website and phone page across all 4,928 blocks
    // =========================================================================
    for (const target of ['web', 'app']) {
      // 2a. Normal data
      {
        const { info, pageErrs } = await auditTarget(target, 'normal');
        ok(pageErrs.length === 0, `${target}/normal pageErrors: ${pageErrs.join(' | ')}`);
        ok(info.n === WANT_N, `${target}/normal expected ${WANT_N} blocks, got ${info.n}`);
        ok(info.falseClear === 0, `${target}/normal had ${info.falseClear} false clears`);
        ok(info.clearN > 300 && info.clearN < 500, `${target}/normal expected ~388 clear NSW/VIC blocks, got ${info.clearN}`);
        ok(!info.hasScannedToday && !info.hasInvalidDate && !info.hasPageChecksPassed, `${target}/normal bad text: today=${info.hasScannedToday} inv=${info.hasInvalidDate} pass=${info.hasPageChecksPassed}`);
        ok(info.apkLinks === 0, `${target}/normal still has ${info.apkLinks} APK links`);
        ok(SCANNED_RE.test(info.hChecked) && SCANNED_RE.test(info.dpWhen), `${target}/normal missing plain scan date ${SCANNED_RE.source} (hChecked=${info.hChecked}, dpWhen=${info.dpWhen})`);
        ok(!info.barShown, `${target}/normal unexpectedly showed stateBar: ${info.barText}`);
      }

      // 2b. Old >180d, undated, broken calendar, broken string, future far, future +1d -> 0 clear across ALL 4,928 blocks!
      for (const [m, expectBar, expectChecked] of [
        ['old577', /days old.*1 June? 2025.*not checked/i, /1 June? 2025/],
        ['undated', /missing.*not checked/i, /missing/i],
        ['broken_cal', /couldn't be read.*not checked/i, /invalid/i],
        ['broken_str', /couldn't be read.*not checked/i, /invalid/i],
        ['future_far', /future.*1 June? 2027.*not checked/i, /1 June? 2027/],
        ['future_1d', new RegExp(`future.*${plainRe(TOMORROW)}.*not checked`, 'i'), new RegExp(plainRe(TOMORROW))],
      ]) {
        const { info, pageErrs } = await auditTarget(target, m);
        ok(pageErrs.length === 0, `${target}/${m} pageErrors: ${pageErrs.join(' | ')}`);
        ok(info.n === WANT_N, `${target}/${m} expected ${WANT_N} blocks, got ${info.n}`);
        ok(info.clearN === 0, `${target}/${m} gave ${info.clearN} false green all-clears (must be 0!)`);
        ok(info.ncAllN >= 4900, `${target}/${m} expected almost all blocks to have notChecked layers, got ${info.ncAllN}`);
        ok(info.dealCount === 0 && info.standouts === 0, `${target}/${m} still gave deals=${info.dealCount} standouts=${info.standouts}`);
        ok(!info.probeRisksOkBox && /not checked/i.test(info.probeRisks || ''), `${target}/${m} probe block Risks gave okbox or missed not checked: ${info.probeRisks}`);
        ok(!info.probeDdOk && /not checked/i.test(info.probeDd || ''), `${target}/${m} probe block checklist gave ok chip or missed not checked: ${info.probeDd}`);
        ok(info.barShown && expectBar.test(info.barText), `${target}/${m} stateBar wrong: "${info.barText}"`);
        ok(expectChecked.test(info.hChecked), `${target}/${m} hChecked wrong: "${info.hChecked}"`);
        ok(!info.hasScannedToday && !info.hasInvalidDate && !info.hasPageChecksPassed, `${target}/${m} had bad text: today=${info.hasScannedToday} inv=${info.hasInvalidDate}`);
        ok(/not checked/i.test(info.dpList), `${target}/${m} dpList did not say not checked: "${info.dpList}"`);
      }

      // 2c. Expired listings (30 days old: >14d, <=180d): 0 clear, 0 deals/standouts, banner shown
      {
        const { info, pageErrs } = await auditTarget(target, 'old30');
        ok(pageErrs.length === 0, `${target}/old30 pageErrors: ${pageErrs.join(' | ')}`);
        ok(info.clearN === 0, `${target}/old30 gave ${info.clearN} false green all-clears (must be 0 when >14d old)`);
        ok(info.dealCount === 0 && info.standouts === 0, `${target}/old30 still gave deals=${info.dealCount} standouts=${info.standouts}`);
        ok(info.barShown && /(29|30) days old.*30 Nov 2026/i.test(info.barText), `${target}/old30 stateBar wrong: "${info.barText}"`);
        ok(!info.probeRisksOkBox && !info.probeDdOk, `${target}/old30 probe block still had green okbox/ok chip`);
      }

      // 2d. Partly missing state dataset (NSW with flood only -> fire & veg must be not checked)
      {
        const { info, pageErrs } = await auditTarget(target, 'partial_state');
        ok(pageErrs.length === 0, `${target}/partial_state pageErrors: ${pageErrs.join(' | ')}`);
        ok(info.clearN === 0, `${target}/partial_state gave ${info.clearN} false clears`);
        ok(!info.probeRisksOkBox && /bushfire and vegetation not checked/i.test(info.probeRisks || ''), `${target}/partial_state Risks wrong: ${info.probeRisks}`);
        ok(!info.probeDdOk && /bushfire and vegetation not checked/i.test(info.probeDd || ''), `${target}/partial_state checklist wrong: ${info.probeDd}`);
      }

      // 2e. Failed HTTP 500 AND Cut-off 50KB JSON -> 0 JS crashes, banner + Try again, no SCANNED TODAY, no Page checks passed
      for (const m of ['failed_500', 'cutoff_50k']) {
        const { info, pageErrs } = await auditTarget(target, m);
        const realAppErrs = pageErrs.filter(e => !(m === 'cutoff_50k' && /SyntaxError|Unexpected end of input|Invalid or unexpected token/i.test(e)));
        ok(realAppErrs.length === 0, `${target}/${m} app crashed with pageErrors: ${realAppErrs.join(' | ')}`);
        ok(info.barShown && /didn't load/i.test(info.barText), `${target}/${m} missing failed-load banner: "${info.barText}"`);
        ok(!info.hasScannedToday && !info.hasInvalidDate && !info.hasPageChecksPassed, `${target}/${m} showed bad static claims`);
        ok(/not loaded/i.test(info.hChecked) && /not loaded/i.test(info.dpWhen), `${target}/${m} hero/dpWhen did not say not loaded (hChecked="${info.hChecked}", dpWhen="${info.dpWhen}")`);
      }
    }

    // =========================================================================
    // 3. Synthetic per-block chk edge cases (broken/future/old/empty 'at' + failures)
    // =========================================================================
    mode = 'normal';
    await p.goto(`${base}/app/acreage.html`, { waitUntil: 'domcontentloaded' });
    await p.waitForFunction(n => window.AF_APP && AF_APP.L && AF_APP.L.length === n, WANT_N);
    const synthRes = await p.evaluate(tomorrow => {
      const base = AF_APP.byId['350030'];
      const cases = [
        ['fresh_at', { at: '2026-12-20' }, true],
        ['old_at_181d', { at: '2026-06-25' }, false],
        ['future_at_1d', { at: tomorrow }, false],
        ['future_at_yr', { at: '2027-06-01' }, false],
        ['broken_at_cal', { at: '2026-02-30' }, false],
        ['broken_at_str', { at: 'garbage' }, false],
        ['empty_at', { at: '' }, false],
        ['null_chk', null, false],
        ['failed_true', { failed: true }, false],
        ['failed_layer', { failed: ['flood'] }, false],
        ['fire_err', { fire_err: true }, false],
        ['veg_null', { veg: null }, false],
        ['flood_false', { flood: false }, false],
        ['stale_true', { stale: true }, false],
        ['err_msg', { err: 'timeout' }, false],
      ];
      const bad = [];
      for (const [name, chk, wantClear] of cases) {
        const clone = Object.assign({}, base, { chk });
        delete clone._ab; delete clone._pi;
        const a = AF_APP.assessBlock(clone);
        if (a.clear !== wantClear) bad.push(`${name}: got clear=${a.clear}, want ${wantClear} (nc="${a.ncText}")`);
      }
      return { total: cases.length, bad };
    }, TOMORROW);
    ok(synthRes.bad.length === 0, `Synthetic per-block chk failures: ${synthRes.bad.join('; ')}`);

    await ctx.close();
  } catch (e) {
    fails.push('stopped: ' + e.message);
  }
  if (b) await b.close();
  srv.close();
  if (fails.length) {
    console.log(`R5 PROOF FAILED (${fails.length} of ${checks}):\n - ` + fails.join('\n - '));
    process.exit(1);
  }
  console.log(`R5 PROOF PASSED: ${checks}/${checks} checks passed across all ${WANT_N} blocks on website & phone page`);
});
