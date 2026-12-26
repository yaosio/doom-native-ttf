import fs from 'node:fs';import init from '@zkl2333/freetype-wasm';
const ft=await init({wasmBinary:fs.readFileSync(new URL('../node_modules/@zkl2333/freetype-wasm/dist/freetype.wasm',import.meta.url))});
const m=ft.module,p=m._malloc(4*512),sim=ft.newFace(fs.readFileSync('dist/doom-state.ttf'));sim.setPixelSize(128);
const schema=JSON.parse(fs.readFileSync('dist/state-schema.json'));
const axes=(f,v)=>{v.forEach((x,i)=>m.setValue(p+4*i,x*65536,'i32'));if(m.ccall('FT_Set_Var_Design_Coordinates','number',['number','number','number'],[f.ptr,v.length,p]))throw Error('axis')};
const outline=(f,ch,n)=>{f.loadGlyph({char:ch,flags:32768|128,render:false});const ol=m.getValue(f.ptr+ft.offsets.FT_FaceRec.glyph,'i32')+108,ct=m.getValue(ol+2,'i16'),pp=m.getValue(ol+4,'i32');if(ct!==n)throw Error('points '+ct);return Array.from({length:n},(_,i)=>m.getValue(pp+i*8+4,'i32'))};
const start=schema.initial;
for(const [name,w,h] of [['doom-view-fast.ttf',96,72],['doom-view.ttf',128,96]]){
 const view=ft.newFace(fs.readFileSync('dist/'+name));view.setPixelSize(16);let state=[...start],time=0,seen=new Set();
 for(let k=0;k<12;k++){
  axes(sim,[...state.slice(0,3),k<6?1:0,0,k>=6?1:0,0,0,...state.slice(4)]);state=outline(sim,0xe300,schema.outline_points).slice(0,schema.state_fields.length);
  const t=performance.now();axes(view,[...state.slice(0,3),...state.slice(7,7+schema.doors),...state.slice(7+schema.doors+8,7+schema.doors+8+schema.pickup_blocks),state[schema.state_fields.indexOf("flash")],state[schema.state_fields.indexOf("hurt")],...state.slice(schema.state_fields.indexOf("enemy0"),schema.state_fields.indexOf("enemy_sound"))]);let all=[];
  for(let s=0;s<w/8;s++){const v=outline(view,0xe310+s,8*h);if(v.some(x=>x<0||x>255))throw Error('invalid palette');all.push(...v);}
  time+=performance.now()-t;seen.add(all.join(','));
 }
 console.log(name,'12 WASM frames; distinct',seen.size,'mean view ms',time/12,'end state',state.slice(0,3));
}
