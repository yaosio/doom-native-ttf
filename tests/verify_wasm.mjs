import fs from 'node:fs';import init from '@zkl2333/freetype-wasm';
const ft=await init({wasmBinary:fs.readFileSync(new URL('../node_modules/@zkl2333/freetype-wasm/dist/freetype.wasm',import.meta.url))});
const m=ft.module,p=m._malloc(24),sim=ft.newFace(fs.readFileSync(process.argv[2])),view=ft.newFace(fs.readFileSync(process.argv[3]));sim.setPixelSize(128);view.setPixelSize(16);
const axes=(f,v)=>{v.forEach((x,i)=>m.setValue(p+4*i,x*65536,'i32'));if(m.ccall('FT_Set_Var_Design_Coordinates','number',['number','number','number'],[f.ptr,v.length,p]))throw Error('axis')};
const outline=(f,ch,n)=>{f.loadGlyph({char:ch,flags:32768|128,render:false});const ol=m.getValue(f.ptr+ft.offsets.FT_FaceRec.glyph,'i32')+108,ct=m.getValue(ol+2,'i16'),pp=m.getValue(ol+4,'i32');if(ct!==n)throw Error('points '+ct);return Array.from({length:n},(_,i)=>m.getValue(pp+i*8+4,'i32'))};
let state=[-416,256,0];let time=0,seen=new Set();
for(let k=0;k<20;k++){
 axes(sim,[...state,k<10?1:0,0,k>=10?1:0]);state=outline(sim,0xe300,4).slice(0,3);
 const t=performance.now();axes(view,state);let all=[];
 for(let s=0;s<6;s++){const v=outline(view,0xe310+s,1152);if(v.some(x=>x<0||x>255))throw Error('invalid palette');all.push(...v);}
 time+=performance.now()-t;seen.add(all.join(','));
}
console.log('20 WASM frames; distinct',seen.size,'mean view ms',time/20,'end state',state);
