"""
Web Host: runs web apps (HTML + JavaScript) on iPhone inside Pythonista 3, and gives them
native calls through one JavaScript API, `native.*`.

FEATURES
  - Launcher: lists every web app installed next to the host. Tap one to open it.
  - Opens one app directly when launched with its folder name (home-screen icons).
  - Native calls for the page: files, photos, videos, clipboard, HTTP without CORS, opening other
    apps, files shared from other apps, keeping the screen on, a log. See native.js for the API.
  - Runs on a computer too, for trying apps in a normal browser (see DESKTOP).

A WEB APP
  A folder next to this one (myapps/<app>/ on the phone, apps/<app>/ in the repo) with app.json:
    name            shown in the launcher
    main            first page, default index.html
    native          groups of calls it may use: photos, clipboard, http, media, open, share, import
                    (files, screen, log and app are always allowed)
    hosts           domains it may reach with native.http (subdomains included)
    open_urls       URL prefixes it may open in other apps
    receives_files  true: files shared to the host go to this app
    import_from     {label: folder under Documents} it may copy into its own data (read only)
  Its pages load the API with <script src="../../host/native.js"></script>.

LAUNCHING
  pythonista3://myapps/web-host/web_host.py?action=run&root=icloud                      launcher
  pythonista3://myapps/web-host/web_host.py?action=run&root=icloud&argv=<app folder>    one app
  Use them in a Shortcuts "Open URLs" action. There is no title bar: apps have their own Close
  button; a two-finger swipe down closes any of them.
  Sharing: a shortcut with "Run Pythonista Script" (this script, Input Files = Shortcut Input, Run
  in Pythonista on), shown in the share sheet.

STORAGE (Pythonista's local storage, ~/Documents/WebApps/)
  data/<app>/          the only files a page can reach. tmp/ in it is emptied at every start.
  data/<app>/debug.log native.log() lines
  incoming/<app>/      shared files the app has not taken yet
  code/<app>/          local copies of the app's own files (opening files in iCloud takes about
                       a second each); refreshed at launch when size or date differ
  debug.log            the host's own log: launch steps, calls that fail, slow calls

HOW IT WORKS
  - A small HTTP server on 127.0.0.1 with a random port serves the pages, their data and the
    native calls. Every address starts with a random token made at each launch, and requests with
    another Host header are refused, so other apps and websites can't use it.
      /<token>/                     launcher
      /<token>/host/native.js       the API
      /<token>/<app>/app/<file>     the app's own files
      /<token>/<app>/data/<path>    GET, PUT: its data
      /<token>/<app>/call/<name>    POST {id, args}: a native call
      /<token>/<app>/wait/<id>      POST: goes on waiting for one
  - Files travel as plain HTTP bodies: no base64 and no eval_js.
  - Calls run on their own threads, never on the main one. A call that takes long (a picker waiting for
    the user) answers "pending" after WAIT seconds and the page asks again, because the web
    view gives up on silent requests after a minute. Repeating a call with the same id returns the
    same job, so the page can retry safely.
  - iOS takes the server's socket away while Pythonista is suspended. keep_serving notices the time
    gap and opens the same port again; the page can also ask for it with app://wake.
  - Taps: native.js clicks buttons and links itself when the finger lifts, instead of waiting for
    the browser's click, and logs the timing of the first 40 taps ("tap:" lines in the app's
    debug.log). native_ios.quick_touches stops the views around the page from delaying touches.
  - The web view only opens addresses of this server.
  - Native code is in native_ios.py (the phone) and native_desktop.py (stand-ins).

DESKTOP
  python3 web_host.py --desktop [--port N] [--data DIR] [--photos DIR]
  Prints the launcher's address. Pickers return the files in --photos; videos need ffmpeg; the
  clipboard is saved to <data>/pasteboard/.
"""
import importlib.util
import json
import mimetypes
import os
import re
import secrets
import shutil
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
APPS_DIR = os.path.dirname(HERE)
BASE = os.path.join(os.path.expanduser('~'), 'Documents', 'WebApps')
DOCUMENTS = os.path.join(os.path.expanduser('~'), 'Documents')
WAIT = 20                                        # seconds before a call answers "pending"
ALWAYS = {'files', 'screen', 'log', 'app'}
TYPES = {'.js': 'text/javascript', '.mjs': 'text/javascript', '.wasm': 'application/wasm',
         '.webp': 'image/webp', '.json': 'application/json', '.opus': 'audio/ogg',
         '.heic': 'image/heic', '.svg': 'image/svg+xml', '.css': 'text/css', '.html': 'text/html'}


