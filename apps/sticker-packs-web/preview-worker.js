import {previewHere} from './media.js';

self.onmessage = async ({data: d}) => {
  try { const out = await previewHere(d.blob, d.crop, d.angle, d.square); self.postMessage({out}, [out.buffer]); }
  catch (e) { self.postMessage({error: String(e)}); }
};
