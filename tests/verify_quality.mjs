import {Worker} from 'node:worker_threads';import fs from 'node:fs';
const schema=JSON.parse(fs.readFileSync('dist/state-schema.json')),st=schema.initial,fi=schema.state_fields;
const presets=JSON.parse(fs.readFileSync('dist/view-schema.json')).presets;
const wasmBytes=fs.readFileSync('dist/vendor/freetype/freetype.wasm');
for(const preset of presets){
 const bytes=fs.readFileSync('dist/'+preset.path),w=preset.width,h=preset.height,bases=preset.bases,cols=w/8;
 const baseline=[];
 for(const n of [1,4]){
  const workers=Array.from({length:n},()=>new Worker(new URL('./node-native-worker.mjs',import.meta.url)));
  let request=0;function send(w,data){return new Promise((res,rej)=>{let id=++request;function fail(e){w.off('message',cb);rej(e);}function cb(r){if(r.id===id){w.off('message',cb);w.off('error',fail);if(r.error)rej(Error(r.error));else res(r);}}w.on('message',cb);w.once('error',fail);w.postMessage({id,...data});});}
  await Promise.all(workers.map(w=>send(w,{font:'test',bytes,wasmBytes})));
  let elapsed=0,fallback=0;
  for(let a=-1;a<12;a++){
   const axes=[-416+Math.max(0,a)*6,256,Math.max(0,a)*5,...st.slice(7,7+schema.doors),...st.slice(fi.indexOf('pickup0'),fi.indexOf('pickup0')+schema.pickup_blocks),st[fi.indexOf('flash')],st[fi.indexOf('hurt')],...st.slice(fi.indexOf('enemy0'),fi.indexOf('enemy_sound'))];
   const begin=performance.now();
   const chunks=await Promise.all(workers.map((worker,i)=>send(worker,{font:'test',axis:axes,height:h,tile:8,first:Math.floor(i*cols/n),last:Math.floor((i+1)*cols/n),bases})));
   if(a<0)continue;
   elapsed+=performance.now()-begin;fallback+=chunks.reduce((sum,c)=>sum+c.fallback,0);
   const pix=Buffer.concat(chunks.map(x=>Buffer.from(x.pixels)));if(pix.length!==w*h)throw Error('size');
   if(n===1)baseline.push(pix);else if(!pix.equals(baseline[a]))throw Error('mismatch');
  }
  console.log(w+'x'+h,n+' workers',Math.round(elapsed/12*10)/10+' ms',w*h*12+' pixels',fallback+' fallbacks');
  await Promise.all(workers.map(w=>w.terminate()));
 }
}
