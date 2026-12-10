/* Level 5 features for Acreage Finder: a picture from above for every block, and real maps (street + satellite).
   Loads before the main script and only uses the main script's helpers when the main script calls L5.*.
   Map pictures come from free public services with their credit shown. No keys, nothing stored on a server.
   Sources: src/l5.js + src/l5.css + vendor/leaflet. Run build_l5.py to copy them into acreage.html. */
(function(){
"use strict";
const LF=window.leaflet||null;
try{if(LF&&LF.noConflict)LF.noConflict()}catch(e){}
const TILE=256,AUS=[[-44.5,111.5],[-9.5,155]];
const SRC={
 sat:{u:(z,x,y)=>`https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/${z}/${y}/${x}`,t:"https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",max:17,by:"Imagery © Esri, Maxar, Earthstar Geographics"},
 sat2:{u:(z,x,y)=>`https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2020_3857/default/g/${z}/${y}/${x}.jpg`,max:14,by:"Sentinel-2 cloudless by EOX"},
 street:{t:"https://tile.openstreetmap.org/{z}/{x}/{y}.png",max:19,by:'© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors'}};
let P={s:"street",b:"sat"};try{Object.assign(P,JSON.parse(localStorage.getItem("af-l5")||"{}"))}catch(e){}
const saveP=()=>{try{localStorage.setItem("af-l5",JSON.stringify(P))}catch(e){}};
const el$=id=>document.getElementById(id);
// the main script hands over its helpers once they exist (it runs inside its own function, so they are not global)
let L=[],byId={},esc=String,short=String,acres=String,gone=()=>false,blockKey=()=>"",row=()=>"",setSview=()=>{},renderSearch=()=>{},app=null;
function use(o){app=o;({L,byId,esc,short,acres,gone,blockKey,row,setSview,renderSearch}=o)}
const cssVar=(v,d)=>{const s=getComputedStyle(document.documentElement).getPropertyValue(v).trim();return s||d};

// ---- pictures from above: a box fills itself with satellite tiles, centred on the block, when it scrolls into view
const tileXY=(lat,lng,z)=>{const n=2**z,s=Math.sin(lat*Math.PI/180);return[(lng+180)/360*n,(0.5-Math.log((1+s)/(1-s))/(4*Math.PI))*n]};
function zoomFor(lat,ac,w,ap){
  const side=Math.sqrt(Math.max(ac||40,5)*4046.86);let span=Math.max(800,side*3.2);if(ap)span=Math.max(span,8000);
  return Math.max(8,Math.min(16,Math.floor(Math.log2(40075016.686*Math.cos(lat*Math.PI/180)*w/(TILE*span)))))}
function aer(x,cls){
  if(!x||!x.lat||!x.lng)return"";
  return `<span class="aer ${cls||""}" data-ll="${(+x.lat).toFixed(5)},${(+x.lng).toFixed(5)}" data-ac="${+x.a||0}"${x.approx?' data-ap="1"':""} aria-hidden="true"></span>`}
function thumb(x,cls){return x&&x.lat&&x.lng?aer(x,cls):(cls==="ri-ph"?'<span class="ri-ph aer-none" aria-hidden="true"></span>':"")}
function fill(el){
  if(el.dataset.on)return;const r=el.getBoundingClientRect();if(r.width<8||r.height<8)return;el.dataset.on="1";
  const ll=el.dataset.ll.split(",").map(Number),lat=ll[0],lng=ll[1],k=r.width>=420&&(window.devicePixelRatio||1)>1.4?2:1;
  const z=Math.min(SRC.sat.max,zoomFor(lat,+el.dataset.ac,r.width,!!el.dataset.ap)+(k>1?1:0)),T=TILE/k,n=2**z,f=tileXY(lat,lng,z),hw=r.width/2/T+.05,hh=r.height/2/T+.05;
  let h="";
  for(let ty=Math.floor(f[1]-hh);ty<=Math.floor(f[1]+hh);ty++)for(let tx=Math.floor(f[0]-hw);tx<=Math.floor(f[0]+hw);tx++){
    if(ty<0||ty>=n)continue;const X=((tx%n)+n)%n;
    h+=`<img alt="" decoding="async" width="${T}" height="${T}" data-t="${z}/${X}/${ty}" style="left:calc(50% + ${((tx-f[0])*T).toFixed(1)}px);top:calc(50% + ${((ty-f[1])*T).toFixed(1)}px)" src="${SRC.sat.u(z,X,ty)}">`}
  el.insertAdjacentHTML("afterbegin",h)}
// a tile that fails tries the open Sentinel-2 picture once; a box with no picture at all steps aside quietly
document.addEventListener("error",e=>{
  const im=e.target;if(!im||im.tagName!=="IMG"||!im.dataset||!im.dataset.t)return;const box=im.closest(".aer");if(!box)return;
  const t=im.dataset.t.split("/").map(Number);
  if(!im.dataset.f&&t[0]<=SRC.sat2.max){im.dataset.f="1";im.src=SRC.sat2.u(t[0],t[1],t[2]);return}
  im.remove();if(!box.querySelector("img")){box.classList.add("aer-off");const fig=box.closest(".bp-aer");if(fig)fig.classList.add("off")}},true);
document.addEventListener("load",e=>{const im=e.target;if(im&&im.tagName==="IMG"&&im.dataset&&im.dataset.t){const box=im.closest(".aer");if(box)box.classList.add("aer-in")}},true);
const io="IntersectionObserver" in window?new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting){io.unobserve(e.target);fill(e.target)}}),{rootMargin:"250px"}):null;
function scan(){document.querySelectorAll(".aer[data-ll]:not([data-seen])").forEach(el=>{el.dataset.seen="1";if(io)io.observe(el);else fill(el)})}
let pend=0;const kick=()=>{if(!pend){pend=1;requestAnimationFrame(()=>{pend=0;scan()})}};
if("MutationObserver" in window)new MutationObserver(kick).observe(document.documentElement,{childList:true,subtree:true});
document.addEventListener("DOMContentLoaded",kick);