def log(msg, path=None):
    """Append to a log and flush it, so it survives a crash."""
    try:
        path = path or os.path.join(BASE, 'debug.log')
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'a', encoding='utf-8') as f:
            f.write('%s %s\n' % (time.strftime('%m-%d %H:%M:%S'), msg))
            f.flush()
            os.fsync(f.fileno())
    except Exception:
        pass


def safe_join(root, rel):
    """root/rel, refusing anything that would leave root."""
    root = os.path.realpath(root)
    path = os.path.realpath(os.path.join(root, str(rel).lstrip('/')))
    if path != root and not path.startswith(root + os.sep):
        raise CallError('Not allowed: %s' % rel, 'forbidden')
    return path


def read_json(path, default=None):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default


class CallError(Exception):
    """An error meant for the page: message for the user, code for the program."""

    def __init__(self, message, code='error'):
        Exception.__init__(self, message)
        self.code = code


# =====================================================================
# Web apps
# =====================================================================

class WebApp(object):
    def __init__(self, folder):
        self.folder = folder
        self.source = os.path.join(APPS_DIR, folder)
        self.code = os.path.join(BASE, 'code', folder)
        self.data = os.path.join(BASE, 'data', folder)
        self.incoming = os.path.join(BASE, 'incoming', folder)
        self.info = {}
        self.ready = False
        self.lock = threading.Lock()

    def refresh_code(self):
        """Bring the local copy of the app's files up to date. Unchanged files aren't opened."""
        t0, names = time.time(), []
        for top, dirs, files in os.walk(self.source):
            dirs[:] = [d for d in dirs if not d.startswith('.')]
            names += [os.path.relpath(os.path.join(top, f), self.source)
                      for f in files if not f.startswith('.')]
        index = os.path.join(BASE, 'code', self.folder + '.json')
        known, now = read_json(index, {}), {}

        def one(name):
            src, dst = os.path.join(self.source, name), os.path.join(self.code, name)
            st = os.stat(src)
            stamp = [st.st_size, st.st_mtime]
            if known.get(name) != stamp or not os.path.exists(dst):
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copyfile(src, dst + '.tmp')
                os.replace(dst + '.tmp', dst)
                return name, stamp, 1
            return name, stamp, 0
        copied = 0
        with ThreadPoolExecutor(8) as pool:
            for name, stamp, n in pool.map(one, names):
                now[name] = stamp
                copied += n
        for name in set(known) - set(now):
            try:
                os.remove(os.path.join(self.code, name))
            except OSError:
                pass
        if now != known:
            with open(index, 'w', encoding='utf-8') as f:
                json.dump(now, f)
        log('%s: %d files, %d copied in %.1f s' % (self.folder, len(names), copied, time.time() - t0))

    def prepare(self):
        with self.lock:
            if self.ready:
                return self
            os.makedirs(self.code, exist_ok=True)
            self.refresh_code()
            self.info = read_json(os.path.join(self.code, 'app.json'), {})
            tmp = os.path.join(self.data, 'tmp')
            shutil.rmtree(tmp, ignore_errors=True)
            os.makedirs(tmp, exist_ok=True)
            self.ready = True
            return self

    def path(self, rel):
        return safe_join(self.data, rel)

    def new_tmp(self, ext=''):
        """(absolute path, path as the page knows it) of a new temporary file."""
        rel = 'tmp/%s%s' % (secrets.token_hex(8), ext)
        full = self.path(rel)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        return full, rel

    def log(self, msg):
        log(msg, os.path.join(self.data, 'debug.log'))


def find_apps():
    apps = {}
    for name in sorted(os.listdir(APPS_DIR)):
        if re.match(r'^[A-Za-z0-9_-]+$', name) and os.path.exists(os.path.join(APPS_DIR, name, 'app.json')):
            apps[name] = WebApp(name)
    return apps


# =====================================================================
# Native calls that need no iOS code
# =====================================================================

def entry(path, name):
    st = os.stat(path)
    return {'name': name, 'size': st.st_size, 'mtime': st.st_mtime, 'dir': os.path.isdir(path)}


def files_list(app, dir=''):
    root = app.path(dir)
    try:
        names = sorted(os.listdir(root))
    except (FileNotFoundError, NotADirectoryError):
        return []
    out = []
    for n in names:
        try:
            out.append(entry(os.path.join(root, n), n))
        except OSError:
            pass                                 # deleted just now
    return out


