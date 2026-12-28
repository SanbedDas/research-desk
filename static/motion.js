/* Motion: the small animations of the interface, inspired by animate-ui.com and written for this app (no React, no
   library). Everything here is decoration: a page works the same without it. The styles are in theme.css ("motion").
   <html data-motion="on"> is set by appearance.js when Settings → Appearance → Motion is on and the computer does not
   ask for reduced motion; nothing below runs otherwise. */
(function(){
const root=document.documentElement,on=()=>root.dataset.motion==='on';
const EASE=window.CSS&&CSS.supports('transition-timing-function','linear(0,1)')?getComputedStyle(root).getPropertyValue('--spring').trim()||'ease-out':'cubic-bezier(.2,.9,.3,1)';

/* ---- highlight: the selected pill (.seg) or underline (.tabs) glides from the old button to the new one. The click
   may redraw the control, or switch it a little later, so it is looked up again for a few frames. */
const BARS='.seg,.tabs';
const chosen=bar=>{const x=[...bar.children].filter(b=>b.tagName==='BUTTON'&&b.classList.contains('on'));return x.length===1?x[0]:null;};
document.addEventListener('click',e=>{
  const btn=on()&&e.target.closest&&e.target.closest('button'),bar=btn&&btn.parentElement;
  if(!bar||!bar.matches(BARS))return;
  const from=chosen(bar);if(!from||from===btn)return;
  const a=from.getBoundingClientRect(),kids=[...bar.children],was=kids.indexOf(from),key=bar.id;let n=0;
  (function look(){
    const now=bar.isConnected?bar:key&&document.getElementById(key),to=now&&chosen(now);
    if(!to||[...now.children].indexOf(to)===was){if(++n<24)requestAnimationFrame(look);return;}
    const b=to.getBoundingClientRect();if(!b.width||Math.abs(a.top-b.top)>4)return;
    to.animate([{transform:`translateX(${a.left-b.left}px) scaleX(${a.width/b.width})`},{transform:'none'}],
      {duration:420,easing:EASE,pseudoElement:now.matches('.tabs')?'::after':'::before'});
  })();
},true);

/* ---- the sidebar: one pill marks the page you are on (it glides between pages, see view transitions in theme.css),
   another follows the pointer */
function rail(){
  const r=document.getElementById('rail');if(!r||r.querySelector('.rd-pill'))return;
  const mk=c=>{const i=document.createElement('i');i.className=c;i.setAttribute('aria-hidden','true');r.prepend(i);return i;};
  const hov=mk('rd-pill-hov'),cur=mk('rd-pill');
  const put=(el,a)=>{el.style.transform=`translate(${a.offsetLeft}px,${a.offsetTop}px)`;el.style.width=a.offsetWidth+'px';el.style.height=a.offsetHeight+'px';};
  const place=()=>{const a=r.querySelector('a.on');cur.hidden=!a||!a.offsetWidth;if(!cur.hidden)put(cur,a);};
  place();r.classList.add('r-live');
  requestAnimationFrame(()=>requestAnimationFrame(()=>cur.classList.add('live')));  // glide from now on, not when the page opens
  new MutationObserver(ms=>{if(ms.some(m=>m.target!==cur&&m.target!==hov))place();}).observe(r,{subtree:true,childList:true,attributes:true,attributeFilter:['class','hidden']});
  new ResizeObserver(()=>requestAnimationFrame(place)).observe(r);
  r.addEventListener('mouseover',e=>{const a=e.target.closest('a:not(.r-logo),button');
    if(!a||a.closest('.r-nav')||a.classList.contains('on')){hov.classList.remove('show');return;}
    if(!hov.classList.contains('show')){hov.style.transition='opacity .15s';put(hov,a);void hov.offsetWidth;hov.style.transition='';}else put(hov,a);
    hov.classList.add('show');});
  r.addEventListener('mouseleave',()=>hov.classList.remove('show'));
}

/* ---- theme: the new theme opens in a circle from where you clicked */
let at=[innerWidth-40,30];
addEventListener('pointerdown',e=>{at=[e.clientX,e.clientY];},true);
const A=window.RDAppearance;
if(A&&document.startViewTransition){
  const save=A.save,modeOf=p=>{const m=p.theme==='system'?(matchMedia('(prefers-color-scheme: light)').matches?'light':'dark'):p.theme;return m+(m==='dark'&&p.black?'+':'');};
  A.save=function(p,quiet){
    const cur=A.read(),next=Object.assign({},cur,p);
    if(quiet||!on()||document.hidden||modeOf(cur)===modeOf(next))return save(p,quiet);
    const [x,y]=at,R=Math.hypot(Math.max(x,innerWidth-x),Math.max(y,innerHeight-y));
    root.classList.add('vt-theme');
    const t=document.startViewTransition(()=>{save(p,quiet);});
    t.ready.then(()=>root.animate({clipPath:[`circle(0px at ${x}px ${y}px)`,`circle(${R}px at ${x}px ${y}px)`]},
      {duration:520,easing:'cubic-bezier(.4,0,.2,1)',pseudoElement:'::view-transition-new(root)'})).catch(()=>{});
    t.finished.finally(()=>root.classList.remove('vt-theme'));
    return next;};
}

/* ---- main buttons: a ripple from the pointer */
addEventListener('pointerdown',e=>{
  const b=on()&&e.button===0&&e.target.closest&&e.target.closest('.btn.primary,.mini.go');if(!b||b.disabled)return;
  const r=b.getBoundingClientRect(),d=2*Math.hypot(Math.max(e.clientX-r.left,r.right-e.clientX),Math.max(e.clientY-r.top,r.bottom-e.clientY));
  const s=document.createElement('i');s.className='rd-rip';s.setAttribute('aria-hidden','true');
  s.style.cssText=`width:${d}px;height:${d}px;left:${e.clientX-r.left-d/2}px;top:${e.clientY-r.top-d/2}px`;
  b.appendChild(s);s.animate([{transform:'scale(0)',opacity:.32},{transform:'scale(1)',opacity:0}],{duration:560,easing:'ease-out'}).finished.catch(()=>{}).then(()=>s.remove());
});

/* ---- numbers: digits roll to a new value (Home's line of counts). The first time in a window they roll up from 0,
   after that only when a number changed. The plain number is put back at the end, so it can be selected and read. */
function roll(el,from,to){
  const len=String(to).length,a=String(from).padStart(len,'0').slice(-len),b=String(to);
  el.setAttribute('aria-label',b);
  el.innerHTML=[...b].map(()=>`<span class="rd-dg" aria-hidden="true"><span>${'0123456789'.split('').map(d=>`<i>${d}</i>`).join('')}</span></span>`).join('');
  const all=[...el.querySelectorAll('.rd-dg>span')].map((s,i)=>s.animate(
    [{transform:`translateY(${-a[i]*10}%)`},{transform:`translateY(${-b[i]*10}%)`}],{duration:700+i*90,easing:EASE,fill:'both'}).finished);
  Promise.all(all).catch(()=>{}).then(()=>{if(el.isConnected){el.textContent=b;el.removeAttribute('aria-label');}});
}
function numbers(){
  const box=document.getElementById('sum');if(!box)return;
  let last=[];try{last=JSON.parse(sessionStorage.getItem('rd.nums')||'[]');}catch(_){}
  const go=()=>{const els=[...box.querySelectorAll('b')];if(!els.length||els.some(x=>x.firstElementChild))return;
    const now=els.map(x=>+x.textContent||0);
    if(on()&&!document.hidden)els.forEach((x,i)=>{if((last[i]||0)!==now[i])roll(x,last[i]||0,now[i]);});
    last=now;try{sessionStorage.setItem('rd.nums',JSON.stringify(now));}catch(_){}};
  new MutationObserver(go).observe(box,{childList:true});go();
}

/* ---- backgrounds for Home (and Settings, where you choose them): contour lines of a slowly changing landscape, stars,
   or dots that swell near the pointer. Drawn on one canvas behind the page; still when motion is off. */
const PERM=(()=>{const p=[...Array(256).keys()];let s=7;for(let i=255;i>0;i--){s=(s*16807)%2147483647;const j=s%(i+1);[p[i],p[j]]=[p[j],p[i]];}return Uint8Array.from([...p,...p]);})();
const fade=t=>t*t*t*(t*(t*6-15)+10),grad=(h,x,y,z)=>{h&=15;const u=h<8?x:y,v=h<4?y:h===12||h===14?x:z;return(h&1?-u:u)+(h&2?-v:v);};
function noise(x,y,z){  // Perlin's gradient noise, about -1 to 1
  const X=Math.floor(x),Y=Math.floor(y),Z=Math.floor(z);x-=X;y-=Y;z-=Z;const i=X&255,j=Y&255,k=Z&255,u=fade(x),v=fade(y),w=fade(z),P=PERM;
  const a=P[i]+j,aa=P[a]+k,ab=P[a+1]+k,b=P[i+1]+j,ba=P[b]+k,bb=P[b+1]+k,L=(t,p,q)=>p+t*(q-p);
  return L(w,L(v,L(u,grad(P[aa],x,y,z),grad(P[ba],x-1,y,z)),L(u,grad(P[ab],x,y-1,z),grad(P[bb],x-1,y-1,z))),
    L(v,L(u,grad(P[aa+1],x,y,z-1),grad(P[ba+1],x-1,y,z-1)),L(u,grad(P[ab+1],x,y-1,z-1),grad(P[bb+1],x-1,y-1,z-1))));}
const DRAW={
  contours(g,W,H,t,m,c,cell){
    cell=cell||15;const nx=Math.ceil(W/cell)+2,ny=Math.ceil(H/cell)+2,F=new Float32Array(nx*ny),q=.0034*15/cell,z=t*.035;
    for(let j=0;j<ny;j++)for(let i=0;i<nx;i++){const x=i*cell,y=j*cell;
      let v=noise(x*q,y*q,z)+.35*noise(x*q*2.3+9,y*q*2.3,z*1.4);
      if(m.k>.01){const d=((x-m.x)**2+(y-m.y)**2)/26000;if(d<6)v+=.34*m.k*Math.exp(-d);}  // a gentle hill under the pointer
      F[j*nx+i]=v;}
    const step=.115,thin=new Path2D(),bold=new Path2D();
    for(let j=0;j<ny-1;j++)for(let i=0;i<nx-1;i++){
      const a=F[j*nx+i],b=F[j*nx+i+1],d=F[(j+1)*nx+i],e=F[(j+1)*nx+i+1],x=i*cell,y=j*cell;
      for(let l=Math.ceil(Math.min(a,b,d,e)/step),top=Math.max(a,b,d,e);l*step<top;l++){
        const v=l*step,p=[];
        if(a<v!==b<v)p.push(x+cell*(v-a)/(b-a),y);if(b<v!==e<v)p.push(x+cell,y+cell*(v-b)/(e-b));
        if(d<v!==e<v)p.push(x+cell*(v-d)/(e-d),y+cell);if(a<v!==d<v)p.push(x,y+cell*(v-a)/(d-a));
        const path=l%4?thin:bold;for(let k=0;k+3<p.length;k+=4){path.moveTo(p[k],p[k+1]);path.lineTo(p[k+2],p[k+3]);}}}
    g.lineWidth=1;g.strokeStyle=c.accent;g.globalAlpha=c.dark?.16:.18;g.stroke(thin);g.globalAlpha=c.dark?.3:.32;g.stroke(bold);},
  stars(g,W,H,t,m,c,area){
    let s=11;const rnd=()=>(s=(s*16807)%2147483647)/2147483647,n=Math.round(W*H/(area||7200));
    for(let i=0;i<n;i++){const depth=.25+rnd()*.75,r=.5+depth*1.1*rnd(),ph=rnd()*6.28,sp=.5+rnd()*1.4;
      let x=rnd()*W+t*depth*1.6-(m.x-W/2)*.018*depth*m.k,y=rnd()*H-(m.y-H/2)*.018*depth*m.k;x=((x%W)+W)%W;
      g.globalAlpha=(c.dark?.75:.5)*depth*(.55+.45*Math.sin(t*sp+ph));g.fillStyle=i%9?c.ink:c.accent;g.beginPath();g.arc(x,y,r,0,6.29);g.fill();}},
  dots(g,W,H,t,m,c){
    const s=24;for(let y=s/2;y<H;y+=s)for(let x=s/2;x<W;x+=s){const k=m.k*Math.exp(-((x-m.x)**2+(y-m.y)**2)/9000);
      g.globalAlpha=(c.dark?.2:.24)+.6*k;g.fillStyle=k>.08?c.accent:c.ink;g.beginPath();g.arc(x,y,.9+2*k,0,6.29);g.fill();}}};
const RATE={contours:16,stars:24,dots:60};
const colours=()=>{const s=getComputedStyle(root);return{accent:s.getPropertyValue('--accent').trim(),ink:s.getPropertyValue('--ink').trim(),dark:root.dataset.mode==='dark'};};
const BACK={cv:null,kind:'none',m:{x:0,y:0,k:0,tx:0,ty:0,tk:0},raf:0,last:0,c:null};
function paint(now){
  const {cv,m}=BACK,W=innerWidth,H=innerHeight,r=Math.min(2,devicePixelRatio||1),g=cv.getContext('2d');
  if(cv.width!==Math.round(W*r)||cv.height!==Math.round(H*r)){cv.width=Math.round(W*r);cv.height=Math.round(H*r);}
  g.setTransform(r,0,0,r,0,0);g.clearRect(0,0,W,H);DRAW[BACK.kind](g,W,H,now/1000,m,BACK.c);}
function tick(now){
  BACK.raf=0;if(BACK.kind==='none'||document.hidden)return;
  if(now-BACK.last>=1000/RATE[BACK.kind]-2){const m=BACK.m;BACK.last=now;
    m.x+=(m.tx-m.x)*.16;m.y+=(m.ty-m.y)*.16;m.k+=(m.tk-m.k)*.08;paint(now);
    if(BACK.kind==='dots'&&Math.abs(m.tx-m.x)+Math.abs(m.ty-m.y)<.5&&Math.abs(m.tk-m.k)<.005)return;}  // still until the pointer moves
  if(on())BACK.raf=requestAnimationFrame(tick);}
const wake=()=>{if(BACK.cv&&BACK.kind!=='none'&&!BACK.raf)BACK.raf=requestAnimationFrame(tick);};
function backdrop(){
  const p=location.pathname,here=(p==='/'&&!location.search)||p==='/home'||p==='/settings',kind=here&&A?A.read().backdrop:'none';
  BACK.kind=DRAW[kind]?kind:'none';BACK.c=colours();
  if(BACK.kind==='none'){if(BACK.cv){BACK.cv.remove();BACK.cv=null;}return;}
  if(!BACK.cv){const cv=BACK.cv=document.createElement('canvas');cv.id='backdrop';cv.setAttribute('aria-hidden','true');document.body.prepend(cv);}
  BACK.last=0;wake();}
addEventListener('pointermove',e=>{if(!BACK.cv||!on())return;const m=BACK.m;if(m.k<.02&&!m.tk){m.x=e.clientX;m.y=e.clientY;}m.tx=e.clientX;m.ty=e.clientY;m.tk=1;wake();},{passive:true});
document.addEventListener('mouseleave',()=>{BACK.m.tk=0;wake();});
document.addEventListener('visibilitychange',wake);addEventListener('resize',()=>{BACK.last=0;wake();});
addEventListener('rd-appearance',backdrop);addEventListener('rd-theme',backdrop);
/* a small still of a background, for Settings */
window.rdBackdropStill=(cv,kind)=>{const r=2,W=cv.clientWidth||130,H=cv.clientHeight||62,g=cv.getContext('2d');cv.width=W*r;cv.height=H*r;g.setTransform(r,0,0,r,0,0);
  if(DRAW[kind])DRAW[kind](g,W,H,40,{x:W*.7,y:H*.5,k:kind==='dots'?1:0},colours(),{contours:5,stars:170}[kind]);};

const start=()=>{rail();numbers();backdrop();};  // common.js builds the sidebar on DOMContentLoaded, just before this
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start);else start();
})();
