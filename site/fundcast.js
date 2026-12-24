// Shared by index.html and rules.html: reading the data, the scoring, and small helpers. No library, no server of ours in between.
const $=q=>document.querySelector(q),E=(t,a,x)=>{const e=document.createElementNS('http://www.w3.org/2000/svg',t);for(const k in a)e.setAttribute(k,a[k]);if(x!=null)e.textContent=x;return e};
const UNIT=1e-8,HOUR=36e5,DAYS=14;
// D holds what is loaded so far. The coins and the units never change, so the page can draw its frame before anything answers.
const D={coins:['BTC','ETH','SOL','XRP','DOGE','HYPE','SUI','AVAX','LINK','BNB'],qs:[.1,.25,.5,.75,.9],unit:UNIT,miners:[]};
const S={file:'wait',chain:'wait',hl:'wait',slow:false,pause:0}; // wait, ok, failed, and for the chain also nobody (no fresh feed, and no paid miner has a forecast open)
let coin='BTC',side=1,size=1e5;
const now=()=>Math.floor(Date.now()/HOUR),wait=ms=>new Promise(r=>setTimeout(r,ms));
const usd=(v,d=0)=>{const a=+Math.abs(v).toFixed(d);return (v<0&&a?'-$':'$')+a.toLocaleString('en-US',{minimumFractionDigits:d,maximumFractionDigits:d})};
const cents=(...v)=>Math.max(...v.map(Math.abs))<20?2:0;   // small sums show cents, and one block of text never mixes the two
const amt=r=>r*24*size*side;                               // funding rate per hour -> dollars over 24 hours, + means you collect
const fmt=(h,o)=>new Date(h*HOUR).toLocaleString('en-GB',{...o,timeZone:'UTC'});
const hm=h=>fmt(h,{hour:'2-digit',minute:'2-digit'}),dm=h=>fmt(h,{day:'numeric',month:'short'}),when=h=>`${dm(h)}, ${hm(h)} UTC`.replaceAll(' ','\u00a0');
const ph=(w,h)=>`<span class="ph" style="width:${w}${h?';height:'+h:''}"></span>`;
const ago=s=>{const m=Math.max(1,Math.round((Date.now()/1e3-s)/60)),[n,u]=m<60?[m,'minute']:m<48*60?[Math.round(m/60),'hour']:[Math.round(m/1440),'day'];return `${n} ${u}${n>1?'s':''} ago`};

// The forecast on screen: straight from the chain, or the saved one when the chain is slow, down, or has nothing open.
const shown=()=>D.live??(S.chain!='wait'||S.slow?D.saved:null)??null;
const fresh=w=>now()-w<=3,over=F=>now()>=F.w+25;
const span=q=>{const a=q.map(v=>amt(v*UNIT));return side>0?a:a.reverse()}; // five numbers in dollars, lowest first
const R={};                                                // R[coin][hour] = the funding rate paid at that hour, from Hyperliquid
const last=c=>{const r=R[c];if(!r||!D.end)return null;for(let h=D.end;h>D.end-6;h--)if(r[h]!=null)return r[h];return null};
const real=(c,w)=>{const r=R[c];let s=0;for(let h=w+2;h<=w+25;h++){if(r?.[h]==null)return null;s+=r[h]}return s/24}; // what the 24 hours of forecast w really paid, per hour