def not_root(app, path):
    full = app.path(path)
    if full == os.path.realpath(app.data):
        raise CallError('Not allowed: the whole data folder', 'forbidden')
    return full


def files_remove(app, paths):
    for p in [paths] if isinstance(paths, str) else paths:
        full = not_root(app, p)
        if os.path.isdir(full):
            shutil.rmtree(full, ignore_errors=True)
        else:
            try:
                os.remove(full)
            except FileNotFoundError:
                pass


def files_move(app, src, dst):
    a, b = not_root(app, src), not_root(app, dst)
    os.makedirs(os.path.dirname(b), exist_ok=True)
    shutil.move(a, b)


def files_copy(app, src, dst):
    a, b = app.path(src), not_root(app, dst)
    os.makedirs(os.path.dirname(b), exist_ok=True)
    shutil.copyfile(a, b)


def import_source(app, label):
    rel = (app.info.get('import_from') or {}).get(label)
    if not rel:
        raise CallError('Not in app.json import_from: %s' % label, 'forbidden')
    return safe_join(DOCUMENTS, rel)


def import_info(app, label):
    """Whether the folder exists, and what is at its top."""
    root = import_source(app, label)
    return {'exists': os.path.isdir(root), 'names': sorted(os.listdir(root)) if os.path.isdir(root) else []}


def import_copy(app, label, dst):
    """Copy the folder to dst in the app's data, replacing it. The source is only read. The
    copy is finished before the old folder goes."""
    root, full = import_source(app, label), not_root(app, dst)
    part, old = full + '.partial', full + '.old'
    for p in (part, old):
        shutil.rmtree(p, ignore_errors=True)
    shutil.copytree(root, part)
    if os.path.exists(full):
        os.replace(full, old)
    os.replace(part, full)
    shutil.rmtree(old, ignore_errors=True)
    return {'files': sum(len(f) for _, _, f in os.walk(full))}


def allowed_host(app, url):
    parts = urlsplit(url)
    host = (parts.hostname or '').lower()
    return parts.scheme == 'https' and any(
        host == h or host.endswith('.' + h) for h in app.info.get('hosts') or [])


def http_request(app, url, method='GET', params=None, headers=None, cookies=None, body=None,
                 saveTo=None, append=False, timeout=60):
    """An HTTP request made by Python: no CORS, any header. Returns {status, url, headers, text}, or
    with saveTo writes the body to that file and returns {status, url, headers, size}."""
    import requests                              # slow to import, so only when needed
    from urllib.parse import urljoin
    for _ in range(6):
        if not allowed_host(app, url):
            raise CallError('Address not in app.json hosts: %s' % url, 'forbidden')
        r = requests.request(method, url, params=params, headers=headers, cookies=cookies,
                             data=body.encode('utf-8') if isinstance(body, str) else body,
                             timeout=timeout, allow_redirects=False)
        if not (r.is_redirect and r.headers.get('location')):
            break
        url, params = urljoin(r.url, r.headers['location']), None
    else:
        raise CallError('Too many redirects', 'http')
    out = {'status': r.status_code, 'url': r.url, 'headers': dict(r.headers)}
    if saveTo and r.ok:
        full = not_root(app, saveTo)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, 'ab' if append else 'wb') as f:
            f.write(r.content)
        out['size'] = len(r.content)
    else:
        out['text'] = r.text
    return out


def share_take(app):
    """Move the shared files that are waiting into tmp/ and return them. They leave the waiting
    folder first, so a file that crashes the app isn't tried again at every launch."""
    out = []
    try:
        names = sorted(os.listdir(app.incoming))
    except OSError:
        return out
    for n in names:
        if n.endswith('.tmp'):
            continue
        full, rel = app.new_tmp(os.path.splitext(n)[1].lower())
        os.replace(os.path.join(app.incoming, n), full)
        out.append({'path': rel, 'name': n, 'size': os.path.getsize(full)})
    return out


def save_shared(app, items):
    """Put shared files (paths or bytes) in the app's waiting folder. Returns how many."""
    os.makedirs(app.incoming, exist_ok=True)
    n, done = 0, set()
    for it in items:
        if isinstance(it, str):
            if it.startswith('file://'):
                it = unquote(urlsplit(it).path)
            if it in done or not os.path.isfile(it):
                continue
            done.add(it)
        elif not isinstance(it, (bytes, bytearray)):
            continue
        ext = os.path.splitext(it)[1].lower() if isinstance(it, str) else ''
        dst = os.path.join(app.incoming, '%d_%02d%s' % (int(time.time() * 1000), n, ext))
        if isinstance(it, str):
            shutil.copyfile(it, dst + '.tmp')
        else:
            with open(dst + '.tmp', 'wb') as f:
                f.write(it)
        os.replace(dst + '.tmp', dst)
        n += 1
    log('shared: %d of %d item(s) saved for %s' % (n, len(items), app.folder))
    return n


