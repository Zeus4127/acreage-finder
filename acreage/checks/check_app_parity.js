// Proof test: opens all 4,928 blocks on the phone page (acreage.html) and compares risk & price wording
// against the website's answer (built in SITE_DIR) with zero differences, plus offline & old-data upgrade checks.
//   node checks/check_app_parity.js SITE_DIR PATH_TO_ACREAGE_HTML
const os = require('os');
try { os.setPriority(os.constants.priority.PRIORITY_BELOW_NORMAL); } catch (e) {}
const { chromium } = require('playwright');
const http = require('http');
const fs = require('fs');
const path = require('path');

const siteDir = process.argv[2];
const appHtml = process.argv[3];
if (!siteDir || !appHtml) {
  console.error('usage: node check_app_parity.js SITE_DIR PATH_TO_ACREAGE_HTML');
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

const norm = s => String(s || '').replace(/\s+/g, ' ').trim();

const srv = http.createServer((q, r) => {
  const f = path.join(siteDir, path.normalize(decodeURIComponent(q.url.split('?')[0])));
  if (!f.startsWith(path.join(siteDir, path.sep)) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) {
    r.writeHead(404);
    return r.end();
  }
  r.writeHead(200, { 'Content-Type': TYPES[path.extname(f)] || 'application/octet-stream' });
  fs.createReadStream(f).pipe(r);
});

srv.listen(0, '127.0.0.1', async () => {
  const base = `http://127.0.0.1:${srv.address().port}/`;
  const fails = [];
  const stats = {};
  let b;
  try {
    b = await chromium.launch();

    // =========================================================================
    // PART 1: Collect Website ground-truth wording for ALL 4,928 shown blocks
    // =========================================================================
    const webCtx = await b.newContext({ viewport: { width: 1366, height: 820 } });
    await webCtx.route(u => !u.href.startsWith(base) && /^https?:/.test(u.protocol),
      r => r.fulfill({ status: 200, contentType: 'image/gif', body: TILE }));
    const wp = await webCtx.newPage();
    await wp.goto(base + 'compare.html');
    await wp.waitForFunction(() => window.ACREAGE_DATA && window.L5 && L5.app);
    // Hydrate full data file on website so all 4,928 blocks have complete fields
    await wp.evaluate(() => { location.hash = 'block-' + L5.app.L[0].id; });
    await wp.waitForFunction(() => !window.ACREAGE_DATA.lite && document.querySelector('#bp .bsec'));

    const webIds = await wp.evaluate(() => L5.app.L.map(x => String(x.id)));
    stats.webBlocks = webIds.length;

    // Website: block detail Risks + Checklist + Price + Verdict for every block
    const webDetail = {};
    for (let k = 0; k < webIds.length; k += 250) {
      Object.assign(webDetail, await wp.evaluate(ids => {
        const o = {};
        const n = s => String(s || '').replace(/\s+/g, ' ').trim();
        for (const id of ids) {
          history.replaceState(null, '', '#block-' + id);
          dispatchEvent(new Event('hashchange'));
          const x = L5.app.byId[id];
          const risksSec = [...document.querySelectorAll('#bp .bsec')]
            .find(e => /Risks to check/.test((e.querySelector('h3') || {}).textContent || ''));
          const risks = risksSec ? n(risksSec.textContent.replace(/^Risks to check\s*/, '')) : '';
          const ddChips = n((document.querySelector('#afDdBrief .af-dd-chips') || {}).textContent || '');
          const ddAsk = n((document.querySelectorAll('#afDdBrief .af-dd-kpi b')[1] || {}).textContent || '');
          const heroPrice = n((document.querySelector('#bp .bp-price b') || {}).textContent || '');
          const pills = [...document.querySelectorAll('#bp .bp-head .pills .pill')].map(e => n(e.textContent));
          const a = L5.app.assessBlock(x);
          const warn4 = n(L5.app.formatWarn(a, 4));
          const warn3 = n(L5.app.formatWarn(a, 3));
          o[id] = {
            heroPrice,
            ddAsk,
            verdictPill: pills[1] || '',
            hasStandout: pills.some(p => /Standout/.test(p)),
            risks,
            ddChips,
            warn4,
            warn3,
            clear: a.clear,
            hasCovLease: a.hasCovenantOrLease,
            uo: !!x.uo
          };
        }
        return o;
      }, webIds.slice(k, k + 250)));
    }

    // Website: Compare cells (Asking, Price verdict, Things to check, Mapped hazards) for every block
    await wp.goto(base + 'compare.html');
    await wp.waitForFunction(() => window.ACREAGE_DATA && window.L5 && L5.app);
    const webCmp = await wp.evaluate(ids => {
      const o = {}, n = s => String(s || '').replace(/\s+/g, ' ').trim();
      const bt = document.createElement('button'); document.body.appendChild(bt);
      const clr = () => { const c = document.querySelector('#afCmpClear'); c && c.click(); };
      clr();
      for (let k = 0; k < ids.length; k += 3) {
        const g = ids.slice(k, k + 3);
        while (g.length < 3) g.push(ids[g.length % ids.length]);
        [...new Set(g)].forEach(i => { bt.dataset.c = i; bt.click(); });
        const heads = [...document.querySelectorAll('.cmpt thead [data-c]')].map(e => e.dataset.c);
        const rowMap = {};
        document.querySelectorAll('.cmpt tbody tr').forEach(tr => {
          rowMap[n(tr.children[0].textContent)] = [...tr.children].slice(1).map(td => n(td.textContent));
        });
        heads.forEach((id, idx) => {
          o[id] = {
            ask: (rowMap['Asking'] || [])[idx] || '',
            verdict: (rowMap['Price verdict'] || [])[idx] || '',
            check: (rowMap['Things to check'] || [])[idx] || '',
            hazards: (rowMap['Mapped hazards'] || [])[idx] || ''
          };
        });
        clr();
      }
      bt.remove();
      return o;
    }, webIds);

    await webCtx.close();

    // =========================================================================
    // PART 2: Open ALL 4,928 blocks on the Phone Page (acreage.html) & compare
    // =========================================================================
    const appCtx = await b.newContext({ viewport: { width: 390, height: 844 } });
    const appOutside = new Set();
    await appCtx.route(/^https?:/, r => {
      appOutside.add(new URL(r.request().url()).host);
      r.abort();
    });
    const ap = await appCtx.newPage();
    const appErrs = [];
    ap.on('pageerror', e => appErrs.push(String(e)));

    const appUrl = 'file://' + path.resolve(appHtml);
    await ap.goto(appUrl, { waitUntil: 'domcontentloaded' });
    await ap.waitForFunction(() => window.ACREAGE_DATA && document.querySelectorAll('.ri').length > 0, { timeout: 30000 });

    const appIds = await ap.evaluate(() => (window.ACREAGE_DATA.listings || []).map(x => String(x.id)));
    stats.appBlocks = appIds.length;
    stats.appOutsideHosts = [...appOutside];

    if (appIds.length !== webIds.length) {
      fails.push(`Block count mismatch: phone page has ${appIds.length}, website has ${webIds.length}`);
    }

    // 2a. Open every single one of the 4,928 blocks on the phone page
    const appDetail = {};
    for (let k = 0; k < webIds.length; k += 250) {
      Object.assign(appDetail, await ap.evaluate(ids => {
        const o = {}, n = s => String(s || '').replace(/\s+/g, ' ').trim();
        for (const id of ids) {
          history.replaceState(null, '', '#block-' + id);
          dispatchEvent(new Event('hashchange'));
          const risksSec = [...document.querySelectorAll('#bp .bsec')]
            .find(e => /Risks to check/.test((e.querySelector('h3') || {}).textContent || ''));
          const risks = risksSec ? n(risksSec.textContent.replace(/^Risks to check\s*/, '')) : '';
          const ddChips = n((document.querySelector('#afDdBrief .af-dd-chips') || {}).textContent || '');
          const ddAsk = n((document.querySelectorAll('#afDdBrief .af-dd-kpi b')[1] || {}).textContent || '');
          const heroPrice = n((document.querySelector('#bp .bp-price b') || {}).textContent || '');
          const pills = [...document.querySelectorAll('#bp .bp-head .pills .pill')].map(e => n(e.textContent));
          o[id] = {
            heroPrice,
            ddAsk,
            verdictPill: pills[1] || '',
            hasStandout: pills.some(p => /Standout/.test(p)),
            risks,
            ddChips
          };
        }
        return o;
      }, webIds.slice(k, k + 250)));
    }

    // 2b. Compare view for all 4,928 blocks on the phone page
    const appCmp = await ap.evaluate(ids => {
      const o = {}, n = s => String(s || '').replace(/\s+/g, ' ').trim();
      history.replaceState(null, '', '#compare');
      dispatchEvent(new Event('hashchange'));
      for (let k = 0; k < ids.length; k += 3) {
        const g = ids.slice(k, k + 3);
        while (g.length < 3) g.push(ids[g.length % ids.length]);
        const uniq = [...new Set(g)];
        localStorage.setItem('acreage-cmp', JSON.stringify(uniq));
        // Trigger re-render via Compare toggle buttons or hashchange after syncing CMP
        // Use real click on [data-c] buttons to exercise live app state
        // First clear existing CMP by clicking every Remove button
        while (document.querySelector('.cmpt thead [data-c]')) {
          document.querySelector('.cmpt thead [data-c]').click();
        }
        const tmp = document.createElement('button');
        document.body.appendChild(tmp);
        uniq.forEach(i => { tmp.dataset.c = i; tmp.click(); });
        tmp.remove();
        const heads = [...document.querySelectorAll('.cmpt thead [data-c]')].map(e => e.dataset.c);
        const rowMap = {};
        document.querySelectorAll('.cmpt tbody tr').forEach(tr => {
          rowMap[n(tr.children[0].textContent)] = [...tr.children].slice(1).map(td => n(td.textContent));
        });
        heads.forEach((id, idx) => {
          o[id] = {
            ask: (rowMap['Asking'] || [])[idx] || '',
            verdict: (rowMap['Price verdict'] || [])[idx] || '',
            check: (rowMap['Things to check'] || rowMap['Read the catch first'] || [])[idx] || '',
            hazards: (rowMap['Mapped hazards'] || rowMap['Risks'] || [])[idx] || ''
          };
        });
      }
      while (document.querySelector('.cmpt thead [data-c]')) {
        document.querySelector('.cmpt thead [data-c]').click();
      }
      return o;
    }, webIds);

    // 2c. Search row & Home card parity across all 4,928 blocks (when AF_APP is exposed)
    const appRowCheck = await ap.evaluate(ids => {
      if (!window.AF_APP || !AF_APP.row) return { available: false };
      const o = {}, n = s => String(s || '').replace(/\s+/g, ' ').trim();
      const div = document.createElement('div');
      for (const id of ids) {
        const x = AF_APP.byId[id];
        if (!x) continue;
        div.innerHTML = AF_APP.row(x);
        const pMain = n((div.querySelector('.ri-p b') || {}).textContent || '');
        const pSuf = n((div.querySelector('.ri-pk') || {}).textContent || '');
        const fullP = pSuf ? pMain + ' ' + pSuf : pMain;
        const rc = div.querySelector('.ri-c');
        const warn = rc ? n(rc.textContent.replace(/^Check:\s*/, '')) : '';
        div.innerHTML = AF_APP.card(x);
        const pcP = n((div.querySelector('.pc-p b') || {}).textContent || '');
        const pcC = n((div.querySelector('.pc-c') || {}).textContent || '');
        o[id] = { rowPrice: fullP, rowWarn: warn, cardPrice: pcP, cardWarn: pcC };
      }
      return { available: true, o };
    }, webIds);

    // Diff every single one of the 4,928 blocks!
    const diffs = {
      heroPrice: [], ddAsk: [], verdictPill: [], standoutUO: [],
      risks: [], ddChips: [],
      cmpAsk: [], cmpVerdict: [], cmpCheck: [], cmpHazards: [],
      rowPrice: [], rowWarn: [], cardPrice: [], cardWarn: []
    };

    for (const id of webIds) {
      const w = webDetail[id], a = appDetail[id];
      const wc = webCmp[id], ac = appCmp[id];
      if (!a) { diffs.risks.push(`${id}: missing on phone page`); continue; }
      if (w.heroPrice !== a.heroPrice) diffs.heroPrice.push(`${id}: app="${a.heroPrice}" vs web="${w.heroPrice}"`);
      if (w.ddAsk !== a.ddAsk) diffs.ddAsk.push(`${id}: app="${a.ddAsk}" vs web="${w.ddAsk}"`);
      if (w.verdictPill !== a.verdictPill) diffs.verdictPill.push(`${id}: app="${a.verdictPill}" vs web="${w.verdictPill}"`);
      if (w.uo && a.hasStandout) diffs.standoutUO.push(`${id}: under-offer block has Standout pill`);
      if (w.risks !== a.risks) diffs.risks.push(`${id}: app="${a.risks.slice(0,90)}" vs web="${w.risks.slice(0,90)}"`);
      if (w.ddChips !== a.ddChips) diffs.ddChips.push(`${id}: app="${a.ddChips.slice(0,90)}" vs web="${w.ddChips.slice(0,90)}"`);
      if (!ac) { diffs.cmpCheck.push(`${id}: missing in Compare`); }
      else {
        if (wc.ask !== ac.ask) diffs.cmpAsk.push(`${id}: app="${ac.ask}" vs web="${wc.ask}"`);
        if (wc.verdict !== ac.verdict) diffs.cmpVerdict.push(`${id}: app="${ac.verdict}" vs web="${wc.verdict}"`);
        if (wc.check !== ac.check) diffs.cmpCheck.push(`${id}: app="${ac.check.slice(0,90)}" vs web="${wc.check.slice(0,90)}"`);
        if (wc.hazards !== ac.hazards) diffs.cmpHazards.push(`${id}: app="${ac.hazards.slice(0,90)}" vs web="${wc.hazards.slice(0,90)}"`);
      }
      if (appRowCheck.available) {
        const ar = appRowCheck.o[id];
        if (!ar) diffs.rowWarn.push(`${id}: missing row`);
        else {
          if (w.heroPrice !== ar.rowPrice) diffs.rowPrice.push(`${id}: app="${ar.rowPrice}" vs web="${w.heroPrice}"`);
          if (w.warn4 !== ar.rowWarn) diffs.rowWarn.push(`${id}: app="${ar.rowWarn.slice(0,80)}" vs web="${w.warn4.slice(0,80)}"`);
          if (w.heroPrice !== ar.cardPrice) diffs.cardPrice.push(`${id}: app="${ar.cardPrice}" vs web="${w.heroPrice}"`);
          if (w.warn3 !== ar.cardWarn) diffs.cardWarn.push(`${id}: app="${ar.cardWarn.slice(0,80)}" vs web="${w.warn3.slice(0,80)}"`);
        }
      }
    }

    stats.diffs = Object.fromEntries(Object.entries(diffs).map(([k, v]) => [k, v.length]));
    const totalDiffs = Object.values(diffs).reduce((s, v) => s + v.length, 0);
    stats.totalDiffs = totalDiffs;
    for (const [k, v] of Object.entries(diffs)) {
      if (v.length) fails.push(`${k}: ${v.length} differences (e.g. ${v.slice(0, 3).join(' | ')})`);
    }

    // 2d. Filter & For Lease & Scatter checks on the phone page
    const extraChecks = await ap.evaluate(() => {
      const issues = [];
      history.replaceState(null, '', '#search');
      dispatchEvent(new Event('hashchange'));
      // Check 6 For Lease blocks excluded by default and excluded by aclean/nocov even when agone=true
      const leaseIds = ['439088', '403244', '441735', '437045', '435715', '435714'];
      const ac = document.getElementById('aclean');
      const ag = document.getElementById('agone');
      const aq = document.getElementById('aq');
      // First verify none of the 6 show with default search (agone=false)
      ag.checked = false; ag.dispatchEvent(new Event('change'));
      ac.checked = false; ac.dispatchEvent(new Event('change'));
      for (const id of leaseIds) {
        const sub = (window.ACREAGE_DATA.listings.find(x => String(x.id) === id) || {}).sub || '';
        aq.value = sub; aq.dispatchEvent(new Event('input'));
        if (document.querySelector(`#alist [href="#block-${id}"]`)) issues.push('lease_live:' + id);
      }
      // Now tick agone=true AND aclean=true: none of the 6 lease blocks should leak
      ag.checked = true; ag.dispatchEvent(new Event('change'));
      ac.checked = true; ac.dispatchEvent(new Event('change'));
      for (const id of leaseIds) {
        const sub = (window.ACREAGE_DATA.listings.find(x => String(x.id) === id) || {}).sub || '';
        aq.value = sub; aq.dispatchEvent(new Event('input'));
        if (document.querySelector(`#alist [href="#block-${id}"]`)) issues.push('lease_aclean:' + id);
      }
      // Check manual CHK Crown lease / no-build / conservation blocks don't leak through aclean or nocov
      const manualIds = ['439254', '382323', '325905', '441884', '438629', '436617'];
      ag.checked = false; ag.dispatchEvent(new Event('change'));
      for (const id of manualIds) {
        const sub = (window.ACREAGE_DATA.listings.find(x => String(x.id) === id) || {}).sub || '';
        aq.value = sub; aq.dispatchEvent(new Event('input'));
        if (document.querySelector(`#alist [href="#block-${id}"]`)) issues.push('chk_aclean:' + id);
      }
      ac.checked = false; ac.dispatchEvent(new Event('change'));
      const ncOn = document.querySelector('[data-rc="nocov"]');
      if (ncOn) ncOn.click();
      for (const id of manualIds) {
        const sub = (window.ACREAGE_DATA.listings.find(x => String(x.id) === id) || {}).sub || '';
        aq.value = sub; aq.dispatchEvent(new Event('input'));
        if (document.querySelector(`#alist [href="#block-${id}"]`)) issues.push('chk_nocov:' + id);
      }
      const ncOff = document.querySelector('[data-rc="nocov"]');
      if (ncOff && ncOff.getAttribute('aria-pressed') === 'true') ncOff.click();
      // Check search text for "crown lease"
      aq.value = 'crown lease'; aq.dispatchEvent(new Event('input'));
      if (!document.querySelector('#alist [href="#block-439254"]')) issues.push('search_crown_lease_missing');
      // Check scatter chart data-chk on Moama 400069
      aq.value = 'Moama'; aq.dispatchEvent(new Event('input'));
      const dot400069 = document.querySelector('#aScatter .af-sc-dot[data-sid="400069"]');
      if (dot400069 && dot400069.dataset.chk !== '1') issues.push('scatter_400069_clean');
      aq.value = ''; aq.dispatchEvent(new Event('input'));
      return issues;
    });
    if (extraChecks.length) fails.push('Filter/search/scatter issues: ' + extraChecks.join(', '));
    if (appOutside.size > 0) fails.push('External hosts requested by phone page: ' + [...appOutside].join(', '));
    if (appErrs.length) fails.push('Phone page script errors: ' + appErrs.slice(0, 3).join(' | '));
    await appCtx.close();

    // =========================================================================
    // PART 3: Offline check on phone page
    // =========================================================================
    const offCtx = await b.newContext({ viewport: { width: 390, height: 844 } });
    await offCtx.setOffline(true);
    const op = await offCtx.newPage();
    const offErrs = [];
    op.on('pageerror', e => offErrs.push(String(e)));
    await op.goto(appUrl, { waitUntil: 'domcontentloaded' });
    await op.waitForFunction(() => window.ACREAGE_DATA && document.querySelectorAll('.ri').length > 0, { timeout: 30000 });
    const offInfo = await op.evaluate(() => {
      const bar = document.getElementById('stateBar');
      const barText = bar && !bar.hidden ? bar.textContent.trim() : '';
      history.replaceState(null, '', '#block-432626');
      dispatchEvent(new Event('hashchange'));
      return {
        n: (window.ACREAGE_DATA.listings || []).length,
        barText,
        bpSecs: document.querySelectorAll('#bp .bsec').length,
        hasFlood: /flood/i.test((document.getElementById('bp') || {}).textContent || '')
      };
    });
    stats.offline = offInfo;
    if (offInfo.n < 4000 || offInfo.bpSecs < 8 || !offInfo.hasFlood) fails.push('Offline block load failed: ' + JSON.stringify(offInfo));
    if (!/offline/i.test(offInfo.barText)) fails.push('Offline banner missing when navigator.onLine is false');
    if (offErrs.length) fails.push('Offline page errors: ' + offErrs.join(' | '));
    await offCtx.close();

    // =========================================================================
    // PART 4: Upgrade test with old saved data from 648fb2c
    // =========================================================================
    const upCtx = await b.newContext({ viewport: { width: 390, height: 844 } });
    await upCtx.route(/^https?:/, r => r.abort());
    const up = await upCtx.newPage();
    const upErrs = [];
    up.on('pageerror', e => upErrs.push(String(e)));
    // First load to set origin for file:// localStorage, seed old user data, then reload
    await up.goto(appUrl, { waitUntil: 'domcontentloaded' });
    await up.waitForFunction(() => window.ACREAGE_DATA && document.querySelectorAll('.ri').length > 0);
    await up.evaluate(() => {
      localStorage.clear();
      localStorage.setItem('acreage-watch', JSON.stringify({
        '432626': { p: 399000, d: '2026-12-20' },
        '439254': { p: 1650000, d: '2026-12-21' }
      }));
      localStorage.setItem('acreage-cmp', JSON.stringify(['432626', '439254']));
      localStorage.setItem('acreage-notes', JSON.stringify({ '432626': 'Check creek crossing after rain' }));
      localStorage.setItem('acreage-dd-chk', JSON.stringify({ '432626': { water: true, access: true } }));
      localStorage.setItem('acreageRules', JSON.stringify({ maxPrice: 800000, states: 'NSW QLD', noFlood: true }));
      localStorage.setItem('af-unit', 'ha');
      localStorage.setItem('af-look', JSON.stringify({ th: 'forest', cn: 'soft' }));
      localStorage.setItem('acreage-pref', JSON.stringify({
        tab: 'saved', preset: 'all', pv: 2, sv: 'list', rc: ['water', 'nocov'],
        sf: { as: 'QLD', amax: '500000', amin: '20', av: '', asort: 'gs', ahouse: false, aclean: true, agone: false }
      }));
    });
    await up.reload({ waitUntil: 'domcontentloaded' });
    await up.waitForFunction(() => window.ACREAGE_DATA && document.querySelectorAll('#watchList .ri').length === 2, { timeout: 30000 });
    const upRes = await up.evaluate(() => {
      const watchRows = document.querySelectorAll('#watchList .ri').length;
      const noteVal = (document.querySelector('[data-af-note="432626"]') || {}).value || '';
      const rMax = (document.getElementById('rMax') || {}).value || '';
      const rStates = (document.getElementById('rStates') || {}).value || '';
      const rNoFlood = !!(document.getElementById('rNoFlood') || {}).checked;
      const unitHa = document.querySelector('[data-unit="ha"]').getAttribute('aria-pressed') === 'true';
      const themeNavy = getComputedStyle(document.documentElement).getPropertyValue('--navy').trim();
      const cn = document.documentElement.dataset.cn || '';
      const asVal = (document.getElementById('as') || {}).value || '';
      const aclean = !!(document.getElementById('aclean') || {}).checked;
      history.replaceState(null, '', '#compare');
      dispatchEvent(new Event('hashchange'));
      const cmpCols = document.querySelectorAll('.cmpt thead [data-c]').length;
      history.replaceState(null, '', '#block-432626');
      dispatchEvent(new Event('hashchange'));
      const ddDone = document.querySelectorAll('#afDdBrief [data-dd-chk]:checked').length;
      const savedBtn = (document.querySelector('#bp .watch[data-w="432626"]') || {}).getAttribute('aria-pressed') === 'true';
      return { watchRows, noteVal, rMax, rStates, rNoFlood, unitHa, themeNavy, cn, asVal, aclean, cmpCols, ddDone, savedBtn };
    });
    stats.upgrade = upRes;
    if (upRes.watchRows !== 2 || upRes.noteVal !== 'Check creek crossing after rain' || upRes.rMax !== '800000' ||
        upRes.rStates !== 'NSW QLD' || !upRes.rNoFlood || !upRes.unitHa || upRes.themeNavy !== '#173B2E' ||
        upRes.cn !== 'soft' || upRes.asVal !== 'QLD' || !upRes.aclean || upRes.cmpCols !== 2 ||
        upRes.ddDone !== 2 || !upRes.savedBtn) {
      fails.push('Upgrade with old saved data lost state: ' + JSON.stringify(upRes));
    }
    if (upErrs.length) fails.push('Upgrade page errors: ' + upErrs.join(' | '));
    await upCtx.close();

  } catch (e) {
    fails.push('stopped: ' + e.message);
  }
  if (b) await b.close();
  srv.close();

  console.log('SUMMARY:', JSON.stringify(stats));
  if (fails.length) {
    console.log('APP PARITY CHECK FAILED:\n - ' + fails.join('\n - '));
    process.exit(1);
  }
  console.log(`APP PARITY CHECK PASSED: ${stats.appBlocks} blocks opened on phone page, 0 differences vs website, offline OK, old-data upgrade OK`);
});
