// Only input, state transport, clock, and palette bitmap transport.
// The fonts perform every game-state update and pixel computation.
import initFreeType from './vendor/freetype/index.mjs';
import {nativeStrip} from './strip-reader.mjs?v=19';
const status=document.querySelector('#status'),canvas=document.querySelector('#view'),ctx=canvas.getContext('2d');
let W=128,H=96;const TILE=8;
const getBytes=async path=>{const r=await fetch(path);if(!r.ok)throw Error('Cannot load '+path);return new Uint8Array(await r.arrayBuffer());};
const wasmBytes=await getBytes('vendor/freetype/freetype.wasm');const ft=await initFreeType({wasmBinary:wasmBytes}),m=ft.module;
const [stateBytes,viewBytes,palette,schema,viewSchema]=await Promise.all([getBytes('doom-state.ttf?v=19'),getBytes('doom-view.ttf?v=19'),fetch('palette.json').then(r=>r.json()),fetch('state-schema.json?v=19').then(r=>r.json()),fetch('view-schema.json?v=19').then(r=>r.json())]);
const paletteBytes=new Uint8Array(1024);for(let i=0;i<256;i++){paletteBytes.set(palette[i],4*i);paletteBytes[4*i+3]=255;}const rgba=new Uint32Array(paletteBytes.buffer);
const sim=ft.newFace(stateBytes);let view=ft.newFace(viewBytes);sim.setPixelSize(128);view.setPixelSize(16);
const presets=viewSchema.presets;let qualityIndex=presets.findIndex(p=>p.key===viewSchema.default);const qualityCache=new Map([['high',{face:view,bytes:viewBytes}]]);
const ptr=m._malloc((schema.state_fields.length+4)*4);
function axes(font,values){
 for(let i=0;i<values.length;i++)m.setValue(ptr+4*i,Math.round(values[i]*65536),'i32');
 if(m.ccall('FT_Set_Var_Design_Coordinates','number',['number','number','number'],[font.ptr,values.length,ptr]))throw Error('Native axis rejection');
}
function outline(font,ch,n){
 font.loadGlyph({char:ch,flags:32768|128,render:false});
 const slot=m.getValue(font.ptr+ft.offsets.FT_FaceRec.glyph,'i32'),ol=slot+108,count=m.getValue(ol+2,'i16'),p=m.getValue(ol+4,'i32');
 if(count!==n)throw Error('Unexpected outline point count '+count);
 return Int32Array.from({length:n},(_,i)=>m.getValue(p+i*8+4,'i32'));
}
let assistMode=0;
const fresh=()=>{const p=schema.initial.slice();p[schema.state_fields.indexOf("assist")]=assistMode;return p;};
let audioContext=null,soundEnabled=true,soundSamples={},soundBuffers={};
const audioReady=(async()=>{try{
 const [bytes,meta]=await Promise.all([getBytes('doom-audio.ttf?v=19'),fetch('audio-schema.json?v=19').then(r=>r.json())]);
 const a=ft.newFace(bytes);a.setPixelSize(16);
 for(const [name,e] of Object.entries(meta.effects)){const samples=new Float32Array(e.samples);let offset=0;for(const block of e.blocks){const values=outline(a,block.char,block.points);for(let i=0;i<block.samples;i++)samples[offset++]=values[i]/meta.scale;}if(offset!==e.samples)throw Error('Audio sample count');soundSamples[name]={samples,rate:e.sample_rate||meta.sample_rate};}
 }catch(e){console.warn('Native effects not loaded',e)}})();
function enableAudio(){if(!soundEnabled)return;try{audioContext??=new (window.AudioContext||window.webkitAudioContext)();if(audioContext.state==='suspended')audioContext.resume().catch(()=>{});}catch{}}
window.addEventListener('pointerdown',enableAudio,{passive:true});window.addEventListener('keydown',enableAudio);
document.querySelector('#assist').addEventListener('click',e=>{assistMode=1-assistMode;state[idx('assist')]=assistMode;e.target.textContent=assistMode?'Assist: on':'Assist: off';dirty=true;});
document.querySelector('#sound').addEventListener('click',e=>{soundEnabled=!soundEnabled;e.target.textContent=soundEnabled?'Sound: on':'Sound: off';if(soundEnabled)enableAudio();});
function playEffect(name,level=.38){if(!soundEnabled||!audioContext||!soundSamples[name]||audioContext.state!=='running')return;
 const a=soundSamples[name];if(!soundBuffers[name]){const buffer=audioContext.createBuffer(1,a.samples.length,a.rate);buffer.copyToChannel(a.samples,0);soundBuffers[name]=buffer;}
 const source=audioContext.createBufferSource(),gain=audioContext.createGain();source.buffer=soundBuffers[name];gain.gain.value=level;source.connect(gain).connect(audioContext.destination);source.start();
}
const idx=name=>schema.state_fields.indexOf(name);
let lastHud='';
function updateHUD(p){
 const h=p[idx('health')],txt='HEALTH '+h+'%  •  ARMOR '+p[idx('armor')]+'%  •  AMMO '+p[idx('bullets')]+'  •  KEYS '+p[4];
 if(lastHud!==txt){document.querySelector('#hud').textContent=txt;lastHud=txt;}
 const overlay=document.querySelector('#end-overlay');overlay.hidden=!(h<=0||p[6]);
 if(!overlay.hidden)document.querySelector('#end-title').textContent=p[6]?'LEVEL COMPLETE':'YOU DIED';
}

