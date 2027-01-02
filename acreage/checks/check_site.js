// Release check for the public website built by build_site.py. Exits 1 (and prints why) if anything is broken.
//   node checks/check_site.js SITE_DIR
// Opens all seven pages at phone and laptop size: no script errors, the right screen shows, nothing runs off the side,
// lists and pins are there, a block opens, and old links such as index.html#search still work.
const {chromium,devices}=require('playwright'),http=require('http'),fs=require('fs'),path=require('path');
const dir=process.argv[2]; if(!dir){console.error('usage: node check_site.js SITE_DIR');process.exit(2)}
const TYPES={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.jpg':'image/jpeg','.woff2':'font/woff2'};
const fails=[],ok=(c,m)=>{if(!c)fails.push(m)};
const srv=http.createServer((q,r)=>{const f=path.join(dir,path.normalize(decodeURIComponent(q.url.split('?')[0])));
  if(!f.startsWith(path.join(dir,'/'))||!fs.existsSync(f)||fs.statSync(f).isDirectory()){r.writeHead(404);return r.end()}
  r.writeHead(200,{'Content-Type':TYPES[path.extname(f)]||'application/octet-stream'});fs.createReadStream(f).pipe(r)});
srv.listen(0,'127.0.0.1',async()=>{const base=`http://127.0.0.1:${srv.address().port}/`;let b;
 try{b=await chromium.launch();
  for(const [label,ctx] of [['phone',{...devices['Pixel 5']}],['laptop',{viewport:{width:1280,height:900}}]]){
    const c=await b.newContext(ctx),p=await c.newPage(),errs=[];p.on('pageerror',e=>errs.push(String(e)));
    p.on('response',r=>{if(r.status()===404&&r.url().startsWith(base)&&!r.url().endsWith('favicon.ico'))errs.push('missing file '+r.url().slice(base.length))});
    const open=async(u,v)=>{await p.goto('about:blank');await p.goto(base+u);
      try{await p.waitForFunction(v=>{const s=document.getElementById('v-'+v);return s&&!s.hidden&&(window.ACREAGE_DATA||{}).listings},v,{timeout:30000})}catch(e){fails.push(`${label}: ${u} didn't show the ${v} screen`)}
      await p.waitForTimeout(300);ok(await p.evaluate(()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth+1),`${label}: ${u} runs off the side`)};
    for(const [u,v] of [['index.html','home'],['search.html','search'],['saved.html','saved'],['insights.html','insights'],['tools.html','more'],['how.html','how'],['compare.html','compare'],['index.html#search','search'],['index.html#insights','insights']])await open(u,v);
    await open('search.html','search');
    ok(await p.evaluate(()=>ACREAGE_DATA.listings.length)>=2000,`${label}: fewer than 2,000 listings`);
    ok(await p.locator('#v-search .ri').count()>=10,`${label}: Search shows too few rows`);
    await p.click('[data-sv="map"]');await p.waitForTimeout(500);ok(await p.evaluate(()=>document.querySelectorAll('#amap circle').length)>=100,`${label}: the map has too few pins`);
    await open('index.html','home');
    // no top picks is fine on a day with none, but the page must say so: a blank area is a fault
    const picks=await p.evaluate(()=>{const e=document.querySelector('#hStars');return{n:e?[...e.querySelectorAll('a.pc')].filter(a=>a.textContent.trim()).length:0,said:e?e.textContent:''}});
    ok(picks.n>=1||/No top picks right now/.test(picks.said),`${label}: no top picks on Home, and it doesn't say so`);
    if(picks.n)await p.click('#hStars a.pc');else await p.evaluate(()=>{const x=window.ACREAGE_DATA.listings.find(x=>!x.uo&&!x.sold&&x.p&&x.fair);location.href='search.html#block-'+x.id});
    try{await p.waitForSelector('#bp .bsec',{state:'attached',timeout:30000})}catch(e){}   // the block's details come from the full data file
    ok(await p.evaluate(()=>location.hash.startsWith('#block-')&&document.querySelectorAll('#bp .bsec').length>=8&&!!document.querySelector('#bp .actbar a.go[href^="http"]')),`${label}: a top pick didn't open its block page`);
    ok(!errs.length,`${label}: ${errs.slice(0,3).join(' | ')}`);await c.close()}
 }catch(e){fails.push(e.message)}
 if(b)await b.close();srv.close();
 if(fails.length){console.log('SITE CHECK FAILED:\n - '+fails.join('\n - '));process.exit(1)}
 console.log('SITE CHECK PASSED')});
