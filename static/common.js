/* Shared by the desk (index.html) and the Feynman chat (feynman.html). */
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

/* Small markdown renderer for Feynman's reports and replies: headings, lists, tables, code, links, emphasis.
   Math is left as $...$ for KaTeX (renderMath) to typeset afterwards. */
function md(src){
  // math is set aside first so markdown never touches it (a*b*c inside $...$ must not turn italic)
  const inl=t=>{const m=[];t=String(t).replace(/\$\$[^$]+\$\$|\\\[.+?\\\]|\\\(.+?\\\)|\$[^$\n]+\$/g,x=>{m.push(x);return '\u0000'+(m.length-1)+'\u0000';});
    return inl0(t).replace(/\u0000(\d+)\u0000/g,(_,i)=>esc(m[i]));};
  const inl0=t=>esc(t).replace(/`([^`]+)`/g,'<code>$1</code>').replace(/\*\*([^*]+)\*\*/g,'<b>$1</b>')
    .replace(/(^|[^*])\*([^*\s][^*]*)\*/g,'$1<i>$2</i>')
    .replace(/!\[([^\]]*)\]\(((?:https?:|\/note-files\/)[^)\s]+)\)/g,(_,a,s)=>`<img class="md-img" src="${s}" alt="${a}" title="${a}" loading="lazy">`)
    .replace(/\[([^\]]+)\]\((https?:[^)\s]+)\)/g,'<a href="$2" target="_blank" rel="noopener">$1</a>')
    .replace(/\[([^\]]+)\]\((\/(?!\/)[^)\s]*)\)/g,'<a href="$2" class="md-in">$1</a>')  // a page of the desk, such as a highlight in the reader
    .replace(/(^|[\s(])(https?:\/\/[^\s<)]+)/g,'$1<a href="$2" target="_blank" rel="noopener">$2</a>');
  const out=[];let list=null,code=null,table=null,para=[];
  const flush=()=>{if(para.length){out.push('<p>'+para.map(inl).join(' ')+'</p>');para=[];}
    if(list){out.push(`<${list.t}>${list.items.map(i=>'<li>'+inl(i)+'</li>').join('')}</${list.t}>`);list=null;}
    if(table){out.push('<table>'+table.map((r,i)=>'<tr>'+r.map(c=>`<${i?'td':'th'}>${inl(c)}</${i?'td':'th'}>`).join('')+'</tr>').join('')+'</table>');table=null;}};
  for(const line of String(src||'').split('\n')){
    if(code!==null){if(/^\s*```/.test(line)){out.push('<pre>'+esc(code.join('\n'))+'</pre>');code=null;}else code.push(line);continue;}
    if(/^\s*```/.test(line)){flush();code=[];continue;}
    let m;
    if(m=line.match(/^(#{1,6})\s+(.*)/)){flush();const h=Math.min(4,m[1].length);out.push(`<h${h}>${inl(m[2])}</h${h}>`);continue;}
    if(m=line.match(/^\s*>\s?(.*)/)){flush();out.push(`<blockquote>${inl(m[1])}</blockquote>`);continue;}
    if(/^\s*\|.*\|\s*$/.test(line)){if(para.length||list)flush();if(/^\s*\|[\s:|-]+\|\s*$/.test(line))continue;
      (table=table||[]).push(line.trim().slice(1,-1).split('|').map(c=>c.trim()));continue;}
    if(m=line.match(/^\s*([-*+]|\d+[.)])\s+(.*)/)){const t=/\d/.test(m[1])?'ol':'ul';if(para.length||table||(list&&list.t!==t))flush();
      (list=list||{t,items:[]}).items.push(m[2]);continue;}
    if(!line.trim()){flush();continue;}
    if(list&&/^\s{2,}/.test(line)){list.items[list.items.length-1]+=' '+line.trim();continue;}
    if(list||table)flush();para.push(line.trim());
  }
  if(code!==null)out.push('<pre>'+esc(code.join('\n'))+'</pre>');flush();
  return out.join('');
}

function renderMath(el){
  if(window.renderMathInElement) renderMathInElement(el,{throwOnError:false,delimiters:[
    {left:'$$',right:'$$',display:true},{left:'\\[',right:'\\]',display:true},{left:'$',right:'$',display:false},{left:'\\(',right:'\\)',display:false}]});
}

/* DOI chip: a link to doi.org and a copy button. doiHTML(doi) anywhere a paper is shown. */
function doiHTML(doi,cls){if(!doi)return '';
  return `<span class="doi ${cls||''}"><a href="https://doi.org/${encodeURI(doi)}" target="_blank" rel="noopener" title="Open via doi.org">doi:${esc(doi)}</a><button type="button" class="doi-copy" data-doi="${esc(doi)}" title="Copy DOI" aria-label="Copy DOI">⧉</button></span>`;}
document.addEventListener('click',async e=>{const b=e.target.closest&&e.target.closest('.doi-copy');if(!b)return;
  e.preventDefault();e.stopPropagation();
  try{await navigator.clipboard.writeText(b.dataset.doi);}catch(_){const t=document.createElement('textarea');t.value=b.dataset.doi;
    document.body.appendChild(t);t.select();document.execCommand('copy');t.remove();}
  const old=b.textContent;b.textContent='✓';setTimeout(()=>b.textContent=old,1200);},true);

/* "Cited by" hover card: rest the pointer on any element with data-cite="<paper id>" (a paper title) to see who
   cites the paper, from OpenAlex via /api/library/citers. Shared by the desk and the library. */
const CITE={cache:{},timer:null,hide:null,el:null,anchor:null,id:null,sort:'cited'};
function citeHTML(d,id){
  if(!d) return '<div class="cp-h"><span class="spin"></span>Finding citing papers…</div>';
  if(d.error) return `<div class="cp-h">${esc(d.error)}</div>`;
  if(!d.found) return '<div class="cp-h">This paper is not in OpenAlex yet, so its citations are unknown.</div>';
  const n=d.total||0;
  return `<div class="cp-h"><b>Cited by ${n.toLocaleString()}</b><span class="grow"></span>
      <span class="cp-sort"><button data-cs="cited" class="${CITE.sort==='cited'?'on':''}">Most cited</button><button data-cs="new" class="${CITE.sort==='new'?'on':''}">Newest</button></span></div>
    ${d.items.length?`<div class="cp-list">${d.items.map((it,i)=>`<div class="cp-it"><a href="${esc(it.url)}" target="_blank" rel="noopener">${esc(it.title)}</a>
      <div class="cp-m">${esc(it.authors)}${it.year?' · '+it.year:''} · cited ${Number(it.cited).toLocaleString()}×${it.doi?' · '+doiHTML(it.doi,'sm'):''}
      ${it.in_library?'<span class="cp-in">in library</span>':it.ref?`<button class="cp-add" data-ci="${i}">+ Library</button>`:''}</div></div>`).join('')}</div>`
      :'<div class="cp-m" style="padding:6px 2px">No citing papers found yet.</div>'}
    <div class="cp-f">${n>d.items.length?`Showing ${d.items.length} of ${n.toLocaleString()} · <a href="${esc(d.openalex)}" target="_blank" rel="noopener">see all</a> · `:''}via OpenAlex</div>`;
}
async function citeLoad(id){
  const key=id+'|'+CITE.sort;
  if(!CITE.cache[key]){
    CITE.cache[key]=fetch('/api/library/citers?id='+encodeURIComponent(id)+'&sort='+CITE.sort).then(r=>r.json())
      .catch(()=>({error:'Could not reach the desk server.'}));
  }
  return CITE.cache[key];
}
function citeDraw(d){
  const el=CITE.el;if(!el)return;el.innerHTML=citeHTML(d,CITE.id);
  el.querySelectorAll('[data-cs]').forEach(b=>b.onclick=async()=>{CITE.sort=b.dataset.cs;citeDraw(null);citeDraw(await citeLoad(CITE.id));});
  el.querySelectorAll('[data-ci]').forEach(b=>b.onclick=async()=>{const it=d.items[+b.dataset.ci];b.disabled=true;b.textContent='Adding…';
    try{const r=await fetch('/api/library/add',{method:'POST',headers:{'Content-Type':'application/json','X-Desk':'1'},body:JSON.stringify({ref:it.ref})});
      const j=await r.json();if(!r.ok||j.error)throw new Error(j.error);it.in_library=true;b.outerHTML='<span class="cp-in">added to library</span>';}
    catch(e){b.textContent='Failed';b.title=e.message;}});
  if(window.renderMathInElement)renderMath(el);
}
function citePlace(){
  const el=CITE.el,a=CITE.anchor;if(!el||!a)return;
  const r=a.getBoundingClientRect(),w=Math.min(440,innerWidth-24);el.style.width=w+'px';
  const left=Math.max(12,Math.min(r.left,innerWidth-w-12));
  const below=innerHeight-r.bottom>320||r.top<320;
  el.style.left=left+'px';el.style.top=below?(r.bottom+8)+'px':'';el.style.bottom=below?'':(innerHeight-r.top+8)+'px';
}
function citeClose(){if(CITE.el){CITE.el.remove();CITE.el=null;CITE.anchor=null;CITE.id=null;}}
async function citeOpen(anchor,id){
  citeClose();
  const el=document.createElement('div');el.className='cite-pop glass';CITE.el=el;CITE.anchor=anchor;CITE.id=id;
  el.addEventListener('mouseenter',()=>clearTimeout(CITE.hide));
  el.addEventListener('mouseleave',()=>{CITE.hide=setTimeout(citeClose,300)});
  document.body.appendChild(el);citeDraw(null);citePlace();
  const d=await citeLoad(id);if(CITE.id===id){citeDraw(d);citePlace();}
}
document.addEventListener('mouseover',e=>{
  const a=e.target.closest&&e.target.closest('[data-cite]');
  if(!a){return;}
  clearTimeout(CITE.hide);
  if(CITE.anchor===a)return;
  clearTimeout(CITE.timer);
  CITE.timer=setTimeout(()=>citeOpen(a,a.dataset.cite),550);  // a short rest, so passing over titles does not trigger it
  a.addEventListener('mouseleave',()=>{clearTimeout(CITE.timer);CITE.hide=setTimeout(citeClose,350)},{once:true});
});
addEventListener('scroll',()=>{if(CITE.el)citePlace()},true);
addEventListener('keydown',e=>{if(e.key==='Escape')citeClose()});

/* Equation source: rest the pointer on any typeset equation to see its LaTeX, copy it, or save it to the Equations
   library. KaTeX keeps the source in each equation's MathML annotation, so this works on every page and for every
   model's replies. The card stays open while the pointer is anywhere between the equation and the card. */
const TEX={timer:null,hide:null,el:null,anchor:null};
function texSource(k){
  const a=k.querySelector('annotation[encoding="application/x-tex"]');if(!a)return null;
  const tex=a.textContent.trim(),display=!!k.closest('.katex-display');
  return {tex,display,src:display?'$$'+tex+'$$':'$'+tex+'$'};
}
function texContext(k){
  // the sentence around the equation, as plain text with other equations written as LaTeX
  const box=k.closest('p,li,td,.md')||k.parentElement;if(!box)return '';
  const c=box.cloneNode(true);
  c.querySelectorAll('.katex').forEach(x=>{const s=texSource(x);x.replaceWith(s?s.src:'');});
  return c.textContent.replace(/\s+/g,' ').trim().slice(0,600);
}
function texWhere(){
  // "Swim pressure · Chat" -> "Chat: Swim pressure"; "Library · Research Desk" -> "Library"
  const t=(document.title||'').replace(/ · Research Desk$/,''),m=t.match(/^(.*) · (\w+)$/);
  return m?(m[1]&&m[1]!=='New chat'?m[2]+': '+m[1]:m[2]):t;
}
function texClose(){clearTimeout(TEX.hide);if(TEX.el){TEX.el.remove();TEX.el=null;TEX.anchor=null;}}
function texPlace(){
  const el=TEX.el,k=TEX.anchor;if(!el||!k)return;
  const r=k.getBoundingClientRect();
  if(r.bottom<0||r.top>innerHeight){texClose();return;}
  const pw=el.offsetWidth,ph=el.offsetHeight;
  el.style.left=Math.max(12,Math.min(r.left,innerWidth-pw-12))+'px';
  el.style.top=(r.top>ph+14?r.top-ph-6:r.bottom+6)+'px';
}
function texOpen(k){
  const s=texSource(k);if(!s)return;
  texClose();
  const el=document.createElement('div');el.className='tex-pop glass';TEX.el=el;TEX.anchor=k;
  el.innerHTML=`<div class="tp-h"><span>LaTeX</span><span class="grow"></span><button class="tp-b tp-copy">Copy</button><button class="tp-b tp-save" title="Save to your Equations library">Save</button></div><pre class="tp-src"></pre>
    <div class="tp-name" hidden><input placeholder="Name it (optional), then Enter" maxlength="300"><a href="/equations" target="_self">Open library</a></div>`;
  el.querySelector('.tp-src').textContent=s.src;
  el.style.maxWidth=Math.min(520,innerWidth-24)+'px';
  el.querySelector('.tp-copy').onclick=async e=>{const b=e.currentTarget;
    try{await navigator.clipboard.writeText(s.src);}catch(_){const r=document.createRange();r.selectNodeContents(el.querySelector('.tp-src'));
      const sel=getSelection();sel.removeAllRanges();sel.addRange(r);document.execCommand('copy');sel.removeAllRanges();}
    b.textContent='Copied';setTimeout(()=>{if(b.isConnected)b.textContent='Copy'},1200);};
  el.querySelector('.tp-save').onclick=async e=>{const b=e.currentTarget;b.disabled=true;b.textContent='Saving…';
    try{const r=await fetch('/api/equations/save',{method:'POST',headers:{'Content-Type':'application/json','X-Desk':'1'},
        body:JSON.stringify({latex:s.tex,display:s.display,context:texContext(k),
          source:texWhere(),source_url:location.pathname+location.search})});
      const j=await r.json();if(!r.ok||j.error)throw new Error(j.error||'Could not save');
      b.textContent=j.existed?'Already saved':'Saved';
      const nm=el.querySelector('.tp-name'),inp=nm.querySelector('input');nm.hidden=false;
      nm.querySelector('a').href='/equations#'+j.id;
      if(!j.existed)inp.focus();else inp.placeholder='Rename (optional), then Enter';
      inp.onkeydown=async ev=>{if(ev.key==='Escape'){texClose();return;}if(ev.key!=='Enter'||!inp.value.trim())return;
        await fetch('/api/equations/save',{method:'POST',headers:{'Content-Type':'application/json','X-Desk':'1'},body:JSON.stringify({id:j.id,title:inp.value.trim()})});
        b.textContent='Saved as “'+inp.value.trim().slice(0,40)+'”';inp.value='';inp.blur();};
      texPlace();}
    catch(err){b.textContent='Failed';b.title=err.message;b.disabled=false;}};
  document.body.appendChild(el);texPlace();
}
function texNear(x,y){
  // anywhere in the box spanning the equation and its card, with a little slack, so the way to Copy never closes it
  const pad=16,a=TEX.anchor.getBoundingClientRect(),b=TEX.el.getBoundingClientRect();
  return x>=Math.min(a.left,b.left)-pad&&x<=Math.max(a.right,b.right)+pad&&y>=Math.min(a.top,b.top)-pad&&y<=Math.max(a.bottom,b.bottom)+pad;
}
document.addEventListener('mousemove',e=>{
  if(TEX.el){
    if(TEX.el.contains(document.activeElement)||texNear(e.clientX,e.clientY)){clearTimeout(TEX.hide);TEX.hide=null;}
    else if(!TEX.hide)TEX.hide=setTimeout(()=>{TEX.hide=null;if(TEX.el&&!TEX.el.contains(document.activeElement))texClose();},400);
    if(TEX.el&&TEX.el.contains(e.target))return;
  }
  const k=e.target.closest&&e.target.closest('.katex');
  if(!k){clearTimeout(TEX.timer);TEX.timer=null;TEX.pending=null;return;}
  if(TEX.anchor===k||TEX.pending===k)return;
  clearTimeout(TEX.timer);TEX.pending=k;
  TEX.timer=setTimeout(()=>{TEX.pending=null;texOpen(k);},350);
});
addEventListener('scroll',()=>{if(TEX.el)texPlace()},true);
addEventListener('resize',()=>{if(TEX.el)texPlace()});
addEventListener('keydown',e=>{if(e.key==='Escape')texClose()});

/* Saving where the user wants. chooseFolder(): the Mac app's own panel, else the system dialog via the server, else
   null (the page then asks for a typed path). saveAs(): a "Save as" dialog for a download (Chromium's file picker on
   Windows/Linux; the Mac app asks with its own save panel), falling back to an ordinary download. */
async function chooseFolder(start, title){
  try{const h=window.webkit&&window.webkit.messageHandlers&&window.webkit.messageHandlers.rd;
    if(h){const p=await h.postMessage({cmd:'chooseFolder',start:start||'',title:title||'Choose a folder'});return p||'';}}catch(_){}
  try{const r=await fetch('/api/pick-folder',{method:'POST',headers:{'Content-Type':'application/json','X-Desk':'1'},
      body:JSON.stringify({start:start||'',title:title||'Choose a folder'})}).then(r=>r.json());
    return r.unavailable?null:(r.path||'');}catch(_){return null;}
}
async function saveAs(url,name,mime){
  const inMacApp=!!(window.webkit&&window.webkit.messageHandlers&&window.webkit.messageHandlers.rd);
  if(window.showSaveFilePicker&&!inMacApp){
    try{
      const ext=(name.split('.').pop()||'').toLowerCase();
      const h=await window.showSaveFilePicker({suggestedName:name,types:[{description:ext.toUpperCase()+' file',accept:{[mime||'application/octet-stream']:['.'+ext]}}]});
      const r=await fetch(url);if(!r.ok)throw new Error((await r.json().catch(()=>({}))).error||('HTTP '+r.status));
      const w=await h.createWritable();await w.write(await r.blob());await w.close();return true;
    }catch(e){if(e.name==='AbortError')return false;if(e.message&&!/showSaveFilePicker|not allowed|SecurityError/i.test(e.message))throw e;}
  }
  const a=document.createElement('a');a.href=url+(url.includes('?')?'&':'?')+'download=1';a.download=name;
  document.body.appendChild(a);a.click();a.remove();return true;
}

/* Theme and accent colours (appearance.js applies them before the page paints; Settings → Appearance changes them).
   Each page header gets a small menu: Light, Dark or System, the accent palette, and a link to Appearance. The
   choice is kept in this browser and on the desk, so it survives restarts and reaches the Mac app and every browser. */
const SVG=d=>`<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const THEME_ICON={system:SVG('<circle cx="12" cy="12" r="8.5"/><path d="M12 3.5v17A8.5 8.5 0 0 0 12 3.5z" fill="currentColor"/>'),
  light:SVG('<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2.2M12 19.3v2.2M2.5 12h2.2M19.3 12h2.2M5.3 5.3l1.6 1.6M17.1 17.1l1.6 1.6M5.3 18.7l1.6-1.6M17.1 6.9l1.6-1.6"/>'),
  dark:SVG('<path d="M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5z"/>')},THEME_NAME={system:'System',light:'Light',dark:'Dark'};
const RDA=window.RDAppearance;
function themeChoice(){return RDA?RDA.read().theme:'system';}
function applyTheme(){const p=RDA?RDA.read():{theme:'system'},mode=document.documentElement.dataset.mode;
  document.querySelectorAll('.theme-btn').forEach(b=>{b.innerHTML=THEME_ICON[p.theme];b.setAttribute('aria-label','Appearance: '+THEME_NAME[p.theme]+' theme');
    b.title='Theme: '+THEME_NAME[p.theme]+(p.theme==='system'?' ('+mode+' now)':'')+'. Click for theme and colours.';});
  try{const h=window.webkit&&window.webkit.messageHandlers&&window.webkit.messageHandlers.rd;if(h)h.postMessage({cmd:'theme',choice:p.theme}).catch(()=>{});}catch(_){}}
function setTheme(choice){if(RDA)RDA.save({theme:choice});applyTheme();}
addEventListener('rd-appearance',applyTheme);
matchMedia('(prefers-color-scheme: light)').addEventListener('change',()=>{if(RDA&&themeChoice()==='system'){const r=RDA.apply();
  if(r.changed)window.dispatchEvent(new CustomEvent('rd-theme',{detail:{mode:r.mode}}));applyTheme();}});
addEventListener('storage',e=>{if(e.key==='rd.appearance'&&RDA){const r=RDA.apply();if(r.changed)window.dispatchEvent(new CustomEvent('rd-theme',{detail:{mode:r.mode}}));applyTheme();}});  // other open pages follow
function themeMenu(btn){document.querySelectorAll('.theme-menu').forEach(x=>x.remove());
  const p=RDA.read(),m=document.createElement('div');m.className='theme-menu';m.setAttribute('role','menu');
  m.innerHTML=`<div class="tm-h">Theme</div>${['light','dark','system'].map(t=>`<button data-t="${t}" class="${p.theme===t?'on':''}">${THEME_ICON[t]} ${THEME_NAME[t]}</button>`).join('')}
    <button data-black class="${p.black?'on':''}" role="menuitemcheckbox" aria-checked="${!!p.black}" title="The dark theme on pure black">${p.black?'●':'○'} Pitch black when dark</button>
    <hr><div class="tm-h">Accent</div><div class="sw">${RDA.PALETTE.map(([n,l,d])=>`<i title="${n}" data-l="${l}" data-d="${d}" style="background:${document.documentElement.dataset.mode==='dark'?d:l}" class="${p.light===l&&p.dark===d?'on':''}"></i>`).join('')}</div>
    <hr><a href="/settings">Appearance settings…</a>`;
  document.body.appendChild(m);const r=btn.getBoundingClientRect();
  m.style.top=Math.min(r.bottom+6,innerHeight-m.offsetHeight-8)+'px';m.style.left=Math.max(8,Math.min(r.right-m.offsetWidth,innerWidth-m.offsetWidth-8))+'px';
  m.querySelectorAll('[data-t]').forEach(b=>b.onclick=()=>{setTheme(b.dataset.t);m.remove();});
  m.querySelector('[data-black]').onclick=()=>{const on=!RDA.read().black;RDA.save(on&&document.documentElement.dataset.mode!=='dark'?{black:true,theme:'dark'}:{black:on});applyTheme();m.remove();};
  m.querySelectorAll('[data-l]').forEach(b=>b.onclick=()=>{RDA.save({light:b.dataset.l,dark:b.dataset.d});m.remove();});
  setTimeout(()=>document.addEventListener('mousedown',function out(e){if(!m.contains(e.target)&&e.target!==btn){m.remove();document.removeEventListener('mousedown',out);}}),0);
  m.addEventListener('keydown',e=>{if(e.key==='Escape')m.remove();});}
function addThemeButtons(){
  document.querySelectorAll('header.glass, #top').forEach(h=>{
    if(h.querySelector('.theme-btn'))return;
    const b=document.createElement('button');b.className='theme-btn';b.type='button';b.dataset.collapse='0.2';b.setAttribute('aria-haspopup','menu');
    b.onclick=()=>document.querySelector('.theme-menu')?document.querySelector('.theme-menu').remove():themeMenu(b);
    const nav=h.querySelector('.navl');
    nav?h.insertBefore(b,nav):h.appendChild(b);
  });
  applyTheme();
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',addThemeButtons);else addThemeButtons();
/* the desk's copy of the preferences wins over this browser's, so a choice made anywhere applies everywhere */
if(RDA)fetch('/api/appearance').then(r=>r.ok?r.json():null).then(srv=>{if(!srv)return;const mine=RDA.read();
  if(!srv.saved){fetch('/api/appearance',{method:'POST',headers:{'Content-Type':'application/json','X-Desk':'1'},body:JSON.stringify(mine)}).catch(()=>{});return;}
  const p=srv.appearance||{};if(Object.keys(RDA.DEFAULTS).some(k=>p[k]!=null&&p[k]!==mine[k]))RDA.save(p,true);}).catch(()=>{});

/* Toolbars that fit any window width. Each bar stays on one line; when it is too narrow, items move into a ⋯ menu at
   its end: page links first, then items marked data-collapse (higher numbers go first). They come back as it widens. */
function fitBar(bar){
  const st=bar.__ovf||(bar.__ovf={moved:[],btn:null,panel:null,w:-1});
  if(bar.clientWidth===st.w&&bar.scrollWidth<=bar.clientWidth+1)return;  // same width and it fits: nothing to do
  st.w=bar.clientWidth;
  if(st.panel&&!st.panel.hidden)closeOvf(st);
  for(const m of st.moved.reverse())m.ph.replaceWith(m.el);
  st.moved=[];
  if(st.btn)st.btn.hidden=true;
  if(!bar.getClientRects().length||bar.scrollWidth<=bar.clientWidth+1)return;
  if(!st.btn){
    st.btn=document.createElement('button');st.btn.type='button';st.btn.className='icon ovf-btn';st.btn.title='More buttons';st.btn.textContent='»';
    st.btn.setAttribute('aria-haspopup','true');
    st.btn.onclick=e=>{e.stopPropagation();st.panel&&!st.panel.hidden?closeOvf(st):openOvf(st);};
    bar.appendChild(st.btn);
  }
  st.btn.hidden=false;
  const kids=[...bar.children].filter(el=>el!==st.btn&&!el.hidden&&el.getClientRects().length);
  const page=kids.filter(el=>el.matches('.navl, a.btn[href^="/"]:not([href^="/api"])')).reverse();
  const marked=kids.filter(el=>el.hasAttribute('data-collapse')&&!page.includes(el))
    .map((el,i)=>[el,+el.dataset.collapse||1,i]).sort((a,b)=>b[1]-a[1]||b[2]-a[2]).map(x=>x[0]);
  for(const el of [...page,...marked]){
    if(bar.scrollWidth<=bar.clientWidth+1)break;
    const ph=document.createComment('moved to ⋯');el.replaceWith(ph);st.moved.push({el,ph});
  }
  // moved buttons wait in the (hidden) menu, so they stay in the page and getElementById still finds them
  const panel=ovfPanel(st);[...st.moved].reverse().forEach(m=>panel.appendChild(m.el));
  st.w=bar.clientWidth;
}
function ovfPanel(st){
  if(!st.panel){st.panel=document.createElement('div');st.panel.className='ovf-panel';st.panel.hidden=true;document.body.appendChild(st.panel);
    st.panel.addEventListener('click',e=>{if(e.target.closest('button,a'))setTimeout(()=>closeOvf(st),0);});}
  return st.panel;
}
function openOvf(st){
  ovfPanel(st);
  st.panel.hidden=false;
  const r=st.btn.getBoundingClientRect(),w=st.panel.offsetWidth;
  st.panel.style.top=(r.bottom+6)+'px';st.panel.style.left=Math.max(8,Math.min(r.right-w,innerWidth-w-8))+'px';
  setTimeout(()=>document.addEventListener('mousedown',st.out=e=>{if(!st.panel.contains(e.target)&&e.target!==st.btn)closeOvf(st);}),0);
}
function closeOvf(st){if(st.panel)st.panel.hidden=true;if(st.out)document.removeEventListener('mousedown',st.out);}
const FIT_BARS='header.glass, #top, .etb, .ptb';
let fitTimer=null;
function fitBars(){clearTimeout(fitTimer);fitTimer=setTimeout(()=>document.querySelectorAll(FIT_BARS).forEach(b=>{if(!b.closest('.modal'))fitBar(b);}),30);}
// a page whose bar changed contents at the same width (a tab hid the search box…) asks for a fresh fit
function refitBars(){document.querySelectorAll(FIT_BARS).forEach(b=>{if(b.__ovf)b.__ovf.w=-1;});fitBars();}
function watchBars(){
  const ro=new ResizeObserver(fitBars);
  // contents change too (a chat title, a status, fonts arriving): refit when a bar's contents change. Safe from loops,
  // since a bar that fits returns at once
  const mo=new MutationObserver(fitBars);
  document.querySelectorAll(FIT_BARS).forEach(b=>{ro.observe(b);mo.observe(b,{childList:true,subtree:true,characterData:true});});
  if(document.fonts&&document.fonts.ready)document.fonts.ready.then(refitBars);
  addEventListener('resize',fitBars);
  addEventListener('keydown',e=>{if(e.key==='Escape')document.querySelectorAll(FIT_BARS).forEach(b=>b.__ovf&&closeOvf(b.__ovf));});
  fitBars();
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',watchBars);else watchBars();

/* Search everything: ⌘K / Ctrl+K on any page (or the Search button in the toolbar). Pages and actions, the guide
   (static/guide.js) and the desk's own content (/api/search: papers, notes, equations, chats, projects…). */
const PAL={el:null,items:[],sel:0,timer:null,seq:0,guide:null,moved:false};
const PAL_PAGES=[
  {title:'Home',sub:'Projects, papers to read, manuscripts, this week’s papers, open questions',url:'/',k:'start overview dashboard status'},
  {title:'Desk',sub:'Feed, peers, methods, topics, notes',url:'/desk',k:'feed new papers'},
  {title:'Notes',sub:'Ideas and folders',url:'/notes',k:'idea folder'},
  {title:'Library',sub:'Saved papers, tags, graph',url:'/library',k:'papers'},
  {title:'Talks',sub:'Lectures, seminars and podcasts on your topics',url:'/talks',k:'videos youtube podcast seminar lecture watch listen'},
  {title:'Chat',sub:'Feynman research agent and local Ollama models',url:'/feynman',k:'feynman ollama ai'},
  {title:'Equations',sub:'Saved LaTeX equations',url:'/equations',k:'latex formula'},
  {title:'Write',sub:'LaTeX papers',url:'/write',k:'latex editor paper overleaf'},
  {title:'Journals',sub:'Find journals: metrics, age, publishers, where to submit',url:'/journals',k:'journal publisher impact factor h-index submit venue issn'},
  {title:'Which journal for my paper?',sub:'Journals · paste your abstract',url:'/journals?tab=paper',k:'submit where suggest venue'},
  {title:'Guide',sub:'How to use Research Desk',url:'/help',k:'help manual docs'},
  {title:'Appearance',sub:'Settings · theme, accent colour, sidebar',url:'/settings',k:'settings theme dark light colour color accent appearance personalise'},
  {title:'Instructions & models',sub:'Chat settings and models',url:'/feynman?view=settings',k:'settings models ollama'},
];
const PAL_ACTIONS=[
  {title:'New note',sub:'Write an idea down',url:'/notes?new=1',k:'add note idea'},
  {title:'New chat with Feynman',sub:'Research agent',url:'/feynman',k:'ask'},
  {title:'Knowledge graph',sub:'Everything on your desk and how it connects',url:'/graph',k:'graph knowledge map network connections links path'},
  {title:'Logbook',sub:'Your research log, day by day, beside what you did on the desk',url:'/journal',k:'logbook journal diary log day entry decision idea result notebook lab'},
  {title:'Inbox',sub:'New papers and talks to queue, save or dismiss; your reading queue',url:'/inbox',k:'inbox triage queue reading new unread'},
  {title:'Add a paper by arXiv id or DOI',sub:'Library',url:'/library?add=1',k:'import'},
  {title:'Open a PDF',sub:'Reader · a PDF on this computer, or your downloaded PDFs',url:'/library?view=pdfs',k:'pdf read open file downloads reader'},
  {title:'Save a talk or podcast link',sub:'Talks',url:'/talks?view=library',k:'video youtube episode add'},
  {title:'Add a YouTube channel or podcast',sub:'Talks · Sources',url:'/talks?view=sources',k:'source feed channel subscribe'},
  {title:'New LaTeX project',sub:'Write',url:'/write',k:'paper template'},
  {title:'Switch light / dark theme',sub:'Appearance',act:()=>{const o=['system','light','dark'];setTheme(o[(o.indexOf(themeChoice())+1)%3]);},k:'theme dark light mode'},
];
function palLoadGuide(){
  if(PAL.guide)return PAL.guide;
  if(typeof GUIDE!=='undefined')return PAL.guide=Promise.resolve(GUIDE);
  return PAL.guide=new Promise(res=>{const s=document.createElement('script');s.src='/guide.js';
    s.onload=()=>res(typeof GUIDE!=='undefined'?GUIDE:[]);s.onerror=()=>res([]);document.head.appendChild(s);});
}
function palWords(q){return q.toLowerCase().split(/\s+/).filter(Boolean)}
function palScore(fields,words){const hay=fields.map(f=>String(f||'').toLowerCase());
  if(!words.every(w=>hay.some(h=>h.includes(w))))return 0;
  return words.reduce((s,w)=>s+(hay[0].includes(w)?3:1),0)+(hay[0].startsWith(words[0])?2:0);}
function palOpen(initial){
  if(!PAL.el){
    const d=document.createElement('div');d.id='pal';d.hidden=true;
    d.innerHTML=`<div class="pal-box" role="dialog" aria-label="Search everything"><div class="pal-in"><svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg>
      <input id="palQ" placeholder="Search papers, talks, notes, equations, chats, or the guide…" autocomplete="off" spellcheck="false"><kbd>Esc</kbd></div>
      <div class="pal-list" id="palList" role="listbox"></div>
      <div class="pal-foot"><span><kbd>↑</kbd><kbd>↓</kbd> move</span><span><kbd>↵</kbd> open</span><span class="grow"></span><a href="/help">Open the guide</a></div></div>`;
    document.body.appendChild(d);PAL.el=d;
    d.addEventListener('mousedown',e=>{if(e.target===d)palClose();});
    const q=d.querySelector('#palQ');
    q.addEventListener('input',()=>palRun(q.value));
    q.addEventListener('keydown',e=>{
      if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();palMove(e.key==='ArrowDown'?1:-1);}
      else if(e.key==='Enter'){e.preventDefault();palGo(PAL.items[PAL.sel],e.metaKey||e.ctrlKey);}
      else if(e.key==='Escape'){e.preventDefault();e.stopPropagation();palClose();}});
    d.querySelector('#palList').addEventListener('mousemove',e=>{const it=e.target.closest('[data-i]');if(it&&+it.dataset.i!==PAL.sel){PAL.sel=+it.dataset.i;palMark();}});
    d.querySelector('#palList').addEventListener('click',e=>{const it=e.target.closest('[data-i]');if(it){e.preventDefault();palGo(PAL.items[+it.dataset.i],e.metaKey||e.ctrlKey);}});
  }
  PAL.el.hidden=false;const q=PAL.el.querySelector('#palQ');q.value=initial||'';q.focus();palRun(q.value);palLoadGuide();
}
function palClose(){if(PAL.el)PAL.el.hidden=true;}
function palMove(d){if(!PAL.items.length)return;PAL.moved=true;PAL.sel=(PAL.sel+d+PAL.items.length)%PAL.items.length;palMark(true);}
function palMark(scroll){PAL.el.querySelectorAll('[data-i]').forEach(x=>x.classList.toggle('on',+x.dataset.i===PAL.sel));
  if(scroll){const on=PAL.el.querySelector('[data-i].on');if(on)on.scrollIntoView({block:'nearest'});}}
function palGo(it,newTab){if(!it)return;palClose();
  if(it.act)return it.act();
  if(it.external||newTab)window.open(it.url,'_blank','noopener');
  else if(it.url.split('#')[0]===location.pathname+location.search&&it.url.includes('#')){location.hash=it.url.split('#')[1];location.reload();}
  else location.href=it.url;}
function palDraw(groups){
  PAL.items=[];const list=PAL.el.querySelector('#palList');
  const html=groups.filter(g=>g.items.length).map(g=>`<div class="pal-g">${esc(g.group)}</div>`+g.items.map(it=>{const i=PAL.items.push(it)-1;
    return `<a class="pal-it" data-i="${i}" href="${esc(it.url||'#')}"><div class="pal-t">${esc(it.title)}${it.external?' <span class="pal-x">↗</span>':''}</div>
      ${it.sub||it.where?`<div class="pal-s">${it.where?`<span class="pal-w">${esc(it.where)}</span>`:''}${esc(it.sub||'')}</div>`:''}
      ${it.snip?`<div class="pal-n">${esc(it.snip)}</div>`:''}${it.latex?`<div class="pal-n pal-tex">${esc(it.latex)}</div>`:''}</a>`;}).join('')).join('');
  list.innerHTML=html||'<div class="pal-empty">Nothing found. Try fewer words, or ask Feynman.</div>';
  PAL.sel=Math.min(PAL.sel,Math.max(0,PAL.items.length-1));palMark();
}
async function palRun(q){
  const words=palWords(q),seq=++PAL.seq;PAL.sel=0;PAL.moved=false;
  const guide=await palLoadGuide();if(seq!==PAL.seq)return;
  const topic=t=>({title:t.title,sub:t.area,where:'Guide',url:'/help#'+t.id,_s:0});
  if(!words.length){palDraw([{group:'Go to',items:PAL_PAGES},{group:'Actions',items:PAL_ACTIONS},
    {group:'Guide',items:guide.filter(t=>['start','shortcuts','notes','folders','providers','focus'].includes(t.id)).map(topic)}]);return;}
  const local=(arr,f)=>arr.map(x=>Object.assign({},x,{_s:palScore(f(x),words)})).filter(x=>x._s).sort((a,b)=>b._s-a._s);
  const head=[{group:'Go to',items:local(PAL_PAGES,x=>[x.title,x.sub,x.k]).slice(0,4)},{group:'Actions',items:local(PAL_ACTIONS,x=>[x.title,x.sub,x.k]).slice(0,3)},
    {group:'Guide',items:local(guide,t=>[t.title,t.keywords,t.area,t.body]).slice(0,5).map(t=>Object.assign(topic(t),{snip:palSnip(t.body,words)}))}];
  const ask={group:'Ask',items:[{title:'Ask Feynman: “'+q.trim()+'”',sub:'Start a research chat with this question',url:'/feynman?q='+encodeURIComponent(q.trim())}]};
  palDraw([...head,{group:'Searching your desk…',items:[]},ask]);
  clearTimeout(PAL.timer);
  PAL.timer=setTimeout(async()=>{
    let r={groups:[]};try{r=await fetch('/api/search?q='+encodeURIComponent(q)).then(x=>x.json());}catch(e){}
    if(seq!==PAL.seq)return;
    const keep=PAL.items[PAL.sel];palDraw([...head.slice(0,1),...(r.groups||[]),...head.slice(1),ask]);
    const i=PAL.moved?PAL.items.indexOf(keep):0;if(i>=0){PAL.sel=i;palMark();}  // the best match, unless the user moved
  },140);
}
function palSnip(md,words){const t=String(md||'').replace(/[`*_#|>]/g,'').replace(/\s+/g,' ');const low=t.toLowerCase();
  const at=Math.max(0,Math.min(...words.map(w=>{const i=low.indexOf(w);return i<0?1e9:i}))) ;if(at>=1e9)return '';
  const st=Math.max(0,at-30);return (st?'…':'')+t.slice(st,st+110)+(st+110<t.length?'…':'');}
addEventListener('keydown',e=>{
  const mac=/Mac|iPhone|iPad/.test(navigator.platform);
  if((mac?e.metaKey:e.ctrlKey)&&!e.shiftKey&&!e.altKey&&(e.key==='k'||e.key==='K'||e.code==='KeyK')){
    e.preventDefault();e.stopPropagation();PAL.el&&!PAL.el.hidden?palClose():palOpen();}
},true);
function addSearchButtons(){
  const mac=/Mac|iPhone|iPad/.test(navigator.platform);
  document.querySelectorAll('header.glass, #top').forEach(h=>{
    if(h.querySelector('.search-btn'))return;
    const b=document.createElement('button');b.className='search-btn';b.type='button';b.title='Search everything and the guide ('+(mac?'⌘K':'Ctrl+K')+')';
    b.innerHTML=`<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg><span>Search</span><kbd>${mac?'⌘K':'Ctrl K'}</kbd>`;
    b.onclick=()=>palOpen();
    const t=h.querySelector('.theme-btn');t?h.insertBefore(b,t):h.appendChild(b);
  });
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',addSearchButtons);else addSearchButtons();

/* Checking what a text cites (checks.py, no AI): the results view shared by Chat ("Check this answer") and Write
   ("Check references"). A check runs on the server; the page polls it. */
const CHK={
  label:{'passage found':'Passage found','abstract only':'Abstract only','partial match':'Partial match','not found in source':'Not found in the source',
    'no open text':'No open text','not found':'Reference not found','unlisted':'No such reference','missing':'Not in the .bib','error':'Could not check',
    'verified':'Matches its record','mismatch':'Differs from its record','no identifier':'Nothing to look up'},
  cls:{'passage found':'ok','verified':'ok','abstract only':'warn','partial match':'warn','no open text':'warn','mismatch':'warn','no identifier':'warn',
    'not found in source':'bad','not found':'bad','unlisted':'bad','missing':'bad','error':'warn'}};
function chkStem(w){for(const s of ['ations','ation','ating','ated','ates','ate','ingly','ings','ing','ly','ies','ied','ed','es','s'])
  if(w.length>s.length+3&&w.endsWith(s))return w.slice(0,-s.length)+(s==='ies'||s==='ied'?'y':'');return w;}
function chkMark(text,matched){const m=new Set(matched||[]);
  return esc(text).replace(/[A-Za-z][A-Za-z0-9-]*[A-Za-z0-9]/g,w=>{const parts=[w.toLowerCase(),...w.toLowerCase().split('-')];
    return parts.some(p=>m.has(chkStem(p)))?`<mark>${w}</mark>`:w;});}
function chkBadge(key){return `<span class="chk-b ${CHK.cls[key]||''}">${esc(CHK.label[key]||key)}</span>`;}
function chkRecord(r){if(!r)return '';const link=r.doi?'https://doi.org/'+r.doi:r.arxiv?'https://arxiv.org/abs/'+r.arxiv:'';
  return `<div class="chk-rec">${link?`<a href="${esc(link)}" target="_blank" rel="noopener">${esc(r.title||'(untitled)')}</a>`:esc(r.title||'')}
    <span class="meta">${esc([r.authors,r.year,r.venue].filter(Boolean).join(' · '))}${r.doi?' · doi:'+esc(r.doi):''}</span></div>`;}
function chkSource(s){const key=s.status==='found'||s.status==='mismatch'?(s.verdict||s.status):s.status;
  const p=(s.passages||[])[0];
  return `<div class="chk-src">${chkBadge(key)}${s.status==='mismatch'?chkBadge('mismatch'):''}<span class="meta">${esc(s.how||'')}</span>
    ${chkRecord(s.record)}
    ${(s.issues||[]).map(i=>`<div class="chk-issue">⚠ ${esc(i)}</div>`).join('')}
    ${s.note?`<div class="chk-note">${esc(s.note)}</div>`:''}
    ${p?`<blockquote class="chk-pass">${chkMark(p.text,p.matched)}<div class="meta">${Math.round(p.coverage*100)}% of the claim's distinctive terms · from ${esc(s.text_via||'the source')}${s.text_url?` · <a href="${esc(s.text_url)}" target="_blank" rel="noopener">open</a>`:''}</div></blockquote>`:''}
    ${(s.passages||[])[1]?`<details class="chk-more"><summary class="meta">Next closest passage</summary><blockquote class="chk-pass">${chkMark(s.passages[1].text,s.passages[1].matched)}<div class="meta">${Math.round(s.passages[1].coverage*100)}%</div></blockquote></details>`:''}</div>`;}
function chkItems(items){return items.map(it=>`<div class="chk-item"><div class="chk-claim">${esc(it.text)}${it.file?` <span class="meta">· ${esc(it.file)}</span>`:''}</div>${it.sources.map(chkSource).join('')}</div>`).join('');}
function chkSummary(sm){const c=sm.counts||{},order=['passage found','abstract only','partial match','not found in source','no open text','record differs','not found','unlisted','error'];
  const parts=order.filter(k=>c[k]).map(k=>`${chkBadge(k==='record differs'?'mismatch':k)} ${c[k]}`);
  return `<div class="chk-sum">${sm.claims} claim${sm.claims===1?'':'s'} with citations${parts.length?': '+parts.join(' '):''}${sm.uncited?` · ${sm.uncited} statement${sm.uncited===1?'':'s'} with no citation`:''}</div>`;}
const CHK_HOW=`<details class="chk-how"><summary class="meta">How this check works</summary><p class="meta">No AI is used. Each citation is looked up
  (Crossref, OpenAlex, arXiv); a reference that does not exist, or whose record differs from what the text says, is flagged. Then the source's own
  words are fetched (the open full text from arXiv, the publisher's open PDF or Europe PMC, otherwise the abstract), and the passage sharing the most
  of the claim's distinctive terms is shown with those terms marked. A passage with the same terms is not proof: read it and judge. "Not found in the
  source" means the available text contains nothing like the claim.</p></details>`;
async function runCheck(path,body,onProgress){
  const post=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Desk':'1'},body:JSON.stringify(body)});
  let job=await post.json();if(!post.ok||job.error&&!job.id)throw new Error(job.error||'Could not start the check.');
  while(job.status==='running'){if(onProgress)onProgress(job.progress);await new Promise(r=>setTimeout(r,1000));
    const r=await fetch('/api/check/'+job.id);job=await r.json();if(!r.ok)throw new Error(job.error||'The check stopped.');}
  if(job.status==='failed')throw new Error(job.error||'The check failed.');
  return job.result;}

/* The app's sidebar: every page, in groups, on every page; page links in the old headers are hidden. It folds to
   icons (the button at its foot, or ⌘\ / Ctrl+\), and remembers that. Compare and Gaps open those views of Research. */
const RAIL=[['/','Home','<path d="M3 11l9-7 9 7"/><path d="M5 10v10h14V10"/><path d="M10 20v-6h4v6"/>'],
  ['','Discover'],
  ['/inbox','Inbox','<path d="M4 13l2.5-8h11L20 13v6H4z"/><path d="M4 13h5l1 2h4l1-2h5"/>'],
  ['/desk','Desk','<path d="M4 5h12v14H6a2 2 0 0 1-2-2z"/><path d="M16 9h4v8a2 2 0 0 1-2 2h-2"/><path d="M7.5 9h5M7.5 12.5h5M7.5 16h3"/>'],
  ['/talks','Talks','<rect x="3" y="5" width="18" height="13" rx="2"/><path d="M10 9l5 2.5-5 2.5z"/><path d="M8 21h8"/>'],
  ['/scholar','Search papers','<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/><path d="M8.5 9.5h5M8.5 12.5h3.5"/>'],
  ['/journals','Journals','<path d="M6 3h11v18H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z"/><path d="M4 17a2 2 0 0 1 2-2h11M9 7h5"/>'],
  ['','Research'],
  ['/library','Library','<path d="M4 4h4v16H4zM10 4h4v16h-4z"/><path d="M16.5 4.5l3.8 1-4 15-3.8-1z"/>'],
  ['/research','Projects','<path d="M9 3h6M10 3v6.2L4.6 18.4A1.7 1.7 0 0 0 6.1 21h11.8a1.7 1.7 0 0 0 1.5-2.6L14 9.2V3"/><path d="M7.2 15h9.6"/>'],
  ['/graph','Graph','<circle cx="6" cy="7" r="2.2"/><circle cx="18" cy="6" r="2.2"/><circle cx="12" cy="17" r="2.2"/><circle cx="19" cy="15" r="1.6"/><path d="M8 7.5l8-1M7.3 9l3.6 6.2M17 7.7l-4 7.5M14 16.6l3.4-1.1"/>'],
  ['','Write'],
  ['/write','Write','<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13 7l4 4"/>'],
  ['/notes','Notes','<path d="M5 4h10l4 4v12H5z"/><path d="M15 4v4h4M8 12h8M8 16h6"/>'],
  ['/equations','Equations','<path d="M17 4H7l6 8-6 8h10"/>'],
  ['/journal','Logbook','<path d="M6 3h11a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H6z"/><path d="M6 3v18M9.5 8h5M9.5 11.5h5"/>'],
  ['/feynman','Chat','<path d="M4 5h16v11H9l-5 4z"/><path d="M8 9h8M8 12h5"/>']];
const RAIL_FOOT=[['/help','Guide','<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .8-1 1.5V14M12 17h.01"/>'],
  ['/settings','Settings','<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>']];
const railIcon=d=>`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const onDesk=()=>{const p=location.pathname;return p==='/desk'||p==='/index.html'||(p==='/'&&!!location.search);};
function railHere(){const p=location.pathname;
  if(p==='/home'||(p==='/'&&!location.search))return '/';
  if(p==='/research')return '/research';
  if(!onDesk())return p;
  return '/desk';}
function railSync(){const h=railHere();document.querySelectorAll('#rail a[data-r]').forEach(a=>{const on=a.dataset.r===h;a.classList.toggle('on',on);
  if(on)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');});}
/* The fold button (and ⌘\). In a narrow window the sidebar is folded to icons whatever you chose, so there the button
   opens it over the page instead (the page keeps its width), until you click outside it, press Esc or fold it again. */
const railNarrow=()=>innerWidth<1180&&innerWidth>760;
function railOverlay(open){const d=document.documentElement;
  if(open){d.dataset.railOverlay='1';delete d.dataset.railAuto;d.dataset.rail='open';}
  else{delete d.dataset.railOverlay;if(RDA)RDA.apply();railAuto(true);}
  railFoldLabel();}
function railFoldLabel(){const b=document.querySelector('#rail .r-fold');if(!b)return;const d=document.documentElement,mac=/Mac/.test(navigator.platform);
  const shut=d.dataset.railAuto==='closed'||(d.dataset.rail==='closed'&&!d.dataset.railOverlay);
  b.title=(shut?'Open the sidebar':'Fold the sidebar')+` (${mac?'⌘':'Ctrl+'}\\)`;b.setAttribute('aria-expanded',String(!shut));
  const s=b.querySelector('span');if(s)s.textContent=shut?'Open sidebar':'Fold sidebar';}
function railFold(){
  if(railNarrow()){railOverlay(!document.documentElement.dataset.railOverlay);return;}
  const p=RDA?RDA.read():{rail:'open'};if(RDA)RDA.save({rail:p.rail==='closed'?'open':'closed'});railFoldLabel();
  if(typeof fitBars==='function')setTimeout(()=>refitBars(),200);}
document.addEventListener('click',e=>{if(document.documentElement.dataset.railOverlay&&!e.target.closest('#rail'))railOverlay(false);},true);
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&document.documentElement.dataset.railOverlay)railOverlay(false);});
/* add-ons (addons.py) get a group of their own, from the last list the desk gave (so the sidebar draws at once),
   then refreshed; an add-on without an icon gets a puzzle piece */
const AO_ICON='<path d="M10 4h4v3a1.5 1.5 0 0 0 3 0V4h3v6h-3a1.5 1.5 0 0 0 0 3h3v7h-6v-3a1.5 1.5 0 0 0-3 0v3H4v-7h3a1.5 1.5 0 0 0 0-3H4V4z"/>';
function railAddons(item){let A=[];try{A=JSON.parse(localStorage.getItem('rd.addons')||'[]');}catch(_){}
  const e=t=>String(t).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  return A.length?item(['','Add-ons'])+A.map(a=>item([e(a.path),e(a.label),/^[\s\S]{0,2000}$/.test(a.icon||'')&&!/<(?!\/?(path|circle|rect|line|polyline|polygon|ellipse)\b)|\son\w+\s*=|javascript:|href/i.test(a.icon||'')&&a.icon||AO_ICON])).join(''):'';}
function railAddonsRefresh(item){fetch('/api/addons').then(r=>r.json()).then(d=>{
  const A=(d.addons||[]).filter(a=>a.status!=='off').map(a=>({path:a.nav.path,label:a.nav.label,icon:a.nav.icon}));
  const was=localStorage.getItem('rd.addons')||'[]',now=JSON.stringify(A);if(was===now)return;
  localStorage.setItem('rd.addons',now);const g=document.querySelector('#rail .r-ao');if(g){g.innerHTML=railAddons(item);railSync();}}).catch(()=>{});}
function addRail(){
  if(document.getElementById('rail')||!document.querySelector('header,#side'))return;
  const r=document.createElement('nav');r.id='rail';r.className='glass';r.setAttribute('aria-label','Pages');
  const mac=/Mac/.test(navigator.platform),item=([u,n,d])=>u?`<a href="${u}" data-r="${u}" title="${n} · ${mac?'⌘':'Ctrl'}-click or right-click to open in a new window">${railIcon(d)}<span>${n}</span></a>`:`<div class="r-g">${n}</div>`;
  r.innerHTML=`<a class="r-logo" href="/" title="Research Desk"><span class="logo"></span><span>Research Desk</span></a>`+
    `<div class="r-nav"><button type="button" class="r-back" title="Back (${mac?'⌘[':'Alt+←'})" aria-label="Back">${railIcon('<path d="M15 5l-7 7 7 7"/>')}</button>`+
    `<button type="button" class="r-fwd" title="Forward (${mac?'⌘]':'Alt+→'})" aria-label="Forward">${railIcon('<path d="M9 5l7 7-7 7"/>')}</button></div>`+RAIL.map(item).join('')+`<div class="r-ao">${railAddons(item)}</div>`+
    `<span class="r-grow"></span><button type="button" class="r-search" title="Search everything (${mac?'⌘':'Ctrl+'}K)">${railIcon('<circle cx="11" cy="11" r="6"/><path d="m20 20-4.5-4.5"/>')}<span>Search</span><kbd>${mac?'⌘K':'Ctrl K'}</kbd></button>`+
    `<button type="button" class="r-bell" hidden title="Activity in shared projects">${railIcon('<path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15z"/><path d="M10 20a2 2 0 0 0 4 0"/>')}<span>Activity</span></button>`+
    RAIL_FOOT.map(item).join('')+
    `<button type="button" class="r-fold" title="Fold the sidebar (${mac?'⌘':'Ctrl+'}\\)">${railIcon('<path d="M15 6l-6 6 6 6"/>')}<span>Fold sidebar</span></button>`;
  document.body.prepend(r);document.body.classList.add('has-rail');railSync();
  railAddonsRefresh(item);
  r.querySelector('.r-search').onclick=()=>palOpen('');
  r.querySelector('.r-fold').onclick=railFold;railFoldLabel();
  r.querySelector('.r-back').onclick=()=>history.back();r.querySelector('.r-fwd').onclick=()=>history.forward();
  navSync();inboxBadge();collabBell();
  r.querySelectorAll('a[data-r]').forEach(a=>a.onclick=e=>{  // on the Desk, Desk switches back to the feed without a reload
    if(e.metaKey||e.ctrlKey||e.shiftKey)return;  // ⌘-click: the browser opens it in a new window
    if(railHere()!==a.dataset.r&&onDesk()&&typeof showTab==='function'&&a.dataset.r==='/desk'){
      e.preventDefault();showTab('feed');history.replaceState(null,'','/desk');}});
  const routes=new Set(RAIL.concat(RAIL_FOOT).map(x=>x[0]).filter(Boolean).concat(['/index.html','/home']));
  document.querySelectorAll('header a[href],.side-top a[href]').forEach(a=>{const u=new URL(a.href,location.href);
    if(u.origin===location.origin&&routes.has(u.pathname)&&!u.search&&!a.dataset.keep)a.hidden=true;});
  if(typeof fitBars==='function')setTimeout(()=>refitBars(),0);}
addEventListener('keydown',e=>{if((e.metaKey||e.ctrlKey)&&!e.altKey&&!e.shiftKey&&e.key==='\\'){e.preventDefault();railFold();}});
/* the Inbox entry shows how many new items wait */
async function inboxBadge(){const a=document.querySelector('#rail a[data-r="/inbox"]');if(!a)return;
  try{const c=await (await fetch('/api/inbox/counts')).json(),n=(c.papers||0)+(c.talks||0);let b=a.querySelector('.r-n');
    if(!n){if(b)b.remove();return;}if(!b){b=document.createElement('b');b.className='r-n';a.appendChild(b);}b.textContent=n>99?'99+':n;}catch(_){}}
/* Back and Forward, like a browser: greyed out when there is nowhere to go (where the browser can tell) */
function navSync(){const b=document.querySelector('#rail .r-back'),f=document.querySelector('#rail .r-fwd');if(!b)return;const n=window.navigation;
  b.disabled=n&&'canGoBack' in n?!n.canGoBack:history.length<2;f.disabled=n&&'canGoForward' in n?!n.canGoForward:false;}
if(window.navigation)navigation.addEventListener('currententrychange',navSync);
addEventListener('popstate',navSync);addEventListener('hashchange',navSync);addEventListener('pageshow',navSync);
/* in a narrow window the sidebar shows icons only, whatever is chosen, so the page keeps its room */
function railAuto(force){const d=document.documentElement,v=railNarrow()?'closed':'';
  if(d.dataset.railOverlay&&force!==true){if(v)return;railOverlay(false);return;}  // opened over the page: stays until closed, or the window widens
  if((d.dataset.railAuto||'')!==v){
    if(v)d.dataset.railAuto=v;else delete d.dataset.railAuto;if(typeof refitBars==='function')setTimeout(()=>refitBars(),200);}
  railFoldLabel();}
railAuto();addEventListener('resize',railAuto);
/* side panels that can be widened or narrowed by dragging their left edge; the width is remembered per panel */
function makeResizable(el,key,min,max){if(!el||el.querySelector(':scope>.rz-h'))return;
  if(getComputedStyle(el).position==='static')el.style.position='relative';
  try{const w=+localStorage.getItem('rd.w.'+key);if(w)el.style.width=Math.max(min,Math.min(max,w))+'px';}catch(_){}
  const h=document.createElement('div');h.className='rz-h';h.title='Drag to resize';h.setAttribute('aria-hidden','true');el.prepend(h);
  h.onpointerdown=e=>{e.preventDefault();h.classList.add('on');h.setPointerCapture(e.pointerId);const x0=e.clientX,w0=el.getBoundingClientRect().width;
    h.onpointermove=ev=>{el.style.width=Math.max(min,Math.min(max,w0-(ev.clientX-x0)))+'px';};
    h.onpointerup=()=>{h.classList.remove('on');h.onpointermove=null;try{localStorage.setItem('rd.w.'+key,Math.round(el.getBoundingClientRect().width));}catch(_){}
      if(typeof refitBars==='function')refitBars();};};
  h.ondblclick=()=>{el.style.width='';try{localStorage.removeItem('rd.w.'+key);}catch(_){}};
  el.style.maxWidth='calc(100vw - 24px)';
  new MutationObserver(()=>{if(!el.contains(h))el.prepend(h);}).observe(el,{childList:true});}  // pages redraw the panel's content
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',addRail);else addRail();

/* An open page notices when Research Desk's code was updated and offers a reload (a page keeps running the code it loaded) */
let CODE_V=null;
function updMark(v){const r=document.getElementById('rail');if(!r)return;let a=r.querySelector('.r-upd');  // a newer version was found: a line above Settings
  if(!v){if(a)a.remove();return;}if(a)return;const s=r.querySelector('a[data-r="/settings"]');if(!s)return;
  a=document.createElement('a');a.className='r-upd';a.href='/settings#updates';a.title='Research Desk '+v+' is available';
  a.innerHTML=railIcon('<path d="M12 4v11M7.5 10.5L12 15l4.5-4.5M5 19.5h14"/>')+'<span>Update to '+esc(v)+'</span>';s.before(a);}
async function codeCheck(){try{const d=await (await fetch('/api/version',{cache:'no-store'})).json(),v=d.v;updMark(d.update);
  if(CODE_V===null){CODE_V=v;return;}
  if(v!==CODE_V&&!document.getElementById('updBar')){const b=document.createElement('div');b.id='updBar';
    b.innerHTML='Research Desk was updated. <button class="btn primary">Reload</button><button class="icon" aria-label="Later">&#10005;</button>';
    document.body.appendChild(b);b.querySelector('.btn').onclick=()=>location.reload();b.querySelector('.icon').onclick=()=>b.remove();}}catch(e){}}
document.readyState==='loading'?document.addEventListener('DOMContentLoaded',codeCheck):codeCheck();setInterval(codeCheck,120000);addEventListener('focus',codeCheck);

/* Author names on papers: click one to follow or unfollow that person (Peers). authorLinks(authors, max) gives the
   names as buttons; the menu asks the desk whether the name is followed (any spelling of the same person). */
function authorLinks(authors,max){const all=String(authors||'').split(/,| and /).map(s=>s.trim()).filter(Boolean);
  const shown=max?all.slice(0,max):all;
  return shown.map(a=>`<span class="au" role="button" tabindex="0" data-au="${esc(a)}" title="Follow or unfollow ${esc(a)}">${esc(a)}</span>`).join(', ')
    +(max&&all.length>max?' et al.':'');}
(function(){
  const st=document.createElement('style');
  st.textContent=`.au{cursor:pointer;border-radius:3px}.au:hover,.au:focus-visible{color:var(--accent-ink);text-decoration:underline dotted;outline:none}
#auMenu{position:absolute;z-index:1000;min-width:230px;max-width:320px;background:var(--raised);border:1px solid var(--line-2);border-radius:var(--r);
  box-shadow:0 10px 30px rgba(0,0,0,.16);padding:10px 12px;font-size:13px;color:var(--ink)}
#auMenu b{font:600 15px var(--serif);display:block}#auMenu .m{color:var(--muted);font-size:12px;margin:3px 0 8px}
#auMenu .r{display:flex;gap:6px;flex-wrap:wrap}`;
  document.head.appendChild(st);
  let menu=null;
  const close=()=>{if(menu){menu.remove();menu=null;}};
  const send=(u,b)=>fetch(u,{method:'POST',headers:{'Content-Type':'application/json','X-Desk':'1'},body:JSON.stringify(b||{})}).then(r=>r.json());
  const say=t=>{const el=document.getElementById('toast');if(el){el.textContent=t;el.style.display='block';clearTimeout(el._t);el._t=setTimeout(()=>el.style.display='none',3500);}};
  async function open(el){close();const name=el.dataset.au;
    menu=document.createElement('div');menu.id='auMenu';menu.setAttribute('role','dialog');menu.setAttribute('aria-label',name);
    menu.innerHTML=`<b>${esc(name)}</b><div class="m">Looking…</div>`;document.body.appendChild(menu);
    const r=el.getBoundingClientRect();menu.style.left=Math.max(8,Math.min(r.left+scrollX,scrollX+innerWidth-330))+'px';menu.style.top=(r.bottom+scrollY+4)+'px';
    let d;try{d=await (await fetch('/api/peer-status?name='+encodeURIComponent(name))).json();}catch(_){d=null;}
    if(!menu)return;
    if(!d){menu.querySelector('.m').textContent='The desk is not reachable.';return;}
    const sur=name.split(/\s+/).pop();
    menu.innerHTML=`<b>${esc(name)}</b><div class="m">${d.peer?`You follow ${d.peer.name===name?'this person':'this person as “'+esc(d.peer.name)+'”'}.`:'Not followed.'} ${d.papers} paper${d.papers===1?'':'s'} on your desk.</div>
      <div class="r">${d.peer?'<button class="btn" data-x="unf">Unfollow</button>':d.followable?'<button class="btn primary" data-x="fol">Follow</button>':'<span class="m">A full name is needed to follow.</span>'}
      <a class="btn" href="/desk?tab=peers">Peers</a><a class="btn" href="/library?q=${encodeURIComponent(sur)}">In your library</a></div>`;
    const b=menu.querySelector('[data-x]');if(b)b.focus();
    if(b)b.onclick=async()=>{
      if(b.dataset.x==='fol'){const x=await send('/api/peer',{name});if(x.error){say(x.error);return;}say(`Following ${name}. Their recent papers arrive with the next refresh.`);}
      else{if(!confirm(`Unfollow ${d.peer.name}? Their unread papers that you have not marked Useful leave your feed.`))return;
        await send('/api/peer-delete/'+d.peer.id);say(`Unfollowed ${d.peer.name}.`);}
      close();dispatchEvent(new CustomEvent('rd-peers'));};}
  document.addEventListener('click',e=>{const el=e.target.closest&&e.target.closest('.au');
    if(el){e.preventDefault();e.stopPropagation();open(el);return;}
    if(menu&&!menu.contains(e.target))close();},true);
  document.addEventListener('keydown',e=>{if(e.key==='Escape')close();
    const el=e.target.closest&&e.target.closest('.au');if(el&&(e.key==='Enter'||e.key===' ')){e.preventDefault();e.stopPropagation();open(el);}},true);
})();

/* Disclosure lines. Any element with data-disclose="ai", "search" or "ai search" ends with a line saying that what is
   above it was written by a language model and/or found and ranked by a search, so every reader knows. Optional:
   data-disclose-what (which part), data-disclose-src (where the search looked), data-disclose-model (which model wrote it). The line is kept last through redraws. */
function discloseHTML(kinds,what,src,model){const k=String(kinds||'').split(/\s+/);const out=[];
  if(k.includes('ai'))out.push(`<b>AI-generated${what?': '+esc(what):''}.</b> Written by ${model?'the language model <b>'+esc(model)+'</b>':'a language model'}; it can be incomplete or wrong and is not professional advice. Check it against the original sources before you rely on it or cite it.`);
  if(k.includes('search'))out.push(`<b>Search results${!k.includes('ai')&&what?': '+esc(what):''}.</b> Found and ranked automatically${src?' from '+esc(src):''}; not complete, and being listed is not an endorsement.`);
  return out.join(' ');}
(function(){
  const st=document.createElement('style');
  st.textContent=`.disclose{clear:both;margin:14px 0 4px;padding:8px 0 0;border-top:1px dashed var(--line-2);font-size:11.5px;line-height:1.5;color:var(--muted)}
.disclose b{color:var(--ink);font-weight:600}.disclose:before{content:"ⓘ ";color:var(--accent-ink)}`;
  document.head.appendChild(st);
  let queued=false;
  function apply(){queued=false;
    document.querySelectorAll('.disclose').forEach(f=>{if(!f.parentElement||!f.parentElement.dataset.disclose)f.remove();});
    document.querySelectorAll('[data-disclose]').forEach(el=>{
      let f=[...el.children].find(c=>c.classList.contains('disclose'));
      const empty=![...el.childNodes].some(n=>n!==f&&(n.nodeType===1||n.textContent.trim()));
      const html=empty?'':discloseHTML(el.dataset.disclose,el.dataset.discloseWhat,el.dataset.discloseSrc,el.dataset.discloseModel);
      if(!html){if(f)f.remove();return;}
      if(!f){f=document.createElement('p');f.className='disclose';f.setAttribute('role','note');}
      if(f.dataset.h!==html){f.innerHTML=html;f.dataset.h=html;}
      if(el.lastElementChild!==f)el.appendChild(f);});}
  const later=()=>{if(!queued){queued=true;setTimeout(apply,30);}};  // a timer, not a frame: it runs in background tabs too
  new MutationObserver(later).observe(document.documentElement,{childList:true,subtree:true,attributes:true,attributeFilter:['data-disclose','data-disclose-what','data-disclose-src','data-disclose-model']});
  document.readyState==='loading'?addEventListener('DOMContentLoaded',apply):apply();
})();

/* the head of a view: title, one line on what it is, its main actions on the right (theme.css .tab-head) */
function tabHead(title,sub,actions){return `<div class="tab-head"><div class="th-t"><h2>${title}</h2><p class="sub">${sub}</p></div>${actions?`<div class="th-a">${actions}</div>`:''}</div>`;}

/* In the Mac app the page's header bar is the window's title bar: double-clicking it (not a button, link or field) does
   what macOS does for a title bar (zoom, minimise or nothing, as set in System Settings → Desktop & Dock). */
document.addEventListener('dblclick',e=>{const h=window.webkit&&window.webkit.messageHandlers&&window.webkit.messageHandlers.rd;
  if(!h||!e.target.closest||!e.target.closest('header.glass,body>header,#top.glass,#rail'))return;
  if(e.target.closest('a,button,input,select,textarea,label,summary,[contenteditable],[role=button],[role=tab],[role=menuitem],[data-open],.theme-btn'))return;
  try{getSelection().removeAllRanges();}catch(_){}
  try{h.postMessage({cmd:'titlebarDoubleClick'}).catch(()=>{});}catch(_){}});

/* Open a page in a new window: ⌘-click (Ctrl-click) or middle-click on a page in the rail, a Desk tab, or any element
   with data-open="/url"; right-click for "Open in new window" and "Copy link". In the app window (Chrome's app mode)
   a new window opens; in a browser, a new tab. */
function openNew(url){const w=window.open(url,'_blank');if(w)try{w.opener=null}catch(_){} }
function openTarget(el){if(!el||!el.closest)return null;
  const t=el.closest('[data-open],#rail a[data-r],a[href]');if(!t)return null;
  const u=t.dataset.open||t.getAttribute('href');if(!u||u.startsWith('#')||/^(javascript|mailto):/i.test(u))return null;
  const url=new URL(u,location.href);return url.origin===location.origin?{el:t,url:url.pathname+url.search+url.hash,mine:!!t.dataset.open}:null;}
document.addEventListener('click',e=>{if(!(e.metaKey||e.ctrlKey))return;const o=openTarget(e.target);
  if(o&&o.mine){e.preventDefault();e.stopImmediatePropagation();openNew(o.url);}},true);  // links do this by themselves
document.addEventListener('auxclick',e=>{if(e.button!==1)return;const o=openTarget(e.target);if(o&&o.mine){e.preventDefault();openNew(o.url);}},true);
document.addEventListener('mousedown',e=>{if(e.button===1&&openTarget(e.target))e.preventDefault();},true);  // no autoscroll
let OPENMENU=null;
function closeOpenMenu(){if(OPENMENU){OPENMENU.remove();OPENMENU=null;}}
document.addEventListener('contextmenu',e=>{const o=openTarget(e.target);
  if(!o||!(o.mine||o.el.closest('#rail')||o.el.closest('.tabs,#tabs')))return;  // other links keep the usual menu
  e.preventDefault();closeOpenMenu();const m=document.createElement('div');m.className='open-menu';m.setAttribute('role','menu');
  m.innerHTML='<button type="button" role="menuitem" data-a="new">Open in new window</button><button type="button" role="menuitem" data-a="here">Open here</button><button type="button" role="menuitem" data-a="copy">Copy link</button>';
  m.style.left=Math.min(e.clientX,innerWidth-200)+'px';m.style.top=Math.min(e.clientY,innerHeight-120)+'px';document.body.appendChild(m);OPENMENU=m;
  m.onclick=async ev=>{const a=ev.target.dataset.a;closeOpenMenu();if(a==='new')openNew(o.url);else if(a==='here')location.href=o.url;
    else if(a==='copy'){try{await navigator.clipboard.writeText(location.origin+o.url);}catch(_){}}};
  m.querySelector('button').focus();},true);
document.addEventListener('mousedown',e=>{if(OPENMENU&&!OPENMENU.contains(e.target))closeOpenMenu();},true);
document.addEventListener('keydown',e=>{if(e.key==='Escape')closeOpenMenu();});
addEventListener('blur',closeOpenMenu);

/* Shared projects (collab.py): the bell shows changes, requests and members coming and going, newest first; the
   number is how many are unread. Clicking one marks it read and opens its project in Write. */
const BELL={items:[],unread:0,timer:null};
function bellText(a){const f=a.path?`<b>${esc(a.path)}</b>`:'';if(!a.path)return esc(a.extra||a.kind);
  return esc(a.who)+' '+({added:a.path?`added ${f}`:esc(a.extra),modified:`modified ${f}`,deleted:`deleted ${f}`,renamed:`renamed ${esc((a.extra||'').replace(/^from /,''))} to ${f}`,
    conflict:`made a change that conflicts with yours in ${f}`,kept:`deleted ${f}, but it had changed here, so it was kept`}[a.kind]||esc(a.extra||a.kind));}
async function collabBell(){const b=document.querySelector('#rail .r-bell');if(!b)return;
  try{const j=await (await fetch('/api/collab/activity?limit=40')).json();if(!j.items){return;}
    b.hidden=false;BELL.items=j.items;BELL.unread=j.unread;let n=b.querySelector('.r-n');
    if(!j.unread){if(n)n.remove();}else{if(!n){n=document.createElement('b');n.className='r-n';b.appendChild(n);}n.textContent=j.unread>99?'99+':j.unread;}
    if(document.getElementById('bellPop'))bellDraw();}catch(_){return;}
  if(!BELL.timer){BELL.timer=setInterval(collabBell,30000);b.onclick=e=>{e.stopPropagation();bellToggle();};}}
function bellToggle(){const old=document.getElementById('bellPop');if(old){old.remove();return;}
  if(!document.getElementById('bellCss')){const st=document.createElement('style');st.id='bellCss';st.textContent=
    '#bellPop{position:fixed;left:calc(var(--rail-w,220px) + 10px);bottom:60px;width:380px;max-height:70vh;overflow:auto;z-index:60;border:1px solid var(--line);border-radius:12px;padding:10px 12px;box-shadow:0 12px 40px rgba(0,0,0,.3)}'+
    '#bellPop h3{display:flex;align-items:center;gap:8px;margin:2px 0 8px;font-size:14px}#bellPop h3 span{flex:1}#bellPop .bi{display:block;width:100%;text-align:left;background:none;border:0;border-top:1px solid var(--line);padding:8px 2px;color:var(--ink);font:inherit;font-size:12.5px;cursor:pointer}'+
    '#bellPop .bi.un{font-weight:600}#bellPop .bi.un::before{content:"";display:inline-block;width:7px;height:7px;border-radius:50%;background:var(--accent);margin-right:6px}#bellPop .bi small{display:block;color:var(--muted);font-weight:400;margin-top:2px}'+
    '#bellPop .bi b{font-weight:600}#bellPop .bi:hover{background:color-mix(in srgb,var(--ink) 6%,transparent)}';document.head.appendChild(st);}
  const p=document.createElement('div');p.id='bellPop';p.className='glass';p.setAttribute('role','dialog');p.setAttribute('aria-label','Activity');document.body.appendChild(p);bellDraw();
  setTimeout(()=>document.addEventListener('click',function off(e){if(!e.target.closest('#bellPop')){p.remove();document.removeEventListener('click',off);}}),0);}
function bellDraw(){const p=document.getElementById('bellPop');if(!p)return;
  const when=t=>{const d=new Date(t);return isNaN(d)?t:d.toLocaleString([],{dateStyle:'medium',timeStyle:'short'});};
  p.innerHTML=`<h3><span>Activity in shared projects</span>${BELL.unread?'<button class="btn" id="bellAll" style="font-size:11.5px;padding:2px 8px">Mark all as read</button>':''}</h3>`+
    (BELL.items.length?BELL.items.map(a=>`<button class="bi ${a.read?'':'un'}" data-id="${a.id}" data-pid="${esc(a.pid||'')}">${bellText(a)}${a.n>1?` <span class="meta">(${a.n} times)</span>`:''}<small>${esc(a.project_name||'')} · ${esc(when(a.at))}</small></button>`).join('')
      :'<p class="meta" style="font-size:12.5px">Nothing yet. Changes your collaborators make, and requests to join, appear here.</p>');
  const all=p.querySelector('#bellAll');if(all)all.onclick=async e=>{e.stopPropagation();await fetch('/api/collab/read',{method:'POST',headers:{'Content-Type':'application/json','X-Desk':'1'},body:'{}'});collabBell();};
  p.querySelectorAll('.bi').forEach(x=>x.onclick=async()=>{await fetch('/api/collab/read',{method:'POST',headers:{'Content-Type':'application/json','X-Desk':'1'},body:JSON.stringify({ids:[+x.dataset.id]})});
    if(x.dataset.pid){location.href='/write#p='+encodeURIComponent(x.dataset.pid)+'&collab=1';}else collabBell();});}
