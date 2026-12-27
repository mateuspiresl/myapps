/* Web Host's API for web apps: window.native. Every call returns a promise and rejects with an
   Error whose .code says what happened (cancelled pickers resolve to [] or null).
   Paths are relative to the app's own data folder.

   files.url(path)                     address of a file, for <img>, fetch...
   files.list(dir)                     [{name, size, mtime, dir}]
   files.read(path)                    ArrayBuffer, or null if there is no such file
   files.readJSON(path, fallback)
   files.write(path, blob | buffer | string), files.writeJSON(path, value)
   files.remove(path | [paths]), files.move(src, dst), files.copy(src, dst)
   photos.pick({limit, maxSide})       [{path, name, size, width, height}] GIFs keep their original file;
                                       other photos arrive as JPEG, or PNG if transparent
   photos.pickVideo({maxSeconds})      {path, size} or null; iOS shows its trim screen
   media.videoToGif({path, fps, maxSide, maxSeconds})     {path, frames, seconds}
   media.audioPcm({path, rate, maxSeconds})   {path, rate, samples} 16-bit mono; null: no sound
   media.iconPng({path, size})         {path, size}: first frame as a small square PNG
   clipboard.getImage()                {path} or null
   clipboard.setData({type, path})     puts a file on the pasteboard under a custom type
   http.request({url, method, params, headers, cookies, body, saveTo, append})
                                       {status, url, headers, text} or, with saveTo, {..., size}
   open.url(url)                       opens another app
   share.take()                        [{path, name, size}] files shared to this app
   backup.info()                       {text}: its state in words
   backup.check()                      {files} a restore would bring; 0 if this phone has data
   backup.restore()                    {files}; only when this phone has no data (see backup in web_host.py)
   outside.readJSON({label, path})     a JSON file from another folder, or null (see read_from in web_host.py)
   screen.keepAwake(on)
   log(text)                           adds a line to the app's debug.log
   app.home(), app.close()             back to the launcher; close the web view
   app.insets()                        {top, bottom}, also set as --inset-top / --inset-bottom in CSS */