// ---- live data: the forecasts from the Bittensor chain, the funding from Hyperliquid
const RPC='https://test.finney.opentensor.ai:443',HL='https://api.hyperliquid.xyz/info',NET='9b02'; // subnet 667 as the chain writes it
const OPENED='0xca407206ec1ab726b2636c4b145ac2878fe0c26138ef3467fda7db5c1abf04a8'+NET,PAY='0x658faa385070e074c85bf6b568cf055589c69c2c416b8105d37501394f4de849'+NET,UIDS='0x658faa385070e074c85bf6b568cf05559f99a2ce711f3a31b2fc05604c93f179'+NET;
const FEED='6c0ab77619a36b47c379a4bde0bab25c0089a3f1316188f707aeb98264a96a7b'; // the validator's own key, 5EWNDG9n..., which publishes the finished feed every hour
const FEEDAT=['00','01'].map(ch=>OPENED+'649438ab0f30823d'+FEED+ch),FIRST=499453; // where the chain keeps it, even and odd hours, and the first hour it was there
// One request with a time limit. waits = seconds before each new try, and a 429 answer (too many requests) uses the longer list.
async function post(url,body,{ms=12000,waits=[1],busy=[4,10],onpause}={}){
  for(let i=0;;i++){let why='did not answer',list=waits;
    try{const r=await fetch(url,{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(body),signal:AbortSignal.timeout(ms)});if(r.ok)return await r.json();
      if(r.status==429){why='says there were too many requests';list=busy}else why='answered with error '+r.status}catch{}
    if(i>=list.length)throw Error(why);
    if(list==busy)onpause?.(list[i]);await wait(list[i]*1000);if(list==busy)onpause?.(0)}
}
const rpc=(method,params)=>post(RPC,{id:1,jsonrpc:'2.0',method,params}).then(r=>{if(r.error)throw Error(r.error.message);return r.result});
const bytes=x=>Uint8Array.from(x.slice(2).match(/../g)||[],b=>parseInt(b,16));
function reader(b){let i=0;return{compact(){const m=b[i]&3;if(m==0)return b[i++]>>2;if(m==1){i+=2;return(b[i-2]|b[i-1]<<8)>>2}i+=4;return(b[i-4]|b[i-3]<<8|b[i-2]<<16|b[i-1]<<24)>>>2},take(n){i+=n;return b.subarray(i-n,i)},le(n){return this.take(n).reduceRight((a,x)=>a*256+x,0)}}}
function unpack(t){const b=Uint8Array.from(atob(t.split('|')[0]),c=>c.charCodeAt(0)),v=new DataView(b.buffer);if(b.length!=104)throw Error('size');return{h:v.getUint32(0),f:Object.fromEntries(D.coins.map((c,i)=>[c,[0,1,2,3,4].map(j=>v.getInt16(4+(i*5+j)*2))]))}}
function opened(raw,to){const r=reader(bytes(raw));for(let i=r.compact();i>0;i--){const t=new TextDecoder().decode(r.take(r.compact()));r.le(8);try{const u=unpack(t);if(u.h<now()+1)to[u.h]=u.f}catch{}}}
// First letters of the usual address for a raw key. The last letters are a checksum, so they are left out.
const short=pub=>{let n=BigInt('0x2a'+pub+'0000'),s='';while(n){s='123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'[n%58n]+s;n/=58n}return s.slice(0,8)};
async function chain(){
  const [ok,uk]=await Promise.all([rpc('state_getKeysPaged',[OPENED,1000,null,null]),rpc('state_getKeysPaged',[UIDS,300,null,null])]);
  const [vals]=await rpc('state_queryStorageAt',[[PAY,...ok,...uk]]),got=Object.fromEntries(vals.changes);
  const p=reader(bytes(got[PAY])),n=p.compact(),pay=Array.from({length:n},()=>p.le(2)),tot=pay.reduce((a,b)=>a+b,0)||1,share={},fc={};
  for(const k of uk){const t=k.slice(-4),uid=parseInt(t.slice(2)+t.slice(0,2),16);if(got[k])share[got[k].slice(2)]=(pay[uid]??0)/tot}
  for(const k of ok)if(got[k])opened(got[k],fc[k.slice(-66,-2)]??={});
  const own=fc[FEED]??{},newest=Math.max(...Object.keys(own).map(Number));delete fc[FEED];D.share=share;D.fc=fc;D.read=Date.now();
  if(fresh(newest)){D.live={w:newest,f:own[newest],by:'feed'};return'ok'} // the finished feed, when the validator put one up in the last 3 hours
  // Without it, the page mixes the feed itself: the paid miners' newest forecasts, weighted by their share of the pay.
  const paid=Object.keys(share).filter(k=>share[k]>0&&fc[k]);if(!paid.length)return'nobody';
  const w=Math.max(...paid.flatMap(k=>Object.keys(fc[k]).map(Number))),on=paid.filter(k=>fc[k][w]),s=on.reduce((a,k)=>a+share[k],0);
  if(!fresh(w))return'nobody';
  D.live={w,f:Object.fromEntries(D.coins.map(c=>[c,[0,1,2,3,4].map(i=>on.reduce((a,k)=>a+share[k]*fc[k][w][c][i],0)/s)])),by:'miners'};return'ok';
}
// What the feed said on earlier days. The chain only keeps the newest 20 hours, so this asks for the chain as it was, once for each day.
// A block takes 12 seconds, 300 an hour. Nine hours after a forecast opened it is in the middle of what the chain keeps, so a few slow blocks do no harm.
const PUB={};
async function published(){
  const days=Math.min(DAYS,Math.floor((now()-FIRST)/24));if(days<1)return;
  const head=parseInt((await rpc('chain_getHeader',[])).number,16),at=await rpc('chain_getBlockHash',[Array.from({length:days},(_,d)=>head-300*(24*(d+1)-9))]);
  const got=await post(RPC,at.filter(Boolean).map((h,id)=>({id,jsonrpc:'2.0',method:'state_queryStorageAt',params:[FEEDAT,h]})));
  for(const g of got)for(const [,raw] of g.result?.[0].changes??[])if(raw)opened(raw,PUB);
}
// Put the live pay next to the saved record, and add any miner the saved record does not know yet.
function join(){
  if(!D.share||S.file!='ok')return;const known=new Set(D.miners.map(m=>m.pub));
  for(const m of D.miners)m.live=D.share[m.pub]??0;
  for(const pub in D.share)if(pub!=FEED&&!known.has(pub)&&(D.fc[pub]||D.share[pub]))D.miners.push({pub,hotkey:short(pub),name:'new miner',what:'on the chain, but not in my saved record yet',ours:null,counted:0,live:D.share[pub]});
  D.burned=D.share[FEED]??0; // pay that nobody earned goes to the validator's key, and the chain burns it
}
async function hl(coin,from,to,o){const out={};let t=from*HOUR;for(;;){const p=await post(HL,{type:'fundingHistory',coin,startTime:t,endTime:to*HOUR+999},o);for(const x of p)out[Math.round(x.time/HOUR)]=+x.fundingRate;if(p.length<500)return out;t=p.at(-1).time+1}}
// Fill R[coin] for these hours. Hours it already has are not asked for again.
async function need(c,from,to,o){const r=R[c]??={};while(from<=to&&r[from]!=null)from++;while(to>=from&&r[to]!=null)to--;
  const jobs=[];for(let t=from;t<=to;t+=480)jobs.push(hl(c,t,Math.min(to,t+479),o));for(const g of await Promise.all(jobs))Object.assign(r,g);return r}
