// Exact native pixels only: retry a too-complex glyph as smaller native glyphs.
const BASE={8:0xe310,4:0xe380,2:0xe3c0};
export function nativeStrip(load,index,width,height,bases=BASE){
 try{return {pixels:load(bases[width]+index,width*height),fallback:0};}
 catch(error){
  if(width<=2)throw error;
  const n=width/2,a=nativeStrip(load,index*2,n,height,bases),b=nativeStrip(load,index*2+1,n,height,bases);
  const pixels=new Uint8Array(width*height);
  for(let y=0;y<height;y++){pixels.set(a.pixels.subarray(y*n,(y+1)*n),y*width);pixels.set(b.pixels.subarray(y*n,(y+1)*n),y*width+n);}
  return {pixels,fallback:1+a.fallback+b.fallback};
 }
}