CALLS = {
    'files.list': files_list, 'files.remove': files_remove, 'files.move': files_move,
    'files.copy': files_copy,
    'import.info': import_info, 'import.copy': import_copy,
    'http.request': http_request, 'share.take': share_take,
    'log.write': lambda app, text: app.log(str(text)[:4000]),
}


# =====================================================================
# Server
# =====================================================================

class Job(object):
    """One native call, running on its own thread."""

    def __init__(self, app, name, args):
        self.done = threading.Event()
        self.result = None
        self.finished = None

        def work():
            t0 = time.time()
            try:
                group = name.split('.')[0]
                if name not in CALLS:
                    raise CallError('No such native call: %s' % name, 'unknown')
                if group not in ALWAYS and group not in (app.info.get('native') or []):
                    raise CallError('Not in app.json native: %s' % group, 'forbidden')
                self.result = {'ok': CALLS[name](app, **(args or {}))}
            except CallError as e:
                self.result = {'error': str(e), 'code': e.code}
            except Exception as e:
                self.result = {'error': str(e) or repr(e), 'code': 'error'}
                log('%s %s failed: %r' % (app.folder, name, e))
            if time.time() - t0 > 2:
                log('%s %s took %.1f s' % (app.folder, name, time.time() - t0))
            self.finished = time.time()
            self.done.set()
        threading.Thread(target=work, daemon=True).start()


class Host(object):
    def __init__(self, port=0):
        self.apps = find_apps()
        self.token = secrets.token_urlsafe(16)
        self.jobs, self.lock = {}, threading.Lock()
        self.port, self.httpd, self.closed = port, None, False
        self.on_navigate = None
        self.start()

    @property
    def root(self):
        return 'http://127.0.0.1:%d/%s/' % (self.port, self.token)

    def app_url(self, folder):
        app = self.apps[folder].prepare()
        return self.root + '%s/app/%s' % (folder, app.info.get('main') or 'index.html')

    def start(self):
        """Open the port, or open it again after iOS took it away."""
        with self.lock:
            if self.closed:
                return
            old, self.httpd = self.httpd, None
            if old:
                try:
                    old.socket.close()
                except Exception:
                    pass
            for attempt in range(20):
                try:
                    self.httpd = ThreadingHTTPServer(('127.0.0.1', self.port), handler_for(self))
                    break
                except OSError as e:
                    if attempt == 19:
                        log('server: cannot open port %d: %r' % (self.port, e))
                        raise
                    time.sleep(0.1)
            self.httpd.daemon_threads = True
            self.port = self.httpd.server_address[1]
            httpd = self.httpd

        def serve():
            try:
                httpd.serve_forever(poll_interval=0.5)
            except Exception as e:                # its socket was closed under it
                if not self.closed and self.httpd is httpd:
                    log('server stopped: %r' % e)
        threading.Thread(target=serve, daemon=True).start()

    def alive(self):
        import socket
        try:
            socket.create_connection(('127.0.0.1', self.port), 1).close()
            return True
        except OSError:
            return False

    def wake(self):
        if not self.closed and not self.alive():
            log('server: opening port %d again' % self.port)
            self.start()

    def keep_serving(self):
        """After a suspension (seen as a jump in time) check that the port still answers."""
        last = time.time()
        while not self.closed:
            time.sleep(0.5)
            now = time.time()
            if now - last > 3:
                try:
                    self.wake()
                except Exception as e:
                    log('server: wake failed: %r' % e)
            last = now

    def job(self, app, name, args, job_id):
        with self.lock:
            for k in [k for k, j in self.jobs.items() if j.finished and time.time() - j.finished > 300]:
                del self.jobs[k]
            if job_id not in self.jobs:
                self.jobs[job_id] = Job(app, name, args)
            return self.jobs[job_id]

    def close(self):
        self.closed = True
        httpd = self.httpd
        if httpd:
            def stop():
                try:
                    httpd.shutdown()
                    httpd.server_close()
                except Exception:
                    pass
            threading.Thread(target=stop, daemon=True).start()


