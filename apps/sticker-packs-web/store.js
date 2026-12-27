/* Packs, inbox and settings: what is stored, and the operations on it. No screen code.
   packs/<id>/pack.json {id, wa, name, publisher, animated, tray, edit, sent, copy, seq, created,
     stickers: [{file, src, crop, rot90, fine, emojis, sound, enc}]}
   packs/_inbox/inbox.json {items: [{key, file, added, animated, sound}], seen, dismissed, gifs, videos}
   packs/settings.json {publisher, board_url}
   previews/  small copies for the grids; can be made again at any time */
import * as M from './media.js';

const {files} = native;
export const MIN = 3, MAX = 30, EMOJI = '\u{1F642}', ENCODING = 2;
export const BOARD = 'https://www.pinterest.com/mateusplpl/stickers/';
const INBOX = 'packs/_inbox/';
export const store = {packs: [], inbox: null, settings: {}};

export const dir = p => `packs/${p.id}/`;
export const stickerPath = (p, s) => dir(p) + s.file;
export const inboxPath = it => INBOX + it.file;
export const bytes = async path => { const b = await files.read(path); if (!b) throw new Error('A file is missing: ' + path.split('/').pop()); return new Uint8Array(b); };
const base = name => name.replace(/\.[^.]*$/, ''), ext = name => name.split('.').pop();

export async function load() {
  const found = await files.list('packs');
  store.packs = (await Promise.all(found.filter(f => f.dir && f.name !== '_inbox').map(async f => {
    const p = await files.readJSON(`packs/${f.name}/pack.json`);
    return p && Array.isArray(p.stickers) ? {...p, id: f.name} : null;
  }))).filter(Boolean).sort((a, b) => (a.created || 0) - (b.created || 0));
  for (const p of store.packs) await whatsappId(p).catch(e => native.log(`id of ${p.id}: ${e}`));     // sendPack tries again
  store.settings = await files.readJSON('packs/settings.json', {}) || {};
  const [inbox, there] = await Promise.all([files.readJSON(INBOX + 'inbox.json', {}), files.list('packs/_inbox')]);
  const names = new Set(there.map(f => f.name));
  store.inbox = {items: [], seen: [], dismissed: [], gifs: [], videos: [], ...inbox};
  store.inbox.items = store.inbox.items.filter(it => names.has(it.file));
}
export const saveInbox = () => files.writeJSON(INBOX + 'inbox.json', store.inbox);
export const savePack = p => files.writeJSON(dir(p) + 'pack.json', p);
export const changed = p => { p.edit = (p.edit || 0) + 1; return savePack(p); };
export const setting = (key, value) => { store.settings[key] = value; return files.writeJSON('packs/settings.json', store.settings); };

export async function newPack(name, publisher, animated) {
  const slug = name.replace(/[^A-Za-z0-9_-]/g, '_').slice(0, 40).replace(/^_+|_+$/g, '') || 'pack', now = Date.now() / 1000;
  const id = `${slug}_${Math.floor(now)}`, p = {id, wa: id, name, publisher, stickers: [], tray: 0, edit: 0, sent: -1, copy: 0, created: now, animated: !!animated};
  await savePack(p);
  store.packs.push(p);
  return p;
}
export async function deletePack(p) { store.packs.splice(store.packs.indexOf(p), 1); await files.remove(dir(p)); }

/** File names never repeat, so anything cached by name stays right. */
function nextFile(p) {
  p.seq = Math.max(p.seq || 0, ...p.stickers.map(s => +s.file.replace(/\D/g, '') || 0)) + 1;
  return String(p.seq).padStart(4, '0') + '.webp';
}
export function removeAt(p, i) {
  p.stickers.splice(i, 1);
  const t = p.tray || 0;
  p.tray = i < t ? t - 1 : i === t ? 0 : t;
}
export async function deleteStickers(p, indexes) {
  const gone = [];
  for (const i of [...indexes].sort((a, b) => b - a)) { const s = p.stickers[i]; gone.push(...[s.file, s.src, s.sound].filter(Boolean).map(f => dir(p) + f)); removeAt(p, i); }
  await changed(p);
  await files.remove(gone);
}

const {openImage} = M;
export const fileBlob = async path => new Blob([await bytes(path)]);

const make = async (p, src, crop, angle, signal) => {
  if (p.animated) { const r = await M.encodeAnimated(src, crop, angle, signal); native.log('animated: ' + r.info); return r.data; }
  const still = src instanceof M.Gif ? src.draw(0) : src;
  return M.encodeStill(M.drawSticker(M.canvas(M.SIZE, M.SIZE), still, crop, angle));
};