(() => {
  const parts = location.pathname.split('/');          // ['', token, app, 'app', ...]
  const root = `/${parts[1]}/`;
  const app = parts[2] && parts[3] === 'app' ? parts[2] : 'host';
  const base = root + app + '/';
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const encode = path => String(path).split('/').map(encodeURIComponent).join('/');

  // iOS closes the server's port while the app is suspended. A request that finds it closed asks
  // for it to be opened again and repeats.
  let waking = 0;
  const wake = () => {
    if (Date.now() - waking < 1000) return;
    waking = Date.now();
    const f = document.createElement('iframe');
    f.hidden = true;
    f.src = 'app://wake';
    document.documentElement.append(f);
    setTimeout(() => f.remove(), 500);
  };
  const request = async (path, options) => {
    for (let n = 0; ; n++) {
      try { return await fetch(base + path, options); }
      catch (e) {
        if (n >= 30) throw Object.assign(new Error('Lost contact with the app. Close it and open it again.'), {code: 'offline'});
        if (n) wake();
        await sleep(300);
      }
    }
  };
  let count = 0;
  const session = Math.random().toString(36).slice(2);
  const call = async (name, args) => {
    const id = `${session}-${++count}`;
    const post = (path, body) => request(path, {method: 'POST', body: JSON.stringify(body)}).then(r => r.json());
    let r = await post('call/' + name, {id, args: args || {}});
    while (r.pending) r = await post('wait/' + id, {});
    if ('error' in r) throw Object.assign(new Error(r.error), {code: r.code});
    return r.ok;
  };

  const files = {
    url: path => base + 'data/' + encode(path),
    list: (dir = '') => call('files.list', {dir}),
    async read(path) {
      const r = await request('data/' + encode(path));
      if (r.status === 404) return null;
      if (!r.ok) throw new Error('Could not read ' + path);
      return r.arrayBuffer();
    },
    async readJSON(path, fallback = null) {
      const data = await files.read(path);
      if (!data) return fallback;
      try { return JSON.parse(new TextDecoder().decode(data)); } catch (e) { return fallback; }
    },
    async write(path, data) {
      const body = data instanceof Blob ? data : new Blob([data]);
      const r = await request('data/' + encode(path), {method: 'PUT', body});
      if (!r.ok) throw new Error('Could not save ' + path);
    },
    writeJSON: (path, value) => files.write(path, JSON.stringify(value, null, 1)),
    remove: paths => call('files.remove', {paths}),
    move: (src, dst) => call('files.move', {src, dst}),
    copy: (src, dst) => call('files.copy', {src, dst}),
  };
  const group = (name, calls) => Object.fromEntries(calls.map(c => [c, args => call(`${name}.${c}`, args)]));
  window.native = {
    call, files,
    photos: group('photos', ['pick', 'pickVideo']),
    media: group('media', ['videoToGif', 'audioPcm', 'iconPng']),
    clipboard: group('clipboard', ['getImage', 'setData']),
    http: group('http', ['request']),
    share: group('share', ['take']),
    outside: group('outside', ['readJSON']),
    backup: group('backup', ['info', 'check', 'restore']),
    open: {url: url => call('open.url', {url})},
    screen: {keepAwake: on => call('screen.keepAwake', {on})},
    log: text => call('log.write', {text: String(text)}).catch(() => {}),
    app: {home: () => { location.href = root; }, close: () => call('app.close'), insets: () => call('app.insets')},
  };
  // Taps. iOS may hold a click back for about a third of a second, in case a second tap follows. So
  // a button is clicked here as soon as the finger lifts, and the late click is dropped, wherever
  // the page has moved to by then. Listeners are passive: scrolling never waits for them.
  const passive = {passive: true, capture: true};
  let touch = null, handled = 0, scrolled = 0, samples = 0;
  addEventListener('scroll', () => { scrolled = performance.now(); }, passive);
  addEventListener('touchstart', e => {
    const t = e.touches[0], now = performance.now();
    touch = e.touches.length === 1 && now - scrolled > 120 ? {x: t.clientX, y: t.clientY, now, sent: now - e.timeStamp, target: e.target} : null;
  }, passive);
  addEventListener('touchmove', e => {
    const t = e.touches[0];
    if (touch && Math.hypot(t.clientX - touch.x, t.clientY - touch.y) > 10) touch = null;
  }, passive);
  addEventListener('touchcancel', () => { touch = null; }, passive);
  addEventListener('touchend', e => {
    const t = touch, now = performance.now(), button = t && t.target.closest && t.target.closest('button, a[href]');
    touch = null;
    if (!button || !button.isConnected || now - t.now > 600) return;
    handled = now;
    if (!button.disabled) button.click();
    if (samples++ < 40) {                              // where the time goes, for the log
      const ran = performance.now(), late = now - e.timeStamp;
      requestAnimationFrame(() => setTimeout(() => native.log(`tap: down arrived after ${Math.round(t.sent)} ms, held ${Math.round(now - t.now)}, `
        + `up arrived after ${Math.round(late)}, action ${Math.round(ran - now)}, next frame ${Math.round(performance.now() - ran)}`)));
    }
  }, passive);
  for (const kind of ['mousedown', 'mouseup', 'click']) addEventListener(kind, e => {
    if (!e.isTrusted || !handled || performance.now() - handled > 1200) return;
    e.preventDefault(); e.stopImmediatePropagation();
    if (kind === 'click') { if (samples <= 40) native.log(`tap: the browser's own click came ${Math.round(performance.now() - handled)} ms later`); handled = 0; }
  }, true);

  window.addEventListener('error', e => native.log(`page error: ${e.message} (${e.filename}:${e.lineno})`));
  window.addEventListener('unhandledrejection', e => native.log(`page error: ${e.reason && e.reason.stack || e.reason}`));
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) request('call/log.write', {method: 'HEAD'}).catch(() => {});   // wakes the server early
  });
  native.app.insets().then(i => {
    for (const side of ['top', 'bottom']) document.documentElement.style.setProperty('--inset-' + side, (i[side] || 0) + 'px');
  }).catch(() => {});
})();