async function live(onpause){
  const to=now(),got=await Promise.all(D.coins.map(c=>need(c,to-50,to,{onpause}).catch(()=>({})))),ends=got.map(p=>Math.max(...Object.keys(p).map(Number))).filter(isFinite);
  if(!ends.length)throw Error('Hyperliquid did not answer');
  D.end=Math.min(...ends); // the last hour that every coin has
}

// ---- the same scoring as rules.py, in the visitor's browser
const pin=(q,y)=>q.reduce((a,v,i)=>a+Math.max(D.qs[i]*(y-v),(D.qs[i]-1)*(y-v)),0);
// The free forecast for one coin, step by step like free_forecast in fundcast.py. p = {hour: funding}, h = the hour it is made in.
function free(p,h){const m={};let run=0;for(let k=h-743;k<=h;k++){run+=p[k];if(k-24>=h-743)run-=p[k-24];if(k>=h-720)m[k]=run/24} // m = the 24 hour average at each hour of the last 30 days
  const miss=[],usual=[],at=(a,q)=>a[Math.floor(q*(a.length-1))];
  for(let k=h-720;k<h-25;k++)miss.push(m[k+25]-m[k]);  // how far off that average was, a day later
  for(let k=h-694;k<=h;k++)usual.push(m[k]);           // where it usually is
  miss.sort((a,b)=>a-b);usual.sort((a,b)=>a-b);
  return D.qs.map(q=>(m[h]+at(miss,q)+at(usual,q))/2).sort((a,b)=>a-b).map(v=>Math.round(v/UNIT)*UNIT)}