LAUNCHER = """<!doctype html><html><head><meta charset="utf-8"><title>Web apps</title>
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<style>:root{color-scheme:light dark}body{font:17px -apple-system,system-ui,sans-serif;margin:0;
padding:calc(max(env(safe-area-inset-top),var(--inset-top,0px)) + 24px) 20px 40px;background:Canvas;color:CanvasText}
h1{font-size:32px;margin:0 0 20px}a,button{display:block;width:100%;box-sizing:border-box;padding:18px;margin:0 0 10px;
border:0;border-radius:14px;background:color-mix(in srgb,CanvasText 8%,Canvas);color:inherit;font:inherit;
text-align:left;text-decoration:none}button{background:none;text-align:center;opacity:.6}</style>
<script src="host/native.js"></script></head><body><h1>Web apps</h1>%s
<button onclick="native.app.close()">Close</button></body></html>"""


def handler_for(host):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, *a):
            pass

        def reply(self, status, body=b'', kind='application/json', cache=False):
            if not isinstance(body, bytes):
                body = json.dumps(body).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', kind)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'max-age=31536000, immutable' if cache else 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(body)

        def send_path(self, path, cache):
            """A file, or the part of it the browser asks for (media players need parts)."""
            try:
                size = os.path.getsize(path)
                f = open(path, 'rb')
            except (OSError, IsADirectoryError):
                return self.reply(404, {'error': 'No such file'})
            with f:
                ext = os.path.splitext(path)[1].lower()
                kind = TYPES.get(ext) or mimetypes.guess_type(path)[0] or 'application/octet-stream'
                start, end, status = 0, size - 1, 200
                m = re.match(r'bytes=(\d*)-(\d*)$', self.headers.get('Range') or '')
                if m and (m.group(1) or m.group(2)) and size:
                    if m.group(1):
                        start = int(m.group(1))
                        end = min(int(m.group(2)), end) if m.group(2) else end
                    else:
                        start = max(0, size - int(m.group(2)))
                    if start > end:
                        return self.reply(416, {'error': 'Bad range'})
                    status = 206
                self.send_response(status)
                self.send_header('Content-Type', kind + ('; charset=utf-8' if kind.startswith('text/') else ''))
                self.send_header('Content-Length', str(end - start + 1))
                self.send_header('Accept-Ranges', 'bytes')
                self.send_header('X-Content-Type-Options', 'nosniff')
                self.send_header('Cache-Control', 'max-age=31536000, immutable' if cache else 'no-store')
                if status == 206:
                    self.send_header('Content-Range', 'bytes %d-%d/%d' % (start, end, size))
                self.end_headers()
                if self.command == 'HEAD':
                    return
                f.seek(start)
                left = end - start + 1
                while left > 0:
                    chunk = f.read(min(left, 256 * 1024))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)

        def handle_request(self):
            try:
                self.route()
            except (BrokenPipeError, ConnectionResetError):
                self.close_connection = True
            except CallError as e:
                self.close_connection = True
                self.reply(403, {'error': str(e), 'code': e.code})
            except Exception as e:
                log('server: %s failed: %r' % (self.command, e))
                self.close_connection = True
                try:
                    self.reply(500, {'error': str(e)})
                except Exception:
                    pass

        do_GET = do_HEAD = do_PUT = do_POST = handle_request

        def route(self):
            if self.headers.get('Host') != '127.0.0.1:%d' % host.port:
                self.close_connection = True
                return self.reply(403, {'error': 'Forbidden'})
            parts = unquote(urlsplit(self.path).path).lstrip('/').split('/', 3)
            if not secrets.compare_digest(parts[0].encode('utf-8'), host.token.encode('utf-8')):
                self.close_connection = True
                return self.reply(403, {'error': 'Forbidden'})
            parts = parts[1:]
            reading = self.command in ('GET', 'HEAD')
            if parts in ([], ['']) and reading:
                import html
                rows = ''.join('<a href="open/%s">%s</a>' % (f, html.escape(
                    (read_json(os.path.join(a.source, 'app.json'), {}) or {}).get('name') or f))
                    for f, a in host.apps.items())
                return self.reply(200, (LAUNCHER.replace('%s', rows or '<p>No web apps here yet.</p>'))
                                  .encode('utf-8'), 'text/html; charset=utf-8')
            if parts == ['host', 'native.js'] and reading:
                return self.send_path(os.path.join(HERE, 'native.js'), False)
            if len(parts) == 2 and parts[0] == 'open' and parts[1] in host.apps and reading:
                url = host.app_url(parts[1])
                self.send_response(302)
                self.send_header('Location', url)
                self.send_header('Content-Length', '0')
                self.end_headers()
                return
            # The launcher itself has only the "app" calls.
            if len(parts) == 3 and parts[0] == 'host':
                app = LauncherApp
            elif len(parts) == 3 and parts[0] in host.apps:
                app = host.apps[parts[0]].prepare()
            else:
                return self.reply(404, {'error': 'Not found'})
            area, rest = parts[1], parts[2]
            if area == 'app' and reading and app is not LauncherApp:
                return self.send_path(safe_join(app.code, rest), False)
            if area == 'data' and app is not LauncherApp:
                if reading:
                    return self.send_path(app.path(rest), not rest.endswith(('.json', '.log')))
                if self.command == 'PUT':
                    return self.put(app, rest)
            if self.command == 'POST' and area in ('call', 'wait'):
                body = json.loads(self.rfile.read(int(self.headers.get('Content-Length') or 0)) or b'{}')
                if area == 'call':
                    job = host.job(app, rest, body.get('args'), str(body['id']))
                else:
                    job = host.jobs.get(rest)
                    if job is None:
                        return self.reply(200, {'error': 'The call was lost', 'code': 'lost'})
                if not job.done.wait(WAIT):
                    return self.reply(200, {'pending': True})
                return self.reply(200, job.result)
            self.close_connection = True
            self.reply(404, {'error': 'Not found'})

        def put(self, app, rest):
            path = not_root(app, rest)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            left, tmp = int(self.headers['Content-Length']), path + '.%s.tmp' % secrets.token_hex(4)
            try:
                with open(tmp, 'wb') as f:
                    while left > 0:
                        chunk = self.rfile.read(min(left, 256 * 1024))
                        if not chunk:
                            raise IOError('The upload was cut off')
                        f.write(chunk)
                        left -= len(chunk)
                os.replace(tmp, path)            # complete or not at all
            finally:
                if os.path.exists(tmp):
                    os.remove(tmp)
            self.reply(200, {'ok': True})
    return Handler


