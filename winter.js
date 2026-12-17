(()=>{'use strict';
 const TZ='Europe/Kyiv';
 const parts=()=>Object.fromEntries(new Intl.DateTimeFormat('en-GB',{timeZone:TZ,year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date()).map(x=>[x.type,x.value]));
 const today=()=>{const p=parts();return p.year+'-'+p.month+'-'+p.day};
 const winterNow=()=>{const m=Number(parts().month);return m===12||m===1||m===2};
 const reduced=window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches===true;
 let snowFrame=0,flakes=[],canvas=null,ctx=null,width=0,height=0,last=0;
 function initSnow(){
  if(!winterNow()||reduced||!document.body)return;
  canvas=document.createElement('canvas');canvas.className='winter-snow';canvas.setAttribute('aria-hidden','true');
  document.body.prepend(canvas);ctx=canvas.getContext('2d',{alpha:true});if(!ctx)return;
  const resize=()=>{const dpr=Math.min(window.devicePixelRatio||1,1.5);width=window.innerWidth;height=window.innerHeight;canvas.width=Math.round(width*dpr);canvas.height=Math.round(height*dpr);canvas.style.width=width+'px';canvas.style.height=height+'px';ctx.setTransform(dpr,0,0,dpr,0,0);const count=Math.max(22,Math.min(48,Math.round(width/10)));flakes=Array.from({length:count},()=>({x:Math.random()*width,y:Math.random()*height,r:0.7+Math.random()*1.8,v:0.22+Math.random()*0.55,drift:(Math.random()-.5)*.28,a:.22+Math.random()*.48,phase:Math.random()*6.28}));};
  resize();window.addEventListener('resize',resize,{passive:true});
  const draw=t=>{if(document.hidden){snowFrame=requestAnimationFrame(draw);return}const dt=Math.min(2,(t-last||16)/16);last=t;ctx.clearRect(0,0,width,height);for(const f of flakes){f.y+=f.v*dt;f.x+=f.drift*dt+Math.sin(t/1500+f.phase)*.12;if(f.y>height+5){f.y=-5;f.x=Math.random()*width}if(f.x<-5)f.x=width+5;if(f.x>width+5)f.x=-5;ctx.beginPath();ctx.arc(f.x,f.y,f.r,0,Math.PI*2);const dark=document.documentElement.dataset.theme==='dark';ctx.fillStyle=dark?'rgba(244,250,255,'+f.a+')':'rgba(54,103,151,'+Math.min(.72,f.a+.16)+')';ctx.fill()}snowFrame=requestAnimationFrame(draw)};
  snowFrame=requestAnimationFrame(draw);
 }
 function makeCountdown(){
  const home=document.getElementById('home');if(!home)return;
  let card=document.getElementById('winterCountdown');
  if(!card){card=document.createElement('section');card.id='winterCountdown';card.className='winter-countdown';card.setAttribute('aria-live','polite');card.hidden=true;const intro=document.getElementById('homeIntro');if(intro)intro.insertAdjacentElement('afterend',card);else home.prepend(card)}
  const date=today(),isGreeting=date==='2027-01-01';
  if(!winterNow()||(date>'2027-01-01')){card.hidden=true;return}
  card.hidden=false;
  if(isGreeting){
   card.classList.add('is-greeting');
   card.innerHTML='<div class="winter-card-spark winter-card-spark-a" aria-hidden="true">✦</div><div class="winter-card-spark winter-card-spark-b" aria-hidden="true">✧</div><div class="winter-card-eyebrow">СВЯТКОВИЙ ДЕНЬ · 1 СІЧНЯ</div><strong class="winter-card-title">З Новим 2027 роком! 🎄</strong><p class="winter-card-copy">Нехай у кожній оселі буде світло, тепло та спокій. Дякуємо, що ви з нами 💙</p>';
   return;
  }
  card.classList.remove('is-greeting');
  const target=new Date('2027-01-01T00:00:00+02:00').getTime(),left=Math.max(0,target-Date.now());
  const days=Math.floor(left/86400000),hours=Math.floor(left%86400000/3600000),minutes=Math.floor(left%3600000/60000),seconds=Math.floor(left%60000/1000);
  const pad=n=>String(n).padStart(2,'0');
  card.innerHTML='<div class="winter-card-eyebrow">ЗИМА У СВІТЛО ЧЕРКАСИ</div><strong class="winter-card-title">До Нового року 🎄</strong><div class="winter-countdown-values"><span><b>'+days+'</b><small>днів</small></span><span><b>'+pad(hours)+'</b><small>годин</small></span><span><b>'+pad(minutes)+'</b><small>хвилин</small></span><span><b>'+pad(seconds)+'</b><small>секунд</small></span></div><p class="winter-card-copy">Нехай у 2027 році світла буде більше 💙</p>';
 }
 function overlay(className,html){const node=document.createElement('div');node.className=className;node.innerHTML=html;document.body.append(node);return node}
 function showGreeting(){
  if(document.querySelector('.winter-greeting-overlay'))return;
  const layer=overlay('winter-greeting-overlay','<div class="winter-story" aria-label="Новорічна історія про світло"><div class="winter-story-scene winter-scene-cabin"><svg viewBox="0 0 390 360" role="img" aria-label="Засніжена хата"><defs><linearGradient id="cabinSky" x2="0" y2="1"><stop stop-color="#142b49"/><stop offset="1" stop-color="#527a9a"/></linearGradient><linearGradient id="cabinSnow" x2="0" y2="1"><stop stop-color="#edf7ff"/><stop offset="1" stop-color="#a9c9df"/></linearGradient></defs><rect width="390" height="360" fill="url(#cabinSky)"/><circle cx="310" cy="55" r="23" fill="#f4edce" opacity=".9"/><path d="M0 255 Q80 220 150 255 T300 246 T390 250 V360 H0Z" fill="url(#cabinSnow)"/><path d="M0 292 Q100 260 190 294 T390 282 V360 H0Z" fill="#d6e8f4"/><g class="story-pines" fill="#173d48"><path d="M35 246l26-65 26 65h-15l20 31H30l20-31z"/><path d="M300 240l25-70 28 70h-16l20 31h-61l19-31z"/></g><g class="story-cabin"><path d="M92 183L190 105l108 78v105H92Z" fill="#765c50"/><path d="M78 184L190 91l123 93-13 14-110-82-99 81Z" fill="#d9e9f2"/><path d="M105 192h171v96H105Z" fill="#8b6d5a"/><path d="M174 226h36v62h-36Z" fill="#493b38"/><path d="M117 210h35v36h-35zM229 210h35v36h-35z" fill="#1a2c3d"/><path class="story-cabin-window" d="M117 210h35v36h-35zM229 210h35v36h-35z" fill="#ffd889"/><path d="M134 210v36m-17-18h35m94-18v36m-17-18h35" stroke="#806044" stroke-width="3"/><path d="M242 118v-32h17v45" fill="#765c50"/><path d="M244 79q-10-12 0-22m9 20q-8-13 4-23" fill="none" stroke="#dceaf1" stroke-width="4" opacity=".45"/></g><g class="story-lamp"><path d="M52 214v-57m-12 0h24l-5 12H45z" stroke="#263d4d" stroke-width="4" fill="#f8d994"/><circle cx="52" cy="174" r="27" fill="#ffd98b" opacity=".0" class="lamp-glow"/></g><g fill="#fff" opacity=".8"><circle cx="58" cy="48" r="2"/><circle cx="115" cy="75" r="1.7"/><circle cx="225" cy="39" r="2"/><circle cx="355" cy="115" r="1.6"/><circle cx="175" cy="24" r="1.4"/></g></svg><div class="winter-scene-caption">Спершу світло з’являється вдома…</div></div><div class="winter-story-scene winter-scene-apartment"><svg viewBox="0 0 390 360" role="img" aria-label="Багатоквартирний будинок, у вікнах якого загоряється світло"><defs><linearGradient id="aptSky" x2="0" y2="1"><stop stop-color="#172d4a"/><stop offset="1" stop-color="#6d8ca6"/></linearGradient></defs><rect width="390" height="360" fill="url(#aptSky)"/><path d="M0 290h390v70H0z" fill="#dcebf5"/><path d="M66 92h258v220H66z" fill="#536b80"/><path d="M54 92h270l-18-18H75z" fill="#d9e8f1"/><path d="M84 108h222v196H84z" fill="#40566c"/><g class="apartment-windows" fill="#172b40"><rect x="101" y="125" width="34" height="34"/><rect x="151" y="125" width="34" height="34"/><rect x="201" y="125" width="34" height="34"/><rect x="251" y="125" width="34" height="34"/><rect x="101" y="177" width="34" height="34"/><rect x="151" y="177" width="34" height="34"/><rect x="201" y="177" width="34" height="34"/><rect x="251" y="177" width="34" height="34"/><rect x="101" y="229" width="34" height="34"/><rect x="151" y="229" width="34" height="34"/><rect x="201" y="229" width="34" height="34"/><rect x="251" y="229" width="34" height="34"/></g><g class="apartment-lit-windows" fill="#ffe2a0"><rect x="101" y="125" width="34" height="34"/><rect x="151" y="125" width="34" height="34"/><rect x="201" y="125" width="34" height="34"/><rect x="251" y="125" width="34" height="34"/><rect x="101" y="177" width="34" height="34"/><rect x="151" y="177" width="34" height="34"/><rect x="201" y="177" width="34" height="34"/><rect x="251" y="177" width="34" height="34"/><rect x="101" y="229" width="34" height="34"/><rect x="151" y="229" width="34" height="34"/><rect x="201" y="229" width="34" height="34"/><rect x="251" y="229" width="34" height="34"/></g><path d="M0 308h390" stroke="#b5cedf" stroke-width="3"/><g fill="#fff" opacity=".7"><circle cx="42" cy="49" r="2"/><circle cx="344" cy="61" r="2"/><circle cx="28" cy="135" r="1.5"/><circle cx="365" cy="170" r="1.5"/></g></svg><div class="winter-scene-caption">Потім у цілому будинку…</div></div><div class="winter-story-scene winter-scene-city"><svg viewBox="0 0 390 360" role="img" aria-label="Зимове місто з приватними будинками, багатоповерхівками, церквою та міською площею"><defs><linearGradient id="citySky" x2="0" y2="1"><stop stop-color="#101f3a"/><stop offset=".7" stop-color="#496d8d"/><stop offset="1" stop-color="#9bb8c9"/></linearGradient><linearGradient id="citySnow" x2="0" y2="1"><stop stop-color="#f5fbff"/><stop offset="1" stop-color="#c8dce9"/></linearGradient></defs><rect width="390" height="360" fill="url(#citySky)"/><circle cx="318" cy="52" r="19" fill="#f5edcf" opacity=".8"/><g fill="#dcecf7" opacity=".7"><circle cx="42" cy="45" r="1.8"/><circle cx="112" cy="74" r="1.4"/><circle cx="221" cy="36" r="1.6"/><circle cx="365" cy="112" r="1.5"/></g><path d="M0 278Q80 260 150 279T300 274T390 280V360H0Z" fill="url(#citySnow)"/><g fill="#344e66"><path d="M8 198h53v91H8z"/><path d="M4 198l30-24 31 24z"/><path d="M17 214h12v16H17zm25 0h12v16H42z"/><path d="M69 151h58v139H69z"/><path d="M64 151l34-25 34 25z"/><path d="M78 166h12v17H78zm27 0h12v17h-12zm-27 31h12v17H78zm27 0h12v17h-12z"/><path d="M135 189h46v101h-46z"/><path d="M129 189l29-23 29 23z"/><path d="M145 207h11v15h-11zm18 0h11v15h-11z"/><path d="M190 127h64v163h-64z"/><path d="M184 127l38-29 38 29z"/><path d="M202 143h13v18h-13zm27 0h13v18h-13zm-27 31h13v18h-13zm27 0h13v18h-13zm-27 31h13v18h-13zm27 0h13v18h-13z"/><path d="M267 174h48v116h-48z"/><path d="M262 174l29-22 29 22z"/><path d="M278 191h11v15h-11zm17 0h11v15h-11z"/><path d="M329 203h54v87h-54z"/><path d="M324 203l32-24 32 24z"/><path d="M340 220h12v15h-12zm20 0h12v15h-12z"/></g><g fill="#ffe2a0" class="city-windows"><path d="M18 214h10v13H18zm25 0h10v13H43zM80 167h10v14H80zm27 0h10v14h-10zm-27 31h10v14H80zm27 0h10v14h-10zm-27 31h10v14H80zm27 0h10v14h-10zM145 208h10v13h-10zm18 0h10v13h-10zm39-62h12v15h-12zm27 0h12v15h-12zm-27 31h12v15h-12zm27 0h12v15h-12zm-27 31h12v15h-12zm27 0h12v15h-12zm55-12h10v14h-10zm17 0h10v14h-10zm-10 30h10v14h-10zm20 0h10v14h-10zm35 8h11v14h-11zm20 0h11v14h-11z"/></g><g fill="#263f55"><path d="M150 120l8-32 8 32z"/><path d="M154 119h8v50h-8z"/><path d="M150 169h16v7h-16z"/><path d="M0 268q38-24 72 0v28H0z"/><path d="M315 265q36-29 75 0v31h-75z"/></g><g fill="#fff" opacity=".9"><path d="M0 289q65-13 130 0t130 0t130 0v8H0z"/></g><path d="M0 310q95-13 190 0t200 0" fill="none" stroke="#fff" stroke-width="4" opacity=".65"/></svg><div class="winter-city-glow"></div><div class="winter-scene-caption">А згодом світиться все місто.</div></div><div class="winter-story-finale"><div class="winter-finale-tree" aria-hidden="true"><span class="fir-star">✦</span><span class="fir-layer fir-a"></span><span class="fir-layer fir-b"></span><span class="fir-layer fir-c"></span><span class="fir-layer fir-d"></span><i></i><i></i><i></i><i></i><i></i><i></i><i></i></div><div class="winter-finale-kicker">СВІТЛО ЧЕРКАСИ · 2027</div><h2>З Новим роком!</h2><p>Нехай у кожній оселі буде світло, у кожному серці — тепло, а в новому році буде більше спокою, радості та добрих новин.</p><strong>Дякуємо, що ви з нами 💙</strong><div class="winter-finale-brand">світло<span>.</span> <small>Черкаси та район</small></div><button type="button" class="winter-greeting-close">Продовжити</button></div><div class="winter-story-snow" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i></div></div>');
  const apartmentWindows=[...layer.querySelectorAll('.apartment-lit-windows rect')].sort(()=>Math.random()-.5);
  apartmentWindows.forEach((node,index)=>node.style.setProperty('--window-delay',(4.25+index*.22+Math.random()*.18)+'s'));
  const close=()=>{layer.classList.add('is-closing');setTimeout(()=>layer.remove(),420)};
  layer.querySelector('.winter-greeting-close').addEventListener('click',close);
  layer.addEventListener('click',e=>{if(e.target===layer)close()});
  const esc=e=>{if(e.key==='Escape'){close();document.removeEventListener('keydown',esc)}};
  document.addEventListener('keydown',esc);
  setTimeout(()=>{if(layer.isConnected)layer.classList.add('is-ready')},40);
 } function openDebugMenu(){
  if(document.querySelector('.winter-debug-overlay'))return;
  const menu=overlay('winter-debug-overlay','<section class="winter-debug-screen" role="dialog" aria-modal="true" aria-labelledby="winterDebugTitle"><header class="screen-header winter-debug-header"><button type="button" class="back-btn winter-debug-close" aria-label="Назад">‹</button><div><h1 id="winterDebugTitle">DEBUG MODE</h1><p>Приховані інструменти</p></div></header><div class="winter-debug-list"><div class="winter-debug-section-title">Інструменти</div><button type="button" class="setting-action winter-debug-action"><b>Новорічна анімація</b><span>›</span></button></div><p class="winter-debug-note">Службовий розділ · Beta</p></section>');
  const close=()=>menu.remove();
  menu.querySelector('.winter-debug-close').addEventListener('click',close);
  menu.addEventListener('click',e=>{if(e.target===menu)close()});
  menu.querySelector('.winter-debug-action').addEventListener('click',()=>{close();showGreeting()});
  menu.querySelector('.winter-debug-close').focus();
  const esc=e=>{if(e.key==='Escape'){close();document.removeEventListener('keydown',esc)}};
  document.addEventListener('keydown',esc);
 }
 function initDebug(){
  if(document.documentElement.dataset.winterDebugBound==='1')return;
  document.documentElement.dataset.winterDebugBound='1';
  let taps=0,lastTap=0,debugOpened=false;
  const reset=()=>{taps=0;lastTap=0};
  // Capture at document level so tab animations, nested SVG/span targets and
  // navigation handlers cannot swallow the secret gesture.
  document.addEventListener('click',event=>{
   const target=event.target instanceof Element?event.target:null;
   if(!target)return;
   const settingsTab=target.closest('.bottom-nav [data-go="settings"]');
   const settingsTitle=target.closest('#settings .screen-header h1');
   const otherTab=target.closest('.bottom-nav [data-go]:not([data-go="settings"])');
   if(otherTab){reset();return}
   if(!settingsTab&&!settingsTitle)return;
   // Once opened, the secret gesture is latched for this page session:
   // taps 11+ must never toggle or close the debug screen.
   if(debugOpened)return;
   const now=Date.now();
   if(lastTap&&now-lastTap>2500)taps=0;
   lastTap=now;
   taps++;
   if(taps>=10){debugOpened=true;reset();openDebugMenu()}
  },true);
 }
 function start(){
  if(winterNow()){document.body.classList.add('winter-mode');initSnow();makeCountdown();setInterval(makeCountdown,1000)}
  initDebug();
 }
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start,{once:true});else start();
 window.SvitloWinter={showGreeting,openDebugMenu};
})();