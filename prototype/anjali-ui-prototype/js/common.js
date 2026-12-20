/* Shared: icons, demo data store, layout shell, helpers */
const IC={grid:'M3 3h7v7H3zM14 3h7v7h-7zM14 14h7v7h-7zM3 14h7v7H3z',inbox:'M22 12h-6l-2 3h-4l-2-3H2M5 5h14l3 7v7H2v-7z',users:'M16 21v-2a4 4 0 0 0-8 0v2M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8M22 21v-2a4 4 0 0 0-3-3.9',box:'M21 8l-9-5-9 5 9 5 9-5zM3 8v8l9 5 9-5V8M12 13v8',check:'M20 6L9 17l-5-5',truck:'M1 4h14v12H1zM15 9h4l3 3v4h-7M6 19a2 2 0 1 0 0-.1M18 19a2 2 0 1 0 0-.1',chart:'M3 3v18h18M8 17V9M13 17V5M18 17v-6',tag:'M20 12l-8 8-9-9V3h8zM7 7h.01',out:'M9 21H5V3h4M16 17l5-5-5-5M21 12H9',bell:'M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9M13.7 21a2 2 0 0 1-3.4 0',pin:'M12 22s7-6 7-12a7 7 0 0 0-14 0c0 6 7 12 7 12zM12 12a2 2 0 1 0 0-4 2 2 0 0 0 0 4',rec:'M7 19H4l3-5M17 19h3l-3-5M12 4l-3 5h6zM9 19h6',clock:'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18M12 7v5l3 2',menu:'M3 6h18M3 12h18M3 18h18',search:'M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM21 21l-4.3-4.3',home:'M3 10l9-7 9 7v11h-6v-7H9v7H3z',building:'M4 21V3h11v18M15 9h5v12M8 7h3M8 11h3M8 15h3',shield:'M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10zM9 12l2 2 4-4',chev:'M6 9l6 6 6-6',plus:'M12 5v14M5 12h14'};
const ic=(n,s=20)=>`<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${IC[n]}"/></svg>`;
const SEED={
materials:[{n:'Paper',mk:16,b:12},{n:'Plastic',mk:20,b:15},{n:'Metal',mk:45,b:38},{n:'Cardboard',mk:11,b:8},{n:'E-waste',mk:70,b:55},{n:'Glass',mk:5,b:3}],
hubs:[{id:'h1',n:'Kothrud Green Hub',mgr:'Amit Deshmukh',area:'Kothrud',pin:'411038',ph:'98220 11223',st:'Approved'},{id:'h2',n:'Baner Eco Hub',mgr:'Neha Joshi',area:'Baner',pin:'411045',ph:'98220 44556',st:'Approved'},{id:'h3',n:'Hadapsar Hub',mgr:'Vikram Pawar',area:'Hadapsar',pin:'411028',ph:'98220 77889',st:'Approved'},{id:'h4',n:'Wakad ReCycle Point',mgr:'Sana Shaikh',area:'Wakad',pin:'411057',ph:'98221 33445',st:'Pending'},{id:'h5',n:'Aundh Scrap Centre',mgr:'Rohit Kale',area:'Aundh',pin:'411007',ph:'98221 99001',st:'Pending'}],
users:[{id:'u1',n:'Rhea Kulkarni',r:'Customer',e:'rhea@mail.com',ph:'98765 43210',st:'Active'},{id:'u2',n:'Karan Mehta',r:'Customer',e:'karan@mail.com',ph:'98765 11122',st:'Active'},{id:'u3',n:'Pooja Nair',r:'Customer',e:'pooja@mail.com',ph:'98765 33344',st:'Active'},
{id:'c1',n:'Suresh Patil',r:'Collector',e:'suresh@mail.com',ph:'99220 10001',hub:'h1',ap:'Approved',av:true,st:'Active'},{id:'c2',n:'Ganesh More',r:'Collector',e:'ganesh@mail.com',ph:'99220 10002',hub:'h1',ap:'Approved',av:true,st:'Active'},{id:'c3',n:'Ravi Jadhav',r:'Collector',e:'ravi@mail.com',ph:'99220 10003',hub:'h1',ap:'Approved',av:false,st:'Active'},{id:'c4',n:'Imran Khan',r:'Collector',e:'imran@mail.com',ph:'99220 10004',hub:'h1',ap:'Pending',av:false,st:'Active'},{id:'c5',n:'Sunil Gaikwad',r:'Collector',e:'sunil@mail.com',ph:'99220 10005',hub:'h2',ap:'Approved',av:true,st:'Active'}],
req:[{id:'W2W-1048',cu:'u1',t:'Sell',hub:'h1',it:[{m:'Paper',q:5},{m:'Plastic',q:3.5}],at:'24 Jun, 10:30 AM',ad:'12, Karve Road, Kothrud',s:'Requested'},
{id:'W2W-1049',cu:'u2',t:'Donate',hub:'h1',it:[{m:'Cardboard',q:6}],at:'24 Jun, 1:00 PM',ad:'B-4, Paud Road, Kothrud',s:'Requested'},
{id:'W2W-1046',cu:'u3',t:'Sell',hub:'h1',it:[{m:'Metal',q:4}],at:'24 Jun, 11:30 AM',ad:'7, Mayur Colony, Kothrud',s:'Assigned',c:'c1'},
{id:'W2W-1044',cu:'u1',t:'Sell',hub:'h1',it:[{m:'Cardboard',q:6.4}],at:'23 Jun, 4:30 PM',ad:'12, Karve Road, Kothrud',s:'On the way',c:'c1'},
{id:'W2W-1042',cu:'u2',t:'Sell',hub:'h1',it:[{m:'E-waste',q:2,a:2.2},{m:'Metal',q:3,a:2.8}],at:'23 Jun, 9:00 AM',ad:'B-4, Paud Road, Kothrud',s:'Submitted',c:'c2',pay:'Paid'},
{id:'W2W-1040',cu:'u3',t:'Sell',hub:'h1',it:[{m:'Paper',q:10,a:9.6}],at:'22 Jun, 3:00 PM',ad:'7, Mayur Colony, Kothrud',s:'Completed',c:'c1',pay:'Paid'},
{id:'W2W-1047',cu:'u3',t:'Donate',hub:'h2',it:[{m:'Metal',q:4},{m:'Paper',q:8.2}],at:'24 Jun, 9:00 AM',ad:'Baner Road, Baner',s:'Approved'},
{id:'W2W-1039',cu:'u1',t:'Sell',hub:'h3',it:[{m:'Plastic',q:6,a:6.3},{m:'Metal',q:4.5,a:4.5}],at:'22 Jun, 11:00 AM',ad:'Magarpatta, Hadapsar',s:'Completed',pay:'Paid'}],
inv:{h1:{Paper:120,Plastic:85,Metal:64,Cardboard:150,'E-waste':12,Glass:30}},rr:{h1:'c2'}};
const K='w2w_demo_v1';let S=null;try{S=JSON.parse(localStorage.getItem(K))}catch(e){}S=S||JSON.parse(JSON.stringify(SEED));
const save=()=>{try{localStorage.setItem(K,JSON.stringify(S))}catch(e){}};
const resetDemo=()=>{try{localStorage.removeItem(K)}catch(e){}location.reload()};
const g=id=>document.getElementById(id);
const U=id=>S.users.find(u=>u.id===id)||{n:'—'},H=id=>S.hubs.find(h=>h.id===id)||{n:'—'},R=id=>S.req.find(r=>r.id===id),M=n=>S.materials.find(m=>m.n===n)||{b:0};
const mats=r=>r.it.map(i=>i.m).join(', '),done=r=>r.it[0].a!=null;
const wt=(r,k='q')=>+r.it.reduce((s,i)=>s+(+i[k]||0),0).toFixed(2);
const amt=(r,k='q')=>r.t==='Donate'?0:Math.round(r.it.reduce((s,i)=>s+(+i[k]||0)*M(i.m).b,0));
const inr=n=>'₹'+Number(n).toLocaleString('en-IN');
const badge=s=>`<span class="bd ${s.toLowerCase().replace(/\s/g,'')}">${s}</span>`;
const ini=n=>n.split(' ').map(w=>w[0]).join('').slice(0,2).toUpperCase();
function toast(m){const t=document.createElement('div');t.className='toast';t.setAttribute('role','status');t.textContent=m;document.body.append(t);setTimeout(()=>t.remove(),2600)}
let _ok;function modal(title,body,ok,fn){_ok=fn;g('md').innerHTML=`<div class="mbox" role="dialog" aria-modal="true"><h3>${title}</h3>${body}<div class="mact"><button class="btn ghost" onclick="closeM()">${ok?'Cancel':'Close'}</button>${ok?`<button class="btn" onclick="if(_ok()!==false)closeM()">${ok}</button>`:''}</div></div>`;g('md').classList.add('show')}
function closeM(){g('md').classList.remove('show')}
addEventListener('keydown',e=>{if(e.key==='Escape')closeM()});
const stat=(l,v,i)=>`<div class="stat"><span>${ic(i)}</span><div><small>${l}</small><b>${v}</b></div></div>`;
function table(cols,rows,empty='Nothing here yet.',st=[]){return rows.length?`<div class="tw"><table><thead><tr>${cols.map(c=>`<th>${c}</th>`).join('')}</tr></thead><tbody>${rows.map((r,i)=>`<tr data-s="${st[i]||''}">${r.map(c=>`<td>${c}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`:`<div class="empty">${empty}</div>`}
const reqCell=r=>`<b>${r.id}</b><small>${r.t}</small>`,matCell=(r,k='q')=>`${mats(r)}<small>${wt(r,k)} kg</small>`;
const head=(eb,t,sub,a='')=>`<div class="ph"><div><p class="eb">${eb}</p><h1>${t}</h1><p class="sub">${sub}</p></div>${a}</div>`;
const toolbar=(opts,ph='Search request ID')=>`<div class="tb"><div class="srch">${ic('search',18)}<input id="q" placeholder="${ph}" oninput="filt()" aria-label="Search"></div><select id="fs" onchange="filt()" aria-label="Filter"><option value="">${opts[0]}</option>${opts.slice(1).map(o=>`<option>${o}</option>`).join('')}</select></div>`;
function filt(){const q=(g('q')?.value||'').toLowerCase(),f=g('fs')?.value||'';document.querySelectorAll('tbody tr').forEach(tr=>tr.style.display=tr.textContent.toLowerCase().includes(q)&&(!f||tr.dataset.s===f)?'':'none')}
function details(id){const r=R(id),cu=U(r.cu),d=done(r);modal(r.id+' · '+r.t+' request',`<div class="dl"><div><small>Status</small>${badge(r.s)}</div><div><small>Payment</small>${r.t==='Donate'?'Not applicable':badge(r.pay||'Pending')}</div><div><small>Customer</small>${cu.n}<br><span class="mu">${cu.ph||''}</span></div><div><small>Pickup</small>${r.at}<br><span class="mu">${r.ad}</span></div><div><small>Hub</small>${H(r.hub).n}</div><div><small>Collector</small>${r.c?U(r.c).n:'Not assigned'}</div></div><table class="mini"><tr><th>Material</th><th>Approx</th><th>Actual</th><th>Rate</th></tr>${r.it.map(i=>`<tr><td>${i.m}</td><td>${i.q} kg</td><td>${i.a!=null?i.a+' kg':'—'}</td><td>₹${M(i.m).b}/kg</td></tr>`).join('')}</table><p class="tot">${r.t==='Donate'?'Donation, no payment':(d?'Final amount: ':'Estimated value: ')+inr(amt(r,d?'a':'q'))}</p>`)}
const FLOW=['Requested','Approved','Assigned','On the way','Collected','Submitted','Completed'];
const qid=()=>new URLSearchParams(location.search).get('id');
const notFound=(back,label)=>head('Not found','Request not found','It may have been removed.')+`<a class="btn" href="${back}">${label}</a>`;
const timeline=r=>{const s=FLOW.indexOf(r.s);return`<ol class="tl">${FLOW.map((x,k)=>`<li class="${k<s?'done':k===s?'now':''}">${x}</li>`).join('')}</ol>`};
const matTable=r=>`<table class="mini"><tr><th>Material</th><th>Approx</th><th>Actual</th><th>Rate</th></tr>${r.it.map(i=>`<tr><td>${i.m}</td><td>${i.q} kg</td><td>${i.a!=null?i.a+' kg':'—'}</td><td>₹${M(i.m).b}/kg</td></tr>`).join('')}</table><p class="tot">${r.t==='Donate'?'Donation, no payment':(done(r)?'Final amount: ':'Estimated value: ')+inr(amt(r,done(r)?'a':'q'))}</p>`;
/* The page layout (sidebar, top bar, headings) is plain HTML in each page. shell() only fills #view with the data-driven part and re-draws it after each action. */
function shell(fn){window.rerender=()=>{g('view').innerHTML=fn()};rerender()}
const act=fn=>(...a)=>{fn(...a);save();rerender()};
