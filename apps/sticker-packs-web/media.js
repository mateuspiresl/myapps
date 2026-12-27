/* Images, animations and sounds: GIF reading, sticker rendering, WebP and Opus encoding.
   No screen code and no storage, so it can be tested in any browser. */
import * as webp from './webp.js';

export const SIZE = 512, MARGIN = 16;                  // WhatsApp's sticker size and transparent margin
export const MAX_STILL = 100 * 1024, MAX_ANIMATED = 500 * 1024, MAX_SOUND = 256 * 1024;
const MAX_MS = 10000, FPS = 15, SHORT_FRAMES = 30;     // short clips may go over FPS, up to this many frames
const PREVIEW = 200, PREVIEW_FPS = 10;

export class Stopped extends Error {}
export const FULL = [0, 0, 1, 1];

// ---------- canvases ----------

const inWorker = typeof document === 'undefined';
export const canvas = (w, h) => { const cw = Math.max(1, Math.round(w)), ch = Math.max(1, Math.round(h));
  return inWorker ? new OffscreenCanvas(cw, ch) : Object.assign(document.createElement('canvas'), {width: cw, height: ch}); };
const pen = (c, read) => { const x = c.getContext('2d', read ? {willReadFrequently: true} : undefined); x.imageSmoothingQuality = 'high'; return x; };
export const toBlob = (c, type = 'image/png', quality) => new Promise((ok, no) =>
  c.toBlob(b => b ? ok(b) : no(new Error('Could not save the image')), type, quality));
const free = c => { c.width = c.height = 0; };          // iOS limits how much memory canvases may hold

/** Decode anything the browser can show (JPEG, PNG, WebP, HEIC on iPhone...) into a canvas. */
export async function decode(blob, maxSide = 0) {
  if (inWorker) {
    const img = await createImageBitmap(blob), k = maxSide ? Math.min(1, maxSide / Math.max(img.width, img.height)) : 1;
    try { return scaled(img, img.width, img.height, img.width * k, img.height * k); } finally { img.close(); }
  }
  const url = URL.createObjectURL(blob);
  try {
    const img = new Image();
    img.src = url;
    try { await img.decode(); } catch (e) { throw new Error('This image could not be read'); }
    const w = img.naturalWidth, h = img.naturalHeight, k = maxSide ? Math.min(1, maxSide / Math.max(w, h)) : 1;
    return scaled(img, w, h, w * k, h * k);
  } finally { URL.revokeObjectURL(url); }
}

/** Resize in steps of at most half, which keeps detail that one big step would lose. */
function scaled(src, w, h, tw, th) {
  let from = src, owned = false;
  for (;;) {
    const nw = Math.max(tw, w / 2), nh = Math.max(th, h / 2), c = canvas(nw, nh);
    pen(c).drawImage(from, 0, 0, c.width, c.height);
    if (owned) free(from);
    if (nw <= tw && nh <= th) return c;
    from = c; owned = true; w = nw; h = nh;
  }
}

export function hasAlpha(c) {
  const d = pen(c, true).getImageData(0, 0, c.width, c.height).data;
  for (let i = 3; i < d.length; i += 4) if (d[i] < 255) return true;
  return false;
}

/** Save a canvas as PNG if it has transparency, else JPEG. */
export async function savable(c, quality = 0.92) {
  return hasAlpha(c) ? {blob: await toBlob(c), ext: 'png'} : {blob: await toBlob(c, 'image/jpeg', quality), ext: 'jpg'};
}

/** Size of a w x h picture's bounds after turning it. */
export function turnedSize(w, h, angle) {
  const a = angle * Math.PI / 180, c = Math.abs(Math.cos(a)), s = Math.abs(Math.sin(a));
  return [w * c + h * s, w * s + h * c];
}

/** Draw the crop of a turned picture, whole and centred, into a size x size square.
    crop: [x0, y0, x1, y1] as fractions of the turned picture's bounds. */