class LauncherApp(object):
    folder, info = 'launcher', {}
    log = staticmethod(lambda msg: log('launcher: ' + msg))


# =====================================================================
# Start
# =====================================================================

def load_native(name):
    """Run a native_*.py file next to this one afresh. (A plain import would keep the old
    version until Pythonista is closed.) It gets this module's namespace as `host`."""
    spec = importlib.util.spec_from_file_location('web_host_' + name, os.path.join(HERE, name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    mod.CallError, mod.log = CallError, log
    spec.loader.exec_module(mod)
    CALLS.update(mod.CALLS)
    return mod


def main_ios():
    ios = load_native('native_ios')
    args = sys.argv[1:]
    del sys.argv[1:]                             # so a rerun can't use them again
    apps = find_apps()
    chosen = next((a for a in args if a in apps), None)
    files = [a for a in args if a not in apps]
    takers = [f for f, a in apps.items()
              if (read_json(os.path.join(a.source, 'app.json'), {}) or {}).get('receives_files')]
    taker = chosen if chosen in takers else (takers[0] if takers else None)
    if ios.in_share_sheet():
        items = ios.shared_items(files)
        n = save_shared(apps[taker], items) if taker else 0
        return ios.finish_share_sheet(n)
    if files and taker and save_shared(apps[taker], files):
        chosen = taker
    ios.wait_for_pythonista()
    host = Host()
    log('launch: %s, port %d' % (chosen or 'launcher', host.port))
    threading.Thread(target=host.keep_serving, daemon=True).start()
    ios.show(host, host.app_url(chosen) if chosen else host.root)


def main_desktop(argv):
    global BASE, DOCUMENTS
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--desktop', action='store_true')
    ap.add_argument('--port', type=int, default=0)
    ap.add_argument('--data', default=os.path.join(os.path.expanduser('~'), '.web-host'))
    ap.add_argument('--photos', default='')
    o = ap.parse_args(argv)
    BASE = os.path.abspath(o.data)
    DOCUMENTS = os.path.join(BASE, 'documents')
    desk = load_native('native_desktop')
    desk.PHOTOS, desk.PASTEBOARD = o.photos, os.path.join(BASE, 'pasteboard')
    host = Host(o.port)
    print(host.root, flush=True)
    while True:
        time.sleep(3600)


if __name__ == '__main__':
    if '--desktop' in sys.argv:
        main_desktop(sys.argv[1:])
    else:
        main_ios()
