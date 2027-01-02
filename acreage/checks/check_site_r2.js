// Extra check for the public website: hazards, deal badges, the light list, search links, no-price blocks and keyboard use.
//   node checks/check_site_r2.js SITE_DIR
// Works out what each block should say from the data file itself, then reads the pages. Run by hand with check_site_ux.js.
// No outside sites are contacted: map pictures are answered with a blank tile.
const {chromium}=require('playwright'),http=require('http'),fs=require('fs'),path=require('path');
const dir=process.argv[2];if(!dir){console.error('usage: node check_site_r2.js SITE_DIR');process.exit(2)}
const T={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.jpg':'image/jpeg','.webp':'image/webp','.woff2':'font/woff2'};
let block404=new Set(),edit={};
const srv=http.createServer((q,r)=>{const u=decodeURIComponent(q.url.split('?')[0]),f=path.join(dir,path.normalize(u));
  if(block404.has(u.slice(1))||!f.startsWith(path.join(dir,'/'))||!fs.existsSync(f)||fs.statSync(f).isDirectory()){r.writeHead(404);return r.end()}
  r.writeHead(200,{'Content-Type':T[path.extname(f)]||'application/octet-stream'});
  if(edit[u.slice(1)])return r.end(edit[u.slice(1)](fs.readFileSync(f,'utf8')));fs.createReadStream(f).pipe(r)});
const TILE=Buffer.from('R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs=','base64');
const M=JSON.parse(fs.readFileSync(path.join(dir,'acreage-data.js'),'utf8').replace(/^[^{]*/,'').replace(/;\s*$/,''));
const short=v=>v>=1e6?'$'+(v>=1e7?(v/1e6).toFixed(0):(v/1e6).toFixed(2).replace(/\.?0+$/,''))+'M':'$'+Math.round(v/1e3)+'k';
let n=0;const fails=[],ok=(c,m)=>{n++;if(!c)fails.push(m)};
const live=M.listings.filter(x=>!x.uo),flood=x=>!!((x.chk||{}).flood||(x.flags||[]).includes('flood')||((x.gx||{}).bad||[]).includes('flood area')),
  fire=x=>!!((x.chk||{}).fire||((x.gx||{}).bad||[]).includes('bushfire prone')),
  any=x=>flood(x)||fire(x)||Object.keys(x.chk||{}).some(k=>k!=='ov'&&k!=='at')||((x.gx||{}).bad||[]).length>0||(x.flags||[]).length>0;   // chk.at is only the date the block was checked, not a hazard
srv.listen(0,'127.0.0.1',async()=>{const base=`http://127.0.0.1:${srv.address().port}/`,b=await chromium.launch();
 const page=async(w,h,opt={})=>{const c=await b.newContext({viewport:{width:w,height:h},serviceWorkers:opt.sw?'allow':'block'}),p=await c.newPage();p.errs=[];p.asked=[];
  p.on('pageerror',e=>p.errs.push(String(e)));p.on('request',r=>{if(r.url().startsWith(base))p.asked.push(r.url().slice(base.length).split('?')[0])});
  await c.route(u=>!u.href.startsWith(base)&&/^https?:/.test(u.protocol),r=>r.fulfill({status:200,contentType:'image/gif',body:TILE}));return p};
 const open=async(p,u)=>{await p.goto('about:blank');await p.goto(base+u);await p.waitForFunction(()=>window.ACREAGE_DATA&&!document.querySelector('#alist .sk'))};
 const qs=p=>new URL(p.url()).searchParams, count=p=>p.evaluate(()=>+document.getElementById('acount').textContent.split(' ')[0].replace(/,/g,''));
 const active=p=>p.evaluate(()=>{const a=document.activeElement;return a.id||a.tagName+':'+(a.getAttribute('href')||a.dataset.rc||a.textContent.slice(0,30))});
 try{
  // ---- 1. Compare and the chart count mapped hazards
  {const p=await page(1366,768);await open(p,'compare.html');
   const read=ids=>p.evaluate(ids=>{const o={},bt=document.createElement('button');document.body.appendChild(bt);
     const cell=(t,i)=>{const tr=[...document.querySelectorAll('.cmpt tbody tr')].find(r=>r.children[0].textContent.startsWith(t));return tr?tr.children[i].textContent:null};
     document.querySelector('#afCmpClear')&&document.querySelector('#afCmpClear').click();
     for(let k=0;k<ids.length;k+=3){const g=ids.slice(k,k+3);while(g.length<3)g.push(ids[g.length-1===0?1:0]);const z=[...new Set(g)];z.forEach(i=>{bt.dataset.c=i;bt.click()});
       const heads=[...document.querySelectorAll('.cmpt thead [data-c]')].map(e=>e.dataset.c);heads.forEach((id,i)=>o[id]=[cell('Things to check',i+1),cell('Mapped hazards',i+1)]);
       document.querySelector('#afCmpClear').click()}bt.remove();return o},ids);
   const ids=M.listings.map(x=>String(x.id)),r=await read(ids),got=Object.keys(r).length;
   ok(got>=live.length*.9,`Compare was read for only ${got} blocks`);
   const by={};M.listings.forEach(x=>by[x.id]=x);
   for(const [name,f,word] of [['flood',flood,/flood/i],['bushfire',fire,/bushfire/i]]){const xs=Object.keys(r).filter(i=>by[i]&&f(by[i]));
     const wrong=xs.filter(i=>/No major/.test(r[i][0])||!word.test(r[i][0])||!word.test(r[i][1]));ok(xs.length>100&&!wrong.length,`Compare misses ${name} on ${wrong.length} of ${xs.length}: ${wrong.slice(0,5)}`);console.log(`Compare: ${xs.length} ${name} blocks read, ${wrong.length} wrong`)}
   const clash=Object.keys(r).filter(i=>/No major/.test(r[i][0])&&(r[i][1]!=='None flagged'||(by[i]&&any(by[i]))));ok(!clash.length,`all-clear beside a hazard or flag: ${clash.slice(0,5)}`);
   ok(Object.values(r).some(v=>/No major/.test(v[0])),'no block gets the all-clear any more');
   const q=r['432626'];if(by['432626'])ok(q&&/Flood area/.test(q[0])&&/Flood area/.test(q[1]),'block 432626: '+q);
   ok(!p.errs.length,'compare: '+p.errs.slice(0,2));await p.context().close()}
  {const p=await page(1366,768);await open(p,'search.html');await p.click('#sumCharts');await p.waitForSelector('#aScatter svg');
   const groups=[...new Set(live.map(x=>x.s.toLowerCase()+' '+x.pc.slice(0,2)))].concat([...new Set(live.map(x=>x.s.toLowerCase()+' '+x.pc.slice(0,3)))],[...new Set(live.map(x=>x.s.toLowerCase()+' '+x.pc))]);
   const seen=await p.evaluate(gs=>{const o={},q=document.getElementById('aq'),leg={};for(const g of gs){q.value=g;q.dispatchEvent(new Event('input'));
     document.querySelectorAll('#aScatter .af-sc-dot').forEach(d=>o[d.dataset.sid]=[d.dataset.chk,d.getAttribute('fill')])}return o},groups);
   const hz=live.filter(x=>seen[x.id]&&(flood(x)||fire(x))),bad=hz.filter(x=>seen[x.id][0]!=='1'||seen[x.id][1]==='#0C7081');
   ok(hz.length>100&&!bad.length,`the chart shows ${bad.length} of ${hz.length} flood or fire blocks with no catch: ${bad.slice(0,4).map(x=>x.id)}`);console.log(`Chart: ${hz.length} flood or fire blocks read, ${bad.length} wrong`);
   await p.context().close()}
  // ---- 2. no deal badge at or above the likely sale price; Home picks are 90 days old at most
  for(const [w,h] of [[390,844],[800,1100],[1366,768]]){const p=await page(w,h);await open(p,'search.html?under-offer=yes');
   const r=await p.evaluate(()=>{const A=L5.app,d=document.createElement('div');return A.L.map(x=>{d.innerHTML=A.row(x);return [String(x.id),d.innerText||d.textContent,x.p,x.fair]})});
   const wrong=r.filter(([i,t,pp,f])=>pp&&f&&(pp>=f||short(pp)===short(f))&&/Great deal|Good deal|Standout/.test(t));ok(r.length>2000&&!wrong.length,`${w}: ${wrong.length} cards call a block a deal at or above its likely sale price`);
   ok(r.some(x=>/Great deal/.test(x[1])),w+': no great deals left at all');
   await open(p,'index.html');const by={};M.listings.forEach(x=>by[x.id]=x);
   const ids=await p.evaluate(()=>[...document.querySelectorAll('#hStars a.pc,#hPath a.pc,#pins4 a')].map(a=>a.getAttribute('href').slice(7)));
   ok(ids.length>=6&&ids.every(i=>by[i]&&by[i].dom<=90&&!by[i].uo),`${w}: a Home pick is over 90 days old: ${ids.filter(i=>!by[i]||by[i].dom>90)}`);
   const top=await p.evaluate(()=>[...document.querySelectorAll('#hStars a.pc')].map(a=>a.getAttribute('href').slice(7)));ok(top.length>=3&&top.every(i=>by[i].p<by[i].fair&&by[i].gok),w+': a top pick asks its likely sale price or more');
   await open(p,'search.html?list=great');const g=await p.evaluate(()=>[...document.querySelectorAll('#alist .lc')].map(e=>e.dataset.bid));ok(g.length&&g.every(i=>by[i].p<by[i].fair),w+': the Great deals list holds a block asking its likely price or more');
   // guide wording and the block page
   await p.evaluate(()=>{location.hash='block-432626'});await p.waitForSelector('#bp h1');const err=Math.round(+(M.bt.median_abs_err*100).toFixed(4)),t=await p.evaluate(()=>document.querySelector('.bp-hero').innerText);
   const wantG=by['432626'].p?'it mostly follows the asking price':`half the results were more than ${err}% out`;ok(t.includes(wantG)&&!/% off/.test(t),w+': the block page top does not say what the likely price rests on');
   const cr=await p.evaluate(()=>{const n=c=>c.match(/[\d.]+/g).map(Number),l=c=>{const v=n(c).slice(0,3).map(x=>(x/=255)<=.03928?x/12.92:((x+.055)/1.055)**2.4);return .2126*v[0]+.7152*v[1]+.0722*v[2]},r=(a,b)=>(Math.max(a,b)+.05)/(Math.min(a,b)+.05);
    const bg=e=>{for(;e;e=e.parentElement){const c=getComputedStyle(e).backgroundColor,v=n(c);if(v.length<4||v[3]===1)return c}return 'rgb(255,255,255)'};
    return [...document.querySelectorAll('.bp-guide,.take .mini,.take h2')].map(e=>[e.className||'title',r(l(getComputedStyle(e).color),l(bg(e)))])});
   ok(cr.length>=2&&cr.every(c=>c[1]>=4.5),`${w}: text too faint on the block page: ${cr.filter(c=>c[1]<4.5)}`);
   ok(await p.evaluate(()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth),w+': block page runs off the side');
   ok(!(await p.textContent('#bp')).includes('spp.dsdilgp'),'dead link');ok(!p.errs.length,w+': '+p.errs.slice(0,2));
   await p.evaluate(()=>localStorage.setItem('acreage-cmp','["432626","434545","439883"]'));await open(p,'compare.html');ok((await p.textContent('.cmpt')).includes('mostly follows the asking price where there is one'),w+': Compare does not say what the likely price rests on');
   ok(/Flood area/.test(await p.textContent('.cmpt'))&&await p.evaluate(()=>[...document.querySelectorAll('.cmpt :is(td,th,textarea,.pill)')].filter(e=>e.offsetWidth).every(e=>{const r=e.getBoundingClientRect();const t=e.closest('.tablewrap').getBoundingClientRect();return r.left>=t.left-1&&r.right<=t.right+1})),w+': Compare cut off, or no flood warning');
   // menu links
   const small=await p.evaluate(()=>[...document.querySelectorAll('.top a:not(.brand),.top button,.bnav a')].filter(e=>e.offsetWidth&&e.getBoundingClientRect().height<43.5).map(e=>e.textContent));ok(!small.length,`${w}: menu links under 44 px: ${small}`);
   const hh=await p.evaluate(()=>Math.round(document.querySelector('.top').getBoundingClientRect().height));ok(hh<=(w<760?140:90),`${w}: the header is ${hh} px high`);
   await open(p,'search.html');await p.click('#sumCharts');await p.waitForSelector('#aScatter .af-sc-leg');ok(await p.evaluate(()=>{const l=document.querySelector('#aScatter .af-sc-leg'),r=l.getBoundingClientRect().right;return [...l.children].every(e=>e.getBoundingClientRect().right<=r+1)}),w+': the chart key runs out of its box');
   await p.context().close()}
  // ---- 3. shared or town-centre map points
  {const p=await page(1366,768);await open(p,'search.html');const cnt={};M.listings.forEach(x=>{if(x.lat&&!x.approx)cnt[x.lat+','+x.lng]=(cnt[x.lat+','+x.lng]||0)+1});
   const need=M.listings.filter(x=>x.lat&&!x.approx&&(cnt[x.lat+','+x.lng]>1||x.town&&x.town[1]<=1)).map(x=>String(x.id)).concat(['434545','400069'].filter(i=>M.listings.some(x=>x.id===i)));
   const has=await p.evaluate(()=>L5.app.L.filter(x=>/may be the town centre/.test(L5.blockAerial(x))).map(x=>String(x.id))),all=new Set(await p.evaluate(()=>L5.app.L.map(x=>String(x.id))));
   const miss=need.filter(i=>all.has(i)&&!has.includes(i));ok(need.length>100&&!miss.length,`${miss.length} shared or town-centre points are still called exact`);await p.context().close()}
  // ---- 4. the light list: same words on every card, map note and Compare row as the full file; fallback; mismatch
  {const words=async(p,u)=>{await open(p,u);return p.evaluate(()=>{const A=L5.app,d=document.createElement('div');return [!!ACREAGE_DATA.lite,A.L.map(x=>A.row(x)+[x.gs,x.ratio,x.first,x.rain,x.lots,x._pt].join('|'))]})};
   const p=await page(1366,768),[l1,a]=await words(p,'search.html');ok(l1,'Search did not start from the light list');ok(!p.asked.slice(0,p.asked.indexOf('acreage-list.js')).includes('acreage-data.js'),'the full file was asked for first');
   block404.add('acreage-list.js');const p2=await page(1366,768),[l2,c]=await words(p2,'search.html');ok(!l2,'no light list: the page did not use the full file');
   const diff=a.findIndex((t,i)=>t!==c[i]);ok(a.length===c.length&&a.length>2000&&diff<0,`cards differ between the light list and the full file at ${diff}`);console.log(`Light list: ${a.length} cards the same as from the full file`);
   ok(await p2.locator('#alist .lc').count()>=10&&!p2.errs.length,'no light list: Search is broken');await open(p2,'index.html');ok(await p2.locator('#hStars .pc').count()>=3,'no light list: Home is broken');
   block404.clear();edit['acreage-list.js']=()=>'/* no light list this time */';await open(p2,'search.html');ok(await p2.locator('#alist .lc').count()>=10,'an empty light list breaks Search');edit={};
   // block pages must come out the same whichever file the visit started with
   const some=M.listings.filter((x,i)=>i%167===0||['431858','430167','432626','434545','410521','434977','437715'].includes(x.id)).map(x=>String(x.id));
   const body=async(p)=>p.evaluate(ids=>ids.map(i=>{location.hash='block-'+i;dispatchEvent(new Event('hashchange'));return document.getElementById('bp').innerHTML.replace(/ data-seen="1"| data-on="1"/g,'').replace(/<img[^>]*data-t=[^>]*>/g,'').replace(/aer-in|aer-off/g,'')}),some);
   await open(p,'search.html');await p.evaluate(()=>{location.hash='block-432626'});await p.waitForSelector('#bp h1');ok(await p.evaluate(()=>!ACREAGE_DATA.lite&&ACREAGE_DATA.sold.length>1000),'opening a block did not bring in the full file');const b1=await body(p);
   block404.add('acreage-list.js');await open(p2,'search.html');const b2=await body(p2);block404.clear();const d2=b1.findIndex((t,i)=>t!==b2[i]);ok(b1.length>25&&d2<0&&b1.every(t=>t.length>5000),`block page ${some[d2]} differs when the visit starts from the light list`);console.log(`Block pages: ${b1.length} the same from both files`);
   ok(!p.errs.length,'light list: '+p.errs.slice(0,2));await p.context().close();await p2.context().close()}
  {const p=await page(390,844);edit['acreage-list.js']=t=>t.replace(/"scanned":"[^"]+"/,'"scanned":"2026-12-01T00:00+00:00"');await open(p,'search.html');await p.evaluate(()=>{location.hash='block-432626'});await p.waitForSelector('#bp h1');
   ok(await p.evaluate(()=>!ACREAGE_DATA.lite)&&(await p.evaluate(()=>ACREAGE_DATA.scanned))===M.scanned,'files from two scans were mixed');edit={};await p.context().close()}
  {const p=await page(390,844);await open(p,'search.html');block404.add('acreage-data.js');await p.evaluate(()=>{location.hash='block-432626'});await p.waitForSelector('#bp [data-full]');ok(/didn't load/.test(await p.textContent('#bp')),'no message when a block\'s details fail');
   block404.clear();await p.click('#bp [data-full]');await p.waitForSelector('#bp h1');await p.context().close()}
  {const p=await page(1366,768);await open(p,'index.html');await p.click('#dnav [data-v="insights"]');await p.waitForFunction(()=>document.querySelectorAll('#tsold tr').length>=50&&document.querySelectorAll('#atable tr').length>5&&!document.getElementById('nswpanel').hidden);
   await open(p,'tools.html');await p.click('#sampleBtn');ok(/Likely sale price/.test(await p.textContent('#cResult')),'Check a listing is broken');ok(!p.errs.length,'insights and tools: '+p.errs.slice(0,2));await p.context().close()}
  // ---- 5. search links, Town + state, no-price blocks, limits that clash
  {const p=await page(1366,768);await open(p,'search.html');await p.fill('#aq','Stanthorpe, QLD');await p.keyboard.press('Enter');await p.selectOption('#amax','500000');await p.selectOption('#asort','p');await p.click('[data-rc="water"]');
   const q=qs(p);ok(q.get('town')==='Stanthorpe'&&q.get('km')==='50'&&q.get('max-price')==='500000'&&q.get('sort')==='p'&&q.get('has')==='water','the address does not hold the search: '+p.url());const c1=await count(p);ok(c1>0,'"Stanthorpe, QLD" finds nothing');
   const p2=await page(390,844);await p2.goto(p.url());await p2.waitForSelector('#alist .lc');ok(await count(p2)===c1&&await p2.inputValue('#amax')==='500000'&&await p2.inputValue('#aq')==='Stanthorpe','a sent link opens a different search');
   await p2.click('#alist .lc-t a');await p2.waitForSelector('#bp h1');await p2.goBack();await p2.waitForSelector('#v-search:not([hidden])');ok(qs(p2).get('max-price')==='500000','Back lost the search from the address');await p2.context().close();
   await open(p,'search.html?max-price=77&state=XX&sort=%3Cb%3E&town=%3Cimg%20src%3Dx%3E');ok(!p.errs.length&&await p.locator('#v-search img[src="x"]').count()===0,'a damaged link breaks the page');
   for(const t of ['Stanthorpe QLD','stanthorpe qld 4380','Stanthorpe']){await open(p,'search.html');await p.fill('#aq',t);await p.keyboard.press('Enter');ok(await count(p)>0,`"${t}" finds nothing`)}
   await open(p,'search.html?max-price=500000');const none=live.filter(x=>!x.p).length,note=await p.textContent('.npn');const shown=+note.replace(/,/g,'').match(/\d+/)[0];ok(/hidden/.test(note)&&Math.abs(shown-none)<=none*.05,`no-price note says ${shown}, the data has ${none} ads`);
   const before=await count(p);await p.click('[data-np]');ok(await count(p)===before+shown&&/included/.test(await p.textContent('.npn'))&&qs(p).get('no-price')==='yes','Show them did not add the no-price blocks');ok(await p.evaluate(()=>document.activeElement.hasAttribute('data-np')),'the no-price button lost the keyboard place');
   await p.click('[data-np]');ok(await count(p)===before,'Hide them did not take them off');await open(p,'search.html');
   await open(p,'search.html?min-price=1000000&max-price=200000&min-acres=500&max-acres=20');const e=await p.textContent('#alist');ok(/lowest price is above your highest/.test(e)&&/smallest size is above your biggest/.test(e),'clashing limits are not explained');
   await open(p,'search.html');await p.click('#fBtn').catch(()=>{});await p.evaluate(()=>document.querySelector('[data-fx="all"]')&&document.querySelector('[data-fx="all"]').click());ok(p.url()===base+'search.html','a cleared search leaves words in the address: '+p.url());
   await p.click('#dnav [data-v="home"]');await p.fill('#hq','Stanthorpe, QLD');await p.selectOption('#hmax','500000');await p.keyboard.press('Tab');await p.click('#go4');ok(qs(p).get('town')==='Stanthorpe'&&qs(p).get('max-price')==='500000','the Home search does not reach the address');ok(!p.errs.length,'search links: '+p.errs.slice(0,2));await p.context().close()}
  // ---- 6. keyboard
  for(const w of [390,800,1366]){const p=await page(w,900);await open(p,'index.html');for(const id of ['hq','hmax']){await p.focus('#'+id);ok(await p.evaluate(id=>{const s=getComputedStyle(document.getElementById(id).closest('label'));return s.outlineStyle==='solid'&&parseFloat(s.outlineWidth)>=2},id),`${w}: no focus ring on #${id}`)}
   await open(p,'search.html?max-price=500000&min-acres=20');await p.focus('#fActive [data-fx="amin"]');await p.keyboard.press('Enter');ok(await active(p)==='acount',`${w}: taking off a filter loses the place (${await active(p)})`);
   await p.focus('[data-rc="water"]');await p.keyboard.press('Enter');ok(await p.evaluate(()=>document.activeElement.dataset.rc==='water'),w+': a chip loses the place');
   const href=await p.getAttribute('#alist .lc-t a','href');await p.focus('#alist .lc-t a');await p.keyboard.press('Enter');await p.waitForSelector('#bp h1');await p.waitForFunction(()=>document.activeElement.tagName==='H1',null,{timeout:4000}).catch(()=>{});ok((await active(p)).startsWith('H1'),`${w}: a block does not open on its title (${await active(p)})`);
   await p.goBack();await p.waitForSelector('#v-search:not([hidden])');ok((await active(p)).includes(href),`${w}: Back does not return to the card (${await active(p)})`);await p.context().close()}
  // ---- 7. offline: every page opens, visited or not
  {const p=await page(390,844,{sw:1});await open(p,'index.html');await p.evaluate(async()=>{for(let i=0;i<300;i++){const c=await caches.open('acreage-site-1');if(navigator.serviceWorker.controller&&await c.match('acreage-data.js')&&await c.match('acreage-list.js')&&await c.match('index.html'))return;await new Promise(r=>setTimeout(r,200))}throw Error('no offline copy after a minute')});
   await p.context().setOffline(true);for(const [f,v] of [['index','home'],['search','search'],['saved','saved'],['insights','insights'],['tools','more'],['how','how'],['compare','compare']]){await p.goto(base+f+'.html');await p.waitForFunction(()=>window.ACREAGE_DATA);await p.waitForTimeout(300);ok(await p.evaluate(v=>!document.getElementById('v-'+v).hidden&&[...document.querySelectorAll('section.view')].filter(s=>!s.hidden).length===1,v),'offline: '+f+' does not open')}
   await p.goto(base+'search.html');await p.waitForSelector('#alist .lc');await p.click('#alist .lc-t a');await p.waitForSelector('#bp h1');ok(await p.locator('#bp .bsec').count()>=8,'offline: a block does not open');await p.context().close()}
 }catch(e){fails.push('stopped: '+e.message)}
 await b.close();srv.close();
 if(fails.length){console.log(`ROUND 2 CHECK FAILED: ${fails.length} of ${n}\n - `+fails.join('\n - '));process.exit(1)}
 console.log(`ROUND 2 CHECK PASSED: ${n} checks`)});
