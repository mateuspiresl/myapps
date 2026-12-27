/* Screens. See index.html for what the app does, store.js for its data. */
import * as M from './media.js';
import * as S from './store.js';
import {sync, parseBoard} from './pinterest.js';

const {store} = S, {files} = native;
const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;
const icon = d => { const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true');
  s.innerHTML = `<path d="${d}" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>`; return s; };
const ICONS = {star: 'M12 4l2.4 5 5.6.7-4.1 3.8 1.1 5.5-5-2.8-5 2.8 1.1-5.5L4 9.7l5.6-.7z', check: 'M5 13l4 4L19 7', play: 'M8 5l11 7-11 7z',
  sound: 'M4 10v4h3l5 4V6L7 10zM16 9a4 4 0 010 6', inbox: 'M3 13l3-8h12l3 8v6H3zM3 13h5l1.500 3h5l1.500-3h5', left: 'M4 5v5h5M4.500 10a8 8 0 111 7', right: 'M20 5v5h-5M19.500 10a8 8 0 10-1 7'};
/** el('button.btn.main', {onclick}, 'text', child...) */
function el(kind, props, ...children) {
  const [tag, ...names] = kind.split('.'), e = document.createElement(tag);
  if (names.length) e.className = names.join(' ');
  Object.assign(e, props);
  e.append(...children.filter(c => c != null && c !== false));
  return e;
}

// ---------- dialogs ----------

function shade(kind, content, onBack) {
  const s = el('div.shade' + kind, {}, content);
  s.onclick = e => { if (e.target === s && onBack) onBack(); };
  document.body.append(s);
  s.offsetWidth; s.classList.add('in');
  return () => { s.classList.remove('in'); setTimeout(() => s.remove(), 250); };
}
/** Action list: options are [label, value, bad]. Resolves to the value, or null. */
const choose = (title, options) => new Promise(done => {
  const pick = v => { close(); done(v); };
  const close = shade('', el('div.sheet', {}, el('h2', {}, title),
    ...options.filter(Boolean).map(([label, value, bad]) => el('button' + (bad ? '.bad' : ''), {onclick: () => pick(value)}, label)),
    el('button', {onclick: () => pick(null)}, 'Cancel')), () => pick(null));
});
const card = (title, text, buttons, input) => new Promise(done => {
  const pick = v => { close(); done(v); };
  const body = el('form.card', {onsubmit: e => { e.preventDefault(); pick(buttons[buttons.length - 1][1]()); }}, el('h2', {}, title), text && el('p', {}, text), input,
    el('div.pair', {}, ...buttons.map(([label, value, look]) => el('button.btn' + look, {type: look.includes('main') ? 'submit' : 'button', onclick: look.includes('main') ? null : () => pick(value())}, label))));
  const close = shade('.middle', body);
  if (input) { input.focus(); input.select(); }
});
const say = (title, text = '') => card(title, text, [['OK', () => true, '.main']]);
const confirm = (title, text, yes, bad = true) => card(title, text, [['Cancel', () => false, ''], [yes, () => true, '.main' + (bad ? '.bad' : '')]]);
const ask = (title, text, value = '') => {
  const input = el('input', {value, autocapitalize: 'sentences', autocomplete: 'off', enterKeyHint: 'done'});
  input.setAttribute('aria-label', title);
  return card(title, text, [['Cancel', () => null, ''], ['OK', () => input.value.trim() || null, '.main']], input);
};

let working = false;                                    // a long job runs: previews wait
/** Run work(progress, signal) under a full-screen message. Errors are shown; resolves to undefined then. */
async function busy(text, work, {stop = false} = {}) {
  const label = el('div', {}, text), signal = {stopped: false};
  label.setAttribute('role', 'status');
  const button = stop && el('button', {onclick: () => { signal.stopped = true; button.disabled = true; button.textContent = 'Stopping...'; }}, 'Stop');
  const close = shade('.busy', el('i')); const box = document.body.lastChild; box.append(label); if (button) box.append(button);
  working = true;
  native.screen.keepAwake(true).catch(() => {});
  let error = null, result;
  try { result = await work(t => { label.textContent = t; }, signal); }
  catch (e) { error = e; native.log(`${text} failed: ${e && e.stack || e}`); }
  working = false;
  native.screen.keepAwake(false).catch(() => {});
  close();
  previews.run();
  if (error && !(error instanceof M.Stopped)) await say("That didn't work", error.message);
  return result;
}
/** For event handlers: show errors instead of losing them. One action at a time. */
let acting = false;
const act = fn => async (...a) => {
  if (acting) return;
  acting = true;
  try { await fn(...a); } catch (e) { native.log(`action failed: ${e && e.stack || e}`); await say("That didn't work", e.message); } finally { acting = false; }
};

