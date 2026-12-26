// Only input, state transport, clock, and palette bitmap transport.
// The fonts perform every game-state update and pixel computation.
import initFreeType from './vendor/freetype/index.mjs';
const status=document.querySelector('#status'),canvas=document.querySelector('#view'),ctx=canvas.getContext('2d');
let W=128,H=96;const TILE=8;
const getBytes=async path=>{const r=await fetch(path);if(!r.ok)throw Error('Cannot load '+path);return new Uint8Array(await r.arrayBuffer());};
const wasmBytes=await getBytes('vendor/freetype/freetype.wasm');const ft=await initFreeType({wasmBinary:wasmBytes}),m=ft.module;
const [stateBytes,viewBytes,palette,schema]=await Promise.all([getBytes('doom-state.ttf?v=12'),getBytes('doom-view.ttf?v=12'),fetch('palette.json').then(r=>r.json()),fetch('state-schema.json?v=12').then(r=>r.json())]);
const sim=ft.newFace(stateBytes);let view=ft.newFace(viewBytes);sim.setPixelSize(128);view.setPixelSize(16);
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
const fresh=()=>schema.initial.slice();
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
const dead=v=>v>.27?1:v<-.27?-1:0;
function input(){
 const k=(...v)=>v.some(x=>keys.has(x))?1:0;
 return [Math.max(-1,Math.min(1,k('KeyW','ArrowUp')-k('KeyS','ArrowDown')-dead(sticks.left[1]))),
 Math.max(-1,Math.min(1,k('KeyD')-k('KeyA')+dead(sticks.left[0]))),
 Math.max(-1,Math.min(1,k('ArrowRight')-k('ArrowLeft','KeyQ')+dead(sticks.right[0])))];
}
function nativeTick(cmd){const begin=performance.now();const use=Number(usePending||usePointers.size>0||keys.has('KeyE'));usePending=false;const fire=Number(firePending||firePointers.size>0||keys.has('Space'));firePending=false;axes(sim,[...state.slice(0,3),...cmd,use,fire,...state.slice(4)]);const p=Array.from(outline(sim,0xe300,schema.outline_points)).slice(0,schema.state_fields.length);dirty=dirty||p.some((v,i)=>v!==state[i]&&!['tick','cooldown','lastUse'].includes(schema.state_fields[i]));state=p;blocked=p[3];tickMs=performance.now()-begin;}
// Run independent native-font glyphs concurrently, never game logic.
let pool=[],parallel=true,pending=false,generation=0,fastBytes=null,requestId=0,workerNote=" starting",workerStarting=false;
function workerSlot(){
 const worker=new Worker(new URL('./view-worker.mjs?v=12',import.meta.url),{type:'module'});
 const queue=new Map(),loaded=new Set();
 worker.onmessage=e=>{const p=queue.get(e.data.id);if(!p)return;queue.delete(e.data.id);clearTimeout(p.timer);e.data.error?p.reject(Error(e.data.error)):p.resolve(e.data);};
 worker.onerror=e=>{for(const p of queue.values()){clearTimeout(p.timer);p.reject(Error(e.message||'Worker failed'));}queue.clear();};
 return {worker,loaded,run(payload){return new Promise((resolve,reject)=>{const id=++requestId,timer=setTimeout(()=>{queue.delete(id);reject(Error('Renderer worker timed out'));},30000);queue.set(id,{resolve,reject,timer});worker.postMessage({id,...payload});});}};
}
async function initializeWorkers(){
 if(workerStarting||pool.length)return;
 if(typeof Worker==='undefined'){workerNote=' unsupported';return;}
 workerStarting=true;const n=Math.min(4,Math.max(2,navigator.hardwareConcurrency||2));
 const slots=[];
 try{
  for(let i=0;i<n;i++)slots.push(workerSlot());
  await Promise.all(slots.map(async s=>{await s.run({font:'high',bytes:viewBytes,wasmBytes});s.loaded.add('high');}));
  pool=slots;workerNote="";dirty=true;
 }catch(e){slots.forEach(s=>s.worker.terminate());workerNote=' unavailable: '+e.message;parallel=false;document.querySelector('#parallel').textContent='Render: single';dirty=true;console.warn('Parallel rendering unavailable',e);}finally{workerStarting=false;}
}
function serialRender(face,axis,w,h){
 axes(face,axis);return Array.from({length:w/TILE},(_,strip)=>({first:strip,last:strip+1,pixels:outline(face,0xe310+strip,TILE*h)}));
}
async function parallelRender(axis,w,h){
 const font=w===128?'high':'fast',bytes=w===128?viewBytes:fastBytes,cols=w/TILE,n=Math.min(pool.length,cols);
 return await Promise.all(pool.slice(0,n).map(async(s,i)=>{
  const first=Math.floor(i*cols/n),last=Math.floor((i+1)*cols/n),payload={font,axis,height:h,tile:TILE,first,last};
  if(!s.loaded.has(font))payload.bytes=bytes;
  const result=await s.run(payload);s.loaded.add(font);return result;
 }));
}
function nativeFrame(){
 if(pending)return;pending=true;dirty=false;
 const begin=performance.now(),snapshot=state.slice(),axis=[...snapshot.slice(0,3),...snapshot.slice(7,7+schema.doors),...snapshot.slice(7+schema.doors+8,7+schema.doors+8+schema.pickup_blocks),snapshot[schema.state_fields.indexOf('flash')],...snapshot.slice(schema.state_fields.indexOf('enemy0'))],w=W,h=H,rev=generation,workers=parallel?pool.length:0,face=view;
 (async()=>{
  try{
   const chunks=workers?await parallelRender(axis,w,h):serialRender(face,axis,w,h);
   if(rev!==generation){dirty=true;return;}
   const bitmap=ctx.createImageData(w,h);
   for(const chunk of chunks)for(let strip=chunk.first;strip<chunk.last;strip++)for(let y=0;y<h;y++)for(let x=0;x<TILE;x++){
    const v=chunk.pixels[(strip-chunk.first)*h*TILE+y*TILE+x],rgb=palette[v];if(!rgb)throw Error('Unexpected native palette index '+v);
    const i=((h-1-y)*w+strip*TILE+x)*4;bitmap.data[i]=rgb[0];bitmap.data[i+1]=rgb[1];bitmap.data[i+2]=rgb[2];bitmap.data[i+3]=255;
   }
   ctx.putImageData(bitmap,0,0);frameMs=performance.now()-begin;
   const i=7+schema.doors;document.querySelector('#hud').textContent='HEALTH '+snapshot[i]+'%  •  ARMOR '+snapshot[i+1]+'%  •  AMMO '+snapshot[i+2]+'  •  KEYS '+snapshot[4];
   status.textContent='Native FreeType '+ft.version().join('.')+' • state '+snapshot.slice(0,3).join(', ')+' • '+frameMs.toFixed(1)+'ms view / '+tickMs.toFixed(1)+'ms tick'+(snapshot[3]?' • wall blocked':'')+(snapshot[6]?' • EXIT REACHED':'')+(snapshot[7+schema.doors]<=0?' • GAME OVER':'')+' • '+w+'×'+h+' • '+(workers?workers+' workers':'single'+workerNote);
  }catch(err){
   if(workers){parallel=false;pool.forEach(s=>s.worker.terminate());pool=[];document.querySelector('#parallel').textContent='Render: single';dirty=true;}
   else status.textContent='Native renderer rejected a glyph: '+err;
   console.error(err);
  }finally{pending=false;}
 })();
}
document.querySelector('#parallel').addEventListener('click',e=>{parallel=!parallel;if(parallel&&!pool.length){initializeWorkers();}generation++;dirty=true;e.target.textContent=parallel?'Render: parallel':'Render: single';});
initializeWorkers();
document.querySelector('#reset').addEventListener('click',()=>{state=fresh();generation++;dirty=true;});
document.querySelector('#landscape').addEventListener('click',async()=>{
 try{
  if(!document.fullscreenElement && document.documentElement.requestFullscreen)await document.documentElement.requestFullscreen({navigationUI:'hide'});
 }catch{}
 try{if(screen.orientation?.lock)await screen.orientation.lock('landscape');}
 catch{document.querySelector('#rotate-hint').textContent='Rotate sideways manually; your browser does not permit forced landscape.';}
});
let fastView=null,highView=view,qualityBusy=false;
document.querySelector('#quality').addEventListener('click',async e=>{
 if(qualityBusy)return;qualityBusy=true;
 try{if(W===128){if(!fastView){fastBytes=await getBytes('doom-view-fast.ttf?v=12');fastView=ft.newFace(fastBytes);fastView.setPixelSize(16);}view=fastView;W=96;H=72;e.target.textContent='Quality: fast';}
 else{view=highView;W=128;H=96;e.target.textContent='Quality: high';}canvas.width=W;canvas.height=H;generation++;dirty=true;}catch(err){status.textContent=String(err);}finally{qualityBusy=false;}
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