export function drawSticker(out, src, crop, angle, size = SIZE, background = null) {
  const [bw, bh] = turnedSize(src.width, src.height, angle);
  const cw = Math.max(1, (crop[2] - crop[0]) * bw), ch = Math.max(1, (crop[3] - crop[1]) * bh);
  const k = size * (SIZE - 2 * MARGIN) / SIZE / Math.max(cw, ch);
  const x = pen(out, true);
  let img = src, f = 1;
  if (k < 0.5) { f = k * 1.5 < 1 ? Math.max(k * 1.5, 1 / Math.max(src.width, src.height)) : 1;
    img = scaled(src, src.width, src.height, src.width * f, src.height * f); }
  x.setTransform(1, 0, 0, 1, 0, 0);
  x.clearRect(0, 0, size, size);
  if (background) { x.fillStyle = background; x.fillRect(0, 0, size, size); }
  x.save();
  x.beginPath();
  x.rect((size - cw * k) / 2, (size - ch * k) / 2, cw * k, ch * k);
  x.clip();
  x.translate((size - cw * k) / 2, (size - ch * k) / 2);
  x.scale(k, k);
  x.translate(bw / 2 - crop[0] * bw, bh / 2 - crop[1] * bh);
  x.rotate(angle * Math.PI / 180);
  x.drawImage(img, -src.width / 2, -src.height / 2, src.width, src.height);
  x.restore();
  if (img !== src) free(img);
  return out;
}

// ---------- GIF ----------

export const isGif = u8 => u8[0] === 71 && u8[1] === 73 && u8[2] === 70 && u8[3] === 56;

/** Reads a GIF's structure. Frames are decoded later, one at a time, by draw(). */
export class Gif {
  constructor(buffer) {
    const b = this.b = new Uint8Array(buffer);
    if (!isGif(b)) throw new Error('Not a GIF');
    const u16 = p => b[p] | b[p + 1] << 8;
    this.width = u16(6); this.height = u16(8); this.frames = [];
    let p = 13, global = null;
    if (b[10] & 0x80) { global = [p, 2 << (b[10] & 7)]; p += 3 * global[1]; }
    let delay = 0, clear = -1, disposal = 0;
    const skip = () => { while (p < b.length && b[p]) p += b[p] + 1; p++; };
    while (p < b.length) {
      const kind = b[p++];
      if (kind === 0x3B) break;
      if (kind === 0x21) {
        if (b[p++] === 0xF9) { disposal = b[p + 1] >> 2 & 7; delay = u16(p + 2) * 10; clear = b[p + 1] & 1 ? b[p + 4] : -1; }
        skip();
      } else if (kind === 0x2C) {
        const f = {x: u16(p), y: u16(p + 2), w: u16(p + 4), h: u16(p + 6), interlaced: !!(b[p + 8] & 0x40),
          ms: delay >= 20 ? delay : 100, clear, disposal, colors: global};      // browsers play 0-10 ms at 100
        const flags = b[p + 8]; p += 9;
        if (flags & 0x80) { f.colors = [p, 2 << (flags & 7)]; p += 3 * f.colors[1]; }
        f.data = p; p++; skip();
        if (p > b.length + 1) break;                                           // cut off: drop the last frame
        if (f.colors && f.w && f.h) this.frames.push(f);
        delay = 0; clear = -1; disposal = 0;
      } else break;
    }
    if (!this.frames.length || !this.width || !this.height) throw new Error('This GIF has no frames');
    this.canvas = canvas(this.width, this.height);
    this.at = -1;
  }
  get animated() { return this.frames.length > 1; }
  /** The canvas with frame i as a viewer shows it. Going forward is cheap; going back starts over. */
  draw(i) {
    const x = this.pen || (this.pen = pen(this.canvas, true));
    if (i <= this.at && i !== this.at) this.at = -1;
    while (this.at < i) {
      const last = this.frames[this.at];
      if (!last) { x.clearRect(0, 0, this.width, this.height); this.saved = null; }
      else if (last.disposal === 2) x.clearRect(last.x, last.y, last.w, last.h);
      else if (last.disposal === 3 && this.saved) x.putImageData(this.saved, 0, 0);
      const f = this.frames[++this.at];
      if (f.disposal === 3) this.saved = x.getImageData(0, 0, this.width, this.height);
      const area = x.getImageData(f.x, f.y, f.w, f.h), out = new Uint32Array(area.data.buffer);
      const px = this.pixels(f), [pal, n] = f.colors, table = new Uint32Array(256);
      for (let c = 0; c < 256; c++) { const q = pal + 3 * c;
        table[c] = c < n ? (255 << 24 | this.b[q + 2] << 16 | this.b[q + 1] << 8 | this.b[q]) >>> 0 : 0xFF000000; }
      for (let r = 0, row = 0, pass = 0; r < f.h; r++) {
        const line = f.interlaced ? row : r;
        for (let c = 0, s = r * f.w, d = line * f.w; c < f.w; c++, s++, d++) if (px[s] !== f.clear) out[d] = table[px[s]];
        if (f.interlaced) { row += [8, 8, 4, 2][pass]; while (row >= f.h && pass < 3) row = [4, 2, 1][pass++]; }
      }
      x.putImageData(area, f.x, f.y);
    }
    return this.canvas;
  }
  pixels(f) {                                                                 // LZW
    const b = this.b, total = f.w * f.h, out = new Uint8Array(total);
    const prefix = new Uint16Array(4096), suffix = new Uint8Array(4096), stack = new Uint8Array(4097);
    let p = f.data; const min = b[p++], clear = 1 << min, end = clear + 1;
    let size = min + 1, next = end + 1, prev = -1, first = 0, bits = 0, have = 0, left = 0, n = 0;
    for (let i = 0; i < clear; i++) suffix[i] = i;
    while (n < total) {
      while (have < size) {
        if (!left) { left = b[p++]; if (!left) return out; }
        bits |= b[p++] << have; have += 8; left--;
      }
      let code = bits & (1 << size) - 1; bits >>>= size; have -= size;
      if (code === clear) { size = min + 1; next = end + 1; prev = -1; continue; }
      if (code === end) break;
      if (prev < 0) { out[n++] = first = suffix[code]; prev = code; continue; }
      const now = code; let top = 0;
      if (code >= next) { stack[top++] = first; code = prev; }
      while (code > end) { stack[top++] = suffix[code]; code = prefix[code]; }
      stack[top++] = first = suffix[code];
      if (next < 4096) { prefix[next] = prev; suffix[next++] = first; if (next === 1 << size && size < 12) size++; }
      prev = now;
      while (top && n < total) out[n++] = stack[--top];
    }
    return out;
  }
  free() { free(this.canvas); this.saved = null; }
}

