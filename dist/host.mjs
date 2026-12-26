// Only input, state transport, clock, and palette bitmap transport.
// The fonts perform every game-state update and pixel computation.
import initFreeType from 'https://cdn.jsdelivr.net/npm/@zkl2333/freetype-wasm@2.14.3/dist/index.mjs';
const status=document.querySelector('#status'),canvas=document.querySelector('#view'),ctx=canvas.getContext('2d');
const W=96,H=72,TILE=16;
const ft=await initFreeType(),m=ft.module;
const getBytes=async path=>{const r=await fetch(path);if(!r.ok)throw Error('Cannot load '+path);return new Uint8Array(await r.arrayBuffer());};
const [stateBytes,viewBytes,palette]=await Promise.all([getBytes('doom-state.ttf'),getBytes('doom-view.ttf?v=5'),fetch('palette.json').then(r=>r.json())]);
const sim=ft.newFace(stateBytes),view=ft.newFace(viewBytes);sim.setPixelSize(128);view.setPixelSize(16);
const ptr=m._malloc(6*4);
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
let state=[-416,256,0],keys=new Set(),sticks={left:[0,0],right:[0,0]},last='',dirty=true,blocked=0,frameMs=0,tickMs=0;
for(const ev of ['keydown','keyup'])window.addEventListener(ev,e=>{const k=e.code;if(['KeyW','KeyA','KeyS','KeyD','ArrowUp','ArrowDown','ArrowLeft','ArrowRight','KeyQ','KeyE'].includes(k)){e.preventDefault();if(ev==='keydown')keys.add(k);else keys.delete(k);}});
window.addEventListener('blur',()=>{keys.clear();sticks.left=[0,0];sticks.right=[0,0];});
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
 Math.max(-1,Math.min(1,k('ArrowRight','KeyE')-k('ArrowLeft','KeyQ')+dead(sticks.right[0])))];
}
function nativeTick(cmd){const begin=performance.now();axes(sim,[...state,...cmd]);const p=outline(sim,0xe300,4);state=[p[0],p[1],p[2]];blocked=p[3];tickMs=performance.now()-begin;dirty=true;}
function nativeFrame(){const begin=performance.now();axes(view,state);const bitmap=ctx.createImageData(W,H);
 for(let strip=0;strip<W/TILE;strip++){
  const values=outline(view,0xe310+strip,TILE*H);
  for(let y=0;y<H;y++)for(let x=0;x<TILE;x++){
   const v=values[y*TILE+x],rgb=palette[v];if(!rgb)throw Error('Unexpected native palette index '+v);
   const i=((H-1-y)*W+strip*TILE+x)*4;bitmap.data[i]=rgb[0];bitmap.data[i+1]=rgb[1];bitmap.data[i+2]=rgb[2];bitmap.data[i+3]=255;
  }
 }
 ctx.putImageData(bitmap,0,0);frameMs=performance.now()-begin;dirty=false;
 status.textContent='Native FreeType '+ft.version().join('.')+' • state '+state.join(', ')+' • '+frameMs.toFixed(1)+'ms view / '+tickMs.toFixed(1)+'ms tick'+(blocked?' • wall blocked':'');
}
document.querySelector('#reset').addEventListener('click',()=>{state=[-416,256,0];dirty=true;});
document.querySelector('#landscape').addEventListener('click',async()=>{
 try{
  if(!document.fullscreenElement && document.documentElement.requestFullscreen)await document.documentElement.requestFullscreen({navigationUI:'hide'});
 }catch{}
 try{if(screen.orientation?.lock)await screen.orientation.lock('landscape');}
 catch{document.querySelector('#rotate-hint').textContent='Rotate sideways manually; your browser does not permit forced landscape.';}
});
let lastTick=performance.now();
function loop(now){
 try {
  if(now-lastTick>=50){const cmd=input();let steps=0;while(now-lastTick>=50&&steps++<4){if(cmd.some(Boolean))nativeTick(cmd);lastTick+=50;}if(now-lastTick>=200)lastTick=now;}
  if(dirty)nativeFrame();
 }catch(e){status.textContent='Native runtime rejected a glyph: '+e;console.error(e);}
 requestAnimationFrame(loop);
}
nativeFrame();requestAnimationFrame(loop);