function blockAerial(x){
  if(!x||!x.lat||!x.lng)return"";
  return `<figure class="bp-aer">${aer(x)}${x.approx?'<span class="aer-ring"></span>':'<span class="aer-dot"></span>'}<figcaption><span>${x.approx?"From above: the country around "+esc(x.sub)+". The listing doesn't give the exact spot.":"From above: where this block sits"}</span><small>${SRC.sat.by}</small></figcaption></figure>`}

// ---- real maps
function baseMap(el,which,key){
  const m=LF.map(el,{preferCanvas:true,scrollWheelZoom:false,minZoom:3,maxZoom:18,maxBounds:[[-56,92],[2,172]],maxBoundsViscosity:.6,zoomSnap:.5});
  m.attributionControl.setPrefix(false);
  const wrap=el.parentNode;let ok=0,bad=0;
  const mk=k=>{
    const ly=LF.tileLayer(SRC[k].t,{maxZoom:18,maxNativeZoom:k==="sat"?SRC.sat.max:18,attribution:SRC[k].by});
    ly.on("tileload",()=>{ok++;wrap.classList.remove("l5-notiles")});
    ly.on("tileerror",e=>{
      if(k==="sat"&&e.tile&&!e.tile.dataset.f&&e.coords.z<=SRC.sat2.max){e.tile.dataset.f="1";e.tile.src=SRC.sat2.u(e.coords.z,e.coords.x,e.coords.y);return}
      bad++;if(!ok&&bad>=4){wrap.classList.add("l5-notiles");const ov=el$("amapOvW");if(ov&&wrap.id==="lmapWrap")ov.open=true}});
    return ly};
  const layers={street:mk("street"),sat:mk("sat")};let cur=null,tog=null;
  const set=k=>{if(!layers[k])k="street";if(cur)m.removeLayer(layers[cur]);cur=k;layers[k].addTo(m);P[key]=k;saveP();if(tog)tog.querySelectorAll("button").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.ly===k)))};
  const T=LF.Control.extend({options:{position:"topright"},onAdd(){
    tog=LF.DomUtil.create("div","l5-tog");tog.innerHTML='<button type="button" data-ly="street">Map</button><button type="button" data-ly="sat">Satellite</button>';
    LF.DomEvent.disableClickPropagation(tog);tog.addEventListener("click",e=>{const b=e.target.closest("[data-ly]");if(b)set(b.dataset.ly)});return tog}});
  m.addControl(new T());set(which);
  m.on("click",()=>m.scrollWheelZoom.enable());m.on("mouseout",()=>m.scrollWheelZoom.disable());
  return m}
function pins(grp,list){
  const c={navy:cssVar("--navy","#14304A"),gold:cssVar("--gold","#F7C33B"),ok:cssVar("--ok","#1F7A4D")};
  grp.clearLayers();
  list.filter(x=>x.lat&&x.lng).sort((a,b)=>(a.gstar?2:a.gok?1:0)-(b.gstar?2:b.gok?1:0)).forEach(x=>{
    const st=x.gstar?{radius:7,color:c.navy,weight:2,fillColor:c.gold,fillOpacity:1}:x.gok?{radius:5.5,color:"#fff",weight:1.5,fillColor:c.ok,fillOpacity:.95}:{radius:4.5,color:"#fff",weight:1,fillColor:"#5F7387",fillOpacity:.9};
    const mk=LF.circleMarker([x.lat,x.lng],st);mk.afx=x;grp.addLayer(mk)})}