/** Indexes of the frames to keep so the animation runs at about fps: every Nth when that lands near
    the target, else chosen by time (every 2nd of a clip just over the target would halve its rate). */
export function pickFrames(ms, fps) {
  const total = ms.reduce((a, b) => a + b, 0), rate = ms.length * 1000 / total;
  const step = Math.max(1, Math.round(rate / fps));
  if (rate <= fps * 1.25 || (rate / step / fps >= 0.9 && rate / step / fps <= 1.25)) return ms.map((_, i) => i).filter(i => i % step === 0);
  const keep = []; let t = 0, last = -1;
  ms.forEach((d, i) => { const slot = Math.floor(t * fps / 1000 + 1e-6); if (slot > last) { keep.push(i); last = slot; } t += d; });
  return keep;
}
/** Each kept frame also gets the time of the dropped ones after it, so clips keep their speed. */
export const mergeTimes = (ms, keep) => keep.map((a, i) => ms.slice(a, keep[i + 1] ?? ms.length).reduce((x, y) => x + y, 0));

function gifTimes(gif) {                               // the first 10 seconds
  const ms = []; let total = 0;
  for (const f of gif.frames) { if (ms.length && total + f.ms > MAX_MS) break; ms.push(Math.min(f.ms, MAX_MS)); total += f.ms; }
  return ms;
}

// ---------- WebP files ----------

