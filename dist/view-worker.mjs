// Worker only transports font inputs and outline pixels. No ray or game code.
import initFreeType from 'https://cdn.jsdelivr.net/npm/@zkl2333/freetype-wasm@2.14.3/dist/index.mjs';
const ready=initFreeType({locateFile:p=>'https://cdn.jsdelivr.net/npm/@zkl2333/freetype-wasm@2.14.3/dist/'+p}).then(ft=>({ft,m:ft.module,ptr:ft.module._malloc(128)}));
const fonts=new Map();
self.onmessage=async e=>{
 const {id,font,bytes,axis,height,tile,first,last}=e.data;
 try{
  const {ft,m,ptr}=await ready;
  if(bytes){const face=ft.newFace(new Uint8Array(bytes));face.setPixelSize(16);fonts.set(font,face);}
  if(!axis){self.postMessage({id,ready:true});return;}
  const view=fonts.get(font);if(!view)throw Error('Font not loaded');
  axis.forEach((x,i)=>m.setValue(ptr+4*i,Math.round(x*65536),'i32'));
  if(m.ccall('FT_Set_Var_Design_Coordinates','number',['number','number','number'],[view.ptr,axis.length,ptr]))throw Error('Font rejected axes');
  const out=new Uint8Array((last-first)*tile*height);
  for(let strip=first;strip<last;strip++){
   view.loadGlyph({char:0xe310+strip,flags:32768|128,render:false});
   const slot=m.getValue(view.ptr+ft.offsets.FT_FaceRec.glyph,'i32'),ol=slot+108,n=m.getValue(ol+2,'i16'),p=m.getValue(ol+4,'i32');
   if(n!==tile*height)throw Error('Unexpected point count '+n);
   for(let i=0;i<n;i++){const v=m.getValue(p+i*8+4,'i32');if(v<0||v>255)throw Error('Palette index '+v);out[(strip-first)*n+i]=v;}
  }
  self.postMessage({id,first,last,pixels:out},[out.buffer]);
 }catch(err){self.postMessage({id,error:String(err)});}
};
