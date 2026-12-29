// Extra check for the public website built by build_site.py: how it reads and behaves, not just that it opens.
//   node checks/check_site_ux.js SITE_DIR
// Phone 390, tablet 800, laptop 1366. No outside sites are contacted: map pictures are answered with a blank tile.
// Run it by hand after changing site.html. The daily publish still uses check_site.js only.
const {chromium}=require('playwright'),http=require('http'),fs=require('fs'),path=require('path'),zlib=require('zlib');
const dir=process.argv[2];if(!dir){console.error('usage: node check_site_ux.js SITE_DIR');process.exit(2)}
const T={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.jpg':'image/jpeg','.webp':'image/webp','.woff2':'font/woff2'};
const srv=http.createServer((q,r)=>{const f=path.join(dir,path.normalize(decodeURIComponent(q.url.split('?')[0])));
  if(!f.startsWith(path.join(dir,'/'))||!fs.existsSync(f)||fs.statSync(f).isDirectory()){r.writeHead(404);return r.end()}
  r.writeHead(200,{'Content-Type':T[path.extname(f)]||'application/octet-stream'});fs.createReadStream(f).pipe(r)});
const TILE=Buffer.from('R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs=','base64');
let n=0;const fails=[],ok=(c,m)=>{n++;if(!c)fails.push(m)};
const PAGES=['index','search','saved','insights','tools','how','compare'];
srv.listen(0,'127.0.0.1',async()=>{const base=`http://127.0.0.1:${srv.address().port}/`,b=await chromium.launch();
 const outside=new Set();
 const page=async(w,h,opt={})=>{const c=await b.newContext({viewport:{width:w,height:h},serviceWorkers:opt.sw?'allow':'block'}),p=await c.newPage();p.errs=[];
  p.on('pageerror',e=>p.errs.push(String(e)));p.on('console',m=>{if(m.type()==='error'&&!opt.quiet)p.errs.push(m.text())});
  await c.route(u=>!u.href.startsWith(base)&&/^https?:/.test(u.protocol),r=>{outside.add(new URL(r.request().url()).host);r.fulfill({status:200,contentType:'image/gif',body:TILE})});return p};
 const open=async(p,u)=>{await p.goto(base+u);await p.waitForFunction(()=>window.ACREAGE_DATA&&!document.querySelector('#alist .sk'))};
 try{
  for(const [w,h,first] of [[390,844,620],[800,1100,700],[1366,768,700]]){const p=await page(w,h),at=m=>`${w}: ${m}`;
   for(const u of PAGES){await open(p,u+'.html');const r=await p.evaluate(()=>({sw:document.documentElement.scrollWidth,cw:document.documentElement.clientWidth,h1:[...document.querySelectorAll('h1')].filter(e=>e.offsetWidth).length,
      nest:document.querySelectorAll('a button,a [role=button],button a,a a').length}));
    ok(r.sw<=r.cw,at(u+' scrolls sideways'));ok(r.h1===1,at(`${u} shows ${r.h1} main headings, not 1`));ok(!r.nest,at(u+' has a button inside a link'))}
   // home
   await open(p,'index.html');ok(/\d.*rural blocks.*for sale across Australia/.test(await p.textContent('#hLede')),at('home does not say what the site is'));
   ok(await p.evaluate(()=>{const r=document.getElementById('go4').getBoundingClientRect();return r.bottom<innerHeight-48&&r.top>0}),at('the home search button is not on the first screen'));
   const band=await p.evaluate(()=>{const r=document.getElementById('h4').getBoundingClientRect();return [r.left,r.right,innerWidth]});ok(band[0]<=0&&band[1]>=band[2]-1,at('the home picture stops short of the edges'));
   ok(await p.evaluate(()=>document.body.innerText.includes('Scanned today'))===false,at('home claims "Scanned today" whatever the date'));
   // cards
   await open(p,'search.html');const y=await p.evaluate(()=>Math.round(document.querySelector('#alist .lc').getBoundingClientRect().top+scrollY));ok(y<=first,at(`the first listing starts ${y}px down (limit ${first})`));
   const cards=await p.evaluate(()=>{const by={};ACREAGE_DATA.listings.forEach(x=>by[x.id]=x);const short=v=>v>=1e6?'$'+(v>=1e7?(v/1e6).toFixed(0):(v/1e6).toFixed(2).replace(/\.?0+$/,''))+'M':'$'+Math.round(v/1e3)+'k';
     return [...document.querySelectorAll('#alist .lc')].map(c=>{const x=by[c.dataset.bid],t=c.innerText;return {id:c.dataset.bid,price:c.querySelector('.lc-p b').textContent===(x.p?short(x.p):x.rough?'No set price':'Price on request'),sale:!x.fair||t.includes('Likely sale '+short(x.fair)),
       age:/For sale \d+ (day|month)|Listed today|not known/.test(t),save:!!c.querySelector('button[data-w]'),cmp:!!c.querySelector('button[data-c]')}})});
   ok(cards.length>=10&&cards.every(c=>c.price&&c.sale&&c.age&&c.save&&c.cmp),at('a card is missing its price, likely sale, time for sale, Save or Compare: '+JSON.stringify(cards.find(c=>!(c.price&&c.sale&&c.age&&c.save&&c.cmp)))));
   // save and compare from a card, with the keyboard
   await p.focus('#alist .lc button[data-w]');await p.keyboard.press('Enter');ok(await p.evaluate(()=>Object.keys(JSON.parse(localStorage['acreage-watch'])).length===1),at('Enter on Save did not save the block'));
   for(const i of [0,1,2]){await p.locator('#alist .lc button[data-c]').nth(i).focus();await p.keyboard.press(i?'Space':'Enter')}
   ok(await p.evaluate(()=>JSON.parse(localStorage['acreage-cmp']).length===3),at('Compare buttons did not pick 3 blocks by keyboard'));ok(await p.evaluate(()=>location.hash===''),at('pressing a card button also opened the block'));
   await open(p,'compare.html');await p.waitForSelector('.cmpt td');ok(await p.evaluate(()=>[...document.querySelectorAll('.cmpt td,.cmpt thead a')].every(e=>{const r=e.getBoundingClientRect();return r.left>=0&&r.right<=innerWidth+1})),at('a compared block is cut off'));
   ok(await p.locator('.cmpt tbody tr').count()===17,at('compare lost a row'));
   await open(p,'saved.html');ok(await p.locator('#watchList .lc').count()===1,at('the saved block is not on Saved'));
   await open(p,'search.html');await p.click('#alist .lc-t a');await p.waitForSelector('#bp h1');ok(await p.evaluate(()=>location.hash.startsWith('#block-')&&!!document.querySelector('#bp .ruler,#bp .take,#bp .bsec')&&!!document.querySelector('#bp .af-dd-brief')&&!document.querySelector('.tabp .af-dd-brief')),at('a card title did not open its full block page'));
   ok(!p.errs.length,at('script errors: '+p.errs.slice(0,3).join(' | ')));await p.context().close()}
  // filters
  {const p=await page(1366,768);await open(p,'search.html');const set=(id,v)=>p.selectOption('#'+id,v),cnt=()=>p.evaluate(()=>+document.getElementById('acount').textContent.replace(/\D.*$/,'').replace(/,/g,'')||+document.getElementById('acount').textContent.replace(/[^\d]/g,''));
   await set('apmin','300000');await set('amax','500000');await set('amin','20');await set('amaxa','100');
   const rows=await p.evaluate(()=>{const by={};ACREAGE_DATA.listings.forEach(x=>by[x.id]=x);return [...document.querySelectorAll('#alist .lc')].map(c=>by[c.dataset.bid]).map(x=>[x.p,x.a])});
   ok(rows.length>0&&rows.every(([v,a])=>v>=3e5&&v<=5e5&&a>=20&&a<=100),'price and size filters let the wrong blocks through');
   {const said=await p.evaluate(()=>document.querySelector('[data-q="great"] small').textContent);await p.click('[data-q="great"]');ok(await p.evaluate(()=>document.getElementById('acount').textContent.split(' ')[0])===said,'the Great deals chip counts blocks the filters leave out');await p.click('[data-q="all"]')}
   ok(await p.locator('#fActive .fx').count()===5,'the filters in use are not all listed');
   ok(await p.evaluate(()=>/Show [\d,]+ block/.test(document.getElementById('fDone').textContent)),'the results button does not say how many');
   await p.click('#fActive [data-fx="amax"]');ok(await p.inputValue('#amax')==='0','taking off a filter did not clear it');
   await set('apmin','1000000');await set('amax','200000');ok(/No blocks match/.test(await p.textContent('#alist'))&&await p.locator('#alist .em-a [data-fx]').count()>=1,'no match does not say which filter to take off');
   await p.locator('#alist .em-a [data-fx]').first().click();ok(await p.locator('#alist .lc').count()>0,'the suggested fix still shows nothing');
   await p.click('#fActive [data-fx="all"]');ok(await p.evaluate(()=>document.getElementById('fActive').hidden),'Reset all left a filter on');
   await p.click('.af-unit-top [data-unit="ha"]');ok(await p.evaluate(()=>/ ha$/.test(document.querySelector('#amin option[value="50"]').textContent)&&/ ha/.test(document.querySelector('#alist .lc-t').textContent)),'hectares did not reach the filters and cards');
   ok(await p.evaluate(()=>document.getElementById('aScatter').hidden),'the dot chart is drawn before it is asked for');
   await p.click('#sumCharts');await p.waitForSelector('#aScatter svg');await p.waitForTimeout(200);await p.locator('#aScatter .af-sc-pt').nth(20).focus();await p.keyboard.press('Enter');ok(await p.locator('#alist .af-card-hl').count()===1,'a dot did not jump to its card');
   await p.fill('#aq','Toowoomba');await p.waitForTimeout(900);ok(await p.isVisible('#sRangeR'),'the distance slider did not show for a town');ok(/Toowoomba/.test(await p.textContent('#acount')),'the town is not named beside the count');
   ok(!p.errs.length,'filters: '+p.errs.slice(0,3).join(' | '));await p.context().close()}
  // block page wording
  {const p=await page(1366,768);await open(p,'index.html');const id=await p.evaluate(()=>(ACREAGE_DATA.listings.find(x=>x.s==='VIC'&&x.p&&x.fair&&!x.uo&&Math.abs(x.fair/x.p-1)<.004)||{}).id);
   if(id){await p.evaluate(i=>{location.hash='block-'+i},id);await p.waitForSelector('#bp .ruler');ok(/about the same as asking/.test(await p.textContent('#bp .ruler')),'a likely sale equal to asking is not worded that way');ok(!/QLD Globe|SIX Maps/.test(await p.textContent('#bp .af-dd-links')),'a Victorian block links to other states\' maps')}
   ok(await p.evaluate(()=>document.getElementById('howAcc').textContent.includes(Math.round(+(ACREAGE_DATA.bt.within20*100).toFixed(4))+'%')),'the accuracy words do not match the latest test');await p.context().close()}
  // listings fail to load
  {const p=await page(390,844,{quiet:1});for(const f of ['data','list'])await p.route(`**/acreage-${f}.js`,r=>r.abort());for(const u of ['index','search']){await p.goto(base+u+'.html');await p.waitForSelector('#afRetry');ok(await p.isVisible('#afRetry'),u+': no Try again button when the listings fail');
     ok(!/\b0 (blocks|for sale)/.test(await p.evaluate(()=>document.body.innerText)),u+': shows noughts when the listings fail')}
   for(const f of ['data','list'])await p.unroute(`**/acreage-${f}.js`);await p.click('#afRetry');await p.waitForSelector('#alist .lc');ok(await p.evaluate(()=>document.getElementById('stateBar').hidden),'Try again did not recover');ok(!p.errs.length,'failed load: '+p.errs.join(' | '));await p.context().close()}
  // listings slow to load
  {const p=await page(390,844);let go;const gate=new Promise(r=>go=r);for(const f of ['data','list'])await p.route(`**/acreage-${f}.js`,async r=>{await gate;r.continue()});p.goto(base+'search.html').catch(()=>{});await p.waitForSelector('#alist .sk',{state:'visible'});
   ok(await p.isVisible('#v-search h1')&&/Loading/.test(await p.textContent('#acount')),'nothing useful shows while the listings load');go();await p.waitForSelector('#alist .lc');ok(!await p.locator('#alist .sk').count(),'placeholders stayed after loading');await p.context().close()}
  // old scan, and offline
  {const p=await page(390,844);const t=await(async()=>{await open(p,'index.html');return p.evaluate(()=>Date.parse(ACREAGE_DATA.scanned))})();
   await p.clock.install({time:t+36e5});await p.reload();await p.waitForFunction(()=>window.ACREAGE_DATA);ok(await p.evaluate(()=>document.getElementById('stateBar').hidden),'a fresh scan is called old');
   await p.clock.setFixedTime(t+6*864e5);await p.reload();await p.waitForSelector('#stateBar:not([hidden])');ok(/days old/.test(await p.textContent('#stateBar')),'an old scan is not called old');await p.context().close()}
  {const p=await page(390,844,{sw:1,quiet:1});await open(p,'index.html');await p.evaluate(async()=>{for(let i=0;i<300;i++){const c=await caches.open('acreage-site-1');if(navigator.serviceWorker.controller&&await c.match('acreage-data.js')&&await c.match('index.html'))return;await new Promise(r=>setTimeout(r,200))}});
   await open(p,'search.html');await p.context().setOffline(true);await p.goto(base+'search.html');await p.waitForSelector('#alist .lc');ok(/offline/.test(await p.textContent('#stateBar')),'offline: no message');ok(await p.locator('#alist .lc').count()>=10,'offline: no listings');
   const other=await p.evaluate(async()=>{const c=await caches.open('acreage-site-1');return (await c.keys()).filter(r=>new URL(r.url).origin!==location.origin).length});ok(!other,'the offline copy holds other sites\' files');await p.context().close()}
  ok(![...outside].some(h=>/googleapis|gstatic|analytics|doubleclick|facebook/.test(h)),'the site asks an outside font or tracking service: '+[...outside]);
 }catch(e){fails.push('stopped: '+e.message)}
 await b.close();srv.close();console.log([...outside].length?'Outside hosts asked (map pictures only): '+[...outside].join(', '):'');
 if(fails.length){console.log(`UX CHECK FAILED: ${fails.length} of ${n}\n - `+fails.join('\n - '));process.exit(1)}
 console.log(`UX CHECK PASSED: ${n} checks`)});