const tag = (u8, p) => String.fromCharCode(u8[p], u8[p + 1], u8[p + 2], u8[p + 3]);
function chunks(u8, from, to = u8.length) {
  const out = [], v = new DataView(u8.buffer, u8.byteOffset);
  for (let p = from; p + 8 <= to;) { const n = v.getUint32(p + 4, true); out.push([tag(u8, p), u8.subarray(p + 8, p + 8 + n)]); p += 8 + n + (n & 1); }
  return out;
}
const isPicture = ([id]) => id === 'ALPH' || id === 'VP8 ' || id === 'VP8L';
const join = parts => { const out = new Uint8Array(parts.reduce((a, p) => a + p.length, 0)); let o = 0; for (const p of parts) { out.set(p, o); o += p.length; } return out; };
const u32 = v => [v & 255, v >> 8 & 255, v >> 16 & 255, v >>> 24], u24 = v => u32(v).slice(0, 3);
const chunk = (id, data) => join([[...id].map(c => c.charCodeAt(0)), u32(data.length), data, data.length & 1 ? [0] : []]);
const riff = body => { const all = join([[87, 69, 66, 80], ...body]); return join([[82, 73, 70, 70], u32(all.length), all]); };

/** Join still WebPs into one looping animated WebP. */
export function animatedWebp(stills, ms, size = SIZE) {
  let alpha = false;
  const frames = stills.map((s, i) => {
    const parts = chunks(s, 12).filter(isPicture);
    alpha = alpha || parts.some(([id]) => id !== 'VP8 ');
    return chunk('ANMF', join([u24(0), u24(0), u24(size - 1), u24(size - 1), u24(Math.max(8, Math.round(ms[i]))), [2],
      ...parts.map(([id, d]) => chunk(id, d))]));                              // 2: no blending, each frame is complete
  });
  return riff([chunk('VP8X', [2 | (alpha ? 16 : 0), 0, 0, 0, ...u24(size - 1), ...u24(size - 1)]), chunk('ANIM', [0, 0, 0, 0, 0, 0]), ...frames]);
}
/** The first frame of an animated WebP as a small still, by copying its chunks (nothing is decoded). */
export function firstFrame(u8) {
  if (tag(u8, 0) !== 'RIFF' || tag(u8, 8) !== 'WEBP') return u8;
  const f = chunks(u8, 12).find(([id]) => id === 'ANMF');
  if (!f) return u8;
  const parts = chunks(f[1], 16).filter(isPicture), head = [];
  if (parts.some(([id]) => id === 'ALPH')) head.push(chunk('VP8X', [16, 0, 0, 0, ...f[1].subarray(6, 12)]));
  return riff([...head, ...parts.map(([id, d]) => chunk(id, d))]);
}

// ---------- encoder ----------

/** WebP encoding on several cores. Each worker has its own copy of libwebp; the page itself takes over if
    workers can't start. Workers are replaced now and then, because WebAssembly memory only grows. */
class Pool {
  constructor() { this.workers = null; this.waiting = []; this.error = ''; this.animations = 0; }
  start() {
    return this.workers || (this.workers = (async () => {
      const all = await Promise.all(Array.from({length: Math.min(4, navigator.hardwareConcurrency || 4)}, async () => {
        const w = new Worker(new URL('encode-worker.js', import.meta.url), {type: 'module'});
        try { await this.ask(w, {start: 1}, [], 20000); return w; } catch (e) { this.error = String(e); w.terminate(); return null; }
      }));
      this.free = all.filter(Boolean);
      this.count = this.free.length;
    })());
  }
  ask(w, msg, move, limit = 60000) {
    return new Promise((ok, no) => {
      const t = setTimeout(() => no(new Error('The encoder stopped answering')), limit);
      w.onmessage = e => { clearTimeout(t); e.data.error ? no(new Error(e.data.error)) : ok(e.data); };
      w.onerror = e => { clearTimeout(t); no(new Error(e.message || 'encoder worker error')); };
      w.postMessage(msg, move);
    });
  }
  get lanes() { return Math.max(1, this.count || 1); }
  async encode(image, quality, fast) {
    const {width, height} = image;
    if (inWorker) return webp.encode(image.data, width, height, quality, fast);
    await this.start();
    if (!this.count) return webp.encode(image.data, width, height, quality, fast);
    const w = this.free.pop() || await new Promise(r => this.waiting.push(r));
    if (!w) return webp.encode(image.data, width, height, quality, fast);
    let back = w;
    try { return (await this.ask(w, {pixels: image.data.buffer, width, height, quality, fast}, [image.data.buffer])).out; }
    catch (e) { back = null; this.error = String(e); w.terminate(); this.count--; throw e; }
    finally {
      if (back) { const next = this.waiting.shift(); next ? next(back) : this.free.push(back); }
      else if (!this.count) this.waiting.splice(0).forEach(r => r(null));
    }
  }
  async recycle() {
    if (++this.animations % 5 || !this.workers) return;
    await this.workers;
    if (this.free.length !== this.count || this.waiting.length) return;         // still in use
    this.free.forEach(w => w.terminate()); this.workers = null; this.count = 0;
  }
}
export const pool = new Pool();

