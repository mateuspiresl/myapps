import {load, encode} from './webp.js';

self.onmessage = async e => {
  const d = e.data;
  try {
    if (d.start) { await load(); return self.postMessage({ok: 1}); }
    const out = await encode(new Uint8ClampedArray(d.pixels), d.width, d.height, d.quality, d.fast);
    self.postMessage({out}, [out.buffer]);
  } catch (x) { self.postMessage({error: String(x)}); }
};