let state=fresh(),keys=new Set(),sticks={left:[0,0],right:[0,0]},last='',dirty=true,blocked=0,frameMs=0,tickMs=0;
for(const ev of ['keydown','keyup'])window.addEventListener(ev,e=>{const k=e.code;if(['KeyW','KeyA','KeyS','KeyD','ArrowUp','ArrowDown','ArrowLeft','ArrowRight','KeyQ','KeyE','Space'].includes(k)){e.preventDefault();if(ev==='keydown'){keys.add(k);if(k==='KeyE'&&!e.repeat)usePending=true;if(k==='Space'&&!e.repeat)firePending=true;}else keys.delete(k);}});
let usePending=false,usePointers=new Set(),firePending=false,firePointers=new Set();
for(const el of document.querySelectorAll('[data-action=fire]')){el.disabled=false;el.addEventListener('pointerdown',e=>{el.setPointerCapture(e.pointerId);firePointers.add(e.pointerId);firePending=true;e.preventDefault()});for(const ev of ['pointerup','pointercancel','lostpointercapture'])el.addEventListener(ev,e=>firePointers.delete(e.pointerId));}
for(const el of document.querySelectorAll('[data-action=use]')){el.disabled=false;el.addEventListener('pointerdown',e=>{el.setPointerCapture(e.pointerId);usePointers.add(e.pointerId);usePending=true;e.preventDefault()});for(const ev of ['pointerup','pointercancel','lostpointercapture'])el.addEventListener(ev,e=>usePointers.delete(e.pointerId));}
window.addEventListener('blur',()=>{keys.clear();usePointers.clear();firePointers.clear();usePending=false;firePending=false;sticks.left=[0,0];sticks.right=[0,0];});
function stick(id,name){
 const el=document.querySelector(id),thumb=el.querySelector('.thumb');let active=null;
 function move(e){const r=el.getBoundingClientRect(),dx=(e.clientX-r.left-r.width/2)/(r.width*.40),dy=(e.clientY-r.top-r.height/2)/(r.height*.40),l=Math.max(1,Math.hypot(dx,dy));const x=dx/l,y=dy/l;
  sticks[name]=[x,y];thumb.style.transform='translate(calc(-50% + '+(x*r.width*.33)+'px),calc(-50% + '+(y*r.height*.33)+'px)';}
 el.addEventListener('pointerdown',e=>{if(active!==null)return;active=e.pointerId;el.setPointerCapture(active);move(e);e.preventDefault();});
 el.addEventListener('pointermove',e=>{if(e.pointerId===active)move(e)});
 function up(e){if(e.pointerId!==active)return;active=null;sticks[name]=[0,0];thumb.style.transform='translate(-50%,-50%)';}
 for(const type of ['pointerup','pointercancel','lostpointercapture'])el.addEventListener(type,up);
}
stick('#left-stick','left');stick('#right-stick','right');
const dead=v=>Math.abs(v)<.13?0:Math.sign(v)*Math.max(2,Math.round(16*Math.pow((Math.abs(v)-.13)/.87,1.5)));
function input(){
 const k=(...v)=>v.some(x=>keys.has(x))?16:0;
 return [Math.max(-16,Math.min(16,k('KeyW','ArrowUp')-k('KeyS','ArrowDown')-dead(sticks.left[1]))),
 Math.max(-16,Math.min(16,k('KeyD')-k('KeyA')+dead(sticks.left[0]))),
 Math.max(-16,Math.min(16,k('ArrowRight')-k('ArrowLeft','KeyQ')+dead(sticks.right[0])))];
}
function nativeTick(cmd){const begin=performance.now();const use=Number(usePending||usePointers.size>0||keys.has('KeyE'));usePending=false;const fire=Number(firePending||firePointers.size>0||keys.has('Space'));firePending=false;axes(sim,[...state.slice(0,3),...cmd,use,fire,...state.slice(4)]);const p=Array.from(outline(sim,0xe300,schema.outline_points)).slice(0,schema.state_fields.length);dirty=dirty||p.some((v,i)=>v!==state[i]&&!['tick','cooldown','lastUse'].includes(schema.state_fields[i]));if(p[idx('shot')]!==state[idx('shot')])playEffect('shot');if(p[idx('hurt')]>state[idx('hurt')])playEffect('hurt');if(p[idx('enemy_sound')]!==state[idx('enemy_sound')])playEffect(['shot','fireball','bite','shotgun'][p[idx('enemy_kind')]]||'shot',.23);state=p;updateHUD(p);blocked=p[3];tickMs=performance.now()-begin;}
// Run independent native-font glyphs concurrently, never game logic.
const maxWorkers=Math.min(8,Math.max(2,navigator.hardwareConcurrency||2)),defaultWorkers=Math.min(6,maxWorkers);
const workerModes=[...new Set([defaultWorkers,maxWorkers,Math.min(4,maxWorkers),1])];let workerMode=0,requestedWorkers=defaultWorkers;
let pool=[],parallel=true,pending=false,generation=0,requestId=0,workerNote=" starting",workerStarting=false;
function workerSlot(){
 const worker=new Worker(new URL('./view-worker.mjs?v=19',import.meta.url),{type:'module'});
 const queue=new Map(),loaded=new Set();
 worker.onmessage=e=>{const p=queue.get(e.data.id);if(!p)return;queue.delete(e.data.id);clearTimeout(p.timer);e.data.error?p.reject(Error(e.data.error)):p.resolve(e.data);};
 worker.onerror=e=>{for(const p of queue.values()){clearTimeout(p.timer);p.reject(Error(e.message||'Worker failed'));}queue.clear();};
 return {worker,loaded,run(payload){return new Promise((resolve,reject)=>{const id=++requestId,timer=setTimeout(()=>{queue.delete(id);reject(Error('Renderer worker timed out'));},30000);queue.set(id,{resolve,reject,timer});worker.postMessage({id,...payload});});}};
}
async function initializeWorkers(){
 if(workerStarting||pool.length>=requestedWorkers||requestedWorkers<2)return;
 if(typeof Worker==='undefined'){workerNote=' unsupported';return;}
 workerStarting=true;const n=requestedWorkers;
 const slots=[];
 try{
  for(let i=pool.length;i<n;i++)slots.push(workerSlot());
  await Promise.all(slots.map(async s=>{await s.run({font:'high',bytes:viewBytes,wasmBytes});s.loaded.add('high');}));
  pool.push(...slots);workerNote="";dirty=true;
 }catch(e){slots.forEach(s=>s.worker.terminate());workerNote=' unavailable: '+e.message;parallel=false;document.querySelector('#parallel').textContent='Render: single';dirty=true;console.warn('Parallel rendering unavailable',e);}finally{workerStarting=false;}
}
function serialRender(face,axis,w,h,bases){
 axes(face,axis);return Array.from({length:w/TILE},(_,strip)=>({first:strip,last:strip+1,...nativeStrip((ch,n)=>outline(face,ch,n),strip,TILE,h,bases)}));
}
async function parallelRender(axis,w,h,preset,workerCount){
 const font=preset.key,bytes=qualityCache.get(font).bytes,cols=w/TILE,n=Math.min(workerCount,pool.length,cols);
 async function batch(s,indices){
  const payload={font,axis,height:h,tile:TILE,indices,bases:preset.bases};
  if(!s.loaded.has(font))payload.bytes=bytes;
  const result=await s.run(payload);s.loaded.add(font);return result;
 }
 // Original resolution only: distribute small, far-apart strip batches
 // dynamically. A fast core immediately claims the next batch instead
 // of waiting on the slowest worker's fixed share. Exact same glyphs.
 if(cols===40 && n>=4 && pool.slice(0,n).every(s=>s.loaded.has(font))){
  const order=Array.from({length:cols},(_,i)=>(i*13)%cols),chunks=[];let next=0;
  await Promise.all(pool.slice(0,n).map(async s=>{
   while(next<cols){const indices=order.slice(next,next+2);next+=2;chunks.push(await batch(s,indices));}
  }));
  return chunks;
 }
 return await Promise.all(pool.slice(0,n).map((s,i)=>batch(s,Array.from({length:Math.ceil((cols-i)/n)},(_,j)=>i+j*n))));
}
function nativeFrame(){
 if(pending)return;pending=true;dirty=false;
 const begin=performance.now(),snapshot=state.slice(),axis=[...snapshot.slice(0,3),...snapshot.slice(7,7+schema.doors),...snapshot.slice(7+schema.doors+8,7+schema.doors+8+schema.pickup_blocks),snapshot[idx('flash')],snapshot[idx('hurt')],...snapshot.slice(idx('enemy0'),idx('enemy_sound'))],w=W,h=H,rev=generation,workers=parallel?Math.min(requestedWorkers,pool.length):0,face=view,preset=presets[qualityIndex];
 (async()=>{
  try{
   const chunks=workers?await parallelRender(axis,w,h,preset,workers):serialRender(face,axis,w,h,preset.bases);
   if(rev!==generation){dirty=true;return;}
   const bitmap=ctx.createImageData(w,h);const packed=new Uint32Array(bitmap.data.buffer);
   for(const chunk of chunks){
    const strips=chunk.indices||Array.from({length:chunk.last-chunk.first},(_,i)=>chunk.first+i);
    for(let j=0;j<strips.length;j++)for(let y=0;y<h;y++)for(let x=0;x<TILE;x++){
     const v=chunk.pixels[j*h*TILE+y*TILE+x];
     packed[(h-1-y)*w+strips[j]*TILE+x]=rgba[v];
    }
   }
   ctx.putImageData(bitmap,0,0);frameMs=performance.now()-begin;
   updateHUD(state);
   status.textContent='Native FreeType '+ft.version().join('.')+' • state '+snapshot.slice(0,3).join(', ')+' • '+frameMs.toFixed(1)+'ms view / '+tickMs.toFixed(1)+'ms tick'+(snapshot[3]?' • wall blocked':'')+(snapshot[6]?' • EXIT REACHED':'')+(snapshot[7+schema.doors]<=0?' • GAME OVER':'')+' • '+w+'×'+h+' • '+(workers?workers+' workers':'single'+workerNote)+(chunks.some(c=>c.fallback)?' • narrow glyph recovery':'');
  }catch(err){
   if(workers){parallel=false;pool.forEach(s=>s.worker.terminate());pool=[];document.querySelector('#parallel').textContent='Render: single';dirty=true;}
   else status.textContent='Native renderer rejected a glyph: '+err;
   console.error(err);
  }finally{pending=false;}
 })();
}
const renderButton=document.querySelector('#parallel');
renderButton.textContent='Render: '+requestedWorkers;
renderButton.addEventListener('click',e=>{workerMode=(workerMode+1)%workerModes.length;requestedWorkers=workerModes[workerMode];parallel=requestedWorkers>1;if(parallel)initializeWorkers();generation++;dirty=true;e.target.textContent=parallel?'Render: '+requestedWorkers:'Render: single';});
initializeWorkers();
updateHUD(state);
function restart(){state=fresh();generation++;dirty=true;updateHUD(state);keys.clear();firePending=false;usePending=false;}
document.querySelector('#reset').addEventListener('click',restart);document.querySelector('#restart-end').addEventListener('click',restart);
document.querySelector('#landscape').addEventListener('click',async()=>{
 try{
  if(!document.fullscreenElement && document.documentElement.requestFullscreen)await document.documentElement.requestFullscreen({navigationUI:'hide'});
 }catch{}
 try{if(screen.orientation?.lock)await screen.orientation.lock('landscape');}
 catch{document.querySelector('#rotate-hint').textContent='Rotate sideways manually; your browser does not permit forced landscape.';}
});
let qualityBusy=false;
const labels={fast:'Fast',high:'High',hd:'HD',original:'Original'};
document.querySelector('#quality').addEventListener('click',async e=>{
 if(qualityBusy)return;qualityBusy=true;
 const next=(qualityIndex+1)%presets.length,p=presets[next];
 try{
  if(!qualityCache.has(p.key)){e.target.textContent='Loading '+p.width+'×'+p.height+'…';const bytes=await getBytes(p.path+'?v=19'),face=ft.newFace(bytes);face.setPixelSize(16);qualityCache.set(p.key,{face,bytes});}
  qualityIndex=next;view=qualityCache.get(p.key).face;W=p.width;H=p.height;canvas.width=W;canvas.height=H;generation++;dirty=true;
  e.target.textContent=labels[p.key]+': '+W+'×'+H;document.querySelector('#view-download').href=p.path+'?v=19';document.querySelector('#view-download').textContent='VIEW FONT '+W+'×'+H;
 }catch(err){status.textContent=String(err);e.target.textContent=labels[presets[qualityIndex].key]+': '+W+'×'+H;}finally{qualityBusy=false;}
});
let lastTick=performance.now();
function loop(now){
 try {
  if(now-lastTick>=50){const cmd=input();let steps=0;while(now-lastTick>=50&&steps++<4){nativeTick(cmd);lastTick+=50;}if(now-lastTick>=200)lastTick=now;}
  if(dirty)nativeFrame();
 }catch(e){status.textContent='Native runtime rejected a glyph: '+e;console.error(e);}
 requestAnimationFrame(loop);
}
nativeFrame();requestAnimationFrame(loop);