// ---------- pictures for the lists and grids ----------

const stills = new Map();                               // path -> address of its first frame
async function still(path) {
  if (!stills.has(path)) stills.set(path, S.bytes(path).then(u8 => URL.createObjectURL(new Blob([M.firstFrame(u8)], {type: 'image/webp'}))));
  return stills.get(path);
}
const previews = {
  have: new Set(), queue: [], running: false,
  async load() { this.have = new Set((await files.list('previews')).map(f => f.name)); },
  /** Show previews/<name> in img when it exists; until then make() waits its turn. */
  show(img, name, make) {
    const set = () => { img.src = files.url('previews/' + name); };
    if (this.have.has(name)) return set();
    this.queue.push({img, name, make, set}); this.run();
  },
  async run() {
    if (this.running) return;
    this.running = true;
    while (this.queue.length && !working) {
      const job = this.queue.shift();
      if (!job.img.isConnected && !this.have.has(job.name)) continue;            // its screen is gone
      try {
        if (!this.have.has(job.name)) { const t = performance.now(); await files.write('previews/' + job.name, await job.make()); this.have.add(job.name);
          if (performance.now() - t > 1500) native.log(`preview ${job.name}: ${((performance.now() - t) / 1000).toFixed(1)} s`); }
        job.set();
      } catch (e) { native.log(`preview ${job.name} failed: ${e}`); }
      await new Promise(r => setTimeout(r, 15));
    }
    this.running = false;
  },
  async prune() {                                       // keep only previews of what still exists
    const used = new Set(store.packs.flatMap(p => p.stickers.map(s => stickerPreview(p, s))).concat(store.inbox.items.map(inboxPreview)));
    const old = [...this.have].filter(n => !used.has(n));
    if (old.length) { old.forEach(n => this.have.delete(n)); await files.remove(old.map(n => 'previews/' + n)); }
  },
};
const stickerPreview = (p, s) => `${p.id}__${s.file}`, inboxPreview = it => `inbox__${it.file}.webp`;

function picture(img, p, s) {
  const path = S.stickerPath(p, s);
  still(path).then(u => { if (!img.getAttribute('src')) img.src = u; }).catch(() => {});
  if (!p.animated) return;
  if ((s.src || '').endsWith('.gif')) previews.show(img, stickerPreview(p, s), async () =>
    M.preview(await S.fileBlob(S.dir(p) + s.src), s.crop || M.FULL, (s.rot90 || 0) * 90 + (s.fine || 0), true));
  else if (!s.src) img.src = files.url(path);
}

// ---------- navigation ----------

const stack = [], home = document.getElementById('stack');
/** One screen: {root, title(text), refresh, leave}. actions: [[label, fn], ...] on the right. */
function screen(title, {back = 'Packs', kind = ''} = {}) {
  const h1 = el('h1', {}, title), right = el('div.side'), body = el('section.screen' + kind), left = el('div.side', {}, back && el('button.back', {onclick: () => pop()}, back));
  body.append(el('header', {}, left, h1, right));
  const s = {root: body, refresh() {}, title: t => { h1.textContent = t; },
    actions: list => right.replaceChildren(...list.map(([label, fn]) => el('button', {onclick: act(fn)}, label)))};
  if (back) swipeBack(s);
  return s;
}
function push(s) {
  const under = stack[stack.length - 1];
  stack.push(s); s.root.classList.toggle('right', !!under); home.append(s.root);
  if (under) { s.root.offsetWidth; s.root.classList.remove('right'); under.root.inert = true; }
  s.refresh();
}
function pop() {
  if (stack.length < 2) return;
  const s = stack.pop(), under = stack[stack.length - 1];
  s.root.style.transform = ''; s.root.classList.remove('drag'); s.root.classList.add('right');
  setTimeout(() => s.root.remove(), 320);
  under.root.inert = false; under.refresh();
}
function swipeBack(s) {                                  // from the left edge, as in iOS apps
  // only this strip has a listener that can hold scrolling back, so the rest of the screen reacts at once
  const edge = el('div.edge'); s.root.append(edge);
  let x0 = null, y0, t0, moving;
  edge.addEventListener('touchstart', e => { const t = e.touches[0]; x0 = e.touches.length === 1 ? t.clientX : null; y0 = t.clientY; t0 = Date.now(); moving = false; }, {passive: true});
  edge.addEventListener('touchmove', e => {
    if (x0 === null) return;
    const dx = e.touches[0].clientX - x0, dy = e.touches[0].clientY - y0;
    if (!moving) { if (Math.abs(dy) > 12 && Math.abs(dy) > dx) { x0 = null; return; } if (dx < 8) return; moving = true; s.root.classList.add('drag'); }
    e.preventDefault(); s.root.style.transform = `translateX(${Math.max(0, dx)}px)`;
  }, {passive: false});
  const end = e => {
    if (!moving) { x0 = null; return; }
    moving = false; const dx = e.changedTouches[0].clientX - x0; x0 = null; s.root.classList.remove('drag');
    if (e.type === 'touchend' && (dx > innerWidth / 3 || dx / (Date.now() - t0) > .5)) pop(); else s.root.style.transform = '';
  };
  edge.addEventListener('touchend', end); edge.addEventListener('touchcancel', end);
}

