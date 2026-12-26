// The browser worker on stock FreeType, run under Node for reproducible timing.
import {parentPort} from 'node:worker_threads';
globalThis.self={postMessage:(...args)=>parentPort.postMessage(...args)};
const ready=import('../dist/view-worker.mjs');
parentPort.on('message',async data=>{await ready;await self.onmessage({data});});
