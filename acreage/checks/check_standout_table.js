// Runs one shared table of made-up listings (standout_table.json) through the website, the phone page and the phone alerts, and fails
// unless all three call exactly the same blocks Standouts. Then does the same with today's real listings.
// Also checks that an empty Standouts list says why on both pages.
//   node checks/check_standout_table.js SITE_DIR [PATH_TO_ACREAGE_HTML]
// Nothing is sent: the alerts write to a temporary folder, no ntfy topic is set, and outside sites are blocked.
const {chromium}=require('playwright'),http=require('http'),fs=require('fs'),os=require('os'),path=require('path'),{spawnSync}=require('child_process');
const dir=process.argv[2];if(!dir){console.error('usage: node check_standout_table.js SITE_DIR [ACREAGE_HTML]');process.exit(2)}
const app=path.resolve(process.argv[3]||path.join(__dirname,'..','acreage.html')),src=path.dirname(app);
const PY=process.env.PYTHON||(process.platform==='win32'?'python':'python3');
const read=f=>JSON.parse(fs.readFileSync(f,'utf8').replace(/^[^{]*/,'').replace(/;\s*$/,''));
const T=JSON.parse(fs.readFileSync(path.join(__dirname,'standout_table.json'),'utf8')),REAL=read(path.join(dir,'acreage-data.js')),NOW=Date.now();
const fails=[];let n=0;const ok=(c,m)=>{n++;if(!c)fails.push(m)},same=(a,b)=>[...a].sort().join()===[...b].sort().join();
// ---- the made-up listings
const when=v=>typeof v!=='string'?v:v.replace(/^@([+-]\d+)d(T?)$/,(m,d,t)=>{const s=new Date(NOW+d*864e5).toISOString();return t?s.slice(0,16)+'+00:00':s.slice(0,10)});
const chkOf=c=>c&&Object.fromEntries(Object.entries(c).map(([k,v])=>[k,when(v)]));
const day=d=>new Date(NOW-d*864e5).toISOString().slice(0,10);
const block=(id,i,o)=>{const s=o.s||'NSW',r={id,s,sub:'Testville',addr:`${100+i} Example Road, Testville ${s} 2999`,pc:'2999',a:50,pt:'$400,000',p:400000,uo:false,ct:'For Sale',type:'Lifestyle',
  u:'https://farmbuy.com/example-'+id,bed:0,feats:['creek','dam'],flags:[],desc:'',sold:false,lat:-32-i*.05,lng:148+i*.03,listed:day(10),dom:10,cuts:0,hist:[],town:['Testville',9],city:['Example City',60],
  rain:800,house:false,ppa:8000,first:day(10),fair:520000,cfair:560000,comps:12,lvl:'near50',cids:[],nsold:2,ratio:.7,v:'great',lo:500000,hi:650000,offer:372000,walk:400000,gs:70,
  gx:{town:['Testville',9],city:['Example City',60],path:[],bad:[]},gok:1,gstar:1,...o};if(r.chk==null)delete r.chk;return r};
const seeds=T.seeds.map((x,i)=>block('98000'+i,300+i,{s:x.s,chk:chkOf(x.chk),gok:0,gstar:0,v:'fair'}));
const rowsAll=T.rows.map((x,i)=>{const r=block(x.id,i,{...(x.set||{}),chk:chkOf(x.chk)});(x.drop||[]).forEach(k=>delete r[k]);return r});
const pack=(listings,scanned)=>({...REAL,scanned:scanned||new Date(NOW-36e5).toISOString(),listings,sold:[]});
const bad=new Set(T.rows.filter(x=>!x.want).map(x=>x.id)),SETS={
  table:pack([...seeds,...rowsAll]),
  waiting:pack([...seeds,...rowsAll.filter(r=>bad.has(r.id))]),
  oldscan:pack([...seeds,...rowsAll],new Date(NOW-30*864e5).toISOString()),
  real:null};
// ---- the alerts, run for real in a temporary folder
function alerts(D,label){
  const t=fs.mkdtempSync(path.join(os.tmpdir(),'af-alerts-'));
  try{fs.writeFileSync(path.join(t,'acreage-data.js'),'window.ACREAGE_DATA='+JSON.stringify(D)+';\n');fs.writeFileSync(path.join(t,'alerted.json'),JSON.stringify(D.listings.filter(r=>!r.gstar).map(r=>String(r.id))));fs.writeFileSync(path.join(t,'alert-rules.json'),'{}');
    // one alert already sent under the old rules, for a block that isn't a Standout
    fs.writeFileSync(path.join(t,'alerts-feed.json'),JSON.stringify({alerts:[{id:'979999',when:new Date(NOW-864e5).toISOString(),title:'⭐ Standout: Oldville NSW',text:'',url:'https://farmbuy.com/example-979999',def:1,m:{star:1}}]}));
    const code=`import sys,os,json
sys.path.insert(0,sys.argv[1]);t=sys.argv[2]
import alerts as A
real=A.P;A.P=lambda f:os.path.join(t,f) if f in("acreage-data.js","alerted.json","alert-rules.json","alerts-feed.json") else real(f)
A.main()`;
    const env={...process.env,PYTHONUTF8:'1',PYTHONDONTWRITEBYTECODE:'1'};delete env.ACREAGE_NTFY_TOPIC;
    const r=spawnSync(PY,['-X','utf8','-c',code,src,t],{encoding:'utf8',env,maxBuffer:1e8});
    if(r.status!==0){fails.push(`${label}: alerts.py stopped: ${(r.stderr||String(r.error)).slice(-300)}`);return {stars:[],ids:[]}}
    const feed=JSON.parse(fs.readFileSync(path.join(t,'alerts-feed.json'),'utf8')).alerts;
    ok(feed.every(a=>/Standout/.test(a.title)===!!a.m.star),`${label}: an alert's title and its star mark disagree`);
    const old=feed.find(a=>a.id==='979999');ok(old&&!old.m.star&&!/Standout/.test(old.title),`${label}: an earlier alert still says Standout for a block that isn't one`);
    return {ids:feed.map(a=>a.id),stars:feed.filter(a=>a.m.star).map(a=>a.id)}}
  finally{fs.rmSync?fs.rmSync(t,{recursive:true,force:true}):fs.rmdirSync(t,{recursive:true})}}
// ---- the pages
const TY={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.json':'application/json','.jpg':'image/jpeg','.webp':'image/webp','.woff2':'font/woff2'};
let use=null;
const srv=http.createServer((q,r)=>{const u=decodeURIComponent(q.url.split('?')[0]),site=u.startsWith('/site/'),root=site?dir:src,name=u.replace(/^\/(site|app)\//,''),f=path.join(root,path.normalize(name));
  if(use&&/^acreage-(data|list)\.js$/.test(name)){const D=name==='acreage-list.js'?{...use,lite:1,soldn:0,sold90:0}:use;r.writeHead(200,{'Content-Type':TY['.js']});return r.end('window.ACREAGE_DATA='+JSON.stringify(D).replace(/</g,'\\u003c')+';')}
  if(!f.startsWith(path.join(root,path.sep))||!fs.existsSync(f)||fs.statSync(f).isDirectory()){r.writeHead(404);return r.end()}
  r.writeHead(200,{'Content-Type':TY[path.extname(f)]||'application/octet-stream'});fs.createReadStream(f).pipe(r)});
const bids=()=>({stars:window.ACREAGE_DATA.listings.filter(x=>x.gstar&&!x.uo&&!x.sold).map(x=>String(x.id)),
  list:[...document.querySelectorAll('#alist a[href*="block-"]')].filter(a=>a.offsetParent).map(a=>a.getAttribute('href').split('block-')[1]),
  said:(document.querySelector('#aWhy')||{innerText:''}).innerText+' '+document.querySelector('#alist').innerText,seen:(e=>!!e&&e.getBoundingClientRect().bottom<innerHeight-100)([...document.querySelectorAll('#aWhy b,#alist .em-h')].find(e=>e.offsetParent)),count:document.querySelector('#acount').innerText,wide:document.documentElement.scrollWidth>document.documentElement.clientWidth+1});
srv.listen(0,'127.0.0.1',async()=>{const base=`http://127.0.0.1:${srv.address().port}/`;let b;
 try{b=await chromium.launch();
  const visit=async(set,web)=>{   // a fresh browser each time, so nothing saved carries over
    use=SETS[set];const c=await b.newContext({viewport:{width:390,height:844},timezoneId:'Australia/Sydney',serviceWorkers:'block'}),p=await c.newPage(),errs=[];p.on('pageerror',e=>errs.push(String(e)));
    await p.route('**/*',r=>r.request().url().startsWith(base)?r.continue():r.abort());
    await p.goto(base+(web?'site/index.html':'app/'+path.basename(app)));await p.waitForFunction(()=>(window.ACREAGE_DATA||{}).listings,null,{timeout:60000});await p.waitForTimeout(400);
    const home=await p.evaluate(()=>({top:[...document.querySelectorAll('#hStars a.pc')].map(a=>a.getAttribute('href').split('block-')[1]),said:document.querySelector('#hStars').textContent}));
    if(web){await p.goto(base+'site/search.html?list=star');await p.waitForFunction(()=>(window.ACREAGE_DATA||{}).listings,null,{timeout:60000})}
    else await p.evaluate(()=>[...document.querySelectorAll('[data-preset="star"]')].find(a=>/See all/.test(a.textContent)).click());
    await p.waitForTimeout(400);const s=await p.evaluate(bids),out={home,...s};
    if(process.env.SHOTS)await p.screenshot({path:path.join(process.env.SHOTS,`${set}_${web?'website':'phone'}.png`)});
    if(!web){await p.click('#v-search [data-sv="map"]');await p.waitForTimeout(200);out.mapSaid=await p.evaluate(()=>{const e=document.querySelector('#aWhy');return e.hidden?'':e.innerText});await p.click('#v-search [data-sv="list"]')}
    if(!s.stars.length){await p.click('#v-search button:has-text("Show all blocks")',{timeout:5000}).catch(()=>{});await p.waitForTimeout(300);out.after=await p.evaluate(()=>document.querySelectorAll('#alist .ri').length)}
    ok(!errs.length,`${set} ${web?'website':'phone'}: ${errs.slice(0,2)}`);ok(!s.wide,`${set} ${web?'website':'phone'}: runs off the side`);await c.close();return out};
  const name=Object.fromEntries(T.rows.map(x=>[x.id,x.name])),line=[];
  // 1. the shared table: same answer on all three, and the right one
  const w=await visit('table',1),a=await visit('table',0),al=alerts(SETS.table,'table');
  for(const x of T.rows){const got=[w.stars,a.stars,al.stars].map(l=>l.includes(x.id)),shown=[w.list,a.list].map(l=>l.includes(x.id)),top=[w.home.top,a.home.top].map(l=>l.includes(x.id));
    ['website','phone page','alerts'].forEach((k,i)=>ok(got[i]===x.want,`${x.id} (${x.name}): ${k} says ${got[i]?'Standout':'not a Standout'}, should be ${x.want?'a Standout':'not'}`));
    ['website','phone page'].forEach((k,i)=>{ok(shown[i]===x.want,`${x.id} (${x.name}): ${shown[i]?'is':'is not'} in the ${k} Standouts list`);ok(top[i]===x.want,`${x.id} (${x.name}): ${top[i]?'is':'is not'} a Home top pick on the ${k}`)});
    line.push(`${x.id}  ${got.map(g=>g?'yes':'no ').join('   ')}   ${x.name}`)}
  if(process.env.TABLE)console.log('block   web   phone alerts\n'+line.join('\n'));
  // 2. an empty list says why, in the same words on both pages
  for(const [set,want] of [['waiting',/blocks? ticks? everything else, but (its|their) flood, bushfire or vegetation maps haven't all been checked/],['oldscan',/listings are 30 days old.*don't call any block a Standout/]]){
    const ew=await visit(set,1),ea=await visit(set,0),words=s=>(s.replace(/\s+/g,' ').match(/No Standouts right now\..*?(?= ?Show all blocks)/)||[''])[0];
    ok(!ew.stars.length&&!ea.stars.length&&!alerts(SETS[set],set).stars.length,`${set}: there should be no Standouts`);
    ok(want.test(words(ew.said)),`${set}: the website's empty Standouts list doesn't say why: "${ew.said.slice(0,120)}"`);ok(want.test(words(ea.said)),`${set}: the phone page's empty Standouts list doesn't say why: "${ea.said.slice(0,120)}"`);
    ok(ew.seen&&ea.seen,`${set}: the reason is off the bottom of a phone screen (website ${ew.seen}, phone page ${ea.seen})`);
    ok(words(ew.said)===words(ea.said),`${set}: the two pages give different reasons`);ok(words(ea.mapSaid)===words(ea.said),`${set}: the phone page's map view doesn't say why`);
    ok(ew.after>0&&ea.after>0,`${set}: "Show all blocks" doesn't bring the blocks back`);
    ok(/No top picks right now/.test(ew.home.said)&&/No top picks right now/.test(ea.home.said),`${set}: Home doesn't say there are no top picks`)}
  // 3. today's real listings
  const rw=await visit('real',1),ra=await visit('real',0),raw=read(path.join(src,'acreage-data.js')),rl=alerts(raw,'real');
  ok(same(rw.stars,ra.stars),`today: website Standouts [${rw.stars}] differ from the phone page [${ra.stars}]`);
  const missing=rl.stars.filter(i=>!rw.stars.includes(i)),lost=rw.stars.filter(i=>!rl.stars.includes(i)&&rl.ids.includes(i));
  ok(!missing.length&&!lost.length,`today: alerts Standouts [${rl.stars}] differ from the website [${rw.stars}]`);
  ok(same(rw.home.top,ra.home.top),`today: Home top picks differ: website [${rw.home.top}], phone page [${ra.home.top}]`);
  ok(rw.stars.length||/No Standouts right now/.test(rw.said)&&/No Standouts right now/.test(ra.said),'today: an empty Standouts list does not say so');
  console.log(`Today: ${rw.stars.length} Standouts, ${rw.home.top.length} Home top picks, the same on the website, phone page and alerts`);
 }catch(e){fails.push(e.stack)}
 if(b)await b.close();srv.close();
 if(fails.length){console.log('STANDOUT TABLE CHECK FAILED:\n - '+fails.join('\n - '));process.exit(1)}
 console.log(`STANDOUT TABLE CHECK PASSED: ${T.rows.length} made-up listings, ${n} checks`)});