// ---------- packs list ----------

function packsScreen() {
  const s = screen('Stickers', {back: '', kind: '.home'}), list = el('div.scroll');
  s.root.append(list);
  s.actions([['New', async () => { const p = await createPack(); if (p) push(packScreen(p)); }], ['Sync', async () => { if (await runSync()) push(inboxScreen()); }], ['Close', () => native.app.close()]]);
  // the backup's state, under the list
  const note = el('div.note'), watch = setInterval(async () => {
    if (document.hidden || working || stack[stack.length - 1] !== s) return;
    try { note.textContent = (await native.backup.info()).text; } catch (e) { clearInterval(watch); }
  }, 2000);
  s.refresh = () => {
    const n = store.inbox.items.length;
    list.replaceChildren(
      el('button.row', {onclick: () => push(inboxScreen())}, el('div.icon', {}, icon(ICONS.inbox)), el('div.text', {}, el('b', {}, 'Inbox'), el('small', {}, n ? 'New pins and shared files' : 'Empty')), n > 0 && el('span.count', {}, String(n))),
      ...store.packs.map(p => {
        const img = el('img', {alt: ''}), first = p.stickers[p.tray] || p.stickers[0], isNew = (p.sent ?? -1) !== (p.edit || 0);
        if (first) still(S.stickerPath(p, first)).then(u => { img.src = u; }).catch(() => {});
        return el('button.row', {onclick: () => push(packScreen(p))}, el('div.icon', {}, first && img),
          el('div.text', {}, el('b', {}, p.name), el('small', {}, statusOf(p))), isNew && el('span.dot'));
      }),
      ...(store.packs.length ? [] : [el('div.empty', {}, 'No packs yet. Tap New to make one, or Sync to get images from Pinterest.')]), note);
  };
  return s;
}
function statusOf(p) {
  const sent = (p.sent ?? -1) < 0 ? 'never sent' : p.sent === (p.edit || 0) ? 'sent' : 'changed since last send';
  return `${plural(p.stickers.length, (p.animated ? 'animated' : 'static') + ' sticker')} \u00b7 ${sent}`;
}
async function createPack(animated) {
  const name = await ask('New pack', 'Pack name, shown in WhatsApp');
  if (!name) return null;
  if (animated === undefined) { const r = await choose('Pack type', [['Static stickers', 'static'], ['Animated stickers (GIFs, videos)', 'animated']]); if (!r) return null; animated = r === 'animated'; }
  const publisher = store.settings.publisher || await ask('Publisher', 'Usually your name', 'Me');
  if (!publisher) return null;
  await S.setting('publisher', publisher);
  return S.newPack(name.slice(0, 128), publisher.slice(0, 128), animated);
}
/** Choose a pack, or make one. animated: only that type; except: not this one. */
async function destination(title, {animated, except} = {}) {
  const fit = store.packs.filter(p => p !== except && (animated === undefined || !!p.animated === animated));
  const p = await choose(title, [...fit.map(q => [`${q.name} (${q.stickers.length}${q.animated ? ', animated' : ''})`, q]), ['New pack...', 'new']]);
  return p === 'new' ? createPack(animated) : p;
}
/** The pack's free places for n stickers, after telling the user if they don't all fit. */
async function room(p, n) {
  const free = S.MAX - p.stickers.length;
  if (free <= 0) await say('That pack is full', 'WhatsApp packs hold up to 30 stickers.');
  else if (n > free) await say('Not enough room', `"${p.name}" has room for ${free} more. Only the first ${free} will go.`);
  return Math.max(0, Math.min(n, free));
}
async function runSync() {
  const r = await busy('Checking your Pinterest board...', sync, {stop: true});
  if (!r) return false;
  await say('Sync done', `${r.added ? plural(r.added, 'new image') + ' downloaded.' : 'No new pins.'}${r.failed ? ` ${r.failed} failed; the next sync tries again.` : ''} ${r.total} images on the board.`);
  return r.added > 0;
}
/** On a phone without any data: offer what the iCloud backup has. */
async function offerRestore() {
  const {files: saved} = await native.backup.check();
  if (!saved || !await confirm('Restore your packs?', 'Your iCloud backup has packs that are not on this phone.', 'Restore', false)) return;
  await busy('Restoring from iCloud...', async () => { await native.backup.restore(); await S.load(); });
  stack[0].refresh();
}