/** Add an image, whole, to a pack. sound: path of an .opus to attach. */
export async function addSticker(p, blob, sound) {
  if (p.stickers.length >= MAX) throw new Error('WhatsApp packs hold up to 30 stickers.');
  const src = await openImage(blob, 1024), data = await make(p, src, M.FULL, 0);
  const file = nextFile(p), name = base(file), entry = {file, crop: [...M.FULL], emojis: [EMOJI]};
  await files.write(dir(p) + file, data);
  if (src instanceof M.Gif) { entry.src = name + '_src.gif'; await files.write(dir(p) + entry.src, blob); src.free(); }
  else { const s = await M.savable(src); entry.src = `${name}_src.${s.ext}`; await files.write(dir(p) + entry.src, s.blob); }
  if (p.animated) entry.enc = ENCODING;
  if (sound) { entry.sound = `${name}_sound.${ext(sound)}`; await files.copy(sound, dir(p) + entry.sound); }
  p.stickers.push(entry);
  await changed(p);
  return entry;
}

/** Make a sticker's file again with this crop and rotation. The old file goes only after pack.json names
    the new one, so stopping halfway can't lose the sticker. */
export async function remake(p, s, {crop, rot90, fine}, signal) {
  const src = await openImage(await fileBlob(dir(p) + (s.src || s.file)));
  const data = await make(p, src, crop, rot90 * 90 + fine, signal), old = s.file, file = nextFile(p);
  if (!s.src) { const o = await M.savable(src instanceof M.Gif ? src.draw(0) : src); s.src = `${base(file)}_src.${o.ext}`; await files.write(dir(p) + s.src, o.blob); }
  if (src instanceof M.Gif) src.free();
  await files.write(dir(p) + file, data);
  Object.assign(s, {file, crop, rot90, fine}, p.animated ? {enc: ENCODING} : {});
  await changed(p);
  await files.remove(dir(p) + old);
}
export const toReencode = p => p.animated ? p.stickers.filter(s => (s.src || '').endsWith('.gif') && (s.enc || 0) < ENCODING) : [];

export async function moveStickers(p, indexes, q) {
  const stale = [];
  for (const i of indexes) {                           // copy first, delete once both packs are saved
    const s = p.stickers[i], file = nextFile(q), entry = {...s, file};
    await files.copy(dir(p) + s.file, dir(q) + file);
    for (const [key, name] of [['src', '_src.'], ['sound', '_sound.']]) if (s[key]) {
      entry[key] = base(file) + name + ext(s[key]);
      try { await files.copy(dir(p) + s[key], dir(q) + entry[key]); } catch (e) { delete entry[key]; }
    }
    q.stickers.push(entry);
    stale.push(...[s.file, s.src, s.sound].filter(Boolean).map(f => dir(p) + f));
  }
  await changed(q);
  for (const i of [...indexes].sort((a, b) => b - a)) removeAt(p, i);
  await changed(p);
  await files.remove(stale);
}
export async function removeSound(p, s) { const f = s.sound; delete s.sound; await changed(p); await files.remove(dir(p) + f); }

// ---------- inbox ----------

/** Put an image in the inbox: animated GIFs as they are, the rest at most 1024 px. */
export async function addToInbox(key, blob, sound) {
  const name = key.replace(/[^A-Za-z0-9_-]/g, '_').slice(0, 80), src = await openImage(blob, 1024);
  const animated = src instanceof M.Gif, saved = animated ? {blob, ext: 'gif'} : await M.savable(src, .9);
  if (animated) src.free();
  const item = {key, file: `${name}.${saved.ext}`, added: Date.now() / 1000, animated};
  await files.write(INBOX + item.file, saved.blob);
  if (sound) { item.sound = name + '.opus'; await files.write(INBOX + item.sound, sound); }
  const old = store.inbox.items.filter(it => it.key === key).flatMap(it => [it.file, it.sound]).filter(f => f && f !== item.file && f !== item.sound);
  store.inbox.items = store.inbox.items.filter(it => it.key !== key).concat(item);
  await saveInbox();
  if (old.length) await files.remove(old.map(f => INBOX + f));
  return item;
}
export async function removeFromInbox(items, dismissed) {
  const gone = new Set(items.map(it => it.key)), box = store.inbox;
  box.items = box.items.filter(it => !gone.has(it.key));
  if (dismissed) box.dismissed = [...new Set([...box.dismissed, ...[...gone].filter(k => !k.startsWith('shared_'))])];
  await saveInbox();
  await files.remove(items.flatMap(it => [it.file, it.sound]).filter(Boolean).map(f => INBOX + f));
}
export async function bringBack() {
  const box = store.inbox, gone = new Set(box.dismissed);
  box.seen = box.seen.filter(k => !gone.has(k)); box.dismissed = [];
  await saveInbox();
  return gone.size;
}