export async function encodeStill(c) {
  for (const q of [90, 80, 70, 60, 50, 40, 30, 20, 10]) {
    const out = await pool.encode(pen(c, true).getImageData(0, 0, c.width, c.height), q, false);
    if (out.length <= MAX_STILL) return out;
  }
  throw new Error('The sticker is over 100 KB even at the lowest quality.');
}

// [quality, share of the frames kept], tried in order until it fits: quality drops before frames do.
const LADDER = [[80, 1], [65, 1], [50, 1], [40, 1], [30, 1], [40, .67], [30, .67], [40, .5], [30, .5], [35, .34], [25, .34], [30, .25], [25, .17], [20, .1]];
// size at a quality compared with quality 80, to guess where to start
const SHARE = {80: 1, 65: .84, 50: .74, 40: .68, 35: .65, 30: .62, 25: .59, 20: .55};

async function encodeFrames(frames, max, signal) {
  // frames wait as PNGs (about 0.2 MB each instead of 1 MB of pixels)
  const steps = LADDER.map(([q, r]) => [q, frames.map((_, i) => i).filter(i => i === 0 || Math.floor(i * r) > Math.floor((i - 1) * r))]);
  const done = new Map();
  await pool.start();
  const run = async (picked, q, budget) => {
    const todo = picked.filter(i => !done.has(i + ':' + q)); let next = 0;
    let total = picked.reduce((a, i) => a + (done.has(i + ':' + q) ? done.get(i + ':' + q).length + 24 : 0), 0);
    const lane = async () => {
      const c = canvas(1, 1);
      while (next < todo.length && total <= budget) {
        if (signal && signal.stopped) throw new Stopped();
        const i = todo[next++], pixels = async () => {
          const img = await createImageBitmap(frames[i]);
          c.width = img.width; c.height = img.height;
          const x = pen(c, true); x.drawImage(img, 0, 0); img.close();
          return x.getImageData(0, 0, c.width, c.height);
        };
        let out;
        try { out = await pool.encode(await pixels(), q, true); } catch (e) { out = await pool.encode(await pixels(), q, true); }
        done.set(i + ':' + q, out); total += out.length + 24;
      }
      free(c);
    };
    await Promise.all(Array.from({length: pool.lanes}, lane));
    return total;
  };
  const guess = async ([q, all]) => {                  // predicted size, from up to 8 frames spread over the clip
    const k = Math.min(8, all.length), some = Array.from({length: k}, (_, j) => all[Math.floor(j * all.length / k)]);
    return await run(some, q, Infinity) / k * all.length;
  };
  const fits = max * .92, first = await guess(steps[0]);
  let n = 0;
  if (first > fits) {
    n = 1;
    while (n < steps.length - 1 && first * SHARE[steps[n][0]] * steps[n][1].length / frames.length > fits) n++;
    while (n > 1 && await guess(steps[n - 1]) <= fits) n--;
  }
  for (; n < steps.length; n++) {
    const [q, all] = steps[n];
    if (n && n < steps.length - 1 && await guess(steps[n]) > fits) continue;
    if (await run(all, q, max) <= max) return {keep: all, quality: q, stills: all.map(i => done.get(i + ':' + q))};
  }
  throw new Error('The animated sticker is over 500 KB even at the lowest quality.');
}

