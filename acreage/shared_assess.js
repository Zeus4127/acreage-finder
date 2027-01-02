/* Single shared source of truth for Acreage Finder risk assessment and price/date wording.
   Used by both the website (site.html) and the phone app page (acreage.html) via sync_shared.py,
   build_site.py, and build_page.py so the two can never drift apart. */
window.AF_CORE=function(D){
const NOFIG=["p","v","fair","cfair","offer","walk","ratio","lo","hi","drop","ppa"];
const short=n=>n==null?"–":n>=1e6?"$"+(n>=1e7?(n/1e6).toFixed(0):(n/1e6).toFixed(2).replace(/\.?0+$/,""))+"M":"$"+Math.round(n/1e3)+"k";
const cut=(s,n)=>{s=String(s||"");if(s.length<=n)return s;const c=s.slice(0,n+1),i=c.lastIndexOf(" ");return (i>0?c.slice(0,i):s.slice(0,n)).replace(/[\s,;:.-]+$/,"")+"…"};
const cap=s=>s?s.charAt(0).toUpperCase()+s.slice(1):"";
const joinList=(a,conj="and")=>a.length<=1?(a[0]||""):a.length===2?a[0]+" "+conj+" "+a[1]:a.slice(0,-1).join(", ")+" "+conj+" "+a[a.length-1];
const cleanBurnt=s=>String(s||"").replace(/\b(19|20)(\d{2})(19|20)(\d{2})(?:\.0+)?\b/g,"$1$2–$3$4").replace(/\.0+\b/g,"");
// A price we can use is a plain number above zero. Anything else (none, 0, words) is treated as no price at all, so it is never shown or compared.
(D.listings||[]).forEach(r=>["p","fair"].forEach(k=>{if(r[k]!=null&&!(typeof r[k]==="number"&&r[k]>0&&r[k]<Infinity))r[k]=null}));
// Agents' phone numbers sometimes sit in the price words ("PLS CALL 07 4xxx xxxx"): keep them out of what is shown.
{const PH=/(?<![\d$])(?:\(?0[2378]\)?[\s.-]?\d{4}[\s.-]?\d{4}|04\d{2}[\s.-]?\d{3}[\s.-]?\d{3}|1[38]00[\s.-]?\d{3}[\s.-]?\d{3}|\+?61[\s.-]?[2-478][\s.-]?\d{4}[\s.-]?\d{4})(?!\d)/g;
 (D.listings||[]).forEach(r=>{if(r.pt&&PH.test(r.pt)){PH.lastIndex=0;r.pt=r.pt.replace(PH,"").replace(/\s+([.,])/g,"$1").replace(/\s{2,}/g," ").trim()}PH.lastIndex=0})}
// Checked against the ads on 25 and 26 Dec 2026 (blocks sold in parts, and the ads behind "Great deal" badges). Each note shows only
// while the ad's price words and size are what was checked; if the ad changes, the block goes back to normal.
// part: the price or acres cover only part of the land, so no price, value or verdict is worked out from them.
// gone: the ad says it's under offer or contract. catch: the ad names a catch, so the deal badge is held back. note: a line only.
{const CHK={
 "431858":["$255,000",49.4,"part","Price is for 1 of 2 blocks (about 24.7 acres each). Titles aren't registered yet."],
 "300636":["$177,000 - $192,000",16.9,"part","Price is for one house lot, not all 16.9 acres."],
 "408099":["$899,000",438.5,"part","Price is for the front title only; the rear title is about $700k more."],
 "249422":["$320,000",57.8,"part","Price is for the last lot, about 30 of the 57.8 acres."],
 "368606":["$555,000 - $615,000 including GST",12.4,"part","The range is two lots with a price each. The acres fit one lot."],
 "403054":["$2,200,000",89.4,"part","Lot 229 is sold; the price is for Lot 227. The acres are for both."],
 "430120":["Lot 1: $480,000 - $525,000, Lot 2: Sold",210.5,"part","Lot 2 is sold; the price is for Lot 1. The acres are for both."],
 "410521":["5 Sold, 1 Remaining",2436.5,"part","5 of 6 lots are sold; about 100 ha (247 acres) is left."],
 "415390":["One Lot Remaining",155.4,"part","Lots 1 and 2 are sold; one lot is left. The acres are for all three."],
 "422040":["Various Allotments see listing",304.8,"part","5 of 7 lots are under contract. The acres are for all seven."],
 "435278":["$645,000 - $675,000 each",24.6,"part","This lot (711) is sold; Lot 712 is left."],
 "311036":["$250,000 per block.",20.1,"part","Price is per lot, and one lot is sold or under contract. The acres are for all lots."],
 "420672":["$175,000 Each",31.5,"part","Price is per lot, and one lot is sold or under contract. The acres are for all lots."],
 "186062":["5 Rainforest Blocks - From: $465,000-$585,000",80.0,"part","Price is per block; the acres are for all 5 blocks."],
 "404409":["10 Rainforest Blocks - From: $420,000-$620,000",80.0,"part","Price is per block; the acres are for all 10 blocks."],
 "409737":["($900000 - $1300000)",197.7,"part","The range is per lot; the acres are for all the lots."],
 "369365":["$400,000",103.8,"gone","The ad says both lots are under offer."],
 "421350":["$725000",121.1,"gone","The ad is headed Under Contract."],
 "437715":["Asking $750,000",102.0,"catch","The auction was on 9 Dec and the ad is still up. Check it's still for sale."],
 "430600":["$1,790,000",764.8,"catch","Sold whole or as two parcels; the ad doesn't say which the price buys."],
 "439619":["Fr 3mil - 5mil +",1000.0,"catch","Either lot can be bought alone; the ad ties no price to a lot."],
 "382323":["Price Guide $499,000 - $520,000",60.0,"catch","The ad says there's no right to build a house."],
 "325905":["$700,000 to 750,000",33.6,"catch","The ad says there's no right to build a house."],
 "441884":["$350,000 - $380,000",45.5,"catch","The ad says there's no right to build a house."],
 "352425":["$445,000 + GST",48.0,"catch","The ad says there's no right to build a house."],
 "432567":["OFFERS OVER $650,000",324.4,"catch","The ad says there's no right to build a house."],
 "384698":["$200,000",38.0,"catch","Weekender only: up to 60 days a year."],
 "438629":["623878",770.8,"catch","Zoned Public Conservation and Resource."],
 "436617":["$450,000",879.7,"catch","A conservation zone covers most of it: it can't be logged or cleared."],
 "441985":["$325,000",288.4,"catch","A covenant covers 219.9 of the 288.4 acres."],
 "441542":["Offers Over $595,000",414.4,"catch","A covenant covers about 150 of the 167.7 ha."],
 "415834":["$385,000",462.0,"catch","Covenant: you can only build inside a 2 ha area."],
 "441909":["Offers Over $295,000",11.8,"catch","The title hasn't been issued yet."],
 "407035":["$295,000 - $315,000",14.5,"catch","The way in crosses a river; 4WD needed."],
 "414379":["ONLY $700,000",160.4,"catch","Most of the farm has flood overlays."],
 "440026":["$490,000 - $530,000",20.0,"catch","The house has fire damage."],
 "431115":["$359,000",18.6,"catch","The house has extensive white ant damage."],
 "441060":["$360,000",36.8,"catch","The house has termite damage."],
 "438992":["$620,000 - $680,000",18.0,"catch","The house needs a complete renovation, structural too."],
 "425463":["$999,999",480.0,"catch","No formal council approval."],
 "430818":["$800,000",289.3,"catch","Three of the four cottages need full renovation."],
 "442399":["470000",255.2,"note","The ad's words give 225.25 acres, not 255.2. Check the size."],
 "438275":["265000",23.1,"note","The ad also says about 20 acres. Check the size."],
 "406167":["Best Offer Over $249,000",24.9,"note","The ad also says 22.73 acres. Check the size."],
 "441103":["OFFERS OVER $995,000",10.9,"note","The ad also says 10 acres. Check the size."],
 "393445":["$1,450,000",26.5,"note","The ad also says about 25 acres. Check the size."],
 "420233":["$899,000 - $920,000",168.0,"note","The ad gives 168 acres and 63 ha (155.7 acres). Check the size."],
 "430145":["890000",576.5,"note","May be the same land as block 412392."],
 "412392":["NEW PRICE $890,000",576.2,"note","May be the same land as block 430145."],
 "364125":["$230,000",12.2,"note","Same road, size and price as block 346341: the same land or a neighbouring lot."],
 "346341":["$230,000",12.2,"note","Same road, size and price as block 364125: the same land or a neighbouring lot."],
 "327501":["$750,000 NEG PLUS GST IF APPLICABLE",10.5,"note","Same corner and size as block 269200, listed at another price."],
 "269200":["Offers in the area of $1.5 million +GST Considered",10.5,"note","Same corner and size as block 327501, listed at another price."],
 "372923":["",888.0,"note","The sellers wish to keep about 180 of the 888 acres."],
 // second round, read 26 Dec 2026
 "412958":["$1,400,000 Negotiable",877.2,"catch","The ad's words say 200 ha (494 acres) and 'two grazing properties'; its size box says 355 ha. The size is unclear."],
 "348890":["Price Guide $890,000 to $950,000",51.5,"catch","Half of a 100 acre property, held as tenants in common."],
 "439254":["$1,650,000",19.0,"catch","Crown lease, not freehold."],
 "436471":["1100000",890.0,"catch","Leasehold, ending 30 June 2046."],
 "386930":["$749000",164.4,"catch","The lot isn't registered or approved yet."],
 "434732":["$265,000",20.0,"catch","The lot isn't registered or approved yet."],
 "442059":["$825,000",23.7,"catch","The lot isn't registered or approved yet."],
 "442061":["$1,049,000",24.0,"catch","The lot isn't registered or approved yet."],
 "419445":["$489,000",24.1,"catch","The lot isn't registered or approved yet. May be the same land as block 420185."],
 "431358":["$350,000",69.2,"catch","The ad says there's no right to build a house."],
 "435841":["$315,000",60.0,"catch","The ad says there's no right to build a house."],
 "434494":["$340,000",42.9,"catch","The ad says there's no right to build a house."],
 "441941":["$199,000",92.7,"catch","The ad says there's no right to build a house."],
 "406477":["$620,000",40.0,"catch","The ad says there's no right to build a house."],
 "439871":["$439,000",270.1,"catch","The building isn't approved to live in."],
 "433632":["$595,000.00",126.8,"catch","The building isn't approved to live in."],
 "439582":["$595,000",117.0,"catch","The building isn't approved to live in."],
 "423250":["$350,000",40.0,"catch","The house needs a full renovation."],
 "439475":["$985,000",16.3,"catch","The house is half renovated."],
 "426056":["$290,000",48.9,"catch","The house is in disrepair."],
 "411768":["$780,000 - $840,000",600.0,"catch","A biodiversity agreement is on the land."],
 "441680":["$295,000",157.0,"catch","A covenant is on the land."],
 "433893":["OFFERS ABOVE $1,950,000",133.3,"catch","About 50 acres is reserve bush; GST is added if it isn't farmed."],
 "399235":["$549,000",128.0,"catch","Only part of it is zoned Rural."],
 "437978":["$1,150,000",209.7,"catch","Most of it floods."],
 "434212":["$580,000 - $630,000",101.4,"catch","The auction was on 6 Nov and the ad is still up. Check it's still for sale."],
 "423951":["$899,000",493.0,"catch","The way in is an unformed council road; 4WD needed."],
 "331545":["$950,000",162.8,"catch","25.55 of the 162.8 acres is only a grazing licence."],
 "432072":["$1,450,000",319.8,"note","The ad also says 308 acres. Check the size."],
 "437318":["$450,000",10.6,"note","The ad also says about 10 acres. Check the size."],
 "420185":["$489,000",24.1,"note","May be the same land as block 419445."],
 "433238":["750000",139.3,"note","May be the same land as block 321757."],
 "321757":["750000",139.3,"note","May be the same land as block 433238."],
 "319360":["$490,000",16.0,"note","May be the same land as block 298957."],
 "298957":["$490,000",17.0,"note","May be the same land as block 319360."],
 "333913":["$820,000",51.0,"note","May be the same land as block 325894."],
 "325894":["$820,000",51.0,"note","May be the same land as block 333913."],
 "441556":["$1,650,000",418.0,"note","May be the same land as block 337646, listed at another price."],
 "337646":["$1,750,000",417.0,"note","May be the same land as block 441556, listed at another price."],
 "435936":["$949,000",47.0,"note","May be the same land as block 435935, listed at another price."],
 "435935":["$980,000",47.0,"note","May be the same land as block 435936, listed at another price."]},
  DROP=NOFIG,
  addChkFlags=(r,note)=>{r.flags=Array.isArray(r.flags)?r.flags.slice():[];const push=k=>{if(!r.flags.includes(k))r.flags.push(k)};
    if(/\b(crown lease|leasehold|grazing licence)\b/i.test(note))push("lease");
    if(/\bno right to build\b/i.test(note))push("nobuild");
    if(/\b(covenant|conservation zone|public conservation|biodiversity agreement)\b/i.test(note))push("covenant");
    if(/\b(way in crosses|unformed council road|no legal access|4wd needed)\b/i.test(note))push("access");
    if(/\b(floods|flood overlays?)\b/i.test(note))push("flood")};
 (D.listings||[]).forEach(r=>{const c=CHK[String(r.id)];
  if(c&&(r.pt||"").trim()===c[0]&&Math.abs((r.a||0)-c[1])<0.15){r._chk=1;r._chkNote=c[3];r.pt=c[3]+" Ad: "+(r.pt||"");addChkFlags(r,c[3]);
   if(c[2]==="part"){r._nofig=1;DROP.forEach(k=>delete r[k])}else if(c[2]==="gone"){r.uo=true;r.v=null}else if(c[2]==="catch"){r.v=null;r._catch=1}return}
  // price words that say the whole block is gone or is a lease-only ad
  const ptTrim=(r.pt||"").trim();
  const w=ptTrim.match(/^(sold|leased|under contract)!?$/i);
  if(w&&!r.uo){r._chk=1;r.uo=true;r.v=null;if(/^leased/i.test(w[1])){r.pt="This ad is a lease, not a sale. Ad: "+r.pt;addChkFlags(r,"leasehold")}return}
  if(/^for\s+lease\b/i.test(ptTrim)){r._chk=1;r.uo=true;r.v=null;r.pt="This ad is a lease, not a sale. Ad: "+r.pt;addChkFlags(r,"leasehold")}})}
// Blocks sold as several titles: say so beside the price. Checked against the ads on 25 Dec 2026: some prices buy every
// title, one buys a single title, most ads don't say.
{const N={two:2,three:3,four:4,"2":2,"3":3,"4":4},W={2:"both",3:"all three",4:"all four"},
  WHOLE=new Set(["439050","365578"]),
  ONE={"430167":["Best Offer - $160,000 - $180,000",373.1,"Price is for 1 of 2 titles; about $340k buys both."]},
  NOTE={"434977":["Best Offers ($595k - $635k) - A23 U/CONTRACT",24.7,"Ad covers 3 lots, one under contract. Check what the price covers."],
        "405207":["$1,750,000",233.6,"The ad gives two sizes (233.6 and about 150 acres). Check the size."]},
  same=(r,c)=>(r.pt||"").trim()===c[0]&&Math.abs((r.a||0)-c[1])<0.15;
 (D.listings||[]).forEach(r=>{const id=String(r.id);
  if(ONE[id]&&same(r,ONE[id])){r.pt=ONE[id][2]+" Ad: "+(r.pt||"");r._nofig=1;NOFIG.forEach(k=>delete r[k]);return}
  if(NOTE[id]&&same(r,NOTE[id])){r.pt=NOTE[id][2]+" Ad: "+(r.pt||"");if(id==="434977")r.v=null;return}
  if(r._chk||WHOLE.has(id)||!r.p||!/\d\s*(?:-|to)\s*\$?\d/i.test(r.pt||""))return;
  const m=(r.desc||"").match(/\b(two|three|four|[234])\s+(?:separate\s+|freehold\s+)?titles\b/i),n=r.nt||(m&&N[m[1].toLowerCase()]);
  if(W[n])r.pt=`On ${n} titles: check the price covers ${W[n]}. Ad: ${r.pt}`})}
// Price history: before 24 Dec a closing date's year was sometimes read as a price ($2,026,000 from "2026", $27,000 from "/27").
// Leave those points out of what is shown; the saved history file is unchanged.
function cleanHist(r){if(r.hist&&r.hist.length)r.hist=r.hist.filter(e=>!(e[1]>=2024000&&e[1]<=2028000&&e[1]%1000===0)&&!(e[1]>=24000&&e[1]<=28000&&e[1]%1000===0&&/\/\s*(2[4-8])\b|20(2[4-8])/.test(r.pt||"")))}
(D.listings||[]).forEach(cleanHist);
// Honest scan-date, price, range, auction/EOI guide, and past-closing-date parsing: one shared source used everywhere.
// Freshness limits by data kind:
//  - Listings/prices/availability: warn after 2 days (ads change daily); expire after 14 days (never a green all-clear, withhold New/deal badges).
//  - Government hazard map checks (flood/bushfire/vegetation): 180 days (state planning layers update on multi-month/annual cycles).
//  - Any missing, broken, or future scan/check date counts as NOT CHECKED for everything depending on it.
const LISTING_WARN_DAYS=2,LISTING_MAX_DAYS=14,HAZARD_MAX_DAYS=180,FUTURE_SKEW_MS=15*60*1000;
const NOW_MS=Date.now();
function parseScanDate(val){
  if(val==null)return null;
  if(typeof val==="number"){
    if(!isFinite(val))return null;
    const ms=val<1e12?val*1000:val;
    const d=new Date(ms),yr=d.getUTCFullYear();
    if(isNaN(ms)||yr<2000||yr>2100)return null;
    const ymd=`${yr}-${String(d.getUTCMonth()+1).padStart(2,"0")}-${String(d.getUTCDate()).padStart(2,"0")}`;
    return {ms,ymd,dateOnly:false};
  }
  const s=String(val).trim();if(!s)return null;
  const m=s.match(/^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?)?$/i);
  if(!m)return null;
  const yr=+m[1],mo=+m[2],da=+m[3];
  if(yr<2000||yr>2100||mo<1||mo>12||da<1||da>31)return null;
  const chk=new Date(Date.UTC(yr,mo-1,da));
  if(chk.getUTCFullYear()!==yr||chk.getUTCMonth()!==mo-1||chk.getUTCDate()!==da)return null;
  const ymd=`${m[1]}-${m[2]}-${m[3]}`;
  if(m[4]==null)return {ms:Date.UTC(yr,mo-1,da),ymd,dateOnly:true};
  const hh=+m[4],mm=+m[5],ss=m[6]==null?0:+m[6];
  if(hh>23||mm>59||ss>59)return null;
  let tz=m[7]||"Z";if(/^[+-]\d{4}$/.test(tz))tz=tz.slice(0,3)+":"+tz.slice(3);
  const ms=Date.parse(`${ymd}T${m[4]}:${m[5]}:${m[6]||"00"}${tz}`);
  if(!isFinite(ms))return null;
  return {ms,ymd,dateOnly:false};
}
function isFutureDate(p,nowMs){
  if(!p)return false;
  if(p.dateOnly){const nd=new Date(nowMs);return p.ms>Date.UTC(nd.getFullYear(),nd.getMonth(),nd.getDate())}
  return p.ms>nowMs+FUTURE_SKEW_MS;
}
function formatPlainDate(p){
  if(!p||!p.ymd)return "";
  if(!p.dateOnly&&isFinite(p.ms))return new Date(p.ms).toLocaleDateString("en-AU",{day:"numeric",month:"short",year:"numeric",timeZone:"Australia/Sydney"});
  const [yr,mo,da]=p.ymd.split("-").map(Number);
  return new Date(Date.UTC(yr,mo-1,da)).toLocaleDateString("en-AU",{day:"numeric",month:"short",year:"numeric",timeZone:"UTC"});
}
function evaluateScan(raw,nowMs){
  const s=raw==null?"":String(raw).trim();
  if(!s)return {status:"missing",valid:false,listingValid:false,listingExpired:true,hazardValid:false,daysOld:null,ms:null,ymd:"",plainDate:"",
    shortLabel:"Scan date missing",shortReason:"scan date is missing",plainStatus:"scan date missing",
    bannerTitle:"Scan date is missing.",bannerBody:"We can't tell how old these listings are. Hazard checks are marked not checked, and prices or availability may have changed."};
  const p=parseScanDate(raw);
  if(!p)return {status:"broken",valid:false,listingValid:false,listingExpired:true,hazardValid:false,daysOld:null,ms:null,ymd:"",plainDate:"",
    shortLabel:"Scan date invalid",shortReason:"scan date is invalid",plainStatus:"scan date invalid",
    bannerTitle:"Scan date couldn't be read.",bannerBody:"The scan date in this file is broken. Hazard checks are marked not checked, and prices or availability may have changed."};
  const plainDate=formatPlainDate(p);
  if(isFutureDate(p,nowMs))return {status:"future",valid:false,listingValid:false,listingExpired:true,hazardValid:false,daysOld:null,ms:p.ms,ymd:p.ymd,plainDate,
    shortLabel:`Scan date in the future (${plainDate})`,shortReason:`scan date is in the future (${plainDate})`,plainStatus:`future scan date (${plainDate})`,
    bannerTitle:`Scan date is in the future (${plainDate}).`,bannerBody:"This file's scan date is after today. Hazard checks are marked not checked until a valid scan loads."};
  const nd=new Date(nowMs),todayUtc=Date.UTC(nd.getFullYear(),nd.getMonth(),nd.getDate());
  const exactDays=p.dateOnly?Math.max(0,Math.round((todayUtc-p.ms)/864e5)):Math.max(0,(nowMs-p.ms)/864e5);
  const daysOld=Math.floor(exactDays);
  const ageMs=p.dateOnly?exactDays*864e5:Math.max(0,nowMs-p.ms);
  const ageHours=Math.floor(ageMs/36e5);
  const ageWords=limit=>daysOld>limit?`${daysOld} days old`:`over ${limit} days old`;
  if(ageMs>HAZARD_MAX_DAYS*864e5){const al=ageWords(HAZARD_MAX_DAYS);return {status:"old",valid:true,listingValid:false,listingExpired:true,hazardValid:false,daysOld,ageHours,ageLabel:al,ms:p.ms,ymd:p.ymd,plainDate,
    shortLabel:`Scanned ${plainDate} (${al})`,shortReason:`scan is ${al} (over ${HAZARD_MAX_DAYS} days)`,plainStatus:`${plainDate} (${al})`,
    bannerTitle:`These listings are ${al}.`,bannerBody:`Last scanned ${plainDate} (over ${HAZARD_MAX_DAYS} days ago). Hazard checks are marked not checked, and prices or availability will have changed.`}}
  if(ageMs>LISTING_MAX_DAYS*864e5){const al=ageWords(LISTING_MAX_DAYS);return {status:"expired_listings",valid:true,listingValid:false,listingExpired:true,hazardValid:true,daysOld,ageHours,ageLabel:al,ms:p.ms,ymd:p.ymd,plainDate,
    shortLabel:`Scanned ${plainDate} (${al})`,shortReason:`listings are ${al} (over ${LISTING_MAX_DAYS} days)`,plainStatus:`${plainDate} (${al})`,
    bannerTitle:`These listings are ${al}.`,bannerBody:`Last scanned ${plainDate} (over ${LISTING_MAX_DAYS} days ago). Prices, deal labels and availability are not checked recently, so check the ad.`}}
  if(ageMs>LISTING_WARN_DAYS*864e5){const al=ageWords(LISTING_WARN_DAYS);return {status:"stale_listings",valid:true,listingValid:true,listingExpired:false,hazardValid:true,daysOld,ageHours,ageLabel:al,ms:p.ms,ymd:p.ymd,plainDate,
    shortLabel:`Scanned ${plainDate}`,shortReason:"",plainStatus:`${plainDate} (${al})`,
    bannerTitle:`These listings are ${al}.`,bannerBody:`Last scanned ${plainDate}. Prices may have changed and some blocks may have sold, so check the ad.`}}
  return {status:"ok",valid:true,listingValid:true,listingExpired:false,hazardValid:true,daysOld,ageHours,ageLabel:"",ms:p.ms,ymd:p.ymd,plainDate,
    shortLabel:`Scanned ${plainDate}`,shortReason:"",plainStatus:plainDate,bannerTitle:"",bannerBody:""};
}
const SCAN_INFO=evaluateScan(D.scanned,NOW_MS);
const SCAN_MS=SCAN_INFO.valid?SCAN_INFO.ms:NOW_MS;
const CLOSE_REF_MS=Math.max(SCAN_MS,NOW_MS);
const MONS={jan:0,january:0,feb:1,february:1,mar:2,march:2,apr:3,april:3,may:4,jun:5,june:5,jul:6,july:6,aug:7,august:7,sep:8,sept:8,september:8,oct:9,october:9,nov:10,november:10,dec:11,december:11};
function parsePriceRange(rawPt){
  if(!rawPt||!/[-–—]|\bto\b/i.test(rawPt))return null;
  const s=rawPt.replace(/\b\d{1,2}[.:]\d{2}\s*(?:-|–|—|to)\s*\d{1,2}[.:]\d{2}\s*(?:am|pm)?\b/gi," ");
  const re=/(\$)?\s*(\d[\d,]*(?:\.\d+)?)\s*(k|m|mil|million)?\s*(?:-|–|—|\bto\b)\s*(\$)?\s*(\d[\d,]*(?:\.\d+)?)\s*(k|m|mil|million)?(?![a-z0-9])/gi;
  const mult=u=>!u?1:/^k/i.test(u)?1e3:1e6;let m;
  while((m=re.exec(s))){
    const after=s.slice(m.index+m[0].length,m.index+m[0].length+12);
    if(/^\s*(acres?|ac\b|ha\b|hectares?|am\b|pm\b|km\b|mins?\b|lot|block)/i.test(after))continue;
    const u2=m[6]||"",u1=m[3]||(u2&&parseFloat(m[2].replace(/,/g,""))<1000?u2:"");
    const n1=parseFloat(m[2].replace(/,/g,""))*mult(u1),n2=parseFloat(m[5].replace(/,/g,""))*mult(u2);
    if(n1>=1e4&&n2>=1e4&&n1<=1e8&&n2<=1e8&&n2>n1&&n2<=n1*5)return [Math.round(n1),Math.round(n2)]}
  return null}
