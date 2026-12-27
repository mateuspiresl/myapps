/* New pins from a public Pinterest board, with the same calls its website makes (no login). */
import {store, BOARD, addToInbox, saveInbox, openVideo, fileBlob} from './store.js';

const AGENT = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1';
const HEADERS = {Accept: 'application/json, text/javascript, */*, q=0.01', 'X-Requested-With': 'XMLHttpRequest', 'X-APP-VERSION': 'a89153f',
  'X-Pinterest-AppState': 'active', 'X-Pinterest-PWS-Handler': 'www/[username].js', 'User-Agent': AGENT};

export function parseBoard(url) {
  const m = /^https?:\/\/(?:[a-z]+\.)?pinterest\.[a-z.]+\/([^/?#]+)\/([^/?#]+)/.exec(url.trim());
  if (!m) throw new Error('That is not a Pinterest board link.');
  return {username: m[1], slug: m[2]};
}
async function get(options) {
  const r = await native.http.request({headers: {'User-Agent': AGENT}, ...options});
  if (r.status >= 400) throw new Error('Pinterest answered ' + r.status);
  return r;
}
const imagesOf = pin => {
  const slots = pin.carousel_data && pin.carousel_data.carousel_slots;
  if (slots && slots.length) return slots.map(s => { const [size, image] = Object.entries(s.images)[0]; return image.url.replace(`/${size}/`, '/originals/'); });
  const orig = pin.images && pin.images.orig;
  return orig && orig.url ? [orig.url] : [];
};
function videoOf(pin) {
  const lists = [pin.videos && pin.videos.video_list];
  for (const page of (pin.story_pin_data && pin.story_pin_data.pages) || []) for (const b of page.blocks || []) lists.push(b.video && b.video.video_list);
  for (const list of lists.filter(Boolean)) {
    const all = Object.values(list), mp4 = all.filter(v => /\.mp4$/.test(v.url || '')).sort((a, b) => (b.width || 0) - (a.width || 0))[0];
    const best = mp4 || all.find(v => /\.m3u8$/.test(v.url || ''));
    if (best) return {url: best.url, ms: best.duration};
  }
  return null;
}
async function boardPins(url) {
  const cookies = {csrftoken: Array.from(crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2, '0')).join('')};
  const api = async (name, options) => JSON.parse((await get({url: `https://www.pinterest.com/resource/${name}Resource/get/`, headers: HEADERS, cookies,
    params: {data: JSON.stringify({options}), source_url: ''}})).text);
  const board = (await api('Board', {...parseBoard(url), field_set_key: 'detailed'})).resource_response.data;
  const pins = [], options = {board_id: board.id, field_set_key: 'react_grid_pin', prepend: false, bookmarks: null};
  for (;;) {
    const answer = await api('BoardFeed', options), found = answer.resource_response.data;
    for (const pin of Array.isArray(found) ? found : found.results || []) {
      if ((pin.type || 'pin') !== 'pin') continue;
      imagesOf(pin).forEach((image, i) => pins.push({key: i ? `${pin.id}_${i}` : String(pin.id), image, video: i ? null : videoOf(pin)}));
    }
    const mark = answer.resource && answer.resource.options && answer.resource.options.bookmarks;
    if (!mark || !mark[0] || mark[0] === '-end-' || mark[0].startsWith('Y2JOb25lO')) return pins;
    options.bookmarks = mark;
  }
}

/** HLS: a playlist of pieces, joined into one file. Pinterest lists one file many times, by byte range. */
async function joinPlaylist(url, saveTo) {
  const lines = (await get({url})).text.split('\n').map(l => l.trim()), pieces = new Set();
  for (const l of lines) { const map = /^#EXT-X-MAP:.*URI="([^"]+)"/.exec(l); if (map) pieces.add(map[1]); else if (l && l[0] !== '#') pieces.add(l); }
  let first = true;
  for (const p of pieces) { await get({url: new URL(p, url).href, saveTo, append: !first}); first = false; }
}
async function fetchVideo({url, ms}, name) {
  const video = `tmp/${name}.mp4`, sound = `tmp/${name}.m4a`; let audio = null;
  if (/\.m3u8$/.test(url)) {
    const lines = (await get({url})).text.split('\n').map(l => l.trim()), sizes = [];
    lines.forEach((l, i) => {
      if (l.startsWith('#EXT-X-MEDIA') && l.includes('TYPE=AUDIO')) audio = audio || (/URI="([^"]+)"/.exec(l) || [])[1];
      if (l.startsWith('#EXT-X-STREAM-INF')) sizes.push([+(/RESOLUTION=(\d+)/.exec(l) || [0, 0])[1], lines.slice(i + 1).find(x => x && x[0] !== '#')]);
    });
    sizes.sort((a, b) => a[0] - b[0]);
    const best = sizes.filter(s => s[0] <= 720).pop() || sizes[0];
    await joinPlaylist(best ? new URL(best[1], url).href : url, video);
    if (audio) await joinPlaylist(new URL(audio, url).href, sound);
  } else await get({url, saveTo: video});
  try { return await openVideo(video, audio && sound, Math.min(10, (ms || 10000) / 1000)); }
  finally { await native.files.remove([video, sound]); }
}

/** Download pins never seen before into the inbox. Resolves to {total, added, failed}. */
export async function sync(progress, signal) {
  const box = store.inbox;
  progress('Checking your Pinterest board...');
  const pins = await boardPins(store.settings.board_url || BOARD), seen = new Set(box.seen), gifs = new Set(box.gifs), videos = new Set(box.videos);
  // pins stored as stills by older versions of the Python app are fetched once more
  const isNew = pins.filter(p => !seen.has(p.key) || (/\.gif$/i.test(p.image) && !gifs.has(p.key)) || (p.video && !videos.has(p.key)));
  let added = 0, failed = 0;
  for (const [i, pin] of isNew.entries()) {
    if (signal.stopped) break;
    progress(`Downloading ${i + 1} of ${isNew.length}${pin.video ? ' (video)' : ''}...`);
    try {
      if (pin.video) { const v = await fetchVideo(pin.video, 'pin_' + i); await addToInbox(pin.key, v.blob, v.sound); }
      else {
        const tmp = `tmp/pin_${i}`;
        await get({url: pin.image, saveTo: tmp});
        await addToInbox(pin.key, await fileBlob(tmp));
        await native.files.remove(tmp);
      }
    } catch (e) { native.log(`sync: ${pin.key} failed: ${e}`); failed++; continue; }      // tried again next time
    if (!seen.has(pin.key)) box.seen.push(pin.key);
    if (/\.gif$/i.test(pin.image)) box.gifs.push(pin.key);
    if (pin.video) box.videos.push(pin.key);
    added++;
    await saveInbox();                                 // after every pin, so stopping loses nothing
  }
  return {total: pins.length, added, failed};
}
