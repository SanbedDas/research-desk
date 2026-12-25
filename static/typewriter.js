/* Typewriter mode for Write and Notes: ink on old paper, key sounds, and a lamp on a rail under the page that follows the
   type. The sounds are made here with Web Audio, so there are no audio files and it works offline.
   typewriter.write(cm,o) for CodeMirror, typewriter.text(textarea,o) for a plain text box; o = host (the page), root (gets
   the classes), btn and tools (the toolbar parts in typewriter.BTN), key (where on/off is kept). */
const typewriter=(()=>{
const pref=(k,d)=>{try{const v=localStorage.getItem('write.'+k);return v===null?d:JSON.parse(v);}catch(_){return d;}};
const setPref=(k,v)=>{try{localStorage.setItem('write.'+k,JSON.stringify(v));}catch(_){}};
document.head.appendChild(Object.assign(document.createElement('style'),{textContent:`
.tw{--tw-paper:#221b13;--tw-ink:color-mix(in srgb,#fffdf6 var(--tw-lift),#eadcbd);--tw-red:color-mix(in srgb,#ffe9e0 var(--tw-lift),#f0b19b);--tw-fade:color-mix(in srgb,#e6d8b8 var(--tw-lift),#a5936f);--tw-lamp:var(--tw-lampD)}
:root[data-mode=light] .tw{--tw-paper:#ddcdaa;--tw-ink:#2c2219;--tw-red:#9c2f1f;--tw-fade:#7d6b4c;--tw-lamp:var(--tw-lampL)}
.tw .twpage{background:var(--tw-paper);overflow:hidden}
.tw .twpage .CodeMirror,.tw .twpage textarea{font-family:"Courier Prime","American Typewriter","Courier New",Courier,monospace!important;line-height:1.85!important;color:var(--tw-ink)!important}
.tw .CodeMirror-lines{padding:18px 0 55vh}
.tw .CodeMirror-gutters{border-color:transparent}.tw .CodeMirror-linenumber{color:var(--tw-fade)!important;opacity:.6}
.tw .CodeMirror-activeline-background{background:none!important}
.tw .CodeMirror-cursor{border-left:.55em solid rgba(var(--tw-lamp),.45)!important}
.tw .CodeMirror .CodeMirror-line span[class*=cm-]{color:inherit!important}
.tw .CodeMirror .CodeMirror-line span.cm-tag,.tw .CodeMirror .CodeMirror-line span.cm-keyword,.tw .CodeMirror .CodeMirror-line span.cm-builtin{color:var(--tw-red)!important}
.tw .CodeMirror .CodeMirror-line span.cm-comment{color:var(--tw-fade)!important}
.tw .twpage .CodeMirror [contenteditable]{outline:none!important}
.twwrap{display:flex;flex-direction:column;min-height:0;min-width:0}.twwrap .twpage{flex:1;min-height:0;position:relative;display:flex}.twwrap textarea{position:relative}
.tw .twwrap{border-radius:var(--r);overflow:hidden}
.tw .twwrap textarea{background:none!important;border:0!important;box-shadow:none!important;border-radius:0!important;padding:18px 26px 45vh!important;caret-color:rgb(var(--tw-lamp))}
:root[data-mode=light] .tw .twwrap textarea{caret-color:var(--tw-ink)}.tw .twwrap textarea::placeholder{color:var(--tw-fade)}
.tw .nhint{display:none!important}
.twmirror{position:absolute;left:0;top:0;visibility:hidden;pointer-events:none;white-space:pre-wrap;overflow-wrap:break-word;box-sizing:border-box}
.twlight{position:absolute;inset:0;pointer-events:none;overflow:hidden;opacity:0;transition:opacity .35s}
.tw.lit .twlight.on{opacity:1}
.twlight i{position:absolute;left:0;top:0;transition:transform .11s cubic-bezier(.2,.8,.3,1)}
.twlight .pool{width:760px;height:300px;margin:-150px 0 0 -380px;background:radial-gradient(closest-side,rgba(var(--tw-lamp),calc(.32*var(--tw-lb))),rgba(var(--tw-lamp),calc(.16*var(--tw-lb))) 45%,transparent)}
.twlight .beam{width:560px;height:100px;margin-left:-280px;transform-origin:50% 0;background:conic-gradient(from -68deg at 50% 100%,transparent,rgba(var(--tw-lamp),calc(.42*var(--tw-lb))) 68deg,transparent 136deg);-webkit-mask-image:linear-gradient(to top,#000,transparent);mask-image:linear-gradient(to top,#000,transparent)}
:root[data-mode=light] .twlight .pool{background:radial-gradient(closest-side,rgba(var(--tw-lamp),calc(.95*var(--tw-lb))),rgba(var(--tw-lamp),calc(.4*var(--tw-lb))) 45%,transparent)}
.twrail{position:relative;height:30px;flex:none;display:none;background:linear-gradient(#3b3026,#1b1510);overflow:hidden}
.tw .twrail{display:block}
.twrail::before{content:"";position:absolute;left:0;right:0;top:17px;height:4px;background:linear-gradient(#d3ab62,#7a5a28)}
.twlamp{position:absolute;left:0;top:0;width:40px;height:30px;margin-left:-20px;padding:0;border:0;background:none;cursor:pointer;color:#5a4c3a;transition:transform .11s cubic-bezier(.2,.8,.3,1)}
.tw.lit .twlamp{color:color-mix(in srgb,rgb(var(--tw-lampD)) 60%,#fff);filter:drop-shadow(0 0 calc(7px*var(--tw-lb)) rgba(var(--tw-lampD),.95))}
.twlamp svg,#twTools svg{display:block}
#twTools{display:none;align-items:center;gap:2px}.tw #twTools{display:inline-flex}#twTools input{width:64px}#twTools [hidden]{display:none}
#twBtn.on,#twLit[aria-pressed=true]{color:var(--accent-ink)}
#twPop{position:fixed;z-index:95;padding:12px 14px;border-radius:var(--r-lg);display:grid;grid-template-columns:auto 130px;gap:8px 12px;align-items:center;font-size:12.5px}#twPop[hidden]{display:none}
#twPop button{grid-column:1/-1;justify-self:end}
@media (prefers-reduced-motion:reduce){.twlight i,.twlamp{transition:none}}`}));

/* ---- sounds: a few takes of each, built once for the page */
let ac=null,out=null,B=null,lastHit=0;
const SR=44100,R=()=>Math.random()*2-1,E=(t,d)=>t<0?0:Math.exp(-t/d);
function take(sec,f){const b=ac.createBuffer(1,Math.ceil(sec*SR),SR),d=b.getChannelData(0);let lp=0,m=0;
  for(let i=0;i<d.length;i++){const n=R();lp+=.35*(n-lp);d[i]=f(i/SR,n-lp,lp);m=Math.max(m,Math.abs(d[i]));}
  for(let i=0;i<d.length;i++)d[i]*=.9/m;return b;}
const strike=(t,hi,lo,p,w)=>w*(.9*hi*E(t,.003)+.55*lo*E(t,.014))+.5*Math.sin(6.283*150*p*t)*E(t,.022)
  +.12*w*(Math.sin(6.283*1870*p*t)+.7*Math.sin(6.283*3140*p*t)+.4*Math.sin(6.283*4710*p*t))*E(t,.02);
function build(){
  const many=(n,f)=>Array.from({length:n},(_,i)=>f(1+(i-n/2)*.03));
  const zip=(len,clicks)=>take(len+.2,(t,hi,lo)=>{const g=len/clicks,k=Math.floor(t/g);
    return (t<len?.3*hi*E(t-k*g,.0025)+.07*lo:0)+(t>len?strike(t-len,hi,lo,.6,1):0);});
  B={key:many(8,p=>take(.16,(t,hi,lo)=>strike(t,hi,lo,p,1)+(t>.07?.2*strike(t-.07,hi,lo,p*1.3,1):0))),
    space:many(3,p=>take(.16,(t,hi,lo)=>strike(t,hi,lo,p*.62,.35)+(t>.08?.2*strike(t-.08,hi,lo,p,.5):0))),
    back:many(3,p=>take(.12,(t,hi,lo)=>.6*hi*E(t,.004)+.6*hi*E(t-.035,.004)+.2*lo*E(t,.02))),
    ret:[zip(.36,24)],wrap:[zip(.2,14)],
    bell:[take(1.6,t=>Math.sin(6.283*2210*t)*E(t,.45)+.45*Math.sin(6.283*5930*t)*E(t,.16)+.3*Math.sin(6.283*2224*t)*E(t,.5))]};}
function unlock(){if(!pref('tw.sound',true))return;   // browsers allow sound only after a key press or a click
  if(!ac){ac=new (window.AudioContext||window.webkitAudioContext)();out=ac.createGain();out.connect(ac.destination);volume();build();}
  if(ac.state!=='running')ac.resume();}
function volume(){if(out)out.gain.value=Math.pow(pref('tw.vol',.6),2);}
const GAIN={key:.75,space:.6,back:.5,ret:.7,wrap:.45,bell:.4};
function play(k){if(!ac||!pref('tw.sound',true))return;const now=performance.now();
  if(k!=='bell'&&k!=='wrap'){if(now-lastHit<22)return;lastHit=now;}
  const s=ac.createBufferSource(),v=ac.createGain();s.buffer=B[k][Math.floor(Math.random()*B[k].length)];
  if(k!=='bell')s.playbackRate.value=1+R()*.04;v.gain.value=GAIN[k]*(1+R()*.12);s.connect(v);v.connect(out);s.start();}

/* ---- the two editors: where the caret is, scrolling, and what was typed (key, space, ret, back; null only moves the lamp) */
const forCodeMirror=cm=>({el:cm.getWrapperElement(),focus:()=>cm.focus(),refresh:()=>cm.refresh(),
  caret(){const l=cm.cursorCoords(null,'local'),w=cm.cursorCoords(null,'window');return {row:l.top,left:w.left,y:(w.top+w.bottom)/2};},
  view(){const i=cm.getScrollInfo();return {h:i.clientHeight,top:i.top};},scrollTo:y=>cm.scrollTo(null,y),
  watch(hit,soon,fresh){
    cm.on('change',(_,ch)=>{const g=ch.origin||'',t=ch.text.join('\n');
      if(!t)hit(g==='+delete'||g==='cut'?'back':null);
      else if(g[0]==='+'||g[0]==='*'||g==='complete'||g==='')hit(t.trim()?'key':ch.text.length>1?'ret':'space');
      else hit(null);});
    cm.on('cursorActivity',soon);cm.on('scroll',soon);cm.on('refresh',soon);cm.on('swapDoc',fresh);}});
/* A text box does not say where its caret is, so the same text is laid out in a hidden div: the lines above in one block, which
   changes only when the caret changes line, and the current line in another. Typing in a long note then lays out one line. */
function forTextarea(ta){const m=document.createElement('div'),above=document.createElement('div'),line=document.createElement('div'),k=document.createElement('span');
  m.className='twmirror';k.textContent='\u2060';m.append(above,line);ta.parentNode.appendChild(m);
  const COPY=['fontFamily','fontSize','fontWeight','fontStyle','lineHeight','letterSpacing','tabSize','paddingTop','paddingLeft','paddingRight'];
  let looks='',head=null;
  return {el:ta,focus:()=>ta.focus({preventScroll:true}),refresh(){},
    caret(){const cs=getComputedStyle(ta),b=ta.getBoundingClientRect(),v=ta.value,at=ta.selectionDirection==='backward'?ta.selectionStart:ta.selectionEnd;
      const now=COPY.map(p=>cs[p]).join('|')+ta.clientWidth;
      if(now!==looks){looks=now;COPY.forEach(p=>m.style[p]=cs[p]);m.style.width=ta.clientWidth+'px';}
      const from=at?v.lastIndexOf('\n',at-1)+1:0,h=from?v.slice(0,from-1)+'\u200b':'';   // the zero-width space keeps an empty last line
      if(h!==head){head=h;above.textContent=h;}
      line.replaceChildren(v.slice(from,at),k,v.slice(at,at+200).split(/\s/,1)[0]);
      return {row:k.offsetTop,left:b.left+ta.clientLeft+k.offsetLeft,y:b.top+ta.clientTop+k.offsetTop+k.offsetHeight/2-ta.scrollTop};},
    view:()=>({h:ta.clientHeight,top:ta.scrollTop}),scrollTo:y=>{ta.scrollTop=y;},
    watch(hit,soon,fresh,signal){
      ta.addEventListener('input',e=>{const t=e.inputType||'';
        hit(/^delete/.test(t)?'back':/^insert(LineBreak|Paragraph)$/.test(t)?'ret':/^insert/.test(t)?(e.data&&!e.data.trim()?'space':'key'):null);},{signal});
      ta.addEventListener('scroll',soon,{signal});document.addEventListener('selectionchange',soon,{signal});
      for(const k of ['keyup','click','focus'])ta.addEventListener(k,soon,{signal});}};}

function make(ed,o){
  const {host,root,btn,tools}=o,key=o.key||'tw',gone=new AbortController(),signal=gone.signal;
  host.classList.add('twpage');
  const light=document.createElement('div');light.className='twlight';light.innerHTML='<i class="beam"></i><i class="pool"></i>';host.prepend(light);
  const rail=document.createElement('div');rail.className='twrail';
  rail.innerHTML=`<button class="twlamp" title="Lamp: click to switch it on or off" aria-label="Lamp"><svg width="40" height="30" viewBox="0 0 40 30"><path d="M13 5h14l-3.5 8h-7z" fill="currentColor"/><path d="M16 13h8v4h-8z" fill="#b98f49"/><rect x="11" y="16" width="18" height="7" rx="2" fill="#94702f"/><circle cx="15" cy="25" r="2.6" fill="#c9a058"/><circle cx="25" cy="25" r="2.6" fill="#c9a058"/></svg></button>`;
  host.after(rail);
  const beam=light.firstChild,pool=light.lastChild,lamp=rail.firstChild;
  let on=false,typed=false,raf=0,last=null,rung=false;

  /* the lamp and the page */
  const size=()=>pref('tw.size',1);
  const mix=(w,a,b,c)=>a.map((_,i)=>Math.round(w<.5?a[i]+(b[i]-a[i])*w*2:b[i]+(c[i]-b[i])*(w-.5)*2)).join(',');
  function shine(){const b=pref('tw.bri',1),w=pref('tw.warm',.5),st=root.style;   // warmth: 0 candle, 0.5 bulb, 1 daylight
    st.setProperty('--tw-lb',b);st.setProperty('--tw-lift',Math.max(0,(b-1)*160)+'%');   // a brighter lamp also lifts the ink, so the text stays readable
    st.setProperty('--tw-lampD',mix(w,[255,140,50],[255,190,96],[205,225,255]));st.setProperty('--tw-lampL',mix(w,[255,214,140],[255,246,214],[240,248,255]));soon();}
  function place(){raf=0;if(!on)return;
    const box=host.getBoundingClientRect();rail.style.display=box.height?'':'none';if(!box.height)return;
    const c=ed.caret();
    if(typed){const v=ed.view(),want=Math.max(0,c.row-v.h*.58);if(Math.abs(want-v.top)>1){ed.scrollTo(want);c.y-=ed.view().top-v.top;}}
    const x=Math.min(box.width-14,Math.max(14,c.left-box.left)),y=c.y-box.top;
    light.classList.toggle('on',y>-10&&y<box.height+10);
    pool.style.transform=`translate(${x}px,${y}px) scale(${size()})`;beam.style.transform=`translate(${x}px,${y}px) scale(${size()},${Math.max(0,box.height-y)/100})`;
    lamp.style.transform=`translateX(${x}px)`;
    const edge=box.width-Math.max(75,box.width*.14);
    if(typed&&typed!=='back'&&last){
      if(c.row>last.row+4){rung=false;if(typed!=='ret')play('wrap');}
      else if(!rung&&x>edge&&last.x<=edge){rung=true;play('bell');}}
    if(x<edge-30)rung=false;
    last={row:c.row,x};typed=false;}
  const soon=()=>{if(on&&!raf)raf=requestAnimationFrame(place);};
  ed.watch(k=>{if(!on)return;if(k){play(k);typed=k;}soon();},soon,()=>{last=null;soon();},signal);
  const ro=new ResizeObserver(soon);ro.observe(host);
  ed.el.addEventListener('keydown',()=>{if(on)unlock();},{capture:true,signal});

  /* switches */
  tools.innerHTML=`<button class="icon" id="twSnd"></button><input type="range" id="twVol" min="0.05" max="1" step="0.05" title="Typewriter volume" aria-label="Typewriter volume">
    <button class="icon" id="twLit" aria-label="Lamp"><svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.7 10.7c.7.6 1 1.3 1 2.3h5.4c0-1 .3-1.7 1-2.3A6 6 0 0 0 12 3z"/></svg></button><input type="range" id="twBri" min="0.2" max="1.5" step="0.05" title="Lamp brightness" aria-label="Lamp brightness">
    <button class="icon" id="twMore" title="Glow size and warmth" aria-label="Glow size and warmth" aria-expanded="false">▾</button>`;
  const q=s=>tools.querySelector(s),snd=q('#twSnd'),vol=q('#twVol'),lit=q('#twLit'),bri=q('#twBri'),more=q('#twMore');
  const pop=document.createElement('div');pop.id='twPop';pop.className='glass';pop.hidden=true;
  pop.innerHTML=`<label for="twSize">Glow size</label><input type="range" id="twSize" min="0.5" max="2" step="0.05">
    <label for="twWarm">Candle to daylight</label><input type="range" id="twWarm" min="0" max="1" step="0.05"><button class="btn" id="twReset">Reset lamp</button>`;
  document.body.appendChild(pop);
  const siz=pop.querySelector('#twSize'),warm=pop.querySelector('#twWarm');
  function popShow(v){pop.hidden=!v;more.setAttribute('aria-expanded',!!v);if(!v)return;
    const b=more.getBoundingClientRect();pop.style.top=b.bottom+6+'px';pop.style.left=Math.max(8,Math.min(innerWidth-pop.offsetWidth-8,b.right-pop.offsetWidth))+'px';}
  function draw(){root.classList.toggle('tw',on);root.classList.toggle('lit',on&&pref('tw.lamp',true));btn.classList.toggle('on',on);btn.setAttribute('aria-pressed',on);
    const s=pref('tw.sound',true),l=pref('tw.lamp',true);snd.textContent=s?'🔊':'🔇';snd.title=s?'Turn the typewriter sounds off':'Turn the typewriter sounds on';vol.hidden=!s;vol.value=pref('tw.vol',.6);
    lit.setAttribute('aria-pressed',l);lit.title=l?'Switch the lamp off':'Switch the lamp on';bri.hidden=more.hidden=!l;
    bri.value=pref('tw.bri',1);siz.value=size();warm.value=pref('tw.warm',.5);if(!on||!l)popShow(false);shine();}
  function set(v){on=!!v;typed=false;last=null;setPref(key,on);draw();if(on)unlock();ed.refresh();if(window.refitBars)refitBars();soon();}
  btn.onclick=()=>{set(!on);ed.focus();};
  lamp.onclick=lit.onclick=()=>{setPref('tw.lamp',!pref('tw.lamp',true));draw();ed.focus();};
  snd.onclick=()=>{setPref('tw.sound',!pref('tw.sound',true));draw();unlock();play('key');ed.focus();};
  vol.oninput=()=>{setPref('tw.vol',+vol.value);volume();};vol.onchange=()=>{unlock();play('key');};
  for(const [el,k] of [[bri,'tw.bri'],[siz,'tw.size'],[warm,'tw.warm']])el.oninput=()=>{setPref(k,+el.value);shine();};
  more.onclick=()=>popShow(pop.hidden);
  pop.querySelector('#twReset').onclick=()=>{setPref('tw.bri',1);setPref('tw.size',1);setPref('tw.warm',.5);draw();};
  addEventListener('pointerdown',e=>{if(!pop.hidden&&!pop.contains(e.target)&&!more.contains(e.target))popShow(false);},{signal});
  addEventListener('resize',()=>popShow(false),{signal});
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!pop.hidden){popShow(false);more.focus();}
    if((e.metaKey||e.ctrlKey)&&e.altKey&&e.code==='Digit4'&&btn.closest('body')&&!btn.closest('[hidden]')){e.preventDefault();btn.click();}},{signal});
  on=pref(key,false);draw();if(on)ed.refresh();
  return {set,get on(){return on;},get audio(){return ac&&ac.state;},get takes(){return B;},
    destroy(){on=false;gone.abort();ro.disconnect();pop.remove();}};
}
return {write:(cm,o)=>make(forCodeMirror(cm),o),text:(ta,o)=>make(forTextarea(ta),o),
  BTN:`<button class="icon" id="twBtn" title="Typewriter mode: old paper, key sounds and a lamp that follows the type (⌘⌥4 / Ctrl+Alt+4)" aria-label="Typewriter mode"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" style="display:block"><path d="M7 9V3h10v6M3 9h18M5 9v4l-2 7h18l-2-7V9M8 13h.01M12 13h.01M16 13h.01M8 16.5h8"/></svg></button><span id="twTools"></span>`};
})();
