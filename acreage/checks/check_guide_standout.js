// Extra check: what the price guide claims, and that no Standout or top pick has an unchecked map.
//   node checks/check_guide_standout.js SITE_DIR [PATH_TO_ACREAGE_HTML]
// The wording is checked on the website and the phone page, in every tab of a block page, open or not.
// Works from today's data alone, no fixed block numbers. All outside sites are blocked.
const {chromium}=require('playwright'),http=require('http'),fs=require('fs'),path=require('path');
const dir=process.argv[2];if(!dir){console.error('usage: node check_guide_standout.js SITE_DIR');process.exit(2)}
const app=path.resolve(process.argv[3]||path.join(__dirname,'..','acreage.html')),appDir=path.dirname(app);
const T={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.json':'application/json','.jpg':'image/jpeg','.webp':'image/webp','.woff2':'font/woff2'};
const M=JSON.parse(fs.readFileSync(path.join(dir,'acreage-data.js'),'utf8').replace(/^[^{]*/,'').replace(/;\s*$/,''));
const fails=[];let n=0;const ok=(c,m)=>{n++;if(!c)fails.push(m)};
// the rule worked out again from the raw data, not with the page's own code
const at=r=>r.lat+','+r.lng,cnt={},lay={},full={};
M.listings.forEach(r=>{if(r.lat&&!r.approx)cnt[at(r)]=(cnt[at(r)]||0)+1});
const sure=r=>!!(r.chk&&r.lat&&!r.approx&&cnt[at(r)]===1&&!(r.town&&r.town[1]<=1)&&r.id!=='400069');
M.listings.filter(sure).forEach(r=>['flood','fire','veg'].forEach(k=>{if(r.chk[k])(lay[r.s]=lay[r.s]||new Set()).add(k)}));
M.listings.forEach(r=>full[r.id]=sure(r)&&!!lay[r.s]&&lay[r.s].size===3);
const miss=Math.round(+(M.bt.median_abs_err*100).toFixed(4));
const srv=http.createServer((q,r)=>{const u=decodeURIComponent(q.url.split('?')[0]),root=u.startsWith('/app/')?appDir:dir,f=path.join(root,path.normalize(u.replace(/^\/app\//,'/')));
  if(!f.startsWith(path.join(root,'/'))||!fs.existsSync(f)||fs.statSync(f).isDirectory()){r.writeHead(404);return r.end()}
  r.writeHead(200,{'Content-Type':T[path.extname(f)]||'application/octet-stream'});fs.createReadStream(f).pipe(r)});
// the old claim, and the old lines that went with it, must be gone from the files themselves, so no hidden part can still hold them
const STALE=[[/typically[^<>`"]{0,80}% off/i,'"typically about N% off"'],[/12 most similar blocks, real sales counted first/i,'"12 most similar blocks, real sales counted first"'],
  [/Within 20% for \$\{[^`]{0,160}on sales it hadn't seen/,'the old Accuracy row'],[/half sold within \d+% of the likely sale price/i,'the old "half sold within" line'],
  [/On recent sales it hadn't seen, it came within/i,'the old answer to "How accurate is the likely sale price?"']];
const stale=(t,w)=>STALE.forEach(([re,s])=>ok(!re.test(t),`${w} still has ${s}`));
[...fs.readdirSync(dir).filter(f=>f.endsWith('.html')).map(f=>path.join(dir,f)),app].forEach(f=>stale(fs.readFileSync(f,'utf8'),path.basename(f)));
srv.listen(0,'127.0.0.1',async()=>{const base=`http://127.0.0.1:${srv.address().port}/`;let b;
 try{b=await chromium.launch();
  // the plain answer on the phone page says what the price follows and what the test left out
  const faq=(fs.readFileSync(app,'utf8').match(/How accurate is the likely sale price\?<\/summary>([\s\S]*?)<\/details>/)||['',''])[1];
  ok(/mostly follows that price, so it is not a separate valuation/.test(faq)&&/Without one, it comes from similar blocks alone/.test(faq),'the phone page answer to "How accurate is the likely sale price?" does not say what the price follows');
  // open every tab in turn and read the Accuracy row where a reader finds it
  const workings=async(p,x,w)=>{const tabs=await p.locator('#bp [data-tab]').count();let seen='';
    for(let i=0;i<tabs;i++){await p.locator('#bp [data-tab]').nth(i).evaluate(e=>e.click());await p.waitForTimeout(60);const t=await p.evaluate(()=>{document.querySelectorAll('#bp details').forEach(d=>d.open=true);return document.querySelector('#bp').innerText});stale(t,`${w} block ${x.id} tab ${i+1}`);if(/similar blocks alone was more than/.test(t))seen=t}
    ok(seen,`${w}: block ${x.id} has no Accuracy row saying what was tested`);
    ok(/The likely sale price here mostly follows the asking price, which this test left out/.test(seen)===!!x.p,`${w}: block ${x.id} Accuracy row ${x.p?"doesn't say":'wrongly says'} the price follows the asking price`)};
  for(const [w,h] of [[390,844],[1366,900]]){
   const c=await b.newContext({viewport:{width:w,height:h}}),p=await c.newPage(),errs=[];p.on('pageerror',e=>errs.push(String(e)));
   await p.route('**/*',r=>r.request().url().startsWith(base)?r.continue():r.abort());
   const go=async u=>{await p.goto('about:blank');await p.goto(base+u);await p.waitForFunction(()=>(window.ACREAGE_DATA||{}).listings,null,{timeout:30000});await p.waitForTimeout(400)};
   await go('index.html');
   const top=await p.evaluate(()=>({ids:window.AF_TOP,text:document.querySelector('#hStars').innerText}));
   ok(top.ids.every(i=>full[i]),`${w}: a top pick has an unchecked map: ${top.ids.filter(i=>!full[i])}`);
   ok(!/not checked/i.test(top.text),`${w}: a top pick card says "not checked"`);
   ok(!/% off/.test(top.text),`${w}: a top pick card still says "% off"`);
   await go('search.html?list=star');
   const st=await p.evaluate(()=>({stars:window.ACREAGE_DATA.listings.filter(x=>x.gstar).map(x=>x.id),list:document.querySelector('#alist').innerText}));
   ok(st.stars.every(i=>full[i]),`${w}: a Standout has an unchecked map: ${st.stars.filter(i=>!full[i])}`);
   if(!st.stars.length)ok(/No Standouts right now/.test(st.list)&&/maps haven't all been checked/.test(st.list),`${w}: an empty Standout list does not say why`);
   const live=M.listings.filter(x=>!x.uo&&!x.sold&&x.fair&&/^\d+$/.test(x.id)),ask=live.find(x=>x.p),none=live.find(x=>!x.p);
   for(const [x,want] of [[ask,'mostly follows the asking price'],[none,`half the results were more than ${miss}% out`]]){
     if(!x)continue;await go('search.html#block-'+x.id);await p.waitForSelector('#bp .bp-guide',{state:'attached',timeout:30000});
     const t=await p.evaluate(()=>document.querySelector('#bp').textContent);
     ok(t.includes(want),`${w}: block ${x.id} guide does not say "${want}"`);ok(!/typically (about )?\d+% off/.test(t),`${w}: block ${x.id} still says "% off"`);
     await workings(p,x,`${w}: website`);
     ok(await p.evaluate(()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth+1),`${w}: block ${x.id} runs off the side`);
     if(process.env.SHOTS)await p.screenshot({path:path.join(process.env.SHOTS,`${w}_${x.p?'ask':'noask'}.png`)})}
   await go('app/'+path.basename(app));
   for(const [x,want] of [[ask,'mostly follows the asking price'],[none,`half the results were more than ${miss}% out`]]){
     if(!x)continue;await p.evaluate(i=>{location.hash='block-'+i},x.id);await p.waitForFunction(i=>location.hash==='#block-'+i&&document.querySelector('#bp .bp-guide'),x.id,{timeout:30000});await p.waitForTimeout(200);
     const t=await p.evaluate(()=>document.querySelector('#bp').textContent);ok(t.includes(want),`${w}: phone page block ${x.id} guide does not say "${want}"`);await workings(p,x,`${w}: phone page`);
     ok(await p.evaluate(()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth+1),`${w}: phone page block ${x.id} runs off the side`)}
   // the test result must be the same number wherever it is given, on both pages
   const charts={};
   for(const u of ['app/'+path.basename(app)+'#home','insights.html','how.html']){await go(u);
     await p.evaluate(()=>document.querySelectorAll('details').forEach(d=>d.open=true));if(u!=='how.html')await p.waitForFunction(()=>[...document.querySelectorAll('.kv')].some(e=>/Half were out by more than/.test(e.textContent)),null,{timeout:15000}).catch(()=>{});await p.waitForTimeout(300);   // the charts are drawn a moment after the page opens
     const [g,chart]=await p.evaluate(()=>{const c=document.body.cloneNode(true);c.querySelectorAll('script,style').forEach(e=>e.remove());return [[...c.textContent.matchAll(/(?:Half were out by more than|results were more than|alone was more than)\s*(\d+)%/g)].map(m=>+m[1]),/Half were out by more than\s*\d/.test(c.textContent)]});if(chart)charts[u.startsWith('app/')?'phone page':'website']=1;
     ok(g.length&&g.every(v=>v===miss),`${w}: ${u} gives the test result as ${g}%, should be ${miss}% each time`)}
   for(const k of ['website','phone page'])ok(charts[k],`${w}: the accuracy chart never showed on the ${k}`);
   if(process.env.SHOTS){await go('search.html?list=star');await p.screenshot({path:path.join(process.env.SHOTS,`${w}_star.png`)});await go('index.html');await p.locator('#hPicks').scrollIntoViewIfNeeded();await p.waitForTimeout(300);await p.screenshot({path:path.join(process.env.SHOTS,`${w}_home.png`)})}
   ok(!errs.length,`${w}: ${errs.slice(0,2)}`);await c.close()}
 }catch(e){fails.push(e.message)}
 if(b)await b.close();srv.close();
 if(fails.length){console.log('GUIDE AND STANDOUT CHECK FAILED:\n - '+fails.join('\n - '));process.exit(1)}
 console.log(`GUIDE AND STANDOUT CHECK PASSED: ${n} checks`)});