/** An animated sticker from a Gif, or from a still canvas (two equal frames, because animated packs
    can't hold a sticker that isn't animated). */
export async function encodeAnimated(src, crop, angle, signal) {
  const t0 = performance.now(), out = canvas(SIZE, SIZE), frames = [];
  let ms = [1000, 1000];
  if (src instanceof Gif) {
    const all = gifTimes(src), keep = pickFrames(all, Math.max(FPS, SHORT_FRAMES * 1000 / all.reduce((a, b) => a + b, 0)));
    ms = mergeTimes(all, keep);
    for (const i of keep) {
      if (signal && signal.stopped) throw new Stopped();
      frames.push(await toBlob(drawSticker(out, src.draw(i), crop, angle)));
    }
    if (frames.length === 1) { frames.push(frames[0]); ms = [ms[0] / 2, ms[0] / 2]; }
  } else {
    const f = await toBlob(drawSticker(out, src, crop, angle));
    frames.push(f, f);
  }
  free(out);
  const drawn = performance.now(), r = await encodeFrames(frames, MAX_ANIMATED - 2048, signal);
  const data = animatedWebp(r.stills, mergeTimes(ms, r.keep));
  pool.recycle();
  if (data.length > MAX_ANIMATED) throw new Error('The animated sticker is over 500 KB.');
  return {data, info: `${r.keep.length} of ${frames.length} frames, quality ${r.quality}, ${data.length >> 10} KB, drawn in `
    + `${((drawn - t0) / 1000).toFixed(1)} s, encoded in ${((performance.now() - drawn) / 1000).toFixed(1)} s, ${pool.count} workers ${pool.error}`};
}

/** The original of an image: a Gif if it's animated, else a canvas. */
export async function openImage(blob, maxSide) {
  const u8 = new Uint8Array(await blob.slice(0, 4).arrayBuffer());
  if (isGif(u8)) { const g = new Gif(await blob.arrayBuffer()); if (g.animated) return g; g.free(); }
  return decode(blob, maxSide);
}

/** A small copy of an image file for the grids: 200 px, about 10 fps. Made in a worker, so the page
    keeps answering touches; on the page itself only if the worker can't. */
let maker = null, makerFailed = false;
export async function preview(blob, crop, angle, square) {
  if (!makerFailed) {
    maker = maker || new Worker(new URL('preview-worker.js', import.meta.url), {type: 'module'});
    const r = await new Promise(ok => {
      const t = setTimeout(() => ok({broken: 'no answer'}), 60000), end = v => { clearTimeout(t); ok(v); };
      maker.onmessage = e => end(e.data);
      maker.onerror = e => end({broken: e.message || 'worker error'});
      maker.postMessage({blob, crop, angle, square});
    });
    if (r.out) return r.out;
    maker.terminate(); maker = null;
    if (r.broken) makerFailed = true;                  // it can't run here at all
    native.log(`preview worker: ${r.broken || r.error}`);
  }
  return previewHere(blob, crop, angle, square);
}
export async function previewHere(blob, crop, angle, square) {
  const src = await openImage(blob, 1024);
  try { return await makePreview(src, crop, angle, square); } finally { if (src instanceof Gif) src.free(); }
}
async function makePreview(src, crop, angle, square) {
  let ratio = 1;
  if (!square) ratio = PREVIEW * 1.5 / Math.max(src.width, src.height);
  const out = square ? canvas(PREVIEW, PREVIEW) : canvas(Math.min(src.width, src.width * ratio), Math.min(src.height, src.height * ratio));
  const paint = from => square ? drawSticker(out, from, crop, angle, PREVIEW)
    : (pen(out, true).clearRect(0, 0, out.width, out.height), pen(out, true).drawImage(from, 0, 0, out.width, out.height));
  const shot = () => pool.encode(pen(out, true).getImageData(0, 0, out.width, out.height), 60, true);
  if (!(src instanceof Gif)) {
    const small = square ? src : scaled(src, src.width, src.height, out.width, out.height);
    paint(small);
    return shot();
  }
  const all = gifTimes(src), keep = pickFrames(all, PREVIEW_FPS), stills = [];
  for (const i of keep) { paint(src.draw(i)); stills.push(await shot()); if (!inWorker) await new Promise(r => setTimeout(r)); }
  return square ? animatedWebp(stills, mergeTimes(all, keep), PREVIEW) : animatedWebpSized(stills, mergeTimes(all, keep), out.width, out.height);
}
function animatedWebpSized(stills, ms, w, h) {
  const data = animatedWebp(stills, ms, 1), put = (p, v) => data.set(u24(v), p);
  put(24, w - 1); put(27, h - 1);                                            // canvas size in VP8X
  for (let p = 12; p + 8 <= data.length;) { const n = new DataView(data.buffer).getUint32(p + 4, true);
    if (tag(data, p) === 'ANMF') { put(p + 14, w - 1); put(p + 17, h - 1); } p += 8 + n + (n & 1); }
  return data;
}

