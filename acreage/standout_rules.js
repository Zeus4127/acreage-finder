// The Standout, map and same-block rules for alerts.py, taken from the page's own code so there is only one set of rules.
//   echo '{"scanned":"2027-01-01T17:47+00:00","listings":[...]}' | node standout_rules.js
// Prints {"maps":  [ids with flood, bushfire and vegetation maps all checked],
//         "stars": [ids the website and phone page show as Standouts],
//         "shown": {ad id: the id the page shows instead, when the same block is advertised twice},
//         "gone":  [ids the page shows as under offer or sold],
//         "same":  {ad id: a short code that is the same for two ads of one block},
//         "bad":   [places in the list (0 = first) of listings the rules couldn't read]}.
// Stops with an error if the rules themselves are broken. One unreadable listing doesn't stop the rest.
// "scanned" left out means just now. An empty or broken one means nothing counts as checked, as on the page. "now" (ms) is for tests.
const fs=require("fs"),path=require("path"),{createHash}=require("crypto");
const D=JSON.parse(fs.readFileSync(0,"utf8"));
if(D.now!=null){const t=D.now;Date.now=()=>t}
if(!("scanned" in D))D.scanned=new Date(Date.now()).toISOString();
global.window={};require(path.join(__dirname,"shared_assess.js"));
const hasId=r=>!!r&&typeof r==="object"&&r.id!=null&&String(r.id).trim()!=="";
function rules(rows){   // works on a copy, because the page's code changes the listings as it goes
  const C=window.AF_CORE({...D,listings:JSON.parse(JSON.stringify(rows))}),by={},shown={},same={};C.L.forEach(x=>by[x.id]=x);
  // the same block advertised twice shows once on the page: both ads get that block's answer
  const ids=rows.map(r=>String(r.id)),block=i=>by[i]||C.AKA[i];
  ids.forEach(i=>{const x=block(i);if(!by[i])shown[i]=String(x.id);const k=C.sameAd(x);if(!k.startsWith("id"))same[i]=createHash("sha256").update(k).digest("hex").slice(0,12)});
  return {maps:ids.filter(i=>C.mapsOk(block(i))),stars:C.L.filter(x=>x.gstar&&!C.gone(x)).map(x=>String(x.id)),shown,gone:ids.filter(i=>C.gone(block(i))),same}}
let out;const bad=[];
D.listings.forEach((r,i)=>{if(!hasId(r))bad.push(i)});
const good=()=>D.listings.filter((r,i)=>!bad.includes(i));
try{out=rules(good())}catch(e){
  // is it the rules or a listing? An ordinary made-up listing must work, or the rules are broken.
  rules([{id:"1",s:"NSW",sub:"Test",addr:"1 Test Road",a:50,pt:"$400,000",p:4e5,fair:5e5,v:"great",gok:1,gstar:1,lat:-32,lng:148,chk:{at:"2027-01-01"}}]);
  D.listings.forEach((r,i)=>{if(!bad.includes(i))try{rules([r])}catch(e2){bad.push(i)}});
  out=rules(good())}
fs.writeFileSync(1,JSON.stringify({...out,bad:bad.sort((a,b)=>a-b)}));