// ---------- grids ----------

function grid(cols) {
  const root = el('div.grid'), g = {root, picked: new Set(), selecting: false, onPick() {}, onTap() {},
    show(items) { root.style.setProperty('--cols', cols); root.replaceChildren(...items.map(({key, label, marks, load}) => {
      const img = el('img', {alt: '', decoding: 'async', loading: 'lazy'}), c = el('button.cell', {}, img, ...marks.map(m => el('span.mark.' + m, {}, icon(ICONS[m]))), el('span.mark.check', {}, icon(ICONS.check)));
      c.setAttribute('aria-label', label); c.dataset.key = key;
      c.onclick = () => { if (!g.selecting) return g.onTap(key); g.picked.has(key) ? g.picked.delete(key) : g.picked.add(key); g.paint(); };
      img.load = load; return c;
    })); root.querySelectorAll('img').forEach(i => i.load(i)); g.paint(); },
    paint() { for (const c of root.children) { const on = g.selecting && [...g.picked].some(k => String(k) === c.dataset.key); c.classList.toggle('on', on); g.selecting ? c.setAttribute('aria-pressed', on) : c.removeAttribute('aria-pressed'); } g.onPick(); }};
  return g;
}

// ---------- one pack ----------

function packScreen(p) {
  const s = screen(p.name), g = grid(4), info = el('div.info'), empty = el('div.empty', {}, 'No stickers yet. Tap Add stickers.');
  const normal = [el('button.btn', {onclick: act(add)}, 'Add stickers'), el('button.btn.main', {onclick: act(send)}, 'Send to WhatsApp')];
  const selecting = [el('button.btn.bad', {onclick: act(removePicked)}, 'Delete'), el('button.btn.main', {onclick: act(movePicked)}, 'Move to...')];
  const foot = el('footer');
  s.root.append(info, el('div.scroll', {}, g.root, empty), foot);
  const select = on => {
    g.selecting = on; g.picked.clear();
    s.actions(on ? [['All', () => { const all = g.picked.size === p.stickers.length; g.picked = new Set(all ? [] : p.stickers.keys()); g.paint(); }], ['Done', () => select(false)]]
      : [['Select', () => { if (p.stickers.length) select(true); }], ['More', more]]);
    foot.replaceChildren(...(on ? selecting : normal)); g.paint();
  };
  g.onPick = () => { info.textContent = g.selecting ? `${g.picked.size} selected` : statusOf(p); selecting.forEach(b => { b.disabled = !g.picked.size; }); };
  g.onTap = act(tapped);
  s.refresh = () => {
    s.title(p.name); empty.hidden = p.stickers.length > 0;
    g.show(p.stickers.map((st, i) => ({key: i, label: `Sticker ${i + 1} ${(st.emojis || []).join(' ')}`, marks: [i === (p.tray || 0) && 'star', st.sound && 'sound'].filter(Boolean), load: img => picture(img, p, st)})));
  };
  select(false);

  async function add() {
    if (p.stickers.length >= S.MAX) return say('This pack is full', 'WhatsApp packs hold up to 30 stickers.');
    const from = await choose('Add stickers', [['From Photos', 'photos'], [`Video from Photos (${p.animated ? 'up to 10 s' : 'first frame and sound'})`, 'video'], ['Paste a copied cut-out', 'paste']]);
    let picked = [];
    if (from === 'photos') picked = await native.photos.pick({limit: S.MAX - p.stickers.length});
    if (from === 'video') { const v = await native.photos.pickVideo({maxSeconds: 10}); if (v) picked = [{...v, video: true}]; }
    if (from === 'paste') { const c = await native.clipboard.getImage(); if (!c) return say('Nothing to paste', 'In Photos, touch and hold the subject of a photo, tap Copy, then come back and choose Paste.'); picked = [c]; }
    if (!picked.length) return;
    await busy('Adding...', async (progress, signal) => {
      for (const [i, f] of picked.entries()) {
        if (signal.stopped) break;
        progress(`Adding sticker ${i + 1} of ${picked.length}...`);
        let blob, sound = null;
        if (f.video) { const v = await S.openVideo(f.path); blob = v.blob; if (v.sound) { sound = 'tmp/sound.opus'; await files.write(sound, v.sound); } } else blob = await S.fileBlob(f.path);
        await S.addSticker(p, blob, sound);
        await files.remove(f.path);
      }
    }, {stop: picked.length > 1});
    s.refresh();
  }
  async function send() { await busy('Sending to WhatsApp...', () => S.sendPack(p)); s.refresh(); }
  async function more() {
    const r = await choose(p.name, [['Rename pack', 'name'], ['Change publisher', 'publisher'], p.animated && ['Re-encode all', 'encode'], ['Send as a new copy', 'copy'], ['WhatsApp ID', 'id'], ['Delete pack', 'delete', true]]);
    if (r === 'name') { const n = await ask('Pack name', 'Shown in WhatsApp', p.name); if (n) { p.name = n.slice(0, 128); await S.changed(p); } }
    if (r === 'publisher') { const n = await ask('Publisher', '', p.publisher); if (n) { p.publisher = n.slice(0, 128); await S.setting('publisher', p.publisher); await S.changed(p); } }
    if (r === 'copy' && await confirm('Send as a new copy?', 'WhatsApp will add this as a separate pack. Remove the old copy afterwards in WhatsApp (Stickers > Edit).', 'Send', false)) { p.copy = (p.copy || 0) + 1; await S.savePack(p); return send(); }
    if (r === 'encode') await reencode();
    if (r === 'id') {
      const {now, old, options} = await S.idInfo(p);
      const was = old ? `The old app had: copy ${old.copy || 0}, sent ${old.sent ?? -1}, edit ${old.edit || 0}.` : 'The old app has no record of this pack.';
      const pick = await choose(`Sent to WhatsApp as\n${now}\n\n${was}\n\nTap an ID to send the pack with it. If WhatsApp offers to add the pack, cancel there and try another.`, options.map(o => [o.id, o]));
      if (pick) { await S.setId(p, pick); return send(); }
    }
    if (r === 'delete' && await confirm(`Delete "${p.name}"?`, 'Its stickers are deleted from this app. Packs already in WhatsApp stay there until you remove them there.', 'Delete')) { await S.deletePack(p); return pop(); }
    if (r) s.refresh();
  }
  async function reencode() {
    const todo = S.toReencode(p);
    if (!todo.length) return say('Nothing to re-encode', 'Every GIF sticker in this pack already uses the current quality settings.');
    if (!await confirm(`Re-encode ${plural(todo.length, 'sticker')}?`, 'Makes them again from their originals. You can stop and continue later.', 'Re-encode', false)) return;
    let done = 0, failed = 0; const t0 = Date.now();
    await busy('Re-encoding...', async (progress, signal) => {
      for (const [i, st] of todo.entries()) {
        if (signal.stopped) break;
        progress(`Re-encoding sticker ${i + 1} of ${todo.length}...${i ? `\nAbout ${Math.ceil((Date.now() - t0) / i * (todo.length - i) / 60000)} min left` : ''}`);
        try { await S.remake(p, st, {crop: st.crop || [...M.FULL], rot90: st.rot90 || 0, fine: st.fine || 0}, signal); done++; }
        catch (e) { if (e instanceof M.Stopped) break; failed++; native.log(`re-encode ${st.file} failed: ${e}`); }
      }
    }, {stop: true});
    await say(done + failed < todo.length ? 'Stopped' : 'Finished', `${done} of ${todo.length} done.${failed ? ` ${failed} failed and stayed as they were.` : ''}`);
  }
  async function tapped(i) {
    const st = p.stickers[i]; if (!st) return;
    const emoji = (st.emojis && st.emojis.length ? st.emojis : [S.EMOJI]).join(' ');
    const r = await choose(`Sticker ${i + 1}`, [['Edit image', 'edit'], [`Change emoji (${emoji})`, 'emoji'], ['Move to another pack', 'move'], ['Use as pack icon', 'icon'], st.sound && ['Remove sound', 'sound'], ['Delete sticker', 'delete', true]]);
    if (r === 'edit') { const src = await M.openImage(await S.fileBlob(S.dir(p) + (st.src || st.file))); return push(editScreen(p, st, src)); }
    if (r === 'emoji') { const t = await ask('Emoji', 'Up to 3 emoji, separated by spaces. Used for search in WhatsApp.', emoji); if (t) { st.emojis = t.split(/\s+/).slice(0, 3); await S.changed(p); } }
    if (r === 'move') await move([i]);
    if (r === 'icon') { p.tray = i; await S.changed(p); }
    if (r === 'sound') await S.removeSound(p, st);
    if (r === 'delete' && await confirm('Delete this sticker?', '', 'Delete')) await S.deleteStickers(p, [i]);
    if (r) s.refresh();
  }
  async function move(indexes) {
    const q = await destination(`Move ${plural(indexes.length, 'sticker')} to`, {animated: !!p.animated, except: p});
    const n = q ? await room(q, indexes.length) : 0;
    if (n) await S.moveStickers(p, indexes.slice(0, n), q);
    return n > 0;
  }
  const pickedOnes = () => [...g.picked].sort((a, b) => a - b);
  async function movePicked() { if (await move(pickedOnes())) { select(false); s.refresh(); } }
  async function removePicked() {
    if (!await confirm(`Delete ${plural(g.picked.size, 'sticker')}?`, "This can't be undone.", 'Delete')) return;
    await S.deleteStickers(p, pickedOnes()); select(false); s.refresh();
  }
  return s;
}