function parsePastClosing(x,rawPt){
  if(x.uo||x.sold||!rawPt)return null;
  if(!/clos|auc|e\.?o\.?i|express|tender|sharp|set date|\bby\b/i.test(rawPt))return null;
  if(/\bclosed\b/i.test(rawPt)&&/\b(e\.?o\.?i\.?|expression|tender|auction|offer)/i.test(rawPt))return {label:"closed",past:true};
  if(!/\b(auction|e\.?o\.?i\.?|expressions?\s+of\s+interest|tender|clos(?:e|es|ing)|offers?\b.{0,30}\bby\b|top\s+offer\s+by|set\s+date|sharp)\b/i.test(rawPt))return null;
  const s=rawPt.replace(/\bopen\s+(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*\b[^-|]*/gi," ");
  let day=null,mon=null,yr=null,m=s.match(/\b(\d{1,2})[\/.](\d{1,2})[\/.](\d{2,4})\b/);
  if(m){day=+m[1];mon=+m[2]-1;yr=+m[3];if(yr<100)yr+=2000}
  if(day==null){m=s.match(/\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b(?:\s*,?\s*(\d{2,4}))?/i);
    if(m){day=+m[1];mon=MONS[m[2].toLowerCase()];if(m[3]){yr=+m[3];if(yr<100)yr+=2000}}}
  if(day==null){m=s.match(/\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s+(\d{1,2})(?:st|nd|rd|th)?\b(?:\s*,?\s*(\d{2,4}))?/i);
    if(m){mon=MONS[m[1].toLowerCase()];day=+m[2];if(m[3]){yr=+m[3];if(yr<100)yr+=2000}}}
  if(day==null||mon==null||mon<0||mon>11||day<1||day>31)return null;
  if(yr==null){const refMs=x.listed?Date.parse(String(x.listed).slice(0,10)+"T00:00:00Z"):SCAN_MS;const refY=new Date(isNaN(refMs)?SCAN_MS:refMs).getUTCFullYear();const c1=Date.UTC(refY,mon,day);yr=c1>=(isNaN(refMs)?SCAN_MS:refMs)-7*864e5?refY:refY+1}
  const dt=Date.UTC(yr,mon,day);if(isNaN(dt)||dt>=CLOSE_REF_MS)return null;
  return {dt,label:new Date(dt).toLocaleDateString("en-AU",{day:"numeric",month:"short",year:"numeric",timeZone:"UTC"}),past:true}}
function priceInfo(x){
  if(x._pi)return x._pi;
  const pt=x.pt||"",ai=pt.indexOf(" Ad: "),rawPt=(ai>0?pt.slice(ai+5):pt).trim();
  const isLease=/^for\s+lease\b/i.test(rawPt);
  const maybeG=rawPt&&/auc|e\.?o\.?i|express|tender/i.test(rawPt);
  const isAuction=!!(maybeG&&/\bauction\b/i.test(rawPt)),isEoi=!!(maybeG&&/\b(e\.?o\.?i\.?|expressions?\s+of\s+interest)\b/i.test(rawPt)),isTender=!!(maybeG&&/\btender\b/i.test(rawPt));
  const guideKind=isAuction?"auction":isEoi?"eoi":isTender?"tender":"";
  const guideTag=guideKind==="auction"?"Auction guide":guideKind==="eoi"?"EOI guide":guideKind==="tender"?"Tender guide":"";
  const range=x.p?parsePriceRange(rawPt):null;
  const noPriceText=isLease?"For lease":isAuction?"Auction":isEoi?"Expressions of interest":isTender?"Tender":x.rough?"No set price":"Price on request";
  let suffix="";
  if(x.p){
    const rTxt=range?(Math.abs(x.p-range[0])<=Math.abs(x.p-range[1])?`–${short(range[1])}`:`(${short(range[0])}–${short(range[1])})`):"";
    if(rTxt&&guideTag)suffix=`${rTxt} (${guideTag})`;
    else if(guideTag)suffix=`(${guideTag})`;
    else if(rTxt)suffix=`${rTxt} range`;
  }
  const full=x.p?(short(x.p)+(suffix?" "+suffix:"")):noPriceText;
  const pastClose=parsePastClosing(x,rawPt);
  return (x._pi={rawPt,isLease,isAuction,isEoi,isTender,guideKind,guideTag,range,noPriceText,suffix,full,pastClose})}
// A block is only called a deal (or a Standout) when it asks less than its own likely sale price, in the rounded figures people see,
// never on an auction, EOI or tender guide, and never when under offer or sold. With no asking price or no likely sale price there is
// nothing to compare, so it is never a deal, a Standout or a top pick.
const noDeal=(p,fair)=>!!(p&&fair)&&(p>=fair||short(p)===short(fair));
(D.listings||[]).forEach(r=>{
  if(r.uo||r.sold)r.gstar=0;
  if(SCAN_INFO.listingExpired){if(r.v==="great"||r.v==="good")r.v=null;if(r.gstar)r.gstar=0}
  if(r.p&&/\b(auction|e\.?o\.?i\.?|expressions?\s+of\s+interest|tender)\b/i.test(r.pt||"")){const pi=priceInfo(r);if(pi.guideKind){r._guide=pi.guideKind;if(r.v==="great"||r.v==="good")r.v=null;if(r.gstar)r.gstar=0}}
  if(!r.p||!r.fair){if(r.v==="great"||r.v==="good")r.v=null;if(r.gstar)r.gstar=0}
  if(noDeal(r.p,r.fair)){if(r.v==="great"||r.v==="good")r.v="par";if(r.gstar)r.gstar=0}});
// The ad's map point is sometimes the middle of town: several ads share it, or it sits on a town centre.
// 400069 was looked at from above on 29 Dec 2026: its point is among the houses in Moama.
{const at=r=>r.lat+","+r.lng,n={},SEEN={"400069":"-36.107769012,144.762283325"};(D.listings||[]).forEach(r=>{if(r.lat&&!r.approx)n[at(r)]=(n[at(r)]||0)+1});
 (D.listings||[]).forEach(r=>{if(r.lat&&!r.approx&&(n[at(r)]>1||(r.town&&r.town[1]<=1)||SEEN[r.id]===at(r)))r._pt=1})}
// Work out from verified lot-level checks which hazard layers exist per state (no fixed list of states).
const STATE_CHK={};(D.listings||[]).forEach(r=>{if(!r.chk||!r.s||r.approx||r._pt)return;const s=STATE_CHK[r.s]||(STATE_CHK[r.s]={});if(r.chk.flood)s.flood=1;if(r.chk.fire)s.fire=1;if(r.chk.veg)s.veg=1});
// The same block is sometimes advertised twice (same address, size and price). It shows once, with every ad linked on its page.
const AKA={},RAWN=(D.listings||[]).length;
const sameAd=x=>{const nm=t=>String(t||"").toLowerCase().replace(/[^a-z0-9]+/g," ").trim(),a=nm(x.addr);return /^(lot )?\d/.test(a)?[a,x.a,x.p||nm(x.pt),!!x.uo].join("|"):"id"+x.id};
const L=(()=>{const g={};
  (D.listings||[]).forEach(x=>{const k=sameAd(x);(g[k]=g[k]||[]).push(x)});
  return Object.values(g).map(v=>{if(v.length<2)return v[0];
    v.sort((a,b)=>(b.bed?1:0)-(a.bed?1:0)||String(b.listed||"").localeCompare(String(a.listed||"")));const m=v[0];m.ads=v.slice(1);
    ["feats","flags"].forEach(f=>m[f]=[...new Set(v.flatMap(x=>x[f]||[]))]);
    v.slice(1).forEach(x=>{AKA[x.id]=m;if(x._catch){m._catch=1;m.v=null}if(x._guide&&!m._guide){m._guide=x._guide;if(m.v==="great"||m.v==="good")m.v=null;if(m.gstar)m.gstar=0}if(x.chk){const ov=[...new Set([...((m.chk&&m.chk.ov)||[]),...(x.chk.ov||[])])];m.chk=Object.assign({},x.chk,m.chk);if(ov.length)m.chk.ov=ov}if(x.gx&&x.gx.bad){m.gx=m.gx||{};m.gx.bad=[...new Set([...(m.gx.bad||[]),...x.gx.bad])]}});delete m._ab;delete m._pi;return m})})();
D.listings=L;
const VN={why:"Unusually cheap: find out why",great:"Great deal against similar blocks",good:"Good deal against similar blocks",par:"At or over likely price",fair:"Fair price",high:"A bit high",over:"Overpriced",none:"No price shown",gone:"Under offer / sold",check:"Read the catch first",guide:"Guide only"};
const FEAT={house:"House or cabin",dam:"Dam",bore:"Bore",creek:"Creek or river",power:"Power",solar:"Solar",shed:"Shed",fenced:"Fenced",bitumen:"Sealed road",rain:"Good rainfall",vendor:"Vendor finance",titles:"More than one title",subdiv:"Mentions subdivision",bush:"Bush block"};
const FLAG={covenant:"Covenant / conservation agreement",nobuild:"No house allowed",lease:"Leasehold",access:"Check legal access",flood:"Flood-prone",remote:"Off-grid, no services",gas:"Gas wells",station:"Pastoral station: priced on its own"};
const BADFLAG={covenant:"covenant",leasehold:"lease","may not be allowed to build":"nobuild","access doubtful":"access","pastoral station":"station"};
// ONE shared risk and check assessment for every screen: cards, detail page, Risks, checklist, Compare, map pop-ups,
// scatter chart, filters, sort, saved list, exports, shared links and search text.
// Treats approximate, town-centre, shared-point, missing, failed or old (>180d) checks as NOT CHECKED.
function assessBlock(x){
  if(x._ab)return x._ab;
  const c=(x.chk&&typeof x.chk==="object")?x.chk:null,b=(x.gx&&Array.isArray(x.gx.bad))?x.gx.bad:[],fl=Array.isArray(x.flags)?x.flags:[];
  const pi=priceInfo(x),pt=x.pt||"",ai=pt.indexOf(" Ad: "),chkNote=ai>0?pt.slice(0,ai):"";
  const flagKeys=new Set(fl);
  b.forEach(k=>{if(BADFLAG[k])flagKeys.add(BADFLAG[k]);else if(k==="flood area")flagKeys.add("flood");else if(k==="bushfire prone")flagKeys.add("fire");else if(k==="protected vegetation")flagKeys.add("veg")});
  if(chkNote){
    if(/\b(crown lease|leasehold|grazing licence)\b/i.test(chkNote))flagKeys.add("lease");
    if(/\bno right to build\b/i.test(chkNote))flagKeys.add("nobuild");
    if(/\b(covenant|conservation zone|public conservation|biodiversity agreement)\b/i.test(chkNote))flagKeys.add("covenant");
    if(/\b(way in crosses|unformed council road|no legal access|4wd needed)\b/i.test(chkNote))flagKeys.add("access");
    if(/\b(floods|flood overlays?)\b/i.test(chkNote))flagKeys.add("flood");
  }
  const hasFlood=!!((c&&c.flood)||flagKeys.has("flood")||b.includes("flood area"));
  const hasFire=!!((c&&c.fire)||b.includes("bushfire prone"));
  const hasBurnt=!!(c&&c.burnt);
  const hasVeg=!!((c&&c.veg)||b.includes("protected vegetation"));
  if(hasFlood)flagKeys.add("flood");if(hasFire)flagKeys.add("fire");if(hasVeg)flagKeys.add("veg");
  const problems=[],seen=new Set();
  const add=(key,text,sev,kind,detail)=>{const norm=String(text||"").trim().replace(/\.+$/,"");if(!norm)return;const dk=norm.toLowerCase();if(seen.has(dk))return;seen.add(dk);problems.push({key,text:norm,sev,kind,detail:detail||""})};
  // 1. Mapped & land hazards (most serious first)
  if(hasFlood)add("flood","Flood area",1,"hazard",c&&c.flood);
  if(hasFire)add("fire","Bushfire prone",2,"hazard",c&&c.fire);
  if(hasBurnt)add("burnt","Burnt recently",2,"hazard",cleanBurnt(c.burnt));
  if(hasVeg)add("veg","Protected vegetation",3,"hazard",c&&c.veg);
  // 2. Title, tenure, building, access & manual catches
  if(chkNote){
    const sev=/\bno right to build|crown lease|leasehold|grazing licence|covenant|conservation|biodiversity|way in|unformed|flood|lease, not a sale/i.test(chkNote)?4:8;
    add("chk_note",chkNote,sev,"catch");flagKeys.add("chk_note");
  }
  const noteCovers=re=>chkNote&&re.test(chkNote);
  if(flagKeys.has("nobuild")&&!noteCovers(/\bno right to build|no house allowed/i))add("nobuild",FLAG.nobuild,4,"catch");
  if(flagKeys.has("lease")&&!noteCovers(/\b(crown lease|leasehold|grazing licence|lease, not a sale)\b/i))add("lease",FLAG.lease,5,"catch");
  if(flagKeys.has("covenant")&&!noteCovers(/\b(covenant|conservation|biodiversity agreement)\b/i))add("covenant",FLAG.covenant,6,"catch");
  if(flagKeys.has("access")&&!noteCovers(/\b(access|way in|unformed council road|4wd needed)\b/i))add("access",FLAG.access,7,"catch");
  if(x.mt_warn)add("mt_warn","Multi-title price range: confirm what the price covers",8,"catch");
  if(x.uo){add("uo","Under offer or contract",8,"catch");flagKeys.add("uo")}
  if(SCAN_INFO.listingExpired){
    const staleMsg=SCAN_INFO.valid?`Scan is ${SCAN_INFO.ageLabel||(SCAN_INFO.daysOld+" days old")} (${SCAN_INFO.plainDate}) — price and availability not checked recently`:`Scan date problem (${SCAN_INFO.shortReason}) — price and availability not checked`;
    add("scan_stale",staleMsg,8,"catch");flagKeys.add("scan_stale");
  }
  if(pi.pastClose&&!noteCovers(/check it'?s still for sale/i)){
    add("past_date",pi.pastClose.label==="closed"?"Closing date passed — check it's still for sale":`Closing date passed (${pi.pastClose.label}) — check it's still for sale`,8,"catch");
    flagKeys.add("past_date");
  }
  if(x.v==="why"||b.some(k=>/^price so low/.test(k))){add("why","Unusually cheap: find out why",9,"catch");flagKeys.add("why")}
  // 3. Secondary mapped hazards & other flags
  if(b.includes("very steep"))add("steep","Very steep",11,"hazard");
  if(c&&c.scl)add("scl","Strategic cropping land",11,"hazard",c.scl);
  const ov=((c&&c.ov)||[]).filter(k=>/^(ESO|SLO|EMO|SMO)/.test(k));
  if(ov.length)add("ov","Environment or erosion overlay",11,"hazard",ov.join(", "));
  if(flagKeys.has("gas"))add("gas",FLAG.gas,12,"catch");
  if(flagKeys.has("station"))add("station",FLAG.station,12,"catch");
  if(flagKeys.has("remote"))add("remote",FLAG.remote,12,"catch");
  fl.forEach(k=>{if(!["flood","nobuild","lease","covenant","access","gas","station","remote"].includes(k))add("flag_"+k,FLAG[k]||cap(k),12,"catch")});
  b.forEach(k=>{if(!BADFLAG[k]&&!/^(flood area|bushfire prone|protected vegetation|very steep|price so low)/.test(k))add("bad_"+k,cap(k),12,"catch")});
  if(problems.length>1)problems.sort((p,q)=>p.sev-q.sev);
  // 4. Not-checked layers: approximate, town-centre, shared-point, missing, failed, or old/undated/broken/future checks are all NOT CHECKED.
  const chkDateOk=(()=>{
    if(!SCAN_INFO.hazardValid)return false;
    if(!c)return false;
    const ts=c.at??c.ts??c.date??c.checked;if(ts==null)return true;
    const tp=parseScanDate(ts);if(!tp||isFutureDate(tp,NOW_MS))return false;
    const refMs=Math.max(NOW_MS,SCAN_MS);
    return (refMs-tp.ms)<=HAZARD_MAX_DAYS*864e5;
  })();
  const chkBad=!(c&&!x.approx&&!x._pt&&!c.stale&&c.failed!==true&&!c.err&&!c.error&&!(typeof c.status==="string"&&/^(failed|fail|error|maintenance|unavailable|denied|limit|timeout)$/i.test(c.status.trim()))&&chkDateOk);
  const layerErr=k=>!!(c&&((Array.isArray(c.failed)&&c.failed.includes(k))||c[k+"_err"]||c[k]===null||c[k]===false));
  const st=chkBad?{}:(STATE_CHK[x.s]||{});
  const nc=[];
  if(!hasFlood&&!(!chkBad&&!layerErr("flood")&&(c.flood||st.flood)))nc.push("flood");
  if(!hasFire&&!(!chkBad&&!layerErr("fire")&&(c.fire||st.fire)))nc.push("bushfire");
  if(!hasVeg&&!(!chkBad&&!layerErr("veg")&&(c.veg||st.veg)))nc.push("vegetation");
  // The stricter test for a Standout or a top pick: flood, bushfire AND vegetation each looked up at this block's own map point, with a
  // good date, no failure and no error. Something already found on an old or failed check still shows as a risk, but doesn't count here.
  const failedMap=!!(c&&c.failed&&(!Array.isArray(c.failed)||c.failed.some(k=>/^(flood|fire|bushfire|veg|vegetation)$/i.test(String(k).trim()))));
  const mapsOk=!chkBad&&!failedMap&&!!(x.lat&&x.lng)&&(c.at??c.ts??c.date??c.checked)!=null&&/^(|ok|done|complete|success)$/i.test(String(c.status??"").trim())
    &&["flood","fire","veg"].every(k=>!layerErr(k)&&!!(c[k]||st[k]));
  const ncStr=nc.length?cap(joinList(nc,"and"))+" not checked":"";
  const hazards=problems.filter(p=>p.kind==="hazard").map(p=>p.text.toLowerCase());
  const nonMapProblems=problems.filter(p=>p.kind!=="hazard");
  const problemTexts=problems.map(p=>p.text);
  const clear=problems.length===0&&nc.length===0;
  const hasCovenantOrLease=flagKeys.has("covenant")||flagKeys.has("nobuild")||flagKeys.has("lease");
  const searchText=[...problemTexts,ncStr,pi.guideTag,pi.isLease?"for lease":""].filter(Boolean).join(" ");
  return (x._ab={problems,problemTexts,hazards,nonMapProblems,notChecked:nc,ncText:ncStr,mapsOk,clear,hasProblem:problems.length>0,hasFlood,hasFire,hasBurnt,hasVeg,hasCovenantOrLease,flagKeys,spotUncertain:!!(x.approx||x._pt),searchText})}
// Format risk summary for tight spaces: never hide flood/bushfire/veg, show most serious first + count of any remaining, always keep not-checked.
function formatWarn(a,maxShown=4){
  const ps=a.problems;
  const core=ps.filter(p=>p.sev<=3).length;
  const take=Math.max(maxShown,core);
  const shown=ps.slice(0,take).map(p=>cut(p.text,95).replace(/\.+$/,""));
  const rest=ps.length-shown.length;
  if(rest>0)shown.push(`+${rest} more`);
  if(a.ncText)shown.push(a.ncText);
  return shown.join(" · ")}
function ncExplain(a){
  if(!a.ncText)return "";
  const noun=a.notChecked.length>1?"them":"it";
  if(!SCAN_INFO.hazardValid){
    if(SCAN_INFO.status==="old")return `We can't rely on these map checks because the scan is ${SCAN_INFO.ageLabel||(SCAN_INFO.daysOld+" days old")} (${SCAN_INFO.plainDate}, over the ${HAZARD_MAX_DAYS}-day limit), so treat ${noun} as unknown and check with the council.`;
    return `We can't verify when these map checks were run (${SCAN_INFO.shortReason}), so treat ${noun} as unknown and check with the council.`;
  }
  return `We have no verified lot-level ${joinList(a.notChecked,"or")} map result for this block, so treat ${noun} as unknown and check with the council.`;
}
// A Standout must have had its flood, bushfire and vegetation maps checked. One that hasn't keeps its other marks, and is counted as waiting.
// The website, the phone page and the phone alerts (alerts.py, through standout_rules.js) all use this one rule.
const mapsOk=x=>assessBlock(x).mapsOk;
L.forEach(x=>{if(x.gstar&&!mapsOk(x)){x.gstar=0;x._starWait=1}});
const hazardsOf=x=>assessBlock(x).hazards;
const notChecked=x=>assessBlock(x).notChecked;
const ncText=x=>assessBlock(x).ncText;
const checksOf=x=>assessBlock(x).problemTexts;
const gone=x=>x.uo||x.sold;
// Why the Standouts list is empty, in words for the page. Blank when there are Standouts to show.
const starWhy=()=>{const live=L.filter(x=>!gone(x));if(!L.length||live.some(x=>x.gstar))return "";
  if(SCAN_INFO.listingExpired)return `The ${SCAN_INFO.shortReason}, so we don't call any block a Standout until a new scan loads.`;
  const n=live.filter(x=>x._starWait).length,one=n===1;
  return n?`${n} block${one?" ticks":"s tick"} everything else, but ${one?"its":"their"} flood, bushfire or vegetation maps haven't all been checked, so we don't call ${one?"it a Standout":"them Standouts"}.`:"No block ticks everything today. New listings are checked every day."};
const noP=x=>priceInfo(x).noPriceText,adSays=x=>`Ad says “${x.pt}”`,priceFull=x=>priceInfo(x).full;
const vkey=x=>gone(x)?"gone":x._catch?"check":(x._guide&&!x.v)?"guide":(x.v||"none");
const verdictLabel=x=>{const vk=vkey(x);return vk==="guide"?(priceInfo(x).guideTag||VN.guide):vk==="why"?"Unusually cheap":(VN[vk]||"")};
return {NOFIG,cleanHist,short,cut,cap,joinList,cleanBurnt,LISTING_WARN_DAYS,LISTING_MAX_DAYS,HAZARD_MAX_DAYS,parseScanDate,evaluateScan,SCAN_INFO,ncExplain,parsePriceRange,parsePastClosing,priceInfo,noDeal,STATE_CHK,AKA,RAWN,sameAd,L,VN,FEAT,FLAG,assessBlock,formatWarn,hazardsOf,notChecked,mapsOk,starWhy,ncText,checksOf,gone,noP,adSays,priceFull,vkey,verdictLabel};
};
