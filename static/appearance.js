/* Appearance: theme (light, dark or the computer's), accent colour per theme, how much accent the interface uses, and
   the sidebar's width. Loaded in every page's <head>, before anything is painted, so a page never flashes the wrong
   colours. Preferences live in this browser (localStorage) and on the desk (config.json, /api/appearance), so they
   survive restarts and are the same in the Mac app and in a browser.

   The accent is never used as chosen: each shade the interface needs is derived from it and checked against the
   theme's own backgrounds (WCAG contrast), so any colour stays readable:
     --accent        borders, icons, focus rings, selection   >= 3:1 on the surfaces
     --accent-ink    links and accent text                     >= 4.5:1 on the surfaces
     --accent-fill   primary buttons, with --accent-on text   >= 4.5:1 between them
     --accent-soft   selected rows and badges (a tint of the surface)
     --accent-hover  the fill, a step stronger */
(function(){
  var DEFAULTS={theme:'system',light:'#527C6C',dark:'#91B7A0',strength:'subtle',rail:'open',black:false,motion:'on',backdrop:'none'};  // black: the dark theme on pitch black
  var PALETTE=[['Sage','#527C6C','#91B7A0'],['Forest','#2F6B4A','#7DBF95'],['Ocean','#2D6E8E','#7DB8D6'],
    ['Slate blue','#4A5F9C','#9AAAE0'],['Burgundy','#8A3A4A','#D49AA6'],['Terracotta','#A8553A','#E09A7E'],
    ['Amber','#946512','#E0B45C'],['Violet','#6A4C9C','#B49BE0'],['Graphite','#4A4D52','#B4B8BE']];
  var SURF={light:{bg:'#F7F6F2',surface:'#FFFFFF',ink:'#242620'},dark:{bg:'#171A18',surface:'#222723',ink:'#ECEEE8'},
    black:{bg:'#000000',surface:'#0C0C0C',ink:'#EDEDED'}};

  function hex(h){h=String(h||'').trim().replace(/^#/,'');if(/^[0-9a-f]{3}$/i.test(h))h=h.replace(/./g,'$&$&');
    return /^[0-9a-f]{6}$/i.test(h)?'#'+h.toUpperCase():null;}
  function rgb(h){h=hex(h);return [parseInt(h.slice(1,3),16),parseInt(h.slice(3,5),16),parseInt(h.slice(5,7),16)];}
  function toHex(c){return '#'+c.map(function(v){v=Math.round(Math.max(0,Math.min(255,v)));return (v<16?'0':'')+v.toString(16);}).join('').toUpperCase();}
  function lum(h){var c=rgb(h).map(function(v){v/=255;return v<=0.03928?v/12.92:Math.pow((v+0.055)/1.055,2.4);});return 0.2126*c[0]+0.7152*c[1]+0.0722*c[2];}
  function contrast(a,b){var x=lum(a),y=lum(b);return (Math.max(x,y)+0.05)/(Math.min(x,y)+0.05);}
  function mix(a,b,t){var x=rgb(a),y=rgb(b);return toHex([0,1,2].map(function(i){return x[i]+(y[i]-x[i])*t;}));}
  // move a colour toward black or white, a little at a time, until it reaches the contrast it needs on every background
  function reach(c,bgs,min,toward){for(var i=0;i<40;i++){if(bgs.every(function(b){return contrast(c,b)>=min;}))return c;c=mix(c,toward,0.06);}return c;}

  function derive(accent,mode,strength,black){
    var s=SURF[mode==='dark'&&black?'black':mode],dark=mode==='dark',bgs=[s.bg,s.surface],a=hex(accent)||DEFAULTS[mode];
    var away=dark?'#FFFFFF':'#000000';
    var ui=reach(a,bgs,3,away),ink=reach(a,bgs,4.5,away);
    var on=dark?'#121513':'#FFFFFF',fill=reach(a,[on],4.5,dark?'#FFFFFF':'#000000');
    var soft=mix(s.surface,a,(dark?0.17:0.11)*(strength==='prominent'?1.6:1));
    return {'--accent':ui,'--accent-ink':ink,'--accent-fill':fill,'--accent-on':on,'--accent-hover':mix(fill,dark?'#FFFFFF':'#000000',0.12),
      '--accent-soft':soft,'--accent-soft-2':mix(s.surface,a,dark?0.28:0.2),'--accent-line':mix(s.surface,a,dark?0.45:0.38),
      '--accent-2':ui,'--grad':fill,'--selection':mix(s.surface,a,dark?0.35:0.24),
      'adjusted':ui!==a||ink!==a,'contrast':Math.min(contrast(ink,s.bg),contrast(ink,s.surface))};}

  function read(){var p={};try{p=JSON.parse(localStorage.getItem('rd.appearance')||'{}')||{};}catch(e){}
    if(!p.theme){try{var t=localStorage.getItem('rd.theme');if(t)p.theme=t;}catch(e){}}  // before 0.29 only the theme was kept
    var out={};for(var k in DEFAULTS)out[k]=p[k]!=null?p[k]:DEFAULTS[k];
    out.light=hex(out.light)||DEFAULTS.light;out.dark=hex(out.dark)||DEFAULTS.dark;
    if(['system','light','dark'].indexOf(out.theme)<0)out.theme='system';
    if(['subtle','prominent'].indexOf(out.strength)<0)out.strength='subtle';
    out.black=out.black===true||out.black==='true';
    if(['on','off'].indexOf(out.motion)<0)out.motion='on';
    if(['none','contours','stars','dots'].indexOf(out.backdrop)<0)out.backdrop='none';
    return out;}

  function apply(p){p=p||read();var d=document.documentElement;
    var sys=window.matchMedia&&matchMedia('(prefers-color-scheme: light)').matches?'light':'dark';
    var mode=p.theme==='system'?sys:p.theme,black=mode==='dark'&&p.black,v=derive(p[mode],mode,p.strength,black);
    var changed=d.dataset.mode!==mode||(d.dataset.black==='1')!==black;  // pages that draw on a canvas repaint
    d.dataset.theme=p.theme;d.dataset.mode=mode;if(black)d.dataset.black='1';else delete d.dataset.black;d.dataset.accent=p.strength;
    d.dataset.motion=p.motion==='on'&&!(window.matchMedia&&matchMedia('(prefers-reduced-motion: reduce)').matches)?'on':'off';  // motion.js
    if(!d.dataset.railOverlay){  // the sidebar opened over the page in a narrow window (common.js) stays open
      d.dataset.rail=p.rail==='closed'?'closed':'open';
      if(window.innerWidth<1180&&window.innerWidth>760)d.dataset.railAuto='closed';else delete d.dataset.railAuto;}  // narrow windows: icons only
    for(var k in v)if(k.charAt(0)==='-')d.style.setProperty(k,v[k]);
    return {mode:mode,changed:changed,derived:v};}

  function save(p,quiet){var cur=read();for(var k in p)cur[k]=p[k];
    try{localStorage.setItem('rd.appearance',JSON.stringify(cur));localStorage.setItem('rd.theme',cur.theme);}catch(e){}
    var r=apply(cur);
    if(!quiet)try{fetch('/api/appearance',{method:'POST',headers:{'Content-Type':'application/json','X-Desk':'1'},body:JSON.stringify(cur)}).catch(function(){});}catch(e){}
    if(r.changed)window.dispatchEvent(new CustomEvent('rd-theme',{detail:{mode:r.mode}}));
    window.dispatchEvent(new CustomEvent('rd-appearance',{detail:cur}));
    return cur;}

  window.RDAppearance={DEFAULTS:DEFAULTS,PALETTE:PALETTE,read:read,apply:apply,save:save,derive:derive,contrast:contrast,hex:hex};
  apply();
  // pages fade into each other (theme.css, @view-transition), except when motion is off
  ['pageswap','pagereveal'].forEach(function(n){window.addEventListener(n,function(e){
    var t=e.viewTransition;if(!t)return;
    ['ready','finished'].forEach(function(k){if(t[k])t[k].catch(function(){});});  // a transition cut short by a redirect is no error
    if(document.documentElement.dataset.motion!=='on')t.skipTransition();});});
  if(window.matchMedia)matchMedia('(prefers-reduced-motion: reduce)').addEventListener('change',function(){apply();});
  // the sidebar animates when it is folded, not when a page opens
  window.addEventListener('load',function(){setTimeout(function(){document.documentElement.classList.add('rail-anim');},50);});
})();