// ---------- inbox ----------

function inboxScreen(selected = []) {
  const s = screen('Inbox'), g = grid(3), info = el('div.info'), empty = el('div.empty', {}, 'Nothing new. Tap Sync to check your Pinterest board.');
  const buttons = [el('button.btn', {onclick: act(dismiss)}, 'Dismiss'), el('button.btn.main', {onclick: act(add)}, 'Add to pack')];
  s.root.append(info, el('div.scroll', {}, g.root, empty), el('footer', {}, ...buttons));
  s.actions([['Sync', async () => { await runSync(); s.refresh(); }], ['More', more]]);
  g.selecting = true; g.picked = new Set(selected);
  g.onPick = () => { info.textContent = store.inbox.items.length ? `${plural(store.inbox.items.length, 'image')} \u00b7 ${g.picked.size} selected` : ''; buttons.forEach(b => { b.disabled = !g.picked.size; }); };
  const picked = () => store.inbox.items.filter(it => g.picked.has(it.key));
  s.refresh = () => {
    const items = store.inbox.items, keys = new Set(items.map(it => it.key));
    g.picked = new Set([...g.picked].filter(k => keys.has(k))); empty.hidden = items.length > 0;
    g.show(items.map((it, i) => ({key: it.key, label: `Image ${i + 1}`, marks: [it.animated && 'play', it.sound && 'sound'].filter(Boolean),
      load: img => previews.show(img, inboxPreview(it), async () => M.preview(await S.fileBlob(S.inboxPath(it)), M.FULL, 0, false))})));
  };
  async function add() {
    let its = picked(); const p = await destination(`Add ${plural(its.length, 'image')} to`);
    if (!p) return;
    its = its.slice(0, await room(p, its.length));
    if (!its.length) return;
    await busy('Adding...', async (progress, signal) => {
      for (const [i, it] of its.entries()) {
        if (signal.stopped) break;
        progress(`Adding ${i + 1} of ${its.length} to ${p.name}...`);
        await S.addSticker(p, await S.fileBlob(S.inboxPath(it)), it.sound && S.inboxPath({file: it.sound}));
        await S.removeFromInbox([it]);
      }
    }, {stop: its.length > 1});
    s.refresh();
  }
  async function dismiss() {
    const its = picked();
    if (await confirm(`Dismiss ${plural(its.length, 'image')}?`, "They're removed from the inbox and won't come back on sync.", 'Dismiss')) { await S.removeFromInbox(its, true); s.refresh(); }
  }
  async function more() {
    const r = await choose('Inbox', [['Select all', 'all'], ['Clear selection', 'none'], ['Change board link', 'board'], ['Bring back dismissed images', 'back']]);
    if (r === 'all') { g.picked = new Set(store.inbox.items.map(it => it.key)); g.paint(); }
    if (r === 'none') { g.picked.clear(); g.paint(); }
    if (r === 'board') { const u = await ask('Pinterest board', 'The full board link (pinterest.com/user/board, not a pin.it short link)', store.settings.board_url || S.BOARD); if (u) { parseBoard(u); await S.setting('board_url', u); } }
    if (r === 'back') { const n = store.inbox.dismissed.length; if (!n) return say('Nothing dismissed yet'); await S.bringBack(); await say('Done', `The next sync will download the ${plural(n, 'dismissed image')} again.`); }
  }
  return s;
}