const than=(v,d=0)=>{const a=Math.abs(v*100).toFixed(d);return +a?`${a}% ${v>0?'less':'more'}`:'same'}; // + means less error

// ---- who is paid
const pay=m=>m.live??m.weight,named=m=>m.ours?m.name:`${m.name} ${m.hotkey.slice(0,6)}\u2026`,list=a=>a.length>1?a.slice(0,-1).join(', ')+' and '+a.at(-1):a[0];
const trying=m=>!pay(m)&&m.sent>0&&m.sent<(D.rules?.trial??120); // on its way in, not enough forecasts sent yet

// ---- small parts both pages use
// On a phone the rows of the long tables turn into blocks with css, and that drops the table meaning for a screen reader unless the roles are written out.
function table(id,head,rows){const t=$(id);t.innerHTML=`<thead><tr>${head}</tr></thead><tbody>${rows.map(r=>`<tr>${r}</tr>`).join('')}</tbody>`;t.setAttribute('role','table');
  for(const [q,r] of [['thead,tbody','rowgroup'],['tr','row'],['thead th','columnheader'],['tbody th','rowheader'],['td','cell']])t.querySelectorAll(q).forEach(e=>e.setAttribute('role',r))}
const press=(box,b)=>{for(const x of box.children)x.setAttribute('aria-pressed',x==b)};
function controls(redraw){ // short or long, and the position size
  $('#side').onclick=e=>{const b=e.target.closest('button');if(!b)return;side=+b.dataset.s;press($('#side'),b);redraw()};
  $('#size').oninput=e=>{const m=e.target.value.toLowerCase().replace(/[$,\s]/g,'').match(/^(\d*\.?\d+)([km]?)/),v=m?m[1]*({k:1e3,m:1e6}[m[2]]??1):0;if(v<1)return;size=Math.min(Math.round(v),1e8);redraw()};
  $('#size').onblur=e=>e.target.value=size.toLocaleString('en-US');
}
function hover(box,svg,find){ // find(x in the picture) = the text to show there, or nothing
  const t=box.querySelector('.tip'),W=svg.viewBox.baseVal.width;
  svg.onpointermove=e=>{const r=svg.getBoundingClientRect(),x=(e.clientX-r.left)*W/r.width,s=find(x);if(!s)return svg.onpointerleave();t.textContent=s;t.style.opacity=1;t.style.left=Math.max(0,Math.min(e.clientX-r.left-t.offsetWidth/2,r.width-t.offsetWidth))+'px'};
  svg.onpointerleave=()=>t.style.opacity=0;
}

// ---- loading. onchain, onfile and onpause are set by the page.
const getSaved=(u,ms)=>fetch(u,{cache:'no-store',signal:AbortSignal.timeout(ms)}).then(r=>{if(!r.ok)throw Error(u+' '+r.status);return r.json()}).then(d=>{if(!d.record||!d.updated)throw Error(u+' is not a record');return d});
function load({changed,onpause}){
  if(S.chain!='ok'){S.chain='wait';S.slow=false;const t=setTimeout(()=>{S.slow=true;changed()},5000);
    chain().then(r=>S.chain=r,e=>{console.warn('Bittensor chain:',e.message);S.chain='failed'}).then(()=>{clearTimeout(t);join();changed()})}
  if(S.hl!='ok'){S.hl='wait';live(onpause).then(()=>S.hl='ok',e=>{console.warn(e.message);S.hl='failed'}).then(changed)}
  if(S.file!='ok'){S.file='wait'; // the server writes a new record every hour to this store. The copy that came with the page is the spare.
    const spare=getSaved('data.json',15000),hour=getSaved('https://rf4xjmbxebiwf5h5.public.blob.vercel-storage.com/data.json',6000);spare.catch(()=>{});
    hour.then(d=>spare.then(x=>x.updated>d.updated?x:d,()=>d),e=>{console.warn(e.message);return spare}).then(d=>{
      const {forecast,window:w,...rest}=d;Object.assign(D,rest);if(forecast)D.saved={w,f:forecast};S.file='ok';
    },e=>{console.warn(e.message);S.file='failed'}).then(()=>{join();changed()})}
}
