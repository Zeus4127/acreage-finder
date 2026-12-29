// Publish gate: no flood, bushfire, vegetation, unchecked (incl. approx/town-centre/shared),
// or hand-written catch block may read as clear or slip past filters.
// Works from today's data alone: no fixed block numbers, no fixed list of states.
//   node checks/check_hazards.js SITE_DIR
const {chromium}=require('playwright'),http=require('http'),fs=require('fs'),path=require('path');
const dir=process.argv[2];if(!dir){console.error('usage: node check_hazards.js SITE_DIR');process.exit(2)}
const TYPES={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.json':'application/json; charset=utf-8','.jpg':'image/jpeg','.webp':'image/webp','.woff2':'font/woff2'};
const TILE=Buffer.from('R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs=','base64');
const M=JSON.parse(fs.readFileSync(path.join(dir,'acreage-data.js'),'utf8').replace(/^[^{]*/,'').replace(/;\s*$/,'')).listings;

// Derive shared/town-centre points and checked layers per state independently from the raw data.
const at=r=>r.lat+','+r.lng,ptCnt={};
M.forEach(r=>{if(r.lat&&!r.approx)ptCnt[at(r)]=(ptCnt[at(r)]||0)+1});
const isPt=r=>!!(r.lat&&!r.approx&&(ptCnt[at(r)]>1||(r.town&&r.town[1]<=1)));
const stChk={};
M.forEach(x=>{if(!x.chk||!x.s||x.approx||isPt(x))return;const s=stChk[x.s]||(stChk[x.s]={});if(x.chk.flood)s.flood=1;if(x.chk.fire)s.fire=1;if(x.chk.veg)s.veg=1});
const nm=t=>String(t||'').toLowerCase().replace(/[^a-z0-9]+/g,' ').trim();
const grp={};
M.forEach(x=>{const a=nm(x.addr),k=/^(lot )?\d/.test(a)?[a,x.a,x.p||nm(x.pt),!!x.uo].join('|'):'id'+x.id;(grp[k]=grp[k]||[]).push(x)});
const merged={};
Object.values(grp).forEach(v=>{
  v.sort((a,b)=>(b.bed?1:0)-(a.bed?1:0)||String(b.listed||'').localeCompare(String(a.listed||'')));
  const lead=v[0];
  let chk=null,ov=[];const flags=new Set(),bad=new Set();
  v.forEach(x=>{
    (x.flags||[]).forEach(f=>flags.add(f));
    ((x.gx||{}).bad||[]).forEach(b=>bad.add(b));
    if(x.chk){chk=Object.assign({},chk||{},x.chk);(x.chk.ov||[]).forEach(o=>ov.push(o))}
  });
  if(chk&&ov.length)chk.ov=[...new Set(ov)];
  const comb={s:lead.s,chk,approx:!!lead.approx,_pt:isPt(lead),flags:[...flags],bad:[...bad],pt:lead.pt||'',p:lead.p,uo:!!lead.uo,sold:!!lead.sold};
  v.forEach(x=>{merged[String(x.id)]=comb});
});

const flood=c=>!!((c.chk||{}).flood||c.flags.includes('flood')||c.bad.includes('flood area'));
const fire=c=>!!((c.chk||{}).fire||c.bad.includes('bushfire prone'));
const veg=c=>!!((c.chk||{}).veg||c.bad.includes('protected vegetation'));
const realChk=c=>!!(c.chk&&!c.approx&&!c._pt);
const unk=c=>{
  const rc=realChk(c),st=rc?(stChk[c.s]||{}):{};
  return (!flood(c)&&!(rc&&(c.chk.flood||st.flood)))||
         (!fire(c)&&!(rc&&(c.chk.fire||st.fire)))||
         (!veg(c)&&!(rc&&(c.chk.veg||st.veg)));
};
const nonMapFlag=c=>c.flags.some(k=>['covenant','lease','nobuild','access'].includes(k))||c.bad.some(b=>['covenant','leasehold','may not be allowed to build','access doubtful'].includes(b));

const srv=http.createServer((q,r)=>{
  const f=path.join(dir,path.normalize(decodeURIComponent(q.url.split('?')[0])));
  if(!f.startsWith(path.join(dir,path.sep))||!fs.existsSync(f)||fs.statSync(f).isDirectory()){r.writeHead(404);return r.end()}
  r.writeHead(200,{'Content-Type':TYPES[path.extname(f)]||'application/octet-stream'});
  fs.createReadStream(f).pipe(r);
});
srv.listen(0,'127.0.0.1',async()=>{
  const base=`http://127.0.0.1:${srv.address().port}/`,fails=[];let b;
  try{
    b=await chromium.launch();
    const c=await b.newContext({viewport:{width:1366,height:820}});
    await c.route(u=>!u.href.startsWith(base)&&/^https?:/.test(u.protocol),r=>r.fulfill({status:200,contentType:'image/gif',body:TILE}));
    const p=await c.newPage(),ids=M.map(x=>String(x.id));
    await p.goto(base+'compare.html');
    await p.waitForFunction(()=>window.ACREAGE_DATA&&window.L5&&L5.app);

    // 1. Compare: Things to check + Mapped hazards for every shown block
    const cmp=await p.evaluate(ids=>{
      const o={},t=document.createElement('button');document.body.appendChild(t);
      const clr=()=>{const cl=document.querySelector('#afCmpClear');cl&&cl.click()};clr();
      for(let k=0;k<ids.length;k+=3){
        const g=ids.slice(k,k+3);while(g.length<3)g.push(ids[g.length%ids.length]);
        [...new Set(g)].forEach(i=>{t.dataset.c=i;t.click()});
        const h=[...document.querySelectorAll('.cmpt thead [data-c]')].map(e=>e.dataset.c);
        const r1=[...document.querySelectorAll('.cmpt tbody tr')].find(r=>/Things to check/.test(r.children[0].textContent));
        const r2=[...document.querySelectorAll('.cmpt tbody tr')].find(r=>/Mapped hazards/.test(r.children[0].textContent));
        if(r1&&r2)h.forEach((id,i)=>o[id]=[r1.children[i+1].textContent,r2.children[i+1].textContent]);
        clr();
      }
      t.remove();return o;
    },ids);

    // 2. Search cards + scatter chart + filter consistency for every shown block
    const meta=await p.evaluate(()=>{
      const card={},pt={},e=document.createElement('div');
      for(const x of L5.app.L){e.innerHTML=L5.app.row(x);card[String(x.id)]=e.textContent;pt[String(x.id)]={pt:x.pt||'',approx:!!x.approx,_pt:!!x._pt,v:x.v||''}}
      return {card,pt};
    });
    const card=meta.card;

    // Check aclean ("No covenant or lease") and nocov ("No covenant") filters against manual CHK notes
    await p.goto(base+'search.html');
    await p.waitForFunction(()=>window.ACREAGE_DATA&&!document.querySelector('#alist .sk'));
    const filterLeaks=await p.evaluate(()=>{
      const manualRe=/\b(crown lease|leasehold|grazing licence|no right to build|covenant|conservation zone|public conservation|biodiversity agreement)\b/i;
      const badIds=new Set(L5.app.L.filter(x=>/^(.+?) Ad: /.test(x.pt||'')&&manualRe.test(String(x.pt||'').match(/^(.+?) Ad: /)[1])).map(x=>String(x.id)));
      const ac=document.getElementById('aclean');ac.checked=true;ac.dispatchEvent(new Event('change'));
      // Read full filtered result via search render: test each badId by searching its suburb
      const leaks=[];
      for(const id of badIds){
        const x=L5.app.byId[id];if(!x||x.uo||x.sold)continue;
        document.getElementById('aq').value=x.sub;document.getElementById('aq').dispatchEvent(new Event('input'));
        if(document.querySelector(`#alist [data-bid="${id}"]`))leaks.push('aclean:'+id);
      }
      ac.checked=false;ac.dispatchEvent(new Event('change'));
      document.getElementById('aq').value='';document.getElementById('aq').dispatchEvent(new Event('input'));
      const nc=document.querySelector('[data-rc="nocov"]');if(nc)nc.click();
      for(const id of badIds){
        const x=L5.app.byId[id];if(!x||x.uo||x.sold)continue;
        document.getElementById('aq').value=x.sub;document.getElementById('aq').dispatchEvent(new Event('input'));
        if(document.querySelector(`#alist [data-bid="${id}"]`))leaks.push('nocov:'+id);
      }
      return {checked:badIds.size,leaks};
    });
    if(filterLeaks.leaks.length)fails.push(`No-covenant/lease filter leaked manual CHK blocks: ${filterLeaks.leaks.slice(0,8).join(', ')}`);

    // 3. Block pages: Risks to check + Before-you-buy checklist chips for every ad ID (including merged twins)
    await p.evaluate(i=>{location.hash='block-'+i},ids[0]);
    await p.waitForFunction(()=>!ACREAGE_DATA.lite&&document.querySelector('#bp .bsec'));
    const pg={};
    for(let k=0;k<ids.length;k+=200){
      Object.assign(pg,await p.evaluate(ids=>{
        const o={};
        for(const i of ids){
          history.replaceState(null,'','#block-'+i);dispatchEvent(new Event('hashchange'));
          const s=[...document.querySelectorAll('#bp .bsec')].find(e=>/Risks to check/.test(e.querySelector('h3').textContent));
          const ch=document.querySelector('#afDdBrief .af-dd-chips');
          o[i]=[s?s.textContent:'',ch?ch.textContent:''];
        }
        return o;
      },ids.slice(k,k+200)));
    }

    // 4. Map pop-ups: dynamically pick live mapped flood, unchecked, and non-map-catch blocks
    const popCheck=async(target,wantRe,label)=>{
      if(!target)return;
      await p.goto(base+'search.html?view=map');
      await p.waitForFunction(()=>window.L5&&L5.stats&&L5.stats().searchMap&&L5.stats().pins>100);
      await p.fill('#aq',target.addr||target.sub);
      await p.waitForTimeout(350);
      const popText=await p.evaluate(()=>{
        const m=document.querySelector('#lmap .mp-lab');
        if(m){m.click();const c=document.querySelector('.leaflet-popup-content');return c?c.textContent:''}
        return null;
      });
      if(!popText){
        const box=await p.locator('#lmap').boundingBox();
        if(box){await p.mouse.click(box.x+box.width/2,box.y+box.height/2);await p.waitForTimeout(200)}
        const pt=await p.evaluate(()=>{const c=document.querySelector('.leaflet-popup-content');return c?c.textContent:''});
        if(!pt||!wantRe.test(pt))fails.push(`${label} (${target.id}): map pop-up missing expected text (${(pt||'none').slice(0,120)})`);
      }else if(!wantRe.test(popText)){
        fails.push(`${label} (${target.id}): map pop-up missing expected text (${popText.slice(0,120)})`);
      }
    };
    const liveMapped=M.filter(x=>!x.uo&&!x.sold&&x.lat&&x.lng&&x.p);
    await popCheck(liveMapped.find(x=>flood(merged[String(x.id)])),/flood/i,'flood block');
    await popCheck(liveMapped.find(x=>unk(merged[String(x.id)])),/not checked/i,'unchecked block');
    await popCheck(liveMapped.find(x=>!unk(merged[String(x.id)])&&!flood(merged[String(x.id)])&&!fire(merged[String(x.id)])&&!veg(merged[String(x.id)])&&(merged[String(x.id)].flags.includes('covenant')||merged[String(x.id)].flags.includes('lease'))),/covenant|lease/i,'non-map catch block');

    const isUnk=i=>unk(merged[i])||(meta.pt[i]&&(meta.pt[i].approx||meta.pt[i]._pt)&&!(flood(merged[i])&&fire(merged[i])&&veg(merged[i])));
    const say=(n,f)=>{const v=ids.filter(f);if(v.length)fails.push(`${n}: ${v.length} blocks, such as ${v.slice(0,5)}`)};
    if(Object.keys(cmp).length<ids.length*.9||Object.keys(card).length<ids.length*.9||ids.filter(i=>pg[i]&&pg[i][0]).length<ids.length*.99)fails.push('too few blocks could be read');
    say('flood block, Compare Things to check misses flood',i=>cmp[i]&&flood(merged[i])&&(/No major/.test(cmp[i][0])||!/flood/i.test(cmp[i][0])));
    say('flood block, Compare Mapped hazards misses flood',i=>cmp[i]&&flood(merged[i])&&!/flood/i.test(cmp[i][1]));
    say('bushfire block, Compare misses bushfire',i=>cmp[i]&&fire(merged[i])&&(/No major/.test(cmp[i][0])||!/bushfire/i.test(cmp[i][0])||!/bushfire/i.test(cmp[i][1])));
    say('vegetation block, Compare misses vegetation',i=>cmp[i]&&veg(merged[i])&&(/No major/.test(cmp[i][0])||!/vegetation/i.test(cmp[i][0])||!/vegetation/i.test(cmp[i][1])));
    say('unchecked/approx/shared-pt block, Compare gives the all-clear',i=>cmp[i]&&isUnk(i)&&(/No major/.test(cmp[i][0])||cmp[i][1]==='None flagged'||!/not checked/i.test(cmp[i][0])||!/not checked/i.test(cmp[i][1])));
    if(!Object.values(cmp).some(v=>/No major/.test(v[0])))fails.push('no fully-checked clean block gets the all-clear in Compare');
    say('flood block, card has no flood warning',i=>card[i]&&flood(merged[i])&&!/flood/i.test(card[i]));
    say('bushfire block, card has no bushfire warning',i=>card[i]&&fire(merged[i])&&!/bushfire/i.test(card[i]));
    say('vegetation block, card has no vegetation warning',i=>card[i]&&veg(merged[i])&&!/vegetation/i.test(card[i]));
    say('unchecked/approx/shared-pt block, card has no not-checked warning',i=>card[i]&&isUnk(i)&&!/not checked/i.test(card[i]));
    say('flood block, page has no flood warning',i=>flood(merged[i])&&!/mapped flood area|flagged:.*flood/i.test(pg[i][0]));
    say('bushfire block, page reads clear or misses bushfire',i=>fire(merged[i])&&(/No flood, bushfire/.test(pg[i][0])||!/bushfire/i.test(pg[i][0])));
    say('vegetation block, page reads clear or misses vegetation',i=>veg(merged[i])&&(/No flood, bushfire/.test(pg[i][0])||!/vegetation/i.test(pg[i][0])));
    say('unchecked/approx/shared-pt block, page Risks gives the all-clear',i=>isUnk(i)&&(/No flood, bushfire/.test(pg[i][0])||!/not checked/i.test(pg[i][0])));
    say('unchecked/approx/shared-pt block, checklist gives the all-clear',i=>isUnk(i)&&(/Nothing flagged so far/.test(pg[i][1])||!/not checked/i.test(pg[i][1])));
    say('map-hazard + non-map catch block drops catch from page Risks',i=>(flood(merged[i])||fire(merged[i])||veg(merged[i]))&&nonMapFlag(merged[i])&&!/covenant|conservation|biodiversity|lease|grazing licence|no house allowed|no right to build|access|way in|unformed|4wd/i.test(pg[i][0]));
    say('auction/EOI guide carries Great deal or Good deal badge on card',i=>card[i]&&merged[i].p&&/\b(auction|e\.?o\.?i\.?|expressions?\s+of\s+interest|tender)\b/i.test(merged[i].pt)&&/Great deal|Good deal|Standout/.test(card[i]));
    say('raw float burnt year on page Risks',i=>/\b20\d{6}\.0\b/.test(pg[i][0]));
  }catch(e){fails.push('stopped: '+e.message)}
  if(b)await b.close();srv.close();
  if(fails.length){console.log('HAZARD CHECK FAILED\n - '+fails.join('\n - '));process.exit(1)}
  console.log(`HAZARD CHECK PASSED: ${M.length} ads, ${M.filter(x=>flood(merged[String(x.id)])).length} flood, ${M.filter(x=>fire(merged[String(x.id)])).length} bushfire, ${M.filter(x=>veg(merged[String(x.id)])).length} vegetation, ${M.filter(x=>unk(merged[String(x.id)])).length} not fully checked`);
});