// ---------- editor ----------

function editScreen(p, st, src) {
  const s = screen('Edit image', {back: 'Cancel', kind: '.editor'}), view = el('canvas'), img = src instanceof M.Gif ? src.draw(0) : src;
  let crop = [...(st.crop || M.FULL)], rot90 = (st.rot90 || 0) % 4, fine = st.fine || 0, square = false, drag = null;
  const slider = el('input', {type: 'range', min: -45, max: 45, step: 1, value: fine}), deg = el('button.deg'), sq = el('button.btn', {}, 'Square');
  slider.setAttribute('aria-label', 'Straighten'); view.setAttribute('aria-label', 'Crop area');
  const turn = (label, d, by) => { const b = el('button', {onclick: () => {
    const [a, c, e, f] = crop; crop = by > 0 ? [1 - f, a, 1 - c, e] : [c, 1 - e, f, 1 - a]; rot90 = (rot90 + by + 4) % 4; update(); }}, icon(d)); b.setAttribute('aria-label', label); return b; };
  s.root.append(view, el('div.turn', {}, turn('Turn left', ICONS.left, -1), slider, deg, turn('Turn right', ICONS.right, 1)),
    el('footer', {}, sq, el('button.btn', {onclick: () => { crop = [...M.FULL]; rot90 = fine = 0; update(); }}, 'Reset'), el('button.btn.main', {onclick: act(save)}, 'Save')));
  slider.oninput = () => { fine = +slider.value; update(); };
  deg.onclick = () => { fine = 0; update(); };
  sq.onclick = () => { square = !square; sq.classList.toggle('main', square); sq.setAttribute('aria-pressed', square); update(); };

  const angle = () => rot90 * 90 + fine, limit = (v, a, b) => Math.max(a, Math.min(b, v));
  function place() {                                    // where the turned picture is on screen
    const w = view.clientWidth, h = view.clientHeight, [bw, bh] = M.turnedSize(img.width, img.height, angle()), k = Math.min((w - 44) / bw, (h - 44) / bh);
    return {w, h, bw, bh, k, x: (w - bw * k) / 2, y: (h - bh * k) / 2, pw: bw * k, ph: bh * k};
  }
  /** Make r square in pixels. The corner opposite m stays where it is. */
  function squared(r, m, {bw, bh}) {
    const side = Math.min(Math.max((r[2] - r[0]) * bw, (r[3] - r[1]) * bh), (m.includes('l') ? r[2] : 1 - r[0]) * bw, (m.includes('t') ? r[3] : 1 - r[1]) * bh);
    m.includes('l') ? r[0] = r[2] - side / bw : r[2] = r[0] + side / bw;
    m.includes('t') ? r[1] = r[3] - side / bh : r[3] = r[1] + side / bh;
    return r;
  }
  function update() {
    if (square) { const q = place(), w = (crop[2] - crop[0]) * q.bw, h = (crop[3] - crop[1]) * q.bh, side = Math.min(w, h), cx = (crop[0] + crop[2]) / 2, cy = (crop[1] + crop[3]) / 2;
      crop = [cx - side / 2 / q.bw, cy - side / 2 / q.bh, cx + side / 2 / q.bw, cy + side / 2 / q.bh]; }
    slider.value = fine; deg.textContent = `${fine > 0 ? '+' : ''}${fine}\u00b0`; paint();
  }
  function paint() {
    const d = devicePixelRatio || 1, q = place(), x = view.getContext('2d');
    if (!q.w || !q.h) return;
    if (view.width !== Math.round(q.w * d) || view.height !== Math.round(q.h * d)) { view.width = Math.round(q.w * d); view.height = Math.round(q.h * d); }
    x.setTransform(d, 0, 0, d, 0, 0); x.clearRect(0, 0, q.w, q.h);
    x.fillStyle = '#48504b'; x.fillRect(q.x, q.y, q.pw, q.ph);                    // shows transparent areas
    x.save(); x.translate(q.x + q.pw / 2, q.y + q.ph / 2); x.rotate(angle() * Math.PI / 180); x.drawImage(img, -img.width * q.k / 2, -img.height * q.k / 2, img.width * q.k, img.height * q.k); x.restore();
    const cx = q.x + crop[0] * q.pw, cy = q.y + crop[1] * q.ph, cw = (crop[2] - crop[0]) * q.pw, ch = (crop[3] - crop[1]) * q.ph;
    x.fillStyle = 'rgb(0 0 0/.6)'; x.beginPath(); x.rect(q.x, q.y, q.pw, q.ph); x.rect(cx, cy, cw, ch); x.fill('evenodd');
    x.strokeStyle = 'rgb(255 255 255/.35)'; x.lineWidth = 1; x.beginPath();
    for (const t of [1 / 3, 2 / 3]) { x.moveTo(cx + cw * t, cy); x.lineTo(cx + cw * t, cy + ch); x.moveTo(cx, cy + ch * t); x.lineTo(cx + cw, cy + ch * t); }
    x.stroke(); x.strokeStyle = '#fff'; x.lineWidth = 2; x.strokeRect(cx, cy, cw, ch); x.fillStyle = '#fff';
    for (const a of [cx, cx + cw]) for (const b of [cy, cy + ch]) { x.beginPath(); x.arc(a, b, 9, 0, 7); x.fill(); }
  }
  view.onpointerdown = e => {
    if (drag) return;
    const q = place(), x = e.offsetX, y = e.offsetY, L = q.x + crop[0] * q.pw, T = q.y + crop[1] * q.ph, R = q.x + crop[2] * q.pw, B = q.y + crop[3] * q.ph;
    const near = Object.entries({tl: [L, T], tr: [R, T], bl: [L, B], br: [R, B]}).map(([m, [a, b]]) => [Math.max(Math.abs(x - a), Math.abs(y - b)), m]).sort((a, b) => a[0] - b[0])[0];
    const m = near[0] <= 34 ? near[1] : x > L && x < R && y > T && y < B ? 'move' : null;
    if (m) { drag = {m, x, y, r: [...crop], id: e.pointerId}; view.setPointerCapture(e.pointerId); }
  };
  view.onpointermove = e => {
    if (!drag || e.pointerId !== drag.id) return;
    const q = place(), dx = (e.offsetX - drag.x) / q.pw, dy = (e.offsetY - drag.y) / q.ph, mw = Math.min(1, 32 / q.bw), mh = Math.min(1, 32 / q.bh); let r = [...drag.r];
    if (drag.m === 'move') { const w = r[2] - r[0], h = r[3] - r[1], x = limit(r[0] + dx, 0, 1 - w), y = limit(r[1] + dy, 0, 1 - h); r = [x, y, x + w, y + h]; }
    else {
      drag.m.includes('l') ? r[0] = limit(r[0] + dx, 0, r[2] - mw) : r[2] = limit(r[2] + dx, r[0] + mw, 1);
      drag.m.includes('t') ? r[1] = limit(r[1] + dy, 0, r[3] - mh) : r[3] = limit(r[3] + dy, r[1] + mh, 1);
      if (square) r = squared(r, drag.m, q);
    }
    crop = r; paint();
  };
  view.onpointerup = view.onpointercancel = () => { drag = null; };
  new ResizeObserver(paint).observe(view);
  s.refresh = update;
  async function save() {
    const ok = await busy(p.animated ? 'Saving animation...' : 'Saving...', async () => { await S.remake(p, st, {crop: crop.map(v => +v.toFixed(5)), rot90, fine}); return true; });
    if (ok) pop();
  }
  return s;
}

