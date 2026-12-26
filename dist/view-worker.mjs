// Worker only transports font inputs and outline pixels. No ray or game code.
import initFreeType from './vendor/freetype/index.mjs';
import {nativeStrip} from './strip-reader.mjs?v=19';
let ready=null;
const fonts=new Map();
self.onmessage=async e=>{
 const {id,font,bytes,axis,height,tile,first,last,wasmBytes,bases,indices}=e.data;
 try{
  if(!ready)ready=initFreeType({wasmBinary:wasmBytes}).then(ft=>({ft,m:ft.module,ptr:ft.module._malloc(1024)}));
  const {ft,m,ptr}=await ready;
  if(bytes){const face=ft.newFace(new Uint8Array(bytes));face.setPixelSize(16);fonts.set(font,face);}
  if(!axis){self.postMessage({id,ready:true});return;}
  const view=fonts.get(font);if(!view)throw Error('Font not loaded');
  axis.forEach((x,i)=>m.setValue(ptr+4*i,Math.round(x*65536),'i32'));
  if(m.ccall('FT_Set_Var_Design_Coordinates','number',['number','number','number'],[view.ptr,axis.length,ptr]))throw Error('Font rejected axes');
  const strips=indices||Array.from({length:last-first},(_,i)=>first+i);const out=new Uint8Array(strips.length*tile*height);let fallback=0;
  function load(ch,n){
   view.loadGlyph({char:ch,flags:32768|128,render:false});
   const slot=m.getValue(view.ptr+ft.offsets.FT_FaceRec.glyph,'i32'),ol=slot+108,actual=m.getValue(ol+2,'i16'),p=m.getValue(ol+4,'i32');
   if(actual!==n)throw Error('Unexpected point count '+actual);
   const bytes=new Uint8Array(n);
   for(let i=0;i<n;i++){const v=m.getValue(p+i*8+4,'i32');if(v<0||v>255)throw Error('Palette index '+v);bytes[i]=v;}return bytes;
  }
  for(let j=0;j<strips.length;j++){
   const result=nativeStrip(load,strips[j],tile,height,bases);out.set(result.pixels,j*tile*height);fallback+=result.fallback;
  }
  self.postMessage({id,first,last,indices:strips,fallback,pixels:out},[out.buffer]);
 }catch(err){self.postMessage({id,error:String(err)});}
};
