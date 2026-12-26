import {Worker} from 'node:worker_threads';import fs from 'node:fs';import {pathToFileURL} from 'node:url';
const path=process.cwd(),schema=JSON.parse(fs.readFileSync('dist/state-schema.json')),st=schema.initial,fi=schema.state_fields,preset=JSON.parse(fs.readFileSync('dist/view-schema.json')).presets.find(x=>x.key==='original');
const bytes=fs.readFileSync('dist/'+preset.path),wasmBytes=fs.readFileSync('dist/vendor/freetype/freetype.wasm');let request=0;
const workers=Array.from({length:6},()=>new Worker(pathToFileURL(path+'/tests/node-native-worker.mjs')));
function send(w,d){return new Promise((res,rej)=>{let id=++request;function fail(e){w.off('message',cb);rej(e);}function cb(r){if(r.id===id){w.off('message',cb);w.off('error',fail);if(r.error)rej(Error(r.error));else res(r);}}w.on('message',cb);w.once('error',fail);w.postMessage({id,...d});});}
await Promise.all(workers.map(w=>send(w,{font:'test',bytes,wasmBytes})));
const views=process.argv[2]?JSON.parse(fs.readFileSync(process.argv[2])):Array.from({length:18},(_,a)=>[-416+a*7,256,a*13,...st.slice(7,7+schema.doors),...st.slice(fi.indexOf('pickup0'),fi.indexOf('pickup0')+schema.pickup_blocks),st[fi.indexOf('flash')],st[fi.indexOf('hurt')],...st.slice(fi.indexOf('enemy0'),fi.indexOf('enemy_sound'))]);
async function run(b,mode){let sum=0,seq=[];for(let i=0;i<b.length;i++){const axis=b[i],t=performance.now(),common={font:'test',axis,height:200,tile:8,bases:preset.bases};let chunks=[];
if(mode===0)chunks=await Promise.all(workers.map((w,j)=>send(w,{...common,indices:Array.from({length:Math.ceil((40-j)/6)},(_,k)=>j+k*6)})));
else {let next=0;const order=Array.from({length:40},(_,i)=>(i*13)%40);await Promise.all(workers.map(async w=>{while(next<40){const idx=order.slice(next,next+mode);next+=mode;chunks.push(await send(w,{...common,indices:idx}));}}));}
const pix=Buffer.alloc(64000);for(const c of chunks)for(let j=0;j<c.indices.length;j++)pix.set(c.pixels.subarray(j*1600,j*1600+1600),c.indices[j]*1600);seq.push(pix);sum+=performance.now()-t;}return [sum/b.length,seq];}
await run(views.slice(0,2),0);const baseline=await run(views,0);console.log('round robin',baseline[0]);for(const mode of [2,3,4,0,4,3,2,0]){const r=await run(views,mode);if(!r[1].every((x,i)=>x.equals(baseline[1][i])))throw Error('pixels differ');console.log('dynamic batch',mode,r[0]);}
await Promise.all(workers.map(w=>w.terminate()));