/** A video file in tmp/ as {blob, sound}: an animated GIF and its Opus sound (or null). */
export async function openVideo(video, audio, maxSeconds = 10) {
  const gif = await native.media.videoToGif({path: video, fps: 15, maxSide: 400, maxSeconds});
  const blob = await fileBlob(gif.path);
  let sound = null;
  try {
    const pcm = await native.media.audioPcm({path: audio || video, rate: 48000, maxSeconds: 9.8});
    if (pcm) { sound = await M.encodeSound((await bytes(pcm.path)).buffer, pcm.rate); await files.remove(pcm.path); }
  } catch (e) { native.log('sound failed: ' + e); }    // the animation is still worth keeping
  await files.remove(gif.path);
  return {blob, sound};
}

// ---------- WhatsApp ----------

const base64 = blob => new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(r.result.slice(r.result.indexOf(',') + 1)); r.onerror = () => no(r.error); r.readAsDataURL(blob); });

/** Set p.wa, the identifier WhatsApp knows the pack by ("_c<copy>" is added after Send as a new copy).
    Packs that came from the earlier Python app get the identifier, copy number and sent state they had
    there, meant to match the packs WhatsApp already has. Packs first sent from here, while this app
    added "_web" to identifiers, keep that. Once set, only the WhatsApp ID screen changes wa. */
async function whatsappId(p) {
  if (p.wa) return;
  const old = await native.outside.readJSON({label: 'old', path: p.id + '/pack.json'});
  const next = {wa: p.id};
  if (old) { next.copy = old.copy || 0; next.sent = (old.edit || 0) <= (p.edit || 0) ? old.sent ?? -1 : -1; }
  else if ((p.sent ?? -1) >= 0) next.wa = p.id + '_web';
  await savePack({...p, ...next});
  Object.assign(p, next);
  native.log(`id of "${p.name}": ${p.wa}${p.copy ? '_c' + p.copy : ''}`);
}

const fullId = (wa, copy) => wa + (copy ? '_c' + copy : '');
/** For the WhatsApp ID screen: {now, old, options: [{id, wa, copy}]}. old: what the earlier Python app
    recorded for this pack, or null. */
export async function idInfo(p) {
  await whatsappId(p);
  const old = await native.outside.readJSON({label: 'old', path: p.id + '/pack.json'}), options = [];
  const add = (wa, copy) => { const id = fullId(wa, copy); if (!options.some(o => o.id === id)) options.push({id, wa, copy}); };
  add(p.wa, p.copy || 0);
  for (let c = 0; c <= Math.max(2, (old && old.copy) || 0, p.copy || 0); c++) add(p.id, c);
  add(p.id + '_web', 0);
  return {now: fullId(p.wa, p.copy), old, options};
}
export async function setId(p, {wa, copy}) { p.wa = wa; p.copy = copy; await savePack(p); }

export async function sendPack(p) {
  await whatsappId(p);
  const n = p.stickers.length;
  if (n < MIN || n > MAX) throw new Error(`A pack needs ${MIN} to ${MAX} stickers. This one has ${n}.`);
  // Byte for byte what the earlier Python app sent (Python's JSON spacing and escapes, Pillow's icon):
  // WhatsApp updated packs sent that way, and what it compares isn't documented. Keep it so.
  const json = v => JSON.stringify(v).replace(/[\u007f-\uffff]/g, c => '\\u' + c.charCodeAt(0).toString(16).padStart(4, '0'));
  const icon = await native.media.iconPng({path: stickerPath(p, p.stickers[p.tray || 0] || p.stickers[0]), size: 96}), id = fullId(p.wa, p.copy);
  const parts = [`{"identifier": ${json(id)}, "name": ${json(p.name)}, "publisher": ${json(p.publisher)}, "tray_image": "`, await base64(await fileBlob(icon.path)),
    `", "animated_sticker_pack": ${!!p.animated}, "stickers": [`];              // in pieces: it can be 20 MB
  for (const [i, s] of p.stickers.entries()) {
    parts.push(`${i ? ', ' : ''}{"image_data": "`, await base64(await fileBlob(stickerPath(p, s))), `", "emojis": [${(s.emojis && s.emojis.length ? s.emojis : [EMOJI]).map(json).join(', ')}]`);
    if (s.sound) { const u8 = await files.read(dir(p) + s.sound); if (u8 && u8.byteLength <= M.MAX_SOUND) parts.push(', "sound_data": "', await base64(new Blob([u8])), '"'); }
    parts.push('}');
  }
  parts.push(']}');
  await files.remove(icon.path);
  await files.write('tmp/whatsapp.json', new Blob(parts));
  native.log(`sending "${p.name}" as ${id}, ${n} stickers`);
  await native.clipboard.setData({type: 'net.whatsapp.third-party.sticker-pack', path: 'tmp/whatsapp.json'});
  p.sent = p.edit || 0;
  await savePack(p);
  await native.open.url('whatsapp://stickerPack');
}