// ---------- shared files, start ----------

async function importShared() {
  const shared = await native.share.take();
  if (!shared.length) return;
  const keys = [], errors = [];
  await busy('Importing...', async progress => {
    for (const [i, f] of shared.entries()) {
      progress(`Importing ${i + 1} of ${shared.length}...`);
      try {
        const u8 = (await S.bytes(f.path)).subarray(0, 12), text = String.fromCharCode(...u8), brand = text.slice(8, 12), key = `shared_${Date.now()}_${i}`;
        if (u8[0] === 0x1A && u8[1] === 0x45) throw new Error("WebM videos aren't supported by iOS");
        const isVideo = text.slice(4, 8) === 'ftyp' ? !/^(hei|hev|mif1|msf1|avi)/.test(brand) : /^(moov|mdat|wide|free|skip)$/.test(text.slice(4, 8));
        if (isVideo) {
          let path = f.path;
          if (!/\.(mov|mp4|m4v)$/i.test(path)) { path += brand === 'qt  ' ? '.mov' : '.mp4'; await files.move(f.path, path); }          // iOS goes by the extension
          const v = await S.openVideo(path); await S.addToInbox(key, v.blob, v.sound); await files.remove(path);
        } else { await S.addToInbox(key, await S.fileBlob(f.path)); await files.remove(f.path); }
        keys.push(key);
      } catch (e) { errors.push(e.message); native.log(`shared file failed: ${e}`); }
    }
  });
  if (errors.length) await say(`Could not import ${errors.length} of ${shared.length}`, errors[0]);
  if (keys.length) push(inboxScreen(keys));
}

(async () => {
  const t = performance.now();
  try {
    await Promise.all([S.load(), previews.load()]);
    push(packsScreen());
    native.log(`started in ${Math.round(performance.now() - t)} ms (page ${Math.round(performance.now())} ms), ${store.packs.length} packs, ${store.inbox.items.length} in inbox`);
    if (!store.packs.length && !store.inbox.items.length) await offerRestore();
    await importShared();
    setTimeout(() => previews.prune().catch(e => native.log('prune: ' + e)), 4000);
  } catch (e) { native.log(`start failed: ${e && e.stack || e}`); await say('The app could not start', e.message); }
})();