// ---------- sound ----------

/** 16-bit mono PCM -> Ogg Opus at an even loudness. Null if it's silent. */
export async function encodeSound(buffer, rate) {
  const pcm = new Int16Array(buffer), f = new Float32Array(pcm.length);
  let sum = 0, top = 0;
  for (let i = 0; i < pcm.length; i++) { const v = f[i] = pcm[i] / 32768; sum += v * v; top = Math.max(top, Math.abs(v)); }
  const rms = Math.sqrt(sum / pcm.length);
  if (!pcm.length || rms < 10 ** (-55 / 20) || top < 1e-3) return null;
  const gain = Math.min(.1 / rms, .89 / top);                                 // -20 dB on average, peaks at 0.89
  const w = new Worker(new URL('vendor/opus-encoder-worker.min.js', import.meta.url)), pages = [];
  let data;
  try {
    data = await new Promise((ok, no) => {
      const t = setTimeout(() => no(new Error('Sound encoding timed out')), 120000);
      w.onerror = e => { clearTimeout(t); no(new Error(e.message || 'Sound encoding failed')); };
      w.onmessage = ({data: d}) => {
        if (d.message === 'page') pages.push(d.page);
        else if (d.message === 'done') { clearTimeout(t); ok(join(pages)); }
        else if (d.message === 'ready') {
          w.postMessage({command: 'getHeaderPages'});
          for (let i = 0; i < f.length; i += 4096) {                          // equal pieces; the last one is padded
            const part = new Float32Array(4096); part.set(f.subarray(i, i + 4096)); for (let j = 0; j < 4096; j++) part[j] *= gain;
            w.postMessage({command: 'encode', buffers: [part]});
          }
          w.postMessage({command: 'done'});
        }
      };
      w.postMessage({command: 'init', originalSampleRate: rate, encoderSampleRate: 48000, numberOfChannels: 1, encoderApplication: 2049,
        encoderBitRate: 32000, encoderComplexity: 10, resampleQuality: 3, maxFramesPerPage: 40});
    });
  } finally { w.terminate(); }
  soundSeconds(data);
  return data;
}

/** Length of an Ogg Opus file; throws if WhatsApp would refuse it. */
export function soundSeconds(u8) {
  const v = new DataView(u8.buffer, u8.byteOffset, u8.byteLength);
  if (tag(u8, 0) !== 'OggS' || tag(u8, 28) !== 'Opus') throw new Error('Not an Opus sound');
  if (u8.length > MAX_SOUND) throw new Error('The sound is over 256 KB');
  let end = 0;
  for (let p = 0; p + 27 <= u8.length;) {
    if (tag(u8, p) !== 'OggS') break;
    const g = v.getUint32(p + 6, true) + v.getInt32(p + 10, true) * 2 ** 32; if (g > 0) end = g;
    let size = 0; const n = u8[p + 26]; for (let i = 0; i < n; i++) size += u8[p + 27 + i];
    p += 27 + n + size;
  }
  const seconds = (end - v.getUint16(38, true)) / 48000;
  if (seconds > 10) throw new Error('The sound is over 10 seconds');
  return seconds;
}
