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
  const draw=t=>{if(document.hidden){snowFrame=requestAnimationFrame(draw);return}const dt=Math.min(2,(t-last||16)/16);last=t;ctx.clearRect(0,0,width,height);for(const f of flakes){f.y+=f.v*dt;f.x+=f.drift*dt+Math.sin(t/1500+f.phase)*.12;if(f.y>height+5){f.y=-5;f.x=Math.random()*width}if(f.x<-5)f.x=width+5;if(f.x>width+5)f.x=-5;ctx.beginPath();ctx.arc(f.x,f.y,f.r,0,Math.PI*2);ctx.fillStyle='rgba(255,255,255,'+f.a+')';ctx.fill()}snowFrame=requestAnimationFrame(draw)};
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
  const layer=overlay('winter-greeting-overlay','<div class="winter-greeting-sky" aria-hidden="true"><i></i><i></i><i></i></div><div class="winter-greeting-content"><div class="winter-greeting-kicker">СВІТЛО ЧЕРКАСИ · 2027</div><div class="winter-tree-art" aria-hidden="true"><span class="winter-tree-star">✦</span><span class="winter-tree-layer layer-one"></span><span class="winter-tree-layer layer-two"></span><span class="winter-tree-layer layer-three"></span><span class="winter-tree-trunk"></span><i class="tree-light light-one"></i><i class="tree-light light-two"></i><i class="tree-light light-three"></i><i class="tree-light light-four"></i><i class="tree-light light-five"></i></div><h2>З Новим 2027 роком!</h2><p>Нехай у кожній оселі буде світло!</p><div class="winter-greeting-brand">світло<span>.</span> <small>Черкаси та район</small></div><button type="button" class="winter-greeting-close">Продовжити</button></div>');
  const close=()=>{layer.classList.add('is-closing');setTimeout(()=>layer.remove(),420)};
  layer.querySelector('.winter-greeting-close').addEventListener('click',close);
  layer.addEventListener('click',e=>{if(e.target===layer)close()});
  const esc=e=>{if(e.key==='Escape'){close();document.removeEventListener('keydown',esc)}};
  document.addEventListener('keydown',esc);
  setTimeout(()=>{if(layer.isConnected)layer.classList.add('is-ready')},40);
 }
 function openDebugMenu(){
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