function popHtml(xs){
  return `<div class="l5-pop">${xs.slice(0,5).map(x=>`<a href="#${blockKey(x)}"><b>${esc(x.sub)} ${x.s} · ${acres(x.a)}</b><span>${x.p?short(x.p):"Price on request"}${x.fair?" · likely sale "+short(x.fair):""}</span><span>${x.gs!=null?"Growth "+x.gs+"/100":"No growth score yet"}${x.gstar?" · ★ Standout":x.gok?" · Must-haves ✓":""}${x.approx?" · spot is approximate":""}</span><em>Open this block →</em></a>`).join("")}${xs.length>5?`<div class="more">and ${xs.length-5} more right here. Zoom in, or use the list under the map.</div>`:""}</div>`}
function popAt(m,e,list){ // several blocks can share one spot (a town centre), so a tap lists every block under the finger
  const p=m.latLngToContainerPoint(e.latlng),near=[];
  for(const x of list){if(!x.lat||!x.lng)continue;const q=m.latLngToContainerPoint([x.lat,x.lng]),d=(q.x-p.x)**2+(q.y-p.y)**2;if(d<=169)near.push([d,x])}
  near.sort((a,b)=>a[0]-b[0]);const xs=near.length?near.map(n=>n[1]):[e.layer.afx];
  LF.popup({maxWidth:290,autoPanPadding:[16,16]}).setLatLng(e.layer.getLatLng()).setContent(popHtml(xs)).openOn(m)}

// the Search map
let sm=null,sgrp=null,slist=[],ssig=null,area=null,needFit=false;
const inB=(x,b)=>!!(x.lat&&x.lng)&&x.lat>=b[0]&&x.lat<=b[2]&&x.lng>=b[1]&&x.lng<=b[3];
const boundsOf=m=>{const B=m.getBounds();return[B.getSouth(),B.getWest(),B.getNorth(),B.getEast()]};
function fit(){
  const el=el$("lmap");if(!el||!el.offsetWidth)return; // hidden right now: the size watcher calls back when it shows
  needFit=false;sm.invalidateSize();const pts=slist.filter(x=>x.lat&&x.lng).map(x=>[x.lat,x.lng]);
  if(pts.length)sm.fitBounds(LF.latLngBounds(pts).pad(.08),{maxZoom:11,animate:false});else sm.fitBounds(AUS,{animate:false});areaList()}
function areaList(){
  const box=el$("lmapList"),el=el$("lmap");if(!box||!sm||!el||!el.offsetWidth)return;
  const b=boundsOf(sm),vis=slist.filter(x=>inB(x,b)),n=vis.length;
  box.innerHTML=`<div class="l5-area"><b>${n.toLocaleString("en-AU")} ${n===1?"block":"blocks"} in this part of the map</b>${n?'<button type="button" class="btn ghost" id="l5AreaBtn">Show them all as a list</button>':""}</div>`
    +(n?`<div class="rows">${vis.slice(0,5).map(x=>row(x)).join("")}</div>`:'<div class="empty-row">No blocks here. Zoom out or move the map.</div>')}
function searchMap(list,sig){
  slist=list;const wrap=el$("lmapWrap");if(!LF||!wrap)return;
  if(!sm){
    wrap.innerHTML='<div class="lmap" id="lmap"></div><div class="l5-note">The map pictures can\'t load here, so the simple map of Australia is open below.</div><div id="lmapList"></div>';
    sm=baseMap(el$("lmap"),P.s,"s");sgrp=LF.featureGroup().addTo(sm);
    sgrp.on("click",e=>popAt(sm,e,slist));sm.on("moveend",areaList);sm.setView([-28,134],4);
    if("ResizeObserver" in window)new ResizeObserver(()=>{if(!el$("lmap").offsetWidth)return;sm.invalidateSize();if(needFit)fit()}).observe(el$("lmap"))}
  pins(sgrp,list);
  if(sig!==ssig){ssig=sig;needFit=true;fit()}else areaList()}
const inArea=x=>!area||inB(x,area);
function chip(host,sview){
  if(!host||!area||sview==="map")return;
  host.insertAdjacentHTML("beforeend",' <button type="button" class="l5-chip" id="l5AreaX" aria-label="Stop limiting the list to the map area">Map area only ✕</button>')}

// the map on a block page (made when its tab first shows)
let bm=null,bro=null;
function blockMapBox(x){
  if(!LF||!x||!x.lat||!x.lng)return"";const q=`${x.lat},${x.lng}`;
  return `<div><div class="lmini" id="bpMap"></div><div class="l5-note">The map pictures can't load here. Use the Google Maps button instead.</div></div>
  <div class="l5-links"><a href="https://www.google.com/maps/search/?api=1&query=${q}" target="_blank" rel="noopener">Open in Google Maps ↗</a><a href="https://www.google.com/maps/dir/?api=1&destination=${q}" target="_blank" rel="noopener">Directions ↗</a></div>
  <div class="muted" style="font-size:12.5px">${x.approx?"The listing doesn't give the exact spot, so the dashed circle shows the area. ":"The gold marker is this block. "}Dots are other blocks for sale nearby: tap one to open it.</div>`}
function block(x){
  if(bm){try{bm.remove()}catch(e){}bm=null}if(bro){bro.disconnect();bro=null}
  const el=el$("bpMap");if(!LF||!el||!x||!x.lat||!x.lng)return;
  const start=()=>{
    if(bm){bm.invalidateSize();return}if(!el.offsetWidth)return;
    bm=baseMap(el,P.b,"b");bm.setView([x.lat,x.lng],x.approx?11:x.a<60?15:x.a<300?14:x.a<1500?13:12);
    const near=L.filter(o=>o!==x&&o.lat&&o.lng&&!gone(o)&&Math.abs(o.lat-x.lat)<1.5&&Math.abs(o.lng-x.lng)<2),grp=LF.featureGroup().addTo(bm);
    pins(grp,near);grp.on("click",e=>popAt(bm,e,near));
    const gold=cssVar("--gold","#F7C33B");
    if(x.approx)LF.circle([x.lat,x.lng],{radius:3000,color:gold,weight:3,dashArray:"8 7",fillColor:gold,fillOpacity:.14,interactive:false}).addTo(bm);
    else{LF.circleMarker([x.lat,x.lng],{radius:18,color:gold,weight:2.5,fill:false,interactive:false}).addTo(bm);LF.circleMarker([x.lat,x.lng],{radius:10,color:"#fff",weight:3,fillColor:gold,fillOpacity:1,interactive:false}).addTo(bm)}};
  start();if("ResizeObserver" in window){bro=new ResizeObserver(start);bro.observe(el)}}

// share a block: the phone's own share sheet where there is one, otherwise copy the link
function shareBtn(x){return `<button type="button" class="watch" data-share="${esc(x.id)}">Share</button>`}
function copyText(t){
  if(navigator.clipboard&&navigator.clipboard.writeText)return navigator.clipboard.writeText(t);
  return new Promise((res,rej)=>{const a=document.createElement("textarea");a.value=t;a.setAttribute("readonly","");a.style.cssText="position:fixed;left:-99px;top:0;opacity:0";document.body.appendChild(a);a.select();let ok=false;try{ok=document.execCommand("copy")}catch(e){}a.remove();ok?res():rej()})}
document.addEventListener("click",e=>{
  const t=e.target;if(!t||!t.closest)return;
  if(t.closest("#l5AreaBtn")&&sm){area=boundsOf(sm);setSview("list");const s=el$("v-search");if(s)s.scrollIntoView();return}
  if(t.closest("#l5AreaX")){area=null;renderSearch();return}
  const b=t.closest("[data-share]");
  if(b){const x=byId[b.dataset.share];if(!x)return;
    const url=(location.protocol==="file:"?"https://zeus4127.github.io/acreage-finder/":location.origin+location.pathname)+"#"+blockKey(x),title=`${x.sub} ${x.s} · ${acres(x.a)}${x.p?" · "+short(x.p):""}`;
    const done=w=>{b.textContent=w;setTimeout(()=>{b.textContent="Share"},1800)};
    if(navigator.share)navigator.share({title:title+" · Acreage Finder",url}).catch(()=>{});
    else copyText(url).then(()=>done("Link copied"),()=>done("Couldn't copy"))}});

window.L5={ok:!!LF,use,get app(){return app},aer,thumb,blockAerial,blockMapBox,block,searchMap,inArea,chip,shareBtn,
  stats:()=>({leaflet:!!LF,searchMap:!!sm,pins:sgrp?sgrp.getLayers().length:0,blockMap:!!bm,area:!!area})};
})();
