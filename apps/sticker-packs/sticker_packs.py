"""
Sticker Packs: make and manage WhatsApp sticker packs on iPhone with Pythonista 3.

Static, animated and sound stickers, synced from a Pinterest board, picked from Photos
or shared from other apps (images, GIFs, videos), edited on the phone, and handed to
WhatsApp through its official iOS API (the same pasteboard hand-off real sticker apps
use). One file, no other apps.
Home of the code: apps/sticker-packs/ in the apps repo; the phone gets new versions with
the Update Apps script (apps/pythonista-updater/).
Keep this header in step with the code: describe what the app does now (no change log).

FEATURES
  Packs list (start screen)
    - First row: "Inbox (N new)". Then each pack: icon, sticker count,
      a play mark for animated packs, a dot when changed since the last send.
    - New: asks the name, then Static or Animated (GIFs); the publisher is asked
      once and remembered. Sync: checks the Pinterest board (see below).
  Pack screen
    - Grid where GIFs and animated stickers play in a loop. A star marks the pack
      icon; a speaker marks stickers with sound.
    - Add stickers: From Photos (native iOS picker, multi-select, GIFs keep all frames),
      Video from Photos (one at a time, trimmed to 10 s in the picker; keeps its sound; a
      static pack gets the first frame) or Paste a copied cut-out (subject lifted in the
      Photos app, then Copy). New stickers always show the whole image, here and from the
      inbox, with no framing question; Edit image crops them later.
    - Send to WhatsApp. More: rename, change publisher, Send as a new copy
      (new identifier, for when WhatsApp won't update a pack), Copy what's sent to
      WhatsApp (as text, images and sounds shortened), delete pack. Animated packs
      also have Re-encode all: makes every GIF sticker again from its original with the
      current encoder settings, with progress, time left and Stop. Stickers already made
      with them are skipped, so a stopped or crashed run continues where it was.
    - Select: multi-select, then Move to... or Delete; All toggles everything.
    - Tap a sticker: Edit image, Change emoji (up to 3, for WhatsApp search),
      Move to another pack (same type only, or a new pack), Use as pack icon,
      Remove sound, Delete sticker.
  Edit image
    - Crop box (drag corners to resize, inside to move), Square lock, rotate 90
      left/right, slider to straighten +-45 degrees in 1 degree steps (tap the
      angle to zero it), Reset, Save. Non-destructive: every sticker keeps its
      original, so crops can be widened again. Animated stickers are edited on
      the first frame and re-rendered on every frame.
  Share from other apps
    - Images, GIFs and videos (first 10 s, with sound), one or several. They land in the
      inbox already selected: tap Add to pack. Animated WebP comes in as a still; WebM can't
      be read.
    - Shortcut (opens the app at once): Shortcuts app > new shortcut, "Show in Share Sheet"
      on, receiving Images, Media and Files; one action, Run Pythonista Script, with this
      script, Input Files = Shortcut Input and Run in Pythonista on.
    - Without the shortcut: share sheet > Run Pythonista Script > this script. It only saves
      the files; they are imported the next time the app opens.
  Inbox (new pins and shared files)
    - Sync downloads only pins never seen before from the board (default
      https://www.pinterest.com/mateusplpl/stickers/, changeable under More).
      Images are kept at most 1024 px; GIFs stay animated (GIF badge); video
      pins become a 15 fps GIF plus an Opus sound (speaker badge).
    - Tap to select, then Add to pack (pick a pack) or Dismiss
      (never comes back). More: select all, clear selection, change board link,
      bring back dismissed images.
  Sending
    - Checks 3-30 stickers, builds the 96 px tray icon from the starred sticker,
      puts the pack on the pasteboard and opens whatsapp://stickerPack.
  Launching
    - Lives in Pythonista's iCloud at myapps/sticker-packs/ (installed and updated by
      Update Apps). Home-screen icon: Shortcuts app > Open URLs >
      pythonista3://myapps/sticker-packs/sticker_packs.py?action=run&root=icloud
      Not an ?exec= URL: that freezes a copy and breaks __file__.
    - When the link starts Pythonista from closed, the script can run before Pythonista's own
      screen is up. wait_for_pythonista holds our screen back until it is (first run only) and
      logs each "launch:" step, so a crash there shows how far it got.

STORAGE (Pythonista's local storage, ~/Documents/StickerPacksData/StickerPacks/; not in iCloud,
where opening any file took over a second. A copy is kept there as a backup, see below)
  <pack_id>/pack.json  {id, name, publisher, animated, tray, edit, sent, copy, seq, created,
                        stickers: [{file, src, crop, rot90, fine, emojis, sound,
                        enc}]}
    file: 512x512 WebP sent to WhatsApp. src: original (<n>_src.jpg/png/gif), crop is
    [x0, y0, x1, y1] as 0-1 fractions of the rotated original; rot90 (0-3) and fine
    (degrees) give the rotation. enc: the ENCODING an animated sticker was made with. sound: <n>_sound.opus. File names never repeat (seq),
    so cached thumbnails stay valid. "Sent" means sent == edit; changed() bumps edit.
    WhatsApp identifier: id, plus _c<copy> after "Send as a new copy".
  _inbox/inbox.json    {items: [{key, file, added, animated, sound}], seen, dismissed, gifs, videos}
    seen stops re-downloads; gifs and videos force one re-fetch of pins stored as stills
    by older syncs.
  settings.json        publisher, board_url
  ../incoming/         shared files waiting to be imported (.tried: import started)
  ../debug.log         one line per risky step, flushed to disk (survives crashes);
                       timing and peak-memory figures on encoding steps; timings of
                       every startup step, pack icons, grid loading and slow previews.
  ../debug.log and ../previews/ sit one level up, in StickerPacksData/. previews/ holds the
  grid previews (max 200 MB, safe to delete: they are made again when needed).
  iCloud backup: StickerPacks/ next to the script (in iCloud) is kept as a copy of the local
  data by the Backup class, a few seconds after each change and at launch. One way, local to
  iCloud: edits made there are not read. Its state shows under the packs list;
  ../backed_up.json remembers what was copied. For one phone: a second device would overwrite it.
  Restore: with no local data (new phone, Pythonista reinstalled), the first launch copies the
  iCloud folder back (copy_from_icloud).

WHATSAPP RULES THE CODE FOLLOWS (re-check https://raw.githubusercontent.com/
WhatsApp/stickers/main/iOS/README.md when changing sending or encoding)
  - The hand-off follows WhatsApp's sample app (iOS/WAStickersThirdParty/Interoperability.swift):
    setItems:options: with localOnly and a 60 s expiration, then the link, on the main thread. If that
    fails, plain setData. ios_app_store_link is optional: people who get a sticker can open it.
  - Pasteboard type net.whatsapp.third-party.sticker-pack, JSON {identifier, name,
    publisher, tray_image (base64 PNG 96x96, <=50 KB), animated_sticker_pack,
    stickers: [{image_data (base64 WebP), emojis, sound_data (optional)}]}.
  - 3-30 stickers, all 512x512 WebP, never static and animated in one pack.
    Static <= 100 KB. Animated <= 500 KB, frames >= 8 ms, <= 10 s; a still in an
    animated pack is sent as 2 identical frames. 16 px transparent margin.
  - Sounds (WhatsApp iOS 2.26.48.23+): Ogg Opus (preferred) or .m4a without an edit
    list, <= 256 KB on iOS, <= 10 s, mono, normal loudness, no Ogg granule gaps (a
    bad sound rejects the whole pack). Static and animated stickers may have sounds.
  - Re-sending the same identifier may not update a pack on iOS, hence "new copy".

PINTEREST (public boards, no login; same calls as gallery-dl)
  - BoardResource (slug, username) gives the board id; BoardFeedResource pages through
    pins with bookmarks until '-end-' or 'Y2JOb25lO...'. Needs the XHR headers in
    PIN_HEADERS and a random csrftoken cookie.
  - Images: images.orig (carousels: carousel_data slots, size folder -> /originals/).
    Videos: story_pin_data pages' video_list V_HLSV3_MOBILE (.m3u8) or videos.video_list.
    Each HLS media playlist points at one fMP4 file (video .cmfv, audio .cmfa, byte
    ranges), so each is downloaded once and read by AVFoundation as .mp4 / .m4a.

HOW IT WORKS (main pieces)
  Images      open_image (Pillow, else iOS decoding for WebP/HEIC; animated GIFs keep
              .sticker_raw), to_square, render_sticker, rotated, add_sticker,
              move_sticker, delete_sticker_files.
  Animated    pick_frames (which frames to keep for a target fps), sticker_frames (<=10 s,
              about 15 fps, short clips up to 30 frames), ANIM_TRIES (quality, then
              share-of-frames ladder), mux_animated_webp (builds VP8X+ANIM+ANMF from single
              frames), encode_animated, to_reencode, reencode_sticker. Raise ENCODING when a
              change makes better stickers, so Re-encode all picks up the older ones.
  Encoding    Pillow here can't write WebP, so WebEncoder runs @jsquash/webp 1.5.0
              (libwebp in WebAssembly, SIMD build when supported) in a hidden web view,
              and opus-recorder 8.0.5 (libopus worker) for sounds.
  Video       fetch_pin_video, video_frames (AVAssetImageGenerator), video_pcm
              (AVAssetReader, 48 kHz mono 16-bit), normalize_pcm, check_ogg_opus,
              video_to_gif (any video file -> GIF + sound), import_video_pin, load_video.
  Sharing     App.import_shared: save_shared copies the script's arguments (Shortcuts passes
              Input Files as paths in sys.argv) to incoming/, take_shared and
              import_shared_file move them to the inbox under "shared_" keys.
              save_from_share_sheet is the share-sheet run (little memory: copies only).
  Threads     start_thread: ends quietly when another script starts, because Pythonista then
              clears this script's globals. Copies and backups continue on the next launch.
  Picker      PHPickerViewController with a delegate class; assets are read by local id
              with Pythonista's photos module (needs Full Access). Videos use
              UIImagePickerController (pick_video), which gives a file without completion
              blocks and has a trim screen; it needs no photo access.
  UI          PacksView, PackView, InboxView, EditView + CropCanvas, GridWeb (web view
              grid, taps come back as app:// links), Busy overlay, choose() dialog.
  Grid        GridWeb.render loads a page of empty cells. The page's want() names the images
              to load next (visible stills, visible animations, other stills) and
              GridWeb.load_images, on its own thread, answers with put(). Cells come from
              sticker_cell and inbox_cell.

OPTIMIZATIONS AND WHY (keep them)
  - Animated speed: frames are encoded in up to 4 workers at once (one per core; the page
    itself takes over if workers fail), with libwebp method 2 and no alpha filtering: 2-3x
    faster than method 3 for ~0.3 dB. The size at each quality is predicted from 8 sample
    frames, and the first guess jumps straight to a likely quality; encodes are cached per
    frame and quality. Frame handoff uses PNG compress_level=1.
    A 512 px frame takes ~12 ms on one desktop core. The log line of each animation has the
    ms per encode, the workers and a "js test": under ~50 ms the web view compiles its
    code, 100+ ms that it only interprets it, which makes everything 10x slower or worse.
  - Memory: iOS closes Pythonista without a traceback when memory runs out (random
    crashes mid-encode). So frames stay as PNG data URLs in the encoder page and are
    decoded one per worker; the encoder page reloads every 5 animations (wasm
    memory only grows); sticker_frames is lazy, so Python holds one full-size frame at a
    time; grid animations are small copies (make_preview: 180 px, about 10 fps), only for
    cells on screen.
  - Data stays in local storage: in iCloud every open() cost about 1.2 s, whatever the size.
  - Startup reads only pack.json files, inbox.json and one folder listing; icons follow
    after the list shows. No sticker file is read before that. requests is imported on
    first use (LazyRequests). mark() times each step; log_startup writes them in one line.
  - Grids never read files on the main thread or put all images in the page's HTML: with many
    animated stickers that was tens of MB per open, and again after every change.
  - The still of an animated sticker is its first WebP frame cut out of the file
    (still_bytes), with no decoding. Inbox stills and all animations are cached on disk.
  - Clips keep their speed: a dropped frame's time goes to the frame before it. Frames are
    chosen by time, not only every Nth: every 2nd frame of a clip just over the target
    would halve its fps. Rates a little over the target stay whole, for even motion.
  - To fit 500 KB, quality drops to 30 before any frame is dropped: smooth beats sharp.
  - GIF times are in 1/100 s, so video GIFs mix 60 and 70 ms frames to stay at 15 fps.
  - Inbox stills are shrunk to 1024 px on sync and to 300 px stills for the grid.

TESTING OFF THE PHONE
  Load the script with Pythonista's modules stubbed (see the pythonista-apps skill),
  then: PillowEncoder for WebP, ffmpeg in place of video_frames / video_pcm and of the
  web view's Opus encoder, a fake pasteboard to capture the JSON sent to WhatsApp.
  Check: static, animated (GIF and still) and sound packs; payload limits; edit
  (crop + rotate) re-render; move and delete keep originals and sounds; grid HTML;
  optionally a live sync of the board (www.pinterest.com, i.pinimg.com, v1.pinimg.com).
  Can't run off-device: objc_util calls, ui drawing, the web view encoders.
"""
import time

STARTUP = [('script begins', time.time())]      # (step, when it ended); see log_startup
CPU_AT_START = time.process_time()              # small: Pythonista itself was just launched


def mark(step):
    STARTUP.append((step, time.time()))


import base64
import ctypes
import io
import gc
import hashlib
import json
import math
import os
import re
import shutil
import struct
import sys
import tempfile
import threading
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import unquote, urljoin, urlparse

mark('standard modules')

import clipboard
import console
import dialogs
import photos
import ui
mark('Pythonista modules')
from PIL import Image
mark('Pillow')
from objc_util import (CGSize, ObjCBlock, ObjCClass, ObjCInstance, create_objc_class,
                       ns, nsurl, on_main_thread)

mark('objc_util')


class LazyRequests(object):
    """The requests module, imported on first use: it's slow to load and only syncing needs it."""
    def __getattr__(self, name):
        import requests as module
        return getattr(module, name)


requests = LazyRequests()

HERE = os.path.dirname(os.path.abspath(__file__))
ICLOUD_ROOT = os.path.join(HERE, 'StickerPacks')     # the backup copy, see Backup
BASE = os.path.join(os.path.expanduser('~'), 'Documents', 'StickerPacksData')   # on the phone
LOCAL_ROOT = os.path.join(BASE, 'StickerPacks')
LOG = os.path.join(BASE, 'debug.log')
CACHE = os.path.join(BASE, 'previews')
INCOMING = os.path.join(BASE, 'incoming')            # shared files not imported yet, see take_shared
BACKED_UP = os.path.join(BASE, 'backed_up.json')     # {file: [size, mtime]} as last copied to iCloud
IN_ICLOUD = 'Mobile Documents' in HERE               # iOS keeps every iCloud Drive folder there
SIZE = 512
MARGIN = 16                       # WhatsApp recommends a 16 px transparent margin
MAX_STICKER_BYTES = 100 * 1024
MAX_ANIMATED_BYTES = 500 * 1024      # WhatsApp limit for animated stickers
MAX_ANIM_MS = 10000                    # ... and 10 seconds
ANIM_FPS = 15                          # frames per second aimed for in stickers and video pins
SHORT_FRAMES = 30                      # short clips may go over ANIM_FPS, up to this many frames
ENCODING = 2                           # version of the animated encoding, see to_reencode
PREVIEW_FPS = 10                       # ... and in the grid's small copies
MAX_SOUND_BYTES = 256 * 1024           # WhatsApp for iOS limit per sticker sound
MAX_SOUND_S = 9.8                      # WhatsApp allows 10 s; stay just under
MIN_STICKERS, MAX_STICKERS = 3, 30
DEFAULT_EMOJI = '\U0001F642'
PASTEBOARD_TYPE = 'net.whatsapp.third-party.sticker-pack'
WHATSAPP_URL = 'whatsapp://stickerPack'
PASTEBOARD_SECONDS = 60.0         # the pack leaves the clipboard after this, as in WhatsApp's sample app
APP_STORE_LINK = 'https://apps.apple.com/app/pythonista-3/id1085978097'    # the app that sends the packs


# =====================================================================
# Storage
# =====================================================================


def use_root(path):
    """Point the app at a data folder."""
    global ROOT, SETTINGS, INBOX_DIR, INBOX_JSON
    ROOT = path
    SETTINGS = os.path.join(ROOT, 'settings.json')
    INBOX_DIR = os.path.join(ROOT, '_inbox')
    INBOX_JSON = os.path.join(INBOX_DIR, 'inbox.json')


use_root(LOCAL_ROOT)


def log(msg):
    """Append to debug.log and flush to disk, so it survives a crash."""
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, 'a', encoding='utf-8') as f:
            f.write('%s %s\n' % (time.strftime('%H:%M:%S'), msg))
            f.flush()
            os.fsync(f.fileno())
    except Exception:
        pass


def log_startup(done):
    """One line with how long each startup step took, up to the step called done."""
    mark(done)
    steps, STARTUP[:] = STARTUP[:], []
    if len(steps) < 3:                          # already logged
        return
    begin = steps[0][1]
    log('startup %s: %.2f s in total (began %s, CPU used before %.1f s): %s' % (
        time.strftime('%Y-%m-%d'), steps[-1][1] - begin,
        time.strftime('%H:%M:%S', time.localtime(begin)), CPU_AT_START,
        ', '.join('%s %.2f' % (b[0], b[1] - a[1]) for a, b in zip(steps, steps[1:]))))


# Set once per launch of Pythonista: the environment outlives a script run, but not the app.
FIRST_RUN = not os.environ.get('STICKER_PACKS_RAN')
os.environ['STICKER_PACKS_RAN'] = '1'


def log_launch(step):
    if FIRST_RUN:
        log('launch: ' + step)


log_launch('script loaded its modules')


@on_main_thread
def pythonista_screen_ready():
    """True once Pythonista is in front and its main window shows its own screen."""
    app = ObjCClass('UIApplication').sharedApplication()
    if app.applicationState() != 0:             # 0: active
        return False
    window = app.keyWindow()
    root = window.rootViewController() if window else None
    return bool(root and root.isViewLoaded() and root.view().window())


def wait_for_pythonista(limit=6, settle=1.0):
    """When our link started Pythonista, wait until it has finished opening. Showing a view
    before that can close the app. Later runs don't wait."""
    if not FIRST_RUN:
        return
    end, ready = time.time() + limit, False
    try:
        while not ready and time.time() < end:
            ready = pythonista_screen_ready()
            if not ready:
                time.sleep(0.1)
    except Exception as e:
        log('launch: ready check failed: %r' % e)
    log_launch('Pythonista is ready' if ready else 'gave up waiting for Pythonista')
    time.sleep(settle)                          # its opening animation


def start_thread(work):
    """Run work() in the background. When another script starts, Pythonista clears this one's
    globals and any thread still running hits a NameError: end it quietly then."""
    def guarded():
        try:
            work()
        except NameError:
            if 'start_thread' in globals():     # still our script: a real bug
                raise
    threading.Thread(target=guarded, daemon=True).start()


def mem():
    """Peak memory of this app so far, for the log."""
    try:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return 'peak memory %d MB' % (peak / (1024 * 1024) if peak > 10 ** 7 else peak / 1024)
    except Exception:
        return 'memory n/a'


def read_json(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default


def write_json(path, data):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def settings():
    return read_json(SETTINGS, {})


def save_setting(key, value):
    s = settings()
    s[key] = value
    os.makedirs(ROOT, exist_ok=True)
    write_json(SETTINGS, s)
    backup.soon()


def needs_copy():
    """True until the data next to the script has been copied to the phone's own storage.
    LOCAL_ROOT only appears once a copy is complete."""
    return os.path.isdir(ICLOUD_ROOT) and not os.path.exists(LOCAL_ROOT)


def copy_from_icloud(progress):
    """Copy ICLOUD_ROOT to LOCAL_ROOT; the original is only read. The copy is built in a
    .partial folder and renamed when every file is there with the right size, so an
    interrupted copy continues on the next launch."""
    t0, partial = time.time(), LOCAL_ROOT + '.partial'
    names, waiting = [], 0
    for folder, dirs, files in os.walk(ICLOUD_ROOT):
        dirs[:] = [d for d in dirs if d != '.previews']
        for f in files:
            if f.startswith('.') and f.endswith('.icloud'):
                waiting += 1                    # placeholder: the file isn't on the phone
            elif not (folder == ICLOUD_ROOT and f == 'debug.log'):
                names.append(os.path.relpath(os.path.join(folder, f), ICLOUD_ROOT))
    log('copy: %d files, %d not downloaded' % (len(names), waiting))
    if waiting:
        raise RuntimeError('%d files are in iCloud but not on this phone. In the Files app, touch '
                           'and hold the StickerPacks folder, tap Download Now, then open this '
                           'app again.' % waiting)
    os.makedirs(BASE, exist_ok=True)
    if not os.path.exists(partial):
        progress('Copying your stickers to this phone...\n(only this once)')
        try:                                    # one native copy of the whole folder: fastest
            ok = ObjCClass('NSFileManager').defaultManager().copyItemAtPath_toPath_error_(
                ns(ICLOUD_ROOT), ns(partial), None)
            log('copy: native copy returned %s after %.1f s' % (ok, time.time() - t0))
        except Exception as e:
            log('copy: native copy failed: %r' % e)

    def missing():
        out = []
        for n in names:
            try:
                if (os.path.getsize(os.path.join(partial, n))
                        == os.path.getsize(os.path.join(ICLOUD_ROOT, n))):
                    continue
            except OSError:
                pass
            out.append(n)
        return out

    left = missing()
    if left:
        log('copy: %d files left, one by one' % len(left))

        def one(n):
            dst = os.path.join(partial, n)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(os.path.join(ICLOUD_ROOT, n), dst)
        with ThreadPoolExecutor(6) as pool:
            for k, _ in enumerate(pool.map(one, left), 1):
                progress('Copying your stickers to this phone...\n%d of %d (only this once)'
                         % (k, len(left)))
        left = missing()
    if left:
        raise RuntimeError('%d files could not be copied.' % len(left))
    os.makedirs(partial, exist_ok=True)         # an empty source folder
    os.replace(partial, LOCAL_ROOT)
    log('copy: done, %d files in %.1f s' % (len(names), time.time() - t0))


class Backup(object):
    """Keeps ICLOUD_ROOT a copy of the local data, on its own thread: writing there is slow.
    One way only, local to iCloud. Copies what changed since the last time; removes a file
    from iCloud only if this app put or matched it there and it's gone locally."""

    def __init__(self):
        self.lock, self.running, self.dirty = threading.Lock(), False, 0.0
        self.text, self.on_text = '', None      # shown under the packs list

    def say(self, text):
        self.text = text
        if self.on_text:
            try:
                self.on_text(text)
            except Exception:
                pass

    def soon(self, wait=5):
        """Back up once nothing has changed for `wait` seconds."""
        if ROOT != LOCAL_ROOT:                  # working from iCloud itself
            return
        if not IN_ICLOUD:
            self.say('No iCloud backup: the script is not in iCloud')
            return
        with self.lock:
            self.dirty = time.time() + wait
            if self.running:
                return
            self.running = True
        start_thread(self.work)

    def work(self):
        while globals().get('backup') is self:  # False once this script is run again
            due = self.dirty
            while time.time() < due:
                time.sleep(0.5)
                due = self.dirty
            try:
                self.run()
            except Exception as e:
                log('backup failed: %r' % e)
                self.say('iCloud backup failed, will try again')
            with self.lock:
                if self.dirty == due:           # nothing changed meanwhile
                    self.running = False
                    return

    def run(self):
        t0 = time.time()
        local = {}
        for folder, _, files in os.walk(ROOT):
            for f in files:
                if not f.endswith('.tmp') and '_tmp.' not in f:
                    full = os.path.join(folder, f)
                    try:
                        st = os.stat(full)
                    except OSError:
                        continue                # deleted just now
                    local[os.path.relpath(full, ROOT)] = [st.st_size, st.st_mtime]
        if not any(n.endswith('pack.json') for n in local):
            log('backup: no packs here, iCloud left alone')
            self.say('')
            return
        done = read_json(BACKED_UP, {})
        todo = []
        for n in local:
            if done.get(n) == local[n]:
                continue
            if n not in done and not n.endswith('.json'):
                try:                            # sticker file names never repeat: same size, same file
                    if os.path.getsize(os.path.join(ICLOUD_ROOT, n)) == local[n][0]:
                        done[n] = local[n]
                        continue
                except OSError:
                    pass
            todo.append(n)
        todo.sort(key=lambda n: (n.endswith('.json'), n))   # a pack.json goes after its files
        gone = [n for n in done if n not in local]
        for k, n in enumerate(todo):
            if globals().get('backup') is not self:
                return
            self.say('Backing up to iCloud, %d left' % (len(todo) - k))
            dst = os.path.join(ICLOUD_ROOT, n)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            try:
                shutil.copyfile(os.path.join(ROOT, n), dst + '.tmp')
            except FileNotFoundError:
                if os.path.exists(os.path.join(ROOT, n)):
                    raise
                continue                        # deleted meanwhile; the next round handles it
            os.replace(dst + '.tmp', dst)
            done[n] = local[n]
            write_json(BACKED_UP, done)         # after every file: closing the app loses nothing
        for n in gone:
            try:
                os.remove(os.path.join(ICLOUD_ROOT, n))
            except FileNotFoundError:
                pass
            del done[n]
            try:
                os.rmdir(os.path.dirname(os.path.join(ICLOUD_ROOT, n)))   # only if now empty
            except OSError:
                pass
        write_json(BACKED_UP, done)
        if todo or gone:
            log('backup: %d copied, %d removed in %.1f s' % (len(todo), len(gone), time.time() - t0))
        self.say('Backed up to iCloud')


backup = Backup()


def pack_dir(p):
    return os.path.join(ROOT, p['id'])


def sticker_path(p, s):
    return os.path.join(pack_dir(p), s['file'])


def load_packs():
    os.makedirs(ROOT, exist_ok=True)
    packs = []
    names = os.listdir(ROOT)
    mark('list packs folder')
    for d in names:
        t0 = time.time()
        p = read_json(os.path.join(ROOT, d, 'pack.json'), None)
        if time.time() - t0 > 0.2:
            mark('slow read of %s/pack.json, up to here' % d)
        if isinstance(p, dict):
            p['id'] = d
            packs.append(p)
    packs.sort(key=lambda p: p.get('created', 0))
    return packs


def save_pack(p):
    os.makedirs(pack_dir(p), exist_ok=True)
    write_json(os.path.join(pack_dir(p), 'pack.json'), p)
    backup.soon()


def changed(p):
    """Mark a pack as edited since the last send."""
    p['edit'] = p.get('edit', 0) + 1
    save_pack(p)


def new_pack(name, publisher, animated=False):
    slug = re.sub(r'[^A-Za-z0-9_-]', '_', name)[:40].strip('_') or 'pack'
    p = {'id': '%s_%d' % (slug, int(time.time())), 'name': name,
         'publisher': publisher, 'stickers': [], 'tray': 0,
         'edit': 0, 'sent': -1, 'copy': 0, 'created': time.time(),
         'animated': bool(animated)}
    save_pack(p)
    return p


def next_file(p):
    # never reuse a file name, so cached thumbnails can't go stale
    nums = [int(re.sub(r'\D', '', s['file']) or 0) for s in p['stickers']]
    p['seq'] = max(nums + [p.get('seq', 0)]) + 1
    return '%04d.webp' % p['seq']


def remove_index(p, i):
    del p['stickers'][i]
    t = p.get('tray', 0)
    if i < t:
        p['tray'] = t - 1
    elif i == t:
        p['tray'] = 0


def status_text(p):
    n = len(p['stickers'])
    if p.get('sent', -1) < 0:
        state = 'never sent'
    elif p['sent'] == p.get('edit', 0):
        state = 'sent'
    else:
        state = 'changed since last send'
    kind = 'animated' if p.get('animated') else 'static'
    return '%d %s sticker%s \u00b7 %s' % (n, kind, '' if n == 1 else 's', state)


# =====================================================================
# Images
# =====================================================================

def open_image(raw):
    """Decode with Pillow; fall back to iOS (WebP, HEIC)."""
    try:
        img = Image.open(io.BytesIO(raw))
        img.load()
    except Exception:
        uimg = ui.Image.from_data(raw)
        if uimg is None:
            raise ValueError('unreadable image')
        img = Image.open(io.BytesIO(uimg.to_png()))
        img.load()
    if getattr(img, 'is_animated', False) and img.format == 'GIF':
        img.sticker_raw = raw          # keep the GIF itself for animated stickers
        return img
    try:
        from PIL import ImageOps
        img = ImageOps.exif_transpose(img)
    except Exception:
        pass
    return img


def to_square(img):
    """Fit the whole image into a transparent 512x512 canvas."""
    img = img.convert('RGBA')
    w, h = img.size
    k = (SIZE - 2 * MARGIN) / max(w, h)
    new = (max(1, round(w * k)), max(1, round(h * k)))
    img = img.resize(new, Image.LANCZOS)
    canvas = Image.new('RGBA', (SIZE, SIZE), (0, 0, 0, 0))
    canvas.paste(img, ((SIZE - new[0]) // 2, (SIZE - new[1]) // 2), img)
    return canvas


def tray_png(webp_bytes):
    t = open_image(webp_bytes).convert('RGBA').resize((96, 96), Image.LANCZOS)
    buf = io.BytesIO()
    t.save(buf, 'PNG', optimize=True)
    return buf.getvalue()


# ---------- stickers keep their original image, so crops can be redone ----------

def full_rect():
    return [0.0, 0.0, 1.0, 1.0]


def render_sticker(src, rect):
    """Cut rect (0-1 fractions of the source) and fit it into a 512x512 sticker."""
    w, h = src.size
    box = (int(round(rect[0] * w)), int(round(rect[1] * h)),
           int(round(rect[2] * w)), int(round(rect[3] * h)))
    box = (box[0], box[1], max(box[2], box[0] + 1), max(box[3], box[1] + 1))
    return to_square(src.crop(box))


def rotated(src, angle):
    """Rotate clockwise by angle degrees; the canvas grows and new corners are transparent."""
    if angle % 360 == 0:
        return src
    return src.rotate(-angle, resample=Image.BICUBIC, expand=True)


def sticker_angle(st):
    return st.get('rot90', 0) * 90 + st.get('fine', 0)


def prepare_source(img):
    src = img.convert('RGBA')
    src.thumbnail((1024, 1024), Image.LANCZOS)
    return src


def save_source(p, sticker_file, src):
    """Store the original next to the sticker (PNG if transparent, else JPEG)."""
    has_alpha = src.split()[-1].getextrema()[0] < 255
    name = sticker_file.rsplit('.', 1)[0] + ('_src.png' if has_alpha else '_src.jpg')
    path = os.path.join(pack_dir(p), name)
    if has_alpha:
        src.save(path, 'PNG')
    else:
        src.convert('RGB').save(path, 'JPEG', quality=92)
    return name


def load_source(p, st):
    """The sticker's original image; older stickers fall back to the sticker itself."""
    path = os.path.join(pack_dir(p), st['src']) if st.get('src') else sticker_path(p, st)
    with open(path, 'rb') as f:
        return open_image(f.read())     # animated GIFs stay animated; convert() for a still


# ---------- animated stickers ----------

def is_animated(img):
    return bool(getattr(img, 'is_animated', False) and getattr(img, 'sticker_raw', None))


def gif_ms(img):
    """How long the current GIF frame shows, in ms."""
    d = int(img.info.get('duration') or 100)
    return d if d >= 20 else 100            # GIFs with 0-10 ms frames play at ~100 ms in browsers


def pick_frames(durs, fps):
    """Indexes of the frames to keep so the animation runs at about fps (never more frames
    than it has). Every Nth frame when that lands near the target, else chosen by time."""
    total = sum(durs)
    if not total:
        return list(range(len(durs)))
    rate = len(durs) * 1000.0 / total
    step = max(1, int(round(rate / fps)))
    if rate <= fps * 1.25 or 0.9 <= rate / step / fps <= 1.25:
        return list(range(0, len(durs), step))
    keep, t, last = [], 0, -1
    for i, d in enumerate(durs):
        slot = int(t * fps / 1000.0 + 1e-6)
        if slot > last:
            keep.append(i)
            last = slot
        t += d
    return keep


def merge_durations(durs, keep):
    """Durations of the kept frames: each also gets the time of the dropped ones after it."""
    return [sum(durs[a:b]) for a, b in zip(keep, keep[1:] + [len(durs)])]


def sticker_frames(img, rect, angle):
    """(frames, durations in ms) for an animated sticker. frames is a generator of 512x512
    images: one is in memory at a time. GIFs: the first 10 s at about ANIM_FPS. Stills: two
    identical frames, because an animated pack can't hold a non-animated sticker."""
    if not is_animated(img):
        f = render_sticker(rotated(img.convert('RGBA'), angle), rect)
        return iter([f, f]), [1000, 1000]
    durs, total = [], 0
    for i in range(img.n_frames):
        img.seek(i)
        d = gif_ms(img)
        if durs and total + d > MAX_ANIM_MS:
            break
        durs.append(min(d, MAX_ANIM_MS))
        total += d
    keep = pick_frames(durs, max(ANIM_FPS, SHORT_FRAMES * 1000.0 / total))

    def render():
        for i in keep:
            img.seek(i)
            yield render_sticker(rotated(img.convert('RGBA'), angle), rect)
        img.seek(0)
    return render(), merge_durations(durs, keep)


def _riff_chunks(data):
    if data[:4] != b'RIFF' or data[8:12] != b'WEBP':
        raise ValueError('not a WebP frame')
    pos, out = 12, []
    while pos + 8 <= len(data):
        fourcc = data[pos:pos + 4]
        size = struct.unpack('<I', data[pos + 4:pos + 8])[0]
        out.append((fourcc, data[pos + 8:pos + 8 + size]))
        pos += 8 + size + (size & 1)
    return out


def _chunk(fourcc, payload):
    return fourcc + struct.pack('<I', len(payload)) + payload + (b'\0' if len(payload) & 1 else b'')


def _u24(v):
    return struct.pack('<I', v)[:3]


def mux_animated_webp(frames, durations, w=SIZE, h=SIZE):
    """Join single-frame WebPs into one looping animated WebP (VP8X + ANIM + ANMF)."""
    body, alpha = b'', False
    for data, d in zip(frames, durations):
        parts = [(f, p) for f, p in _riff_chunks(data) if f in (b'ALPH', b'VP8 ', b'VP8L')]
        alpha = alpha or any(f in (b'ALPH', b'VP8L') for f, _ in parts)
        head = (_u24(0) + _u24(0) + _u24(w - 1) + _u24(h - 1)
                + _u24(max(8, min(int(d), 0xFFFFFF)))
                + bytes([0x02]))                         # no blending: each frame is complete
        body += _chunk(b'ANMF', head + b''.join(_chunk(f, p) for f, p in parts))
    vp8x = _chunk(b'VP8X', bytes([0x02 | (0x10 if alpha else 0), 0, 0, 0]) + _u24(w - 1) + _u24(h - 1))
    anim = _chunk(b'ANIM', bytes([0, 0, 0, 0]) + struct.pack('<H', 0))   # loop forever
    payload = b'WEBP' + vp8x + anim + body
    return b'RIFF' + struct.pack('<I', len(payload)) + payload


# (quality, share of the frames kept): tried in order until the sticker fits in 500 KB
ANIM_TRIES = [(80, 1), (65, 1), (50, 1), (40, 1), (30, 1), (40, 0.67), (30, 0.67),
              (40, 0.5), (30, 0.5), (35, 0.34), (25, 0.34), (30, 0.25), (25, 0.17), (20, 0.1)]


def anim_tries(count):
    """ANIM_TRIES for a clip of count frames, as (quality, [frame indexes])."""
    return [(q, [i for i in range(count) if i == 0 or int(i * r) > int((i - 1) * r)])
            for q, r in ANIM_TRIES]


def encode_animated(enc, img, rect, angle):
    t0 = time.time()
    frames, durs = sticker_frames(img, rect, angle)
    bits, keep = enc.encode_frames(frames, MAX_ANIMATED_BYTES - 2048)
    del frames
    gc.collect()
    data = mux_animated_webp(bits, merge_durations(durs, keep))
    log('animated: %d of %d frames, %.1f fps, %d KB in %.1f s'
        % (len(keep), len(durs), len(keep) * 1000.0 / sum(durs), len(data) // 1024, time.time() - t0))
    if len(data) > MAX_ANIMATED_BYTES:
        raise ValueError('animated sticker is still over 500 KB')
    return data


class Stopped(Exception):
    """The user stopped a long job."""


def to_reencode(p):
    """Stickers of an animated pack that Re-encode all would make again: those with their
    GIF kept, made before the current ENCODING."""
    if not p.get('animated'):
        return []
    return [st for st in p['stickers']
            if (st.get('src') or '').endswith('.gif') and st.get('enc', 0) < ENCODING]


def reencode_sticker(p, st, enc):
    """Make an animated sticker again from its original, same crop and rotation. The old file
    goes only after pack.json names the new one, so a crash can't lose the sticker."""
    data = encode_animated(enc, load_source(p, st), st.get('crop') or full_rect(), sticker_angle(st))
    old = sticker_path(p, st)
    fname = next_file(p)                         # new name: thumbnails refresh
    with open(os.path.join(pack_dir(p), fname), 'wb') as f:
        f.write(data)
    st.update({'file': fname, 'enc': ENCODING})
    changed(p)
    try:
        os.remove(old)
    except OSError:
        pass


def add_sticker(p, img, enc, idx, sound_path=None):
    """Encode an image, whole, into pack p. Returns the new entry.
    Animated packs get animated stickers; a GIF added to a static pack uses its first frame.
    sound_path: an .opus/.m4a file to attach as the sticker's sound."""
    still = prepare_source(img)
    rect = full_rect()
    if p.get('animated'):
        data = encode_animated(enc, img if is_animated(img) else still, rect, 0)
    else:
        data = enc.encode(render_sticker(still, rect), idx)
    fname = next_file(p)
    with open(os.path.join(pack_dir(p), fname), 'wb') as f:
        f.write(data)
    if is_animated(img):
        src_name = fname.rsplit('.', 1)[0] + '_src.gif'
        with open(os.path.join(pack_dir(p), src_name), 'wb') as f:
            f.write(img.sticker_raw)
    else:
        src_name = save_source(p, fname, still)
    entry = {'file': fname, 'src': src_name, 'crop': rect, 'emojis': [DEFAULT_EMOJI]}
    if p.get('animated'):
        entry['enc'] = ENCODING
    if sound_path and os.path.exists(sound_path):
        entry['sound'] = fname.rsplit('.', 1)[0] + '_sound.' + sound_path.rsplit('.', 1)[-1]
        shutil.copyfile(sound_path, os.path.join(pack_dir(p), entry['sound']))
    p['stickers'].append(entry)
    return entry


def delete_sticker_files(p, st):
    for name in (st['file'], st.get('src'), st.get('sound')):
        if name:
            try:
                os.remove(os.path.join(pack_dir(p), name))
            except OSError:
                pass


def move_sticker(p, st, q):
    """Move one sticker (and its original) from pack p to the end of pack q."""
    fname = next_file(q)
    shutil.move(sticker_path(p, st), os.path.join(pack_dir(q), fname))
    entry = {'file': fname, 'emojis': st.get('emojis') or [DEFAULT_EMOJI]}
    if st.get('src'):
        ext = st['src'].rsplit('.', 1)[-1]
        new_src = fname.rsplit('.', 1)[0] + '_src.' + ext
        try:
            shutil.move(os.path.join(pack_dir(p), st['src']), os.path.join(pack_dir(q), new_src))
            entry['src'] = new_src
        except OSError:
            pass
    if entry.get('src'):
        for key in ('crop', 'rot90', 'fine', 'enc'):
            if key in st:
                entry[key] = st[key]
    if st.get('sound'):
        new_sound = fname.rsplit('.', 1)[0] + '_sound.' + st['sound'].rsplit('.', 1)[-1]
        try:
            shutil.move(os.path.join(pack_dir(p), st['sound']), os.path.join(pack_dir(q), new_sound))
            entry['sound'] = new_sound
        except OSError:
            pass
    q['stickers'].append(entry)


def still_bytes(path):
    """One frame of a sticker as a small WebP. Animated files (up to 500 KB) give their first
    frame (a few KB) by copying its chunks: nothing is decoded and the rest isn't read."""
    with open(path, 'rb') as f:
        head = f.read(12)
        if head[:4] == b'RIFF' and head[8:12] == b'WEBP':
            while True:
                h = f.read(8)
                if len(h) < 8:
                    break
                size = struct.unpack('<I', h[4:])[0]
                if h[:4] != b'ANMF':
                    f.seek(size + (size & 1), 1)
                    continue
                frame = f.read(size)
                w, hgt = frame[6:9], frame[9:12]             # 24-bit width-1, height-1
                parts, pos = [], 16
                while pos + 8 <= len(frame):
                    n = struct.unpack('<I', frame[pos + 4:pos + 8])[0]
                    parts.append((frame[pos:pos + 4], frame[pos + 8:pos + 8 + n]))
                    pos += 8 + n + (n & 1)
                body = b''.join(_chunk(c, d) for c, d in parts if c in (b'ALPH', b'VP8 ', b'VP8L'))
                if any(c == b'ALPH' for c, _ in parts):
                    body = _chunk(b'VP8X', bytes([0x10, 0, 0, 0]) + w + hgt) + body
                return b'RIFF' + struct.pack('<I', len(body) + 4) + b'WEBP' + body
        f.seek(0)
        return f.read()


_thumbs = {}


def thumb(path, size):
    """Small ui.Image of a sticker for the packs list (kept in memory)."""
    key = (path, size)
    if key not in _thumbs:
        try:
            img = ui.Image.from_data(still_bytes(path))
            with ui.ImageContext(size, size) as ctx:
                img.draw(0, 0, size, size)
                img = ctx.get_image()
        except Exception as e:
            log('icon failed for %s: %r' % (os.path.basename(path), e))
            img = None
        _thumbs[key] = img
    return _thumbs[key]


# =====================================================================
# Native iOS photo picker (PHPickerViewController)
# Shows the whole library with albums and search, and needs no photo permission.
# =====================================================================

_picker = {'cls': None, 'event': None, 'ids': None, 'delegate': None}


def picker_didFinishPicking_(_self, _cmd, picker, results):
    ids = []
    try:
        res = ObjCInstance(results)
        for i in range(res.count()):
            aid = res.objectAtIndex_(i).assetIdentifier()
            if aid:
                ids.append(str(aid))
        log('picker finished: %d picked, %d ids' % (res.count(), len(ids)))
    except Exception as e:
        log('picker callback error: %r' % e)
    _picker['ids'] = ids
    ObjCInstance(picker).dismissViewControllerAnimated_completion_(True, None)
    _picker['event'].set()


@on_main_thread
def _present_picker(limit):
    ctypes.cdll.LoadLibrary('/System/Library/Frameworks/PhotosUI.framework/PhotosUI')
    if _picker['cls'] is None:
        # unique name per run: an Objective-C class outlives the script run
        _picker['cls'] = create_objc_class(
            'StickerPacksPickerDelegate%d' % int(time.time() * 1000),
            methods=[picker_didFinishPicking_],
            protocols=['PHPickerViewControllerDelegate'])
    lib = ObjCClass('PHPhotoLibrary').sharedPhotoLibrary()
    conf = ObjCClass('PHPickerConfiguration').alloc().initWithPhotoLibrary_(lib)
    conf.setSelectionLimit_(limit)
    conf.setFilter_(ObjCClass('PHPickerFilter').imagesFilter())
    try:
        conf.setSelection_(1)                          # ordered: keeps your tap order
    except Exception:
        pass
    picker = ObjCClass('PHPickerViewController').alloc().initWithConfiguration_(conf)
    delegate = _picker['cls'].alloc().init()
    _picker['delegate'] = delegate                     # the picker only holds it weakly
    picker.setDelegate_(delegate)
    picker.setModalInPresentation_(True)               # close with Cancel/Add, not a swipe
    vc = ObjCClass('UIApplication').sharedApplication().keyWindow().rootViewController()
    while vc.presentedViewController():
        vc = vc.presentedViewController()
    vc.presentViewController_animated_completion_(picker, True, None)
    log('picker presented')


class NeedsFullAccess(Exception):
    pass


def pick_photos(limit):
    """System photo picker. Returns a list of functions that each load one image (PIL)."""
    _picker['event'] = threading.Event()
    _picker['ids'] = None
    time.sleep(0.6)          # let the menu that opened this finish closing
    _present_picker(limit)
    _picker['event'].wait()
    time.sleep(0.8)          # let the picker finish closing before anything else opens
    ids = _picker['ids'] or []
    getters = []
    for aid in ids:
        def get(aid=aid):
            log('loading asset %s' % aid)
            try:
                asset = photos.get_asset_with_local_id(aid)
            except Exception:
                asset = None
            if asset is None:
                raise NeedsFullAccess()
            try:                                   # GIFs: keep every frame
                raw = asset.get_image_data(original=True).getvalue()
                if raw[:4] == b'GIF8':
                    img = open_image(raw)
                    log('loaded GIF, %d frame(s)' % getattr(img, 'n_frames', 1))
                    return img
            except Exception as e:
                log('original data not available: %r' % e)
            img = asset.get_image()
            log('loaded %dx%d' % img.size)
            return img
        getters.append(get)
    return getters


# ---------- one video, trimmed in the system's own screen ----------
# UIImagePickerController hands over a file through its delegate. PHPicker only gives videos
# through completion blocks, which crash Pythonista.

_video = {'cls': None, 'event': None, 'path': None, 'error': None, 'delegate': None}


def imagePickerController_didFinishPickingMediaWithInfo_(_self, _cmd, picker, info):
    try:
        url = ObjCInstance(info).objectForKey_('UIImagePickerControllerMediaURL')
        src = str(url.path())
        dst = os.path.join(tempfile.mkdtemp(), 'video' + (os.path.splitext(src)[1] or '.mov'))
        shutil.copyfile(src, dst)                 # iOS may delete its file after this returns
        _video['path'] = dst
        log('video picked: %d KB' % (os.path.getsize(dst) // 1024))
    except Exception as e:
        log('video picker callback error: %r' % e)
        _video['error'] = str(e)
    ObjCInstance(picker).dismissViewControllerAnimated_completion_(True, None)
    _video['event'].set()


def imagePickerControllerDidCancel_(_self, _cmd, picker):
    ObjCInstance(picker).dismissViewControllerAnimated_completion_(True, None)
    _video['event'].set()


@on_main_thread
def _present_video_picker():
    try:
        if _video['cls'] is None:
            _video['cls'] = create_objc_class(
                'StickerPacksVideoDelegate%d' % int(time.time() * 1000),
                methods=[imagePickerController_didFinishPickingMediaWithInfo_,
                         imagePickerControllerDidCancel_],
                protocols=['UINavigationControllerDelegate', 'UIImagePickerControllerDelegate'])
        picker = ObjCClass('UIImagePickerController').alloc().init()
        picker.setSourceType_(0)                       # the photo library
        picker.setMediaTypes_(ns(['public.movie']))
        picker.setAllowsEditing_(True)                 # shows the trim handles...
        picker.setVideoMaximumDuration_(MAX_ANIM_MS / 1000.0)      # ... limited to 10 s
        picker.setVideoQuality_(3)                     # 640x480: enough for a sticker, and fast
        _video['delegate'] = _video['cls'].alloc().init()          # the picker holds it weakly
        picker.setDelegate_(_video['delegate'])
        picker.setModalInPresentation_(True)
        vc = ObjCClass('UIApplication').sharedApplication().keyWindow().rootViewController()
        while vc.presentedViewController():
            vc = vc.presentedViewController()
        vc.presentViewController_animated_completion_(picker, True, None)
        log('video picker presented')
    except Exception as e:
        log('video picker failed: %r' % e)
        _video['error'] = str(e)
        _video['event'].set()


def pick_video():
    """System picker for one video. Returns the path of a copy (in its own temporary folder),
    or None if cancelled."""
    _video.update(event=threading.Event(), path=None, error=None)
    time.sleep(0.6)          # let the menu that opened this finish closing
    _present_video_picker()
    _video['event'].wait()
    time.sleep(0.8)
    if _video['error']:
        raise RuntimeError(_video['error'])
    return _video['path']


# =====================================================================
# WebP encoding
# =====================================================================

def pillow_webp_ok():
    try:
        buf = io.BytesIO()
        Image.new('RGBA', (2, 2)).save(buf, 'WEBP')
        return buf.getvalue()[:4] == b'RIFF'
    except Exception:
        return False


class PillowEncoder(object):
    stopped = None

    def encode(self, img, idx):
        for q in (92, 85, 75, 65, 55, 45, 35, 25, 15):
            buf = io.BytesIO()
            img.save(buf, 'WEBP', quality=q)
            if buf.tell() <= MAX_STICKER_BYTES:
                return buf.getvalue()
        raise ValueError('sticker is still over 100 KB at the lowest quality')

    def encode_frames(self, frames, max_bytes):
        """Returns (list of single-frame WebPs, indexes of the frames used)."""
        frames = list(frames)
        for q, keep in anim_tries(len(frames)):
            out, total = [], 0
            for i in keep:
                buf = io.BytesIO()
                frames[i].save(buf, 'WEBP', quality=q)
                out.append(buf.getvalue())
                total += buf.tell() + 24
                if total > max_bytes:
                    break
            if total <= max_bytes:
                return out, keep
        raise ValueError('animated sticker is still over 500 KB at the lowest quality')

    def close(self):
        pass


ENCODER_HTML = r"""<!doctype html><html><body>
<script>window.__ready=0;window.__res={};</script>
<script type="module">
const OPTS={quality:75,target_size:0,target_PSNR:0,method:4,sns_strength:50,filter_strength:60,
filter_sharpness:0,filter_type:1,partitions:0,segments:4,pass:1,show_compressed:0,preprocessing:0,
autofilter:0,partition_limit:0,alpha_compression:1,alpha_filtering:1,alpha_quality:100,lossless:0,
exact:0,image_hint:0,emulate_jpeg_size:0,thread_level:0,low_memory:0,near_lossless:100,
use_delta_palette:0,use_sharp_yuv:0};
try{
  const simd=WebAssembly.validate(new Uint8Array([0,97,115,109,1,0,0,0,1,5,1,96,0,1,123,3,2,1,0,10,10,1,8,0,65,0,253,15,253,98,11]));
  const base='https://cdn.jsdelivr.net/npm/@jsquash/webp@1.5.0/codec/enc/';
  let factory,encURL=base+(simd?'webp_enc_simd.js':'webp_enc.js');
  try{factory=(await import(encURL)).default}
  catch(e){encURL=base+'webp_enc.js';factory=(await import(encURL)).default}
  const mod=await factory({noInitialRun:true});
  window.__simd=simd;
  const b64=u=>{let s='';for(let i=0;i<u.length;i+=0x8000)s+=String.fromCharCode.apply(null,u.subarray(i,i+0x8000));return btoa(s)};
  window.__job=(id,png,max)=>{(async()=>{try{
    const img=new Image();img.src='data:image/png;base64,'+png;await img.decode();
    const c=document.createElement('canvas');c.width=img.naturalWidth;c.height=img.naturalHeight;
    const x=c.getContext('2d');x.drawImage(img,0,0);
    const d=x.getImageData(0,0,c.width,c.height);
    let out=null;
    for(const q of [90,80,70,60,50,40,30,20,10]){
      const r=mod.encode(d.data,c.width,c.height,{...OPTS,quality:q});
      if(!r)throw new Error('encoding failed');
      out=new Uint8Array(r.buffer,r.byteOffset,r.byteLength).slice();
      if(out.length<=max)break;
    }
    window.__res[id]=(out.length<=max?'ok:':'big:')+b64(out);
  }catch(e){window.__res[id]='err:'+e}})();return 1};
  // frames stay as compressed PNG data URLs (~0.2 MB each) and are decoded one at a time,
  // instead of keeping every frame as raw pixels (1 MB each): low memory for long clips
  window.__frames=[];window.__added=0;
  window.__addFrame=(i,png)=>{window.__frames[i]='data:image/png;base64,'+png;window.__added++;return 1};
  const cv=document.createElement('canvas'),cx=cv.getContext('2d',{willReadFrequently:true});
  const pixels=async src=>{const img=new Image();img.src=src;await img.decode();
    cv.width=img.naturalWidth;cv.height=img.naturalHeight;cx.clearRect(0,0,cv.width,cv.height);
    cx.drawImage(img,0,0);return cx.getImageData(0,0,cv.width,cv.height)};
  // Animated frames: method 2 is 2-3x faster than 3 for ~0.3 dB; alpha is lossless either way
  const ANIM_OPTS={...OPTS,method:2,alpha_filtering:0};
  const encodeHere=(f,q)=>{const t=performance.now();
    const r=mod.encode(f.data,f.width,f.height,{...ANIM_OPTS,quality:q});
    if(!r)throw new Error('encoding failed');
    return {u:new Uint8Array(r.buffer,r.byteOffset,r.byteLength).slice(),ms:performance.now()-t}};
  // Workers: each has its own copy of the encoder on another core. The page decodes the PNGs.
  // They are classic workers, with the encoder's module text turned into a plain script and its
  // wasm handed over: module workers don't start from a page without an address, like this one.
  const WORKER=`let mod;self.onmessage=async e=>{const d=e.data;try{
    if(d.wasm){mod=await Module({noInitialRun:true,wasmBinary:d.wasm});self.postMessage({ok:1});return}
    const t=performance.now(),r=mod.encode(new Uint8ClampedArray(d.buf),d.w,d.h,d.opts);
    if(!r)throw new Error('encoding failed');
    const u=new Uint8Array(r.buffer,r.byteOffset,r.byteLength).slice();
    self.postMessage({u:u,ms:performance.now()-t},[u.buffer]);
  }catch(x){self.postMessage({err:String(x)})}}`;
  const ask=(w,msg,moved,limit)=>new Promise((res,rej)=>{
    const t=setTimeout(()=>rej(new Error('worker timed out')),limit);
    w.onmessage=e=>{clearTimeout(t);e.data.err?rej(new Error(e.data.err)):res(e.data)};
    w.onerror=e=>{clearTimeout(t);rej(new Error(e.message||'worker error'))};
    w.postMessage(msg,moved||[])});
  let pool=null;window.__poolErr='';
  const getPool=()=>pool||(pool=(async()=>{
    const n=Math.min(4,navigator.hardwareConcurrency||4),out=[];
    let url,wasm;
    try{
      const get=async u=>{const a=await fetch(u);if(!a.ok)throw new Error(u+' '+a.status);return a};
      const glue=(await (await get(encURL)).text()).replace(/import\.meta\.url/g,'self.__encURL')
        .replace(/export default Module;?/,'');
      wasm=await (await get(encURL.replace(/js$/,'wasm'))).arrayBuffer();
      url=URL.createObjectURL(new Blob(['self.__encURL='+JSON.stringify(encURL)+';\n',glue+'\n'+WORKER],{type:'text/javascript'}));
    }catch(e){window.__poolErr=String(e);return out}
    await Promise.all(Array.from({length:n},async()=>{let w;
      try{w=new Worker(url);await ask(w,{wasm:wasm},[],20000);out.push(w)}
      catch(e){window.__poolErr=String(e);if(w)w.terminate()}}));
    return out})());
  // how fast plain JavaScript runs here: a few ms when compiled, 100+ ms when only interpreted
  const jsSpeed=()=>{const t=performance.now();let x=1;for(let i=0;i<5e6;i++)x=(x*31+i)|0;
    window.__x=x;return performance.now()-t};
  // bytes of a quality compared with quality 80, to guess where in the ladder to start
  const REL={80:1,65:.84,50:.74,40:.68,35:.65,30:.62,25:.59,20:.55};
  window.__anim=(id,tries,max)=>{(async()=>{try{
    const F=window.__frames,t0=Date.now(),done=new Map();
    let full=0,encMs=0,count=0,ws=await getPool();
    const poolMs=Date.now()-t0;
    // encode frames idx at quality q on every worker; stops early when over budget bytes
    const run=async(idx,q,budget)=>{
      const todo=idx.filter(i=>!done.has(i+':'+q));let next=0,total=0;
      for(const i of idx){const u=done.get(i+':'+q);if(u)total+=u.length+24}
      const lane=async w=>{while(next<todo.length&&total<=budget){
        const i=todo[next++],f=await pixels(F[i]);let r;
        if(w)try{r=await ask(w,{buf:f.data.buffer,w:f.width,h:f.height,opts:{...ANIM_OPTS,quality:q}},
            [f.data.buffer],60000)}
          catch(e){window.__poolErr=String(e);w.terminate();ws=ws.filter(o=>o!==w);w=null}
        if(!r)r=encodeHere(f.data.length?f:await pixels(F[i]),q);
        done.set(i+':'+q,r.u);total+=r.u.length+24;encMs+=r.ms;count++}};
      await Promise.all((ws.length?ws:[null]).map(lane));
      return total};
    // predicted size of one rung of the ladder, from up to 8 evenly spaced frames
    const guess=async([q,idx])=>{const k=Math.min(8,idx.length),pick=[];
      for(let j=0;j<k;j++)pick.push(idx[Math.floor(j*idx.length/k)]);
      return await run(pick,q,Infinity)/k*idx.length};
    const fits=max*0.92,[q0,all]=tries[0],first=await guess(tries[0]);
    let n=0;
    if(first>fits){n=1;
      while(n<tries.length-1&&first*(REL[tries[n][0]]||1)*tries[n][1].length/all.length>fits)n++;
      while(n>1&&await guess(tries[n-1])<=fits)n--}       // guessed too low: go back up
    for(;n<tries.length;n++){
      const [q,idx]=tries[n];
      if(n&&await guess(tries[n])>fits)continue;
      full++;
      if(await run(idx,q,max)>max)continue;
      const out=idx.map(i=>done.get(i+':'+q));
      window.__res[id]='ok:'+JSON.stringify({keep:idx,q:q,full:full,encodes:count,
          enc_ms:Math.round(encMs/count),workers:ws.length,pool_ms:poolMs,pool_err:window.__poolErr,
          js_ms:Math.round(Math.min(jsSpeed(),jsSpeed(),jsSpeed())),ms:Date.now()-t0,simd:window.__simd,frames:out.map(b64)});
      window.__frames=[];return;
    }
    window.__frames=[];window.__res[id]='big:';
  }catch(e){window.__frames=[];window.__res[id]='err:'+e}})();return 1};
  // Ogg Opus sounds: opus-recorder's encoder worker (libopus in WebAssembly)
  window.__opus=(id,pcm,rate)=>{(async()=>{try{
    if(!window.__opusSrc){
      const r=await fetch('https://cdn.jsdelivr.net/npm/opus-recorder@8.0.5/dist/encoderWorker.min.js');
      if(!r.ok)throw new Error('could not load the Opus encoder ('+r.status+')');
      window.__opusSrc=URL.createObjectURL(new Blob([await r.text()],{type:'text/javascript'}));
    }
    const w=new Worker(window.__opusSrc),pages=[];
    let ready,finished,failed;
    const isReady=new Promise(r=>ready=r),done=new Promise((r,j)=>{finished=r;failed=j});
    w.onmessage=e=>{const d=e.data;
      if(d.message==='ready')ready();else if(d.message==='page')pages.push(d.page);
      else if(d.message==='done')finished();};
    w.onerror=e=>failed(new Error(e.message||'Opus worker error'));
    w.postMessage({command:'init',originalSampleRate:rate,encoderSampleRate:48000,numberOfChannels:1,
      encoderApplication:2049,encoderBitRate:32000,encoderComplexity:10,resampleQuality:3,maxFramesPerPage:40});
    await isReady;
    w.postMessage({command:'getHeaderPages'});
    const bin=atob(pcm),n=bin.length>>1,CH=4096,total=Math.ceil(n/CH)*CH,f=new Float32Array(total);
    for(let i=0;i<n;i++){let v=bin.charCodeAt(2*i)|(bin.charCodeAt(2*i+1)<<8);if(v>=32768)v-=65536;f[i]=v/32768}
    for(let i=0;i<total;i+=CH)w.postMessage({command:'encode',buffers:[f.slice(i,i+CH)]});  // equal chunks
    w.postMessage({command:'done'});
    await done;w.terminate();
    const len=pages.reduce((a,p)=>a+p.length,0),out=new Uint8Array(len);let o=0;
    for(const p of pages){out.set(p,o);o+=p.length}
    window.__res[id]='ok:'+b64(out);
  }catch(e){window.__res[id]='err:'+e}})();return 1};
  window.__ready=1;
}catch(e){window.__ready=-1;window.__err=String(e)}
</script></body></html>"""


class WebEncoder(object):
    """libwebp (WebAssembly) running in a tiny, invisible web view."""

    stopped = None                       # optional function: True ends encode_frames early

    def __init__(self, parent):
        self.parent = parent
        self.v = ui.WebView(frame=(0, 0, 4, 4))
        self.v.alpha = 0.02
        self.v.touch_enabled = False
        parent.add_subview(self.v)
        self.n = 0
        self.anims = 0
        self.busy = False                # an animation started and didn't finish
        self.reload()

    def reload(self):
        log('web encoder: loading page (%s)' % mem())
        try:
            self.v.eval_js('window.__ready=0')        # so the old page can't answer "ready"
        except Exception:
            pass
        self.v.load_html(ENCODER_HTML)
        time.sleep(0.2)
        t0 = time.time()
        while True:
            r = self.v.eval_js('String(window.__ready)')
            if r == '1':
                return
            if r == '-1':
                err = self.v.eval_js('window.__err')
                self.close()
                raise RuntimeError('The WebP encoder failed to load: %s' % err)
            if time.time() - t0 > 60:
                self.close()
                raise RuntimeError('The WebP encoder did not load. Check your internet connection.')
            time.sleep(0.3)

    def encode(self, img, idx):
        self.n += 1
        job = self.n
        buf = io.BytesIO()
        img.save(buf, 'PNG')
        png = base64.b64encode(buf.getvalue()).decode('ascii')
        log('web encoder: job %d, %d KB png' % (job, len(png) // 1365))
        self.v.eval_js('window.__job(%d, "%s", %d)' % (job, png, MAX_STICKER_BYTES))
        t0 = time.time()
        while True:
            r = self.v.eval_js('window.__res[%d]||""' % job)
            if r:
                self.v.eval_js('delete window.__res[%d]' % job)
                kind, _, data = r.partition(':')
                if kind == 'ok':
                    return base64.b64decode(data)
                if kind == 'big':
                    raise ValueError('sticker is still over 100 KB at the lowest quality')
                raise RuntimeError('WebP encoding failed: %s' % data)
            if time.time() - t0 > 60:
                raise RuntimeError('WebP encoding timed out')
            time.sleep(0.15)

    def encode_frames(self, frames, max_bytes):
        """Returns (list of single-frame WebPs, indexes of the frames used)."""
        if self.busy or (self.anims and self.anims % 5 == 0):
            self.reload()                 # a stopped or failed job may still be running there;
        self.anims += 1                   # and memory only grows, so a fresh page now and then
        self.busy = True
        t_start = time.time()
        self.v.eval_js('window.__frames=[];window.__added=0;window.__frameErr=null;')
        count = 0
        for f in frames:                              # a generator: one frame in memory at a time
            if self.stopped and self.stopped():
                raise Stopped()
            buf = io.BytesIO()
            f.save(buf, 'PNG', compress_level=1)     # fast: it's only a handoff
            del f
            png = base64.b64encode(buf.getvalue()).decode('ascii')
            self.v.eval_js('window.__addFrame(%d, "%s")' % (count, png))
            count += 1
        gc.collect()
        t0 = time.time()
        while self.v.eval_js('String(window.__added)') != str(count):
            if time.time() - t0 > 60:
                raise RuntimeError('Loading frames into the encoder timed out')
            time.sleep(0.05)
        log('web encoder: %d frames handed over in %.1f s (%s)' % (count, time.time() - t_start, mem()))
        err = self.v.eval_js('window.__frameErr||""')
        if err:
            raise RuntimeError('Could not load a frame: %s' % err)
        self.n += 1
        job = self.n
        log('web encoder: animated job %d, %d frames' % (job, count))
        self.v.eval_js('window.__anim(%d, %s, %d)' % (job, json.dumps(anim_tries(count)), max_bytes))
        t0 = time.time()
        while True:
            if self.stopped and self.stopped():
                raise Stopped()
            r = self.v.eval_js('window.__res[%d]||""' % job)
            if r:
                self.v.eval_js('delete window.__res[%d]' % job)
                kind, _, data = r.partition(':')
                if kind == 'ok':
                    self.busy = False
                    d = json.loads(data)
                    log('web encoder: encoded %d frames in %.1f s (quality %d, %d%% of frames, '
                        '%d full pass, %d encodes of %d ms, %d workers ready in %d ms %s, '
                        'simd %s, js test %d ms, %s)'
                        % (len(d['frames']), d['ms'] / 1000.0, d['q'],
                           100 * len(d['keep']) // count, d['full'], d['encodes'], d['enc_ms'],
                           d['workers'], d['pool_ms'], d['pool_err'], d['simd'], d['js_ms'], mem()))
                    return [base64.b64decode(x) for x in d['frames']], d['keep']
                if kind == 'big':
                    raise ValueError('animated sticker is still over 500 KB at the lowest quality')
                raise RuntimeError('Animated encoding failed: %s' % data)
            if time.time() - t0 > 600:
                raise RuntimeError('Animated encoding timed out')
            time.sleep(0.1)

    def encode_opus(self, pcm, rate=48000):
        """16-bit mono PCM -> Ogg Opus bytes (32 kbps)."""
        self.n += 1
        job = self.n
        b64 = base64.b64encode(pcm).decode('ascii')
        self.v.eval_js('window.__opus(%d, "%s", %d)' % (job, b64, rate))
        t0 = time.time()
        while True:
            r = self.v.eval_js('window.__res[%d]||""' % job)
            if r:
                self.v.eval_js('delete window.__res[%d]' % job)
                kind, _, data = r.partition(':')
                if kind == 'ok':
                    return base64.b64decode(data)
                raise RuntimeError('Opus encoding failed: %s' % data)
            if time.time() - t0 > 120:
                raise RuntimeError('Opus encoding timed out')
            time.sleep(0.1)

    def close(self):
        try:
            self.parent.remove_subview(self.v)
        except Exception:
            pass


def make_encoder(parent):
    return PillowEncoder() if pillow_webp_ok() else WebEncoder(parent)


# =====================================================================
# Pinterest sync (same API calls gallery-dl uses, for public boards)
# =====================================================================

DEFAULT_BOARD = 'https://www.pinterest.com/mateusplpl/stickers/'
PIN_API = 'https://www.pinterest.com/resource/%sResource/get/'
PIN_HEADERS = {
    'Accept': 'application/json, text/javascript, */*, q=0.01',
    'X-Requested-With': 'XMLHttpRequest',
    'X-APP-VERSION': 'a89153f',
    'X-Pinterest-AppState': 'active',
    'X-Pinterest-PWS-Handler': 'www/[username].js',
    'User-Agent': 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) '
                  'AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1',
}


def parse_board_url(url):
    m = re.match(r'https?://(?:[a-z]+\.)?pinterest\.[a-z.]+/([^/?#]+)/([^/?#]+)', url.strip())
    if not m:
        raise ValueError('Not a Pinterest board link: %s' % url)
    return m.group(1), m.group(2)


def _pin_call(session, resource, options):
    r = session.get(PIN_API % resource, headers=PIN_HEADERS, timeout=30,
                    params={'data': json.dumps({'options': options}), 'source_url': ''})
    r.raise_for_status()
    return r.json()


def _pin_images(pin):
    """Original-size image URLs of one pin (carousel pins can have several)."""
    car = pin.get('carousel_data')
    if car and car.get('carousel_slots'):
        urls = []
        for slot in car['carousel_slots']:
            size, image = next(iter(slot['images'].items()))
            urls.append(image['url'].replace('/' + size + '/', '/originals/', 1))
        return urls
    orig = (pin.get('images') or {}).get('orig')
    return [orig['url']] if orig and orig.get('url') else []


def board_images(board_url):
    """Yield (key, image_url, video) for every pin image; video = (url, duration_ms) or None."""
    user, slug = parse_board_url(board_url)
    s = requests.Session()
    s.cookies.set('csrftoken', os.urandom(16).hex())
    board = _pin_call(s, 'Board', {'slug': slug, 'username': user,
                                   'field_set_key': 'detailed'})['resource_response']['data']
    options = {'board_id': board['id'], 'field_set_key': 'react_grid_pin',
               'prepend': False, 'bookmarks': None}
    while True:
        data = _pin_call(s, 'BoardFeed', options)
        results = data['resource_response']['data']
        if isinstance(results, dict):
            results = results.get('results', [])
        for pin in results:
            if pin.get('type', 'pin') != 'pin':
                continue
            vid = _pin_video(pin)
            for i, url in enumerate(_pin_images(pin)):
                yield ('%s_%d' % (pin['id'], i) if i else str(pin['id'])), url, (vid if i == 0 else None)
        bm = (data.get('resource') or {}).get('options', {}).get('bookmarks')
        if not bm or bm[0] == '-end-' or bm[0].startswith('Y2JOb25lO'):
            return
        options['bookmarks'] = bm


def load_inbox():
    d = read_json(INBOX_JSON, None) or {}
    d.setdefault('items', [])       # images waiting in the inbox
    d.setdefault('seen', [])        # every key ever downloaded: never fetched again
    d.setdefault('dismissed', [])   # keys dismissed from the inbox
    d.setdefault('gifs', [])        # GIF pins already downloaded as animated GIFs
    d.setdefault('videos', [])      # video pins already imported as animation + sound
    try:
        there = set(os.listdir(INBOX_DIR))      # one listing, not one lookup per image
    except OSError:
        there = set()
    d['items'] = [it for it in d['items'] if it['file'] in there]
    return d


def save_inbox(d):
    os.makedirs(INBOX_DIR, exist_ok=True)
    write_json(INBOX_JSON, d)
    backup.soon()


def inbox_path(it):
    return os.path.join(INBOX_DIR, it['file'])


def _store_inbox_image(key, img):
    """Save at most 1024 px; PNG if it has transparency, else JPEG."""
    img = img.convert('RGBA')
    img.thumbnail((1024, 1024), Image.LANCZOS)
    has_alpha = img.split()[-1].getextrema()[0] < 255
    base = re.sub(r'[^A-Za-z0-9_-]', '_', key)[:80]
    buf = io.BytesIO()
    if has_alpha:
        img.save(buf, 'PNG')
        fname = base + '.png'
    else:
        img.convert('RGB').save(buf, 'JPEG', quality=90)
        fname = base + '.jpg'
    os.makedirs(INBOX_DIR, exist_ok=True)
    with open(os.path.join(INBOX_DIR, fname), 'wb') as f:
        f.write(buf.getvalue())
    return fname


def store_inbox_file(key, raw):
    """Save image bytes in the inbox folder: GIFs as they are, the rest at most 1024 px."""
    img = open_image(raw)
    if not is_animated(img):
        return _store_inbox_image(key, img)
    fname = re.sub(r'[^A-Za-z0-9_-]', '_', key)[:80] + '.gif'
    os.makedirs(INBOX_DIR, exist_ok=True)
    with open(os.path.join(INBOX_DIR, fname), 'wb') as f:
        f.write(raw)
    return fname


def sync_board(inbox, progress, view=None):
    """Download pins not seen before. Returns (on_board, downloaded, failed).
    view: a visible view to host the sound encoder for video pins."""
    board = settings().get('board_url') or DEFAULT_BOARD
    log('sync: listing %s' % board)
    progress('Checking your Pinterest board...')
    pins = list(board_images(board))
    seen, gifs, videos = set(inbox['seen']), set(inbox['gifs']), set(inbox['videos'])
    # pins synced before GIF/video support only kept a still image: fetch those once more
    new = [(k, u, v) for k, u, v in pins
           if k not in seen or (u.lower().endswith('.gif') and k not in gifs)
           or (v and k not in videos)]
    log('sync: %d on board, %d new' % (len(pins), len(new)))
    ok = failed = 0
    enc = []

    def encoder_for_sound():
        if not enc:
            if view is None:
                raise RuntimeError('no view to host the sound encoder')
            enc.append(WebEncoder(view))
        return enc[0]

    for n, (key, url, vid) in enumerate(new, 1):
        progress('Downloading %d of %d%s...' % (n, len(new), ' (video)' if vid else ''))
        sound = None
        try:
            if vid:
                fname, sound = import_video_pin(key, vid[0], vid[1], encoder_for_sound)
            else:
                r = requests.get(url, timeout=30, headers={'User-Agent': PIN_HEADERS['User-Agent']})
                r.raise_for_status()
                fname = store_inbox_file(key, r.content)
        except Exception as e:
            log('sync: %s failed: %r' % (key, e))
            failed += 1          # not marked seen, so the next sync tries again
            continue
        for old in [it for it in inbox['items'] if it['key'] == key]:   # replaced: drop old files
            for name, keep in ((old.get('file'), fname), (old.get('sound'), sound)):
                if name and name != keep:
                    try:
                        os.remove(os.path.join(INBOX_DIR, name))
                    except OSError:
                        pass
        inbox['items'] = [it for it in inbox['items'] if it['key'] != key]
        item = {'key': key, 'file': fname, 'added': time.time(), 'animated': fname.endswith('.gif')}
        if sound:
            item['sound'] = sound
        inbox['items'].append(item)
        if key not in seen:
            inbox['seen'].append(key)
        if url.lower().endswith('.gif'):
            inbox['gifs'].append(key)
        if vid:
            inbox['videos'].append(key)
        ok += 1
        save_inbox(inbox)        # after every image, so progress survives a crash
    save_inbox(inbox)
    for e in enc:
        e.close()
    return len(pins), ok, failed


# =====================================================================
# Videos: frames and sound (iOS AVFoundation, no extra apps)
# =====================================================================

class CMTime(ctypes.Structure):
    _fields_ = [('value', ctypes.c_int64), ('timescale', ctypes.c_int32),
                ('flags', ctypes.c_uint32), ('epoch', ctypes.c_int64)]


_native = {}


def _libs():
    if not _native:
        for fw in ('AVFoundation', 'CoreMedia', 'CoreFoundation', 'UIKit'):
            _native[fw] = ctypes.CDLL('/System/Library/Frameworks/%s.framework/%s' % (fw, fw))
        cm, cf, uk = _native['CoreMedia'], _native['CoreFoundation'], _native['UIKit']
        cm.CMSampleBufferGetDataBuffer.restype = ctypes.c_void_p
        cm.CMSampleBufferGetDataBuffer.argtypes = [ctypes.c_void_p]
        cm.CMBlockBufferGetDataLength.restype = ctypes.c_size_t
        cm.CMBlockBufferGetDataLength.argtypes = [ctypes.c_void_p]
        cm.CMBlockBufferCopyDataBytes.restype = ctypes.c_int32
        cm.CMBlockBufferCopyDataBytes.argtypes = [ctypes.c_void_p, ctypes.c_size_t,
                                                  ctypes.c_size_t, ctypes.c_void_p]
        cf.CFRelease.argtypes = [ctypes.c_void_p]
        uk.UIImagePNGRepresentation.restype = ctypes.c_void_p
        uk.UIImagePNGRepresentation.argtypes = [ctypes.c_void_p]
    return _native


def _asset(path):
    _libs()
    url = ObjCClass('NSURL').fileURLWithPath_(path)
    return ObjCClass('AVURLAsset').alloc().initWithURL_options_(url, None)


def video_seconds(path):
    """Length of a video. 10 s when iOS doesn't say: frames past the end are skipped anyway."""
    try:
        d = _asset(path).duration(argtypes=[], restype=CMTime)
        s = d.value / float(d.timescale)
        if s > 0:
            return s
    except Exception as e:
        log('video: length unknown: %r' % e)
    return MAX_ANIM_MS / 1000.0


def video_frames(path, duration_s, fps=ANIM_FPS, max_side=400):
    """Frames of a video file as PIL images (palette mode, ready for a GIF)."""
    libs = _libs()
    gen = ObjCClass('AVAssetImageGenerator').alloc().initWithAsset_(_asset(path))
    gen.setAppliesPreferredTrackTransform_(True)
    gen.setMaximumSize_(CGSize(max_side, max_side))
    zero = CMTime(0, 1, 1, 0)
    for setter in ('setRequestedTimeToleranceBefore_', 'setRequestedTimeToleranceAfter_'):
        try:
            getattr(gen, setter)(zero, argtypes=[CMTime], restype=None)
        except Exception as e:
            log('video: %s not set: %r' % (setter, e))
    n = max(1, int(min(duration_s, 10.0) * fps))
    frames = []
    for i in range(n):
        t = CMTime(int(i * 6000 / fps), 6000, 1, 0)
        cg = gen.copyCGImageAtTime_actualTime_error_(t, None, None,
                                                    argtypes=[CMTime, ctypes.c_void_p, ctypes.c_void_p],
                                                    restype=ctypes.c_void_p)
        if not cg:
            continue
        try:
            uimg = ObjCClass('UIImage').imageWithCGImage_(cg)
            data = ObjCInstance(libs['UIKit'].UIImagePNGRepresentation(uimg.ptr))
            png = ctypes.string_at(data.bytes(), data.length())
        finally:
            libs['CoreFoundation'].CFRelease(cg)
        frames.append(Image.open(io.BytesIO(png)).convert('RGB').quantize(256))
    return frames


def video_pcm(path, max_s=MAX_SOUND_S, rate=48000):
    """The audio of a media file as 16-bit mono PCM at 48 kHz, or b'' if it has none."""
    libs = _libs()
    asset = _asset(path)
    tracks = asset.tracksWithMediaType_('soun')
    if not tracks or not tracks.count():
        return b''
    reader = ObjCClass('AVAssetReader').alloc().initWithAsset_error_(asset, None)
    if not reader:
        return b''
    settings = ns({'AVFormatIDKey': 1819304813,          # 'lpcm'
                   'AVSampleRateKey': rate, 'AVNumberOfChannelsKey': 1,
                   'AVLinearPCMBitDepthKey': 16, 'AVLinearPCMIsFloatKey': False,
                   'AVLinearPCMIsBigEndianKey': False, 'AVLinearPCMIsNonInterleaved': False})
    out = ObjCClass('AVAssetReaderAudioMixOutput').assetReaderAudioMixOutputWithAudioTracks_audioSettings_(
        tracks, settings)
    reader.addOutput_(out)
    if not reader.startReading():
        return b''
    limit = int(max_s * rate) * 2
    chunks, size = [], 0
    while size < limit:
        sb = out.copyNextSampleBuffer(restype=ctypes.c_void_p, argtypes=[])
        if not sb:
            break
        try:
            bb = libs['CoreMedia'].CMSampleBufferGetDataBuffer(sb)
            if bb:
                n = libs['CoreMedia'].CMBlockBufferGetDataLength(bb)
                buf = ctypes.create_string_buffer(n)
                libs['CoreMedia'].CMBlockBufferCopyDataBytes(bb, 0, n, buf)
                chunks.append(buf.raw)
                size += n
        finally:
            libs['CoreFoundation'].CFRelease(sb)
    reader.cancelReading()
    return b''.join(chunks)[:limit]


def normalize_pcm(pcm, target_rms_db=-20.0, peak=0.89):
    """Even out loudness (mono 16-bit). Returns None for silent audio."""
    import numpy as np
    a = np.frombuffer(pcm, dtype='<i2').astype(np.float32) / 32768.0
    if not len(a):
        return None
    rms = float(np.sqrt(np.mean(a * a)))
    top = float(np.max(np.abs(a)))
    if rms < 10 ** (-55 / 20.0) or top < 1e-3:
        return None                                  # effectively silent
    gain = min(10 ** (target_rms_db / 20.0) / rms, peak / top)
    a = np.clip(a * gain, -1.0, 1.0)
    return (a * 32767).astype('<i2').tobytes()


def check_ogg_opus(data):
    """WhatsApp's checks we can do here: Ogg Opus, <= 256 KB, <= 10 s."""
    if data[:4] != b'OggS' or b'OpusHead' not in data[:200]:
        raise ValueError('not an Ogg Opus file')
    if len(data) > MAX_SOUND_BYTES:
        raise ValueError('sound is %d KB, over 256 KB' % (len(data) // 1024))
    head = data.find(b'OpusHead')
    pre_skip = struct.unpack('<H', data[head + 10:head + 12])[0]
    pos, granule = 0, 0
    while True:
        pos = data.find(b'OggS', pos)
        if pos < 0:
            break
        g = struct.unpack('<q', data[pos + 6:pos + 14])[0]
        if g > 0:
            granule = g
        pos += 4
    seconds = (granule - pre_skip) / 48000.0
    if seconds > 10.0:
        raise ValueError('sound is %.1f s, over 10 s' % seconds)
    return seconds


def _media_from_playlist(url):
    """Download an HLS media playlist's file(s) and join them into one fragmented MP4."""
    txt = requests.get(url, timeout=30).text
    uris = []
    for line in txt.splitlines():
        line = line.strip()
        m = re.match(r'#EXT-X-MAP:.*URI="([^"]+)"', line)
        if m:
            uris.append(m.group(1))
        elif line and not line.startswith('#'):
            uris.append(line)
    seen, parts = set(), []
    for u in uris:                      # Pinterest serves one file with byte ranges: fetch it once
        if u in seen:
            continue
        seen.add(u)
        r = requests.get(urljoin(url, u), timeout=60)
        r.raise_for_status()
        parts.append(r.content)
    return b''.join(parts)


def fetch_pin_video(master_url, max_width=720):
    """Returns (video_bytes, audio_bytes or None) for a Pinterest HLS video."""
    txt = requests.get(master_url, timeout=30).text
    lines = [l.strip() for l in txt.splitlines()]
    audio_uri, variants = None, []
    for i, l in enumerate(lines):
        if l.startswith('#EXT-X-MEDIA') and 'TYPE=AUDIO' in l:
            m = re.search(r'URI="([^"]+)"', l)
            audio_uri = audio_uri or (m and m.group(1))
        if l.startswith('#EXT-X-STREAM-INF'):
            m = re.search(r'RESOLUTION=(\d+)x(\d+)', l)
            nxt = next((x for x in lines[i + 1:] if x and not x.startswith('#')), None)
            if nxt:
                variants.append((int(m.group(1)) if m else 0, nxt))
    if not variants:                                  # already a media playlist
        return _media_from_playlist(master_url), None
    fit = [v for v in variants if v[0] <= max_width] or [min(variants)]
    video = _media_from_playlist(urljoin(master_url, max(fit)[1]))
    audio = _media_from_playlist(urljoin(master_url, audio_uri)) if audio_uri else None
    return video, audio


def _pin_video(pin):
    """(url, duration_ms) of a pin's video, or None."""
    lists = []
    if pin.get('videos'):
        lists.append(pin['videos'].get('video_list') or {})
    for pg in ((pin.get('story_pin_data') or {}).get('pages') or []):
        for b in pg.get('blocks') or []:
            vl = (b.get('video') or {}).get('video_list')
            if vl:
                lists.append(vl)
    for vl in lists:
        best = None
        for v in vl.values():
            u = v.get('url') or ''
            if u.endswith('.mp4') and (best is None or (v.get('width') or 0) > best[2]):
                best = (u, v.get('duration'), v.get('width') or 0)
        if best:
            return best[0], best[1]
        for v in vl.values():
            if (v.get('url') or '').endswith('.m3u8'):
                return v['url'], v.get('duration')
    return None


def video_to_gif(video, audio, seconds, folder, base, encoder_for_sound):
    """Turn a video file into <base>.gif (+ <base>.opus) in folder. audio: a separate sound file,
    or None to use the video's own. Returns (gif_name, sound_name or None)."""
    t0 = time.time()
    frames = video_frames(video, seconds)
    if not frames:
        raise ValueError('no frames could be read from the video')
    log('video %s: %d frames in %.1f s' % (base, len(frames), time.time() - t0))
    gif_name = base + '.gif'
    ends = [int(round(100.0 * i / ANIM_FPS)) * 10 for i in range(len(frames) + 1)]
    frames[0].save(os.path.join(folder, gif_name), 'GIF', save_all=True,
                   append_images=frames[1:], loop=0,
                   duration=[b - a for a, b in zip(ends, ends[1:])])
    del frames
    sound_name = None
    try:
        pcm = video_pcm(audio or video)
        pcm = normalize_pcm(pcm) if pcm else None
        if pcm:
            opus = encoder_for_sound().encode_opus(pcm, 48000)
            secs = check_ogg_opus(opus)
            sound_name = base + '.opus'
            with open(os.path.join(folder, sound_name), 'wb') as f:
                f.write(opus)
            log('video %s: sound %.1f s, %d KB' % (base, secs, len(opus) // 1024))
        else:
            log('video %s: no sound' % base)
    except Exception as e:
        log('video %s: sound failed: %r' % (base, e))   # keep the animation anyway
        sound_name = None
    return gif_name, sound_name


def load_video(path, enc):
    """A video file as an animated image for add_sticker; .sticker_sound is its sound's path."""
    folder = os.path.dirname(path)
    gif, sound = video_to_gif(path, None, video_seconds(path), folder, 'sticker', lambda: enc)
    with open(os.path.join(folder, gif), 'rb') as f:
        img = open_image(f.read())
    img.sticker_sound = os.path.join(folder, sound) if sound else None
    return img


def import_video_pin(key, url, duration_ms, encoder_for_sound):
    """Turn a video pin into an inbox GIF (+ .opus sound). Returns (gif_name, sound_name)."""
    base = re.sub(r'[^A-Za-z0-9_-]', '_', key)[:80]
    os.makedirs(INBOX_DIR, exist_ok=True)
    tmp_v = os.path.join(INBOX_DIR, base + '_tmp.mp4')
    tmp_a = os.path.join(INBOX_DIR, base + '_tmp.m4a')
    try:
        if url.endswith('.m3u8'):
            vbytes, abytes = fetch_pin_video(url)
        else:
            r = requests.get(url, timeout=60)
            r.raise_for_status()
            vbytes, abytes = r.content, None
        with open(tmp_v, 'wb') as f:
            f.write(vbytes)
        if abytes:
            with open(tmp_a, 'wb') as f:
                f.write(abytes)
        return video_to_gif(tmp_v, tmp_a if abytes else None, (duration_ms or 10000) / 1000.0,
                            INBOX_DIR, base, encoder_for_sound)
    finally:
        for t in (tmp_v, tmp_a):
            try:
                os.remove(t)
            except OSError:
                pass


# =====================================================================
# Files shared from other apps
# =====================================================================

SHARED = 'shared_'                       # inbox keys of shared files start with this


def save_shared(items):
    """Copy shared files (paths or bytes) into INCOMING, from where take_shared imports them.
    Returns how many were saved."""
    os.makedirs(INCOMING, exist_ok=True)
    n, done = 0, set()
    for it in items:
        if isinstance(it, str):
            if it.startswith('file://'):
                it = unquote(urlparse(it).path)
            if it in done or not os.path.isfile(it):
                continue                          # the share sheet can list a file twice
            done.add(it)
        elif not isinstance(it, (bytes, bytearray)):
            continue
        ext = os.path.splitext(it)[1].lower() if isinstance(it, str) else ''
        dst = os.path.join(INCOMING, '%s%d_%02d%s' % (SHARED, int(time.time() * 1000), n, ext))
        if isinstance(it, str):
            shutil.copyfile(it, dst + '.tmp')
        else:
            with open(dst + '.tmp', 'wb') as f:
                f.write(it)
        os.replace(dst + '.tmp', dst)
        n += 1
    log('shared: %d of %d item(s) saved' % (n, len(items)))
    return n


def take_shared():
    """Paths of the files waiting in INCOMING, each renamed to .tried first: a file that
    crashes the app is dropped on the next launch instead of crashing it every time."""
    try:
        names = sorted(os.listdir(INCOMING))
    except OSError:
        return []
    out = []
    for name in names:
        path = os.path.join(INCOMING, name)
        if '.tried' in name or name.endswith('.tmp'):
            log('shared: dropping leftover %s' % name)
            os.remove(path)
        else:
            os.replace(path, path + '.tried')
            out.append(path + '.tried')
    return out


def video_ext(head):
    """'.mov' or '.mp4' if a file's first bytes are a video's, else None. HEIC and AVIF images
    use the same container, told apart by their brand."""
    kind, brand = head[4:8], head[8:12]
    if kind == b'ftyp':
        if brand in (b'heic', b'heix', b'heim', b'heis', b'hevc', b'hevx', b'mif1', b'msf1',
                     b'avif', b'avis'):
            return None
        return '.mov' if brand == b'qt  ' else '.mp4'
    return '.mov' if kind in (b'moov', b'mdat', b'wide', b'free', b'skip') else None


def import_shared_file(path, inbox, encoder_for_sound):
    """Put one file from take_shared in the inbox. Returns its key."""
    key = os.path.basename(path).split('.')[0]
    with open(path, 'rb') as f:
        head = f.read(16)
    log('shared: importing %s, %d KB, %r' % (os.path.basename(path), os.path.getsize(path) // 1024, head))
    sound, ext = None, video_ext(head)
    if ext:
        os.makedirs(INBOX_DIR, exist_ok=True)
        video = os.path.join(INCOMING, key + '.tried' + ext)      # AVFoundation goes by extension
        os.replace(path, video)
        try:
            fname, sound = video_to_gif(video, None, video_seconds(video), INBOX_DIR, key,
                                        encoder_for_sound)
        finally:
            os.remove(video)
    else:
        if head[:4] == b'\x1aE\xdf\xa3':
            raise ValueError("WebM videos aren't supported by iOS")
        with open(path, 'rb') as f:
            fname = store_inbox_file(key, f.read())
        os.remove(path)
    item = {'key': key, 'file': fname, 'added': time.time(), 'animated': fname.endswith('.gif')}
    if sound:
        item['sound'] = sound
    inbox['items'].append(item)
    save_inbox(inbox)
    return key


def in_share_sheet():
    """True when running in the share sheet (or inside Shortcuts), not in the Pythonista app."""
    try:
        import appex
        return bool(appex.is_running_extension())
    except Exception:
        return False


def save_from_share_sheet():
    """There, memory is too small to make stickers: only save the files for the next launch."""
    import appex
    items = list(sys.argv[1:])
    for read in (lambda: appex.get_attachments('public.data'), appex.get_images_data):
        if not any(isinstance(i, bytes) or os.path.isfile(str(i)) for i in items):
            try:
                items += list(read() or [])
            except Exception as e:
                log('share sheet: %r' % e)
    n = save_shared(items)
    if n:
        alert('Saved %d item%s' % (n, '' if n == 1 else 's'), 'Open Sticker Packs to add %s to a pack.'
              % ('it' if n == 1 else 'them'))
    else:
        alert('Nothing to add', 'Share an image, a GIF or a video.')
    appex.finish()


# =====================================================================
# Sending to WhatsApp
# =====================================================================

@on_main_thread
def open_whatsapp():
    @on_main_thread
    def go():
        try:
            ObjCClass('UIApplication').sharedApplication().openURL_options_completionHandler_(
                nsurl(WHATSAPP_URL), ns({}), None)
            return True
        except Exception as e:
            log('open WhatsApp: %r' % e)
            return False
    if not go():
        webbrowser.open(WHATSAPP_URL)


def build_payload(p):
    """The JSON WhatsApp reads from the pasteboard, as bytes."""
    n = len(p['stickers'])
    if not MIN_STICKERS <= n <= MAX_STICKERS:
        raise ValueError('A pack needs %d to %d stickers. This one has %d.'
                         % (MIN_STICKERS, MAX_STICKERS, n))
    stickers, raws = [], []
    for s in p['stickers']:
        with open(sticker_path(p, s), 'rb') as f:
            raw = f.read()
        raws.append(raw)
        entry = {'image_data': base64.b64encode(raw).decode('ascii'),
                 'emojis': s.get('emojis') or [DEFAULT_EMOJI]}
        if s.get('sound'):
            try:
                with open(os.path.join(pack_dir(p), s['sound']), 'rb') as f:
                    snd = f.read()
                if len(snd) <= MAX_SOUND_BYTES:
                    entry['sound_data'] = base64.b64encode(snd).decode('ascii')
                else:
                    log('send: sound %s too big (%d bytes), left out' % (s['sound'], len(snd)))
            except OSError as e:
                log('send: sound %s missing: %r' % (s.get('sound'), e))
        stickers.append(entry)
    t = p.get('tray', 0)
    tray = tray_png(raws[t if 0 <= t < n else 0])
    ident = p['id'] + ('_c%d' % p['copy'] if p.get('copy') else '')
    return json.dumps({
        'identifier': ident,
        'name': p['name'],
        'publisher': p['publisher'],
        'tray_image': base64.b64encode(tray).decode('ascii'),
        'animated_sticker_pack': bool(p.get('animated')),
        'stickers': stickers,
        'ios_app_store_link': APP_STORE_LINK,
    }).encode('utf-8')


def put_like_sample(payload):
    """The way WhatsApp's own sample app does it: one item, for this device only, that expires."""
    uikit = ctypes.CDLL('/System/Library/Frameworks/UIKit.framework/UIKit')
    option = lambda name: ObjCInstance(ctypes.c_void_p.in_dll(uikit, 'UIPasteboardOption' + name))

    @on_main_thread
    def put():
        try:
            data = ObjCClass('NSData').dataWithBytes_length_(payload, len(payload))
            item = ObjCClass('NSDictionary').dictionaryWithObject_forKey_(data, ns(PASTEBOARD_TYPE))
            options = ObjCClass('NSMutableDictionary').dictionary()
            options.setObject_forKey_(ObjCClass('NSNumber').numberWithBool_(True), option('LocalOnly'))
            options.setObject_forKey_(
                ObjCClass('NSDate').dateWithTimeIntervalSinceNow_(PASTEBOARD_SECONDS), option('ExpirationDate'))
            ObjCClass('UIPasteboard').generalPasteboard().setItems_options_(
                ObjCClass('NSArray').arrayWithObject_(item), options)
            return None
        except Exception as e:
            return e
    error = put()
    if error:
        raise error


def put_on_pasteboard(payload):
    pb = ObjCClass('UIPasteboard').generalPasteboard()
    try:
        put_like_sample(payload)
        if pb.dataForPasteboardType_(PASTEBOARD_TYPE) is not None:
            log('pasteboard: %d KB, this device only, expires in %d s' % (len(payload) // 1024, PASTEBOARD_SECONDS))
            return pb
        log('pasteboard: empty after setItems, using setData')
    except Exception as e:
        log('pasteboard: setItems failed, using setData: %r' % e)
    try:
        data = ns(payload)
    except Exception:
        data = ObjCClass('NSData').dataWithBytes_length_(payload, len(payload))
    pb.setData_forPasteboardType_(data, PASTEBOARD_TYPE)
    if pb.dataForPasteboardType_(PASTEBOARD_TYPE) is None:
        raise RuntimeError('Could not put the pack on the clipboard.')
    return pb


def send_pack(p):
    put_on_pasteboard(build_payload(p))
    p['sent'] = p.get('edit', 0)
    save_pack(p)
    open_whatsapp()


def describe_blob(text):
    """Stands in for base64 data in payload_report: format, size and hash of the bytes."""
    raw = base64.b64decode(text)
    if raw[:4] == b'RIFF' and raw[8:12] == b'WEBP':
        kind = 'WebP'
        if raw[12:16] == b'VP8X':
            kind += ' %dx%d%s' % (int.from_bytes(raw[24:27], 'little') + 1, int.from_bytes(raw[27:30], 'little') + 1,
                                  ', %d frames' % raw.count(b'ANMF') if raw[20] & 2 else '')
    elif raw[:4] == b'\x89PNG':
        kind = 'PNG %dx%d' % struct.unpack('>II', raw[16:24])
    else:
        kind = 'Ogg Opus' if raw[:4] == b'OggS' else 'unknown data'
    return '<%s, %d bytes, sha1 %s>' % (kind, len(raw), hashlib.sha1(raw).hexdigest()[:12])


def payload_report(p):
    """What WhatsApp would get for this pack, as text short enough to paste in a chat. It goes on the
    pasteboard the same way as when sending and is read back from there; WhatsApp isn't opened."""
    payload = build_payload(p)
    pb = put_on_pasteboard(payload)
    d = pb.dataForPasteboardType_(PASTEBOARD_TYPE)
    back = ctypes.string_at(d.bytes(), d.length())
    kinds = [str(k) for k in pb.pasteboardTypes()]
    data = json.loads(back.decode('utf-8'))
    data['tray_image'] = describe_blob(data['tray_image'])
    for s in data['stickers']:
        for key in ('image_data', 'sound_data'):
            if key in s:
                s[key] = describe_blob(s[key])
    return '\n'.join([
        'Link opened: ' + WHATSAPP_URL,
        'Pasteboard: %d item(s), types %s' % (pb.numberOfItems(), kinds),
        'Data: %d bytes, sha1 %s, read back %s' % (
            len(back), hashlib.sha1(back).hexdigest(), 'identical' if back == payload else 'DIFFERENT'),
        'Images and sounds are shortened to <format, size, hash>. The rest is as sent:',
        json.dumps(data, ensure_ascii=False, indent=1)])


# =====================================================================
# UI helpers
# =====================================================================

ACCENT = '#25a35a'


def make_button(title, action, filled=False):
    b = ui.Button(title=title, action=action)
    b.font = ('<system-bold>', 17)
    b.corner_radius = 12
    if filled:
        b.background_color = ACCENT
        b.tint_color = 'white'
    else:
        b.border_width = 1.5
        b.border_color = ACCENT
        b.tint_color = ACCENT
    return b


class Busy(object):
    def __init__(self, parent, text, on_stop=None):
        self.v = ui.View(frame=parent.bounds, flex='WH',
                         background_color=(0, 0, 0, 0.5))
        self.l = ui.Label(frame=(20, 0, parent.width - 40, parent.height), flex='WH',
                          alignment=ui.ALIGN_CENTER, number_of_lines=0,
                          text_color='white', font=('<system-bold>', 18), text=text)
        self.v.add_subview(self.l)
        if on_stop:                              # on_stop runs on the main thread: keep it quick
            def tapped(sender):
                sender.enabled = False
                sender.title = 'Stopping...'
                on_stop()
            b = make_button('Stop', tapped, filled=True)
            b.frame = ((parent.width - 160) / 2, parent.height - 110, 160, 46)
            b.flex = 'LRT'
            self.v.add_subview(b)
        parent.add_subview(self.v)

    def set(self, text):
        self.l.text = text

    def close(self):
        if self.v.superview:
            self.v.superview.remove_subview(self.v)


def keep_awake(on):
    """Stop the screen from locking during a long job (iOS suspends the app when it locks)."""
    try:
        console.set_idle_timer_disabled(on)
    except Exception as e:
        log('idle timer: %r' % e)


def alert(title, message=''):
    console.alert(title, message, 'OK', hide_cancel_button=True)


def ask_text(title, message, default):
    try:
        return console.input_alert(title, message, default).strip()
    except KeyboardInterrupt:
        return None


def choose(title, options):
    """Action list; returns the chosen string or None."""
    for attempt in range(20):
        try:
            return dialogs.list_dialog(title, options)
        except ValueError as e:
            if 'already being presented' not in str(e) or attempt == 19:
                raise
            time.sleep(0.25)    # another view is still animating; try again


# =====================================================================
# Pack screen
# =====================================================================

class PackView(ui.View):
    def __init__(self, app, pack):
        self.app = app
        self.pack = pack
        self.name = pack['name']
        self.background_color = 'white'
        self.selecting = False
        self.sel = set()                      # indices of selected stickers
        self.btn_add = make_button('Add stickers', self.add_tapped)
        self.btn_send = make_button('Send to WhatsApp', self.send_tapped, filled=True)
        self.btn_move = make_button('Move to...', self.move_selected_tapped, filled=True)
        self.btn_delete = make_button('Delete', self.delete_selected_tapped)
        self.btn_delete.tint_color = self.btn_delete.border_color = '#d93025'
        self.info = ui.Label(font=('<system>', 14), text_color='#666')
        self.grid = GridWeb(on_tap=self.grid_tap, on_select=self.grid_select)
        for v in (self.btn_add, self.btn_send, self.btn_move, self.btn_delete, self.info, self.grid):
            self.add_subview(v)
        self.cols = 4
        self.set_selecting(False, repaint=False)
        self.reload()

    # ---- select mode ----
    def set_selecting(self, on, repaint=True):
        self.selecting = on
        self.sel = set()
        self.btn_add.hidden = self.btn_send.hidden = on
        self.btn_move.hidden = self.btn_delete.hidden = not on
        if on:
            self.right_button_items = [ui.ButtonItem(title='Done', action=self.select_done),
                                       ui.ButtonItem(title='All', action=self.select_all)]
        else:
            self.right_button_items = [ui.ButtonItem(title='More', action=self.more_tapped),
                                       ui.ButtonItem(title='Select', action=self.select_start)]
        if repaint:
            self.grid.js('setSelecting(%s)' % ('true' if on else 'false'))
        self.update_info()

    def select_start(self, sender):
        if self.pack['stickers']:
            self.set_selecting(True)

    def select_done(self, sender):
        self.set_selecting(False)

    def select_all(self, sender):
        everything = set(range(len(self.pack['stickers'])))
        self.sel = set() if self.sel == everything else everything
        self.grid.js('setSelected(%s)' % json.dumps(sorted(self.sel)))
        self.update_info()

    def update_info(self):
        if self.selecting:
            k = len(self.sel)
            self.info.text = '%d selected \u00b7 tap stickers to select' % k
        else:
            self.info.text = status_text(self.pack)

    def grid_tap(self, i):
        if 0 <= i < len(self.pack['stickers']):
            self.sticker_tapped(ui.View(name=str(i)))

    def grid_select(self, i, on):
        (self.sel.add if on else self.sel.discard)(i)
        self.update_info()

    def selected_indices(self):
        page = self.grid.selected()               # the page is the source of truth
        if page is not None:
            self.sel = page
        n = len(self.pack['stickers'])
        return sorted(i for i in self.sel if 0 <= i < n)

    @ui.in_background
    def move_selected_tapped(self, sender):
        p, idx = self.pack, self.selected_indices()
        if not idx:
            alert('Nothing selected', 'Tap stickers to select them first.')
            return
        q = self.app.pick_destination('Move %d to' % len(idx), exclude=p,
                                      animated=bool(p.get('animated')))
        if not q:
            return
        room = MAX_STICKERS - len(q['stickers'])
        if room <= 0:
            alert('That pack is full', 'WhatsApp packs hold up to 30 stickers.')
            return
        if len(idx) > room:
            alert('Not enough room', '"%s" has room for %d more. Only the first %d will be moved.'
                  % (q['name'], room, room))
            idx = idx[:room]
        for i in idx:                          # copy into destination in order
            move_sticker(p, p['stickers'][i], q)
        for i in sorted(idx, reverse=True):     # then remove from source, last first
            remove_index(p, i)
        changed(q)
        changed(p)
        self.set_selecting(False, repaint=False)
        self.reload()

    @ui.in_background
    def delete_selected_tapped(self, sender):
        p, idx = self.pack, self.selected_indices()
        if not idx:
            alert('Nothing selected', 'Tap stickers to select them first.')
            return
        try:
            console.alert('Delete %d sticker%s?' % (len(idx), '' if len(idx) == 1 else 's'),
                          "This can't be undone.", 'Delete')
        except KeyboardInterrupt:
            return
        for i in sorted(idx, reverse=True):
            delete_sticker_files(p, p['stickers'][i])
            remove_index(p, i)
        changed(p)
        self.set_selecting(False, repaint=False)
        self.reload()

    # ---- layout ----
    def layout(self):
        w, h, pad = self.width, self.height, 12
        bw = (w - pad * 3) / 2
        self.btn_add.frame = self.btn_move.frame = (pad, pad, bw, 46)
        self.btn_send.frame = self.btn_delete.frame = (pad * 2 + bw, pad, bw, 46)
        self.info.frame = (pad, pad + 52, w - 2 * pad, 22)
        self.grid.frame = (0, pad + 78, w, max(0, h - pad - 78))
        if grid_cols(w) != self.cols:
            self.cols = grid_cols(w)
            self.reload()

    def reload(self):
        p = self.pack
        self.name = p['name']
        n = len(p['stickers'])
        self.sel = {i for i in self.sel if i < n}
        cells = []
        for i, st in enumerate(p['stickers']):
            badges = ['<div class="b star">\u2605</div>'] if i == p.get('tray', 0) else []
            if st.get('sound'):
                badges.append('<div class="b snd">\U0001F50A</div>')
            cells.append(sticker_cell(p, st, badges))
        self.grid.render(cells, self.cols, self.selecting, self.sel,
                         empty='No stickers yet.<br>Tap Add stickers.')
        self.update_info()
        self.app.refresh_list()

    # ---- adding ----
    @ui.in_background
    def add_tapped(self, sender):
        p = self.pack
        room = MAX_STICKERS - len(p['stickers'])
        if room <= 0:
            alert('This pack is full', 'WhatsApp packs hold up to 30 stickers.')
            return
        PHOTOS, PASTE = 'From Photos', 'Paste a copied cut-out'
        VIDEO = 'Video from Photos (%s)' % ('up to 10 s' if p.get('animated')
                                            else 'first frame and sound')
        src = choose('Add stickers', [PHOTOS, VIDEO, PASTE])
        if not src:
            return
        enc = video = None
        if src == VIDEO:
            try:
                video = pick_video()
            except Exception as e:
                alert('Could not get the video', str(e))
                return
            if not video:
                return
            images = [lambda: load_video(video, enc)]      # enc: made below, before this runs
        elif src != PASTE:
            try:
                images = pick_photos(room)                  # native picker, max = room left
            except Exception as e:
                print('Native picker failed, using Pythonista picker:', e)
                assets = photos.pick_asset(title='Pick up to %d images' % room, multi=True) or []
                images = [a.get_image for a in assets[:room]]
            if not images:
                return
        else:
            img = clipboard.get_image()
            if img is None:
                alert('Nothing to paste',
                      'In Photos, touch and hold the subject of a photo, tap Copy, '
                      'then come back and choose Paste.')
                return
            images = [lambda img=img: img]

        log('adding %d image(s) to %s' % (len(images), p['id']))
        busy = Busy(self, 'Preparing encoder...')
        added = 0
        try:
            log('creating encoder')
            enc = make_encoder(self)
            log('encoder ready: %s' % type(enc).__name__)
            for k, get in enumerate(images, 1):
                busy.set('Adding sticker %d of %d...' % (k, len(images)))
                img = get()
                log('encoding %d' % k)
                entry = add_sticker(p, img, enc, k,
                                    sound_path=getattr(img, 'sticker_sound', None))
                log('added %d as %s' % (k, entry['file']))
                added += 1
        except NeedsFullAccess:
            log('no full photo access')
            alert('Photo access needed',
                  'To read the photos you pick, Pythonista needs full photo access: '
                  'Settings > Apps > Pythonista > Photos > Full Access.')
        except Exception as e:
            log('add failed: %r' % e)
            alert('Could not add stickers', str(e))
        finally:
            if enc:
                enc.close()
            if video:
                shutil.rmtree(os.path.dirname(video), ignore_errors=True)
            busy.close()
            if added:
                changed(p)
            self.reload()

    # ---- sending ----
    @ui.in_background
    def send_tapped(self, sender):
        try:
            send_pack(self.pack)
        except Exception as e:
            alert('Could not send', str(e))
        self.reload()

    # ---- pack menu ----
    @ui.in_background
    def more_tapped(self, sender):
        p = self.pack
        r = choose(p['name'], ['Rename pack', 'Change publisher'] +
                   (['Re-encode all'] if p.get('animated') else []) +
                   ['Send as a new copy', "Copy what's sent to WhatsApp", 'Delete pack'])
        if r == 'Re-encode all':
            self.reencode_all()
            return
        if r == 'Rename pack':
            name = ask_text('Pack name', 'Shown in WhatsApp', p['name'])
            if name:
                p['name'] = name[:128]
                changed(p)
        elif r == 'Change publisher':
            pub = ask_text('Publisher', '', p['publisher'])
            if pub:
                p['publisher'] = pub[:128]
                save_setting('publisher', p['publisher'])
                changed(p)
        elif r == 'Send as a new copy':
            try:
                if console.alert('Send as a new copy?',
                                 'WhatsApp will add this as a separate pack. Remove the old '
                                 'copy afterwards in WhatsApp (Stickers > Edit).',
                                 'Send') != 1:
                    return
            except KeyboardInterrupt:
                return
            p['copy'] = p.get('copy', 0) + 1
            save_pack(p)
            try:
                send_pack(p)
            except Exception as e:
                alert('Could not send', str(e))
        elif r == "Copy what's sent to WhatsApp":
            try:
                text = payload_report(p)
                clipboard.set(text)
                alert('Copied', '%d characters. Paste it in the chat.' % len(text))
            except Exception as e:
                log('payload report failed: %r' % e)
                alert('Could not copy it', str(e))
            return
        elif r == 'Delete pack':
            try:
                console.alert('Delete "%s"?' % p['name'],
                              'Its stickers are deleted from this app. Packs already in '
                              'WhatsApp stay there until you remove them there.', 'Delete')
            except KeyboardInterrupt:
                return
            shutil.rmtree(pack_dir(p), ignore_errors=True)
            backup.soon()
            self.app.packs.remove(p)
            self.app.refresh_list()
            self.navigation_view.pop_view()
            return
        self.reload()

    def reencode_all(self):
        """Runs on the background thread of more_tapped. Every sticker is saved as it's done."""
        p, todo = self.pack, to_reencode(self.pack)
        if not todo:
            alert('Nothing to re-encode', 'Every GIF sticker in this pack already uses the '
                  'current quality settings.')
            return
        n = len(todo)
        try:
            console.alert('Re-encode %d sticker%s?' % (n, '' if n == 1 else 's'),
                          'Makes them again from their originals, for smoother motion. It can take '
                          'a minute or more each. Keep Pythonista open; you can stop and '
                          'continue later.', 'Re-encode')
        except KeyboardInterrupt:
            return
        stop = threading.Event()
        shown = self.on_screen

        def left():                              # went back to the packs list
            return shown and not self.on_screen

        busy = Busy(self, 'Preparing encoder...', on_stop=stop.set)
        buttons, self.right_button_items = self.right_button_items, []
        scroll = self.grid.scroll
        self.grid.render([], self.cols)              # frees the playing animations' memory
        done, failed, t0 = 0, 0, time.time()
        enc = error = None
        try:
            keep_awake(True)
            enc = make_encoder(self)
            enc.stopped = lambda: stop.is_set() or left()
            for k, st in enumerate(todo, 1):
                if enc.stopped():
                    break
                eta = ''
                if k > 1:
                    mins = (time.time() - t0) / (k - 1) * (n - k + 1) / 60.0
                    eta = '\nAbout %d min left' % math.ceil(mins)
                busy.set('Re-encoding sticker %d of %d...%s' % (k, n, eta))
                try:
                    reencode_sticker(p, st, enc)
                    done += 1
                except Stopped:
                    break
                except Exception as e:               # the old sticker stays; go on
                    failed += 1
                    log('re-encode of %s failed: %r' % (st['file'], e))
        except Exception as e:
            error = e
        finally:
            log('re-encoded %d of %d (%d failed) in %.0f s: %r'
                % (done, n, failed, time.time() - t0, error))
            keep_awake(False)
            if enc:
                enc.close()
            busy.close()
            self.right_button_items = buttons
            self.grid.scroll = scroll
            if left():
                self.app.refresh_list()
            else:
                self.reload()
        if error:
            alert('Could not re-encode', str(error))
        elif not left():
            text = '%d of %d done.' % (done, n)
            if failed:
                text += ' %d failed and stayed as they were.' % failed
            if done + failed < n:
                text += ' Choose Re-encode all again to continue.'
            if done:
                text += ' Send the pack to update it in WhatsApp.'
            alert('Stopped' if done + failed < n else 'Finished', text)

    # ---- sticker menu ----
    @ui.in_background
    def sticker_tapped(self, sender):
        p = self.pack
        i = int(sender.name)
        s = p['stickers'][i]
        emo = ' '.join(s.get('emojis') or [DEFAULT_EMOJI])
        r = choose('Sticker %d' % (i + 1),
                   ['Edit image', 'Change emoji (%s)' % emo, 'Move to another pack',
                    'Use as pack icon'] + (['Remove sound'] if s.get('sound') else []) +
                   ['Delete sticker'])
        if not r:
            return
        if r == 'Edit image':
            try:
                editor = EditView(self, i)
            except Exception as e:
                log('editor failed to open: %r' % e)
                alert('Could not open the image', str(e))
                return
            self.navigation_view.push_view(editor)
            return
        if r == 'Remove sound':
            try:
                os.remove(os.path.join(pack_dir(p), s['sound']))
            except OSError:
                pass
            s.pop('sound', None)
            changed(p)
            self.reload()
            return
        if r.startswith('Change emoji'):
            t = ask_text('Emoji', 'Up to 3 emoji, separated by spaces. Used for search in WhatsApp.', emo)
            if t:
                s['emojis'] = t.split()[:3]
                changed(p)
        elif r == 'Use as pack icon':
            p['tray'] = i
            changed(p)
        elif r == 'Delete sticker':
            try:
                console.alert('Delete this sticker?', '', 'Delete')
            except KeyboardInterrupt:
                return
            delete_sticker_files(p, s)
            remove_index(p, i)
            changed(p)
        elif r == 'Move to another pack':
            q = self.app.pick_destination('Move to', exclude=p, animated=bool(p.get('animated')))
            if not q:
                return
            if len(q['stickers']) >= MAX_STICKERS:
                alert('That pack is full', 'WhatsApp packs hold up to 30 stickers.')
                return
            move_sticker(p, s, q)
            remove_index(p, i)
            changed(q)
            changed(p)
        self.reload()


# =====================================================================
# Animated grid (WebKit plays GIFs and animated WebP in a loop by itself)
# =====================================================================

GRID_HTML = """<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no">
<style>
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent;-webkit-user-select:none;-webkit-touch-callout:none}
body{margin:0;padding:10px;font:13px -apple-system,sans-serif;background:#fff}
.g{display:grid;grid-template-columns:repeat(%(cols)d,minmax(0,1fr));gap:10px}
.c{position:relative;aspect-ratio:1/1;border-radius:10px;background:#efefef;overflow:hidden;
   box-shadow:inset 0 0 0 0 #25a35a;transition:box-shadow .1s}
.c img{width:100%%;height:100%%;object-fit:contain;display:block}
.c img:not([src]){visibility:hidden}
body.sel .c.on{box-shadow:inset 0 0 0 4px #25a35a}
.b{position:absolute;color:#fff;font-weight:700;text-align:center}
.star{top:4px;right:4px;width:22px;height:22px;line-height:22px;border-radius:11px;background:#25a35a;font-size:13px}
.gif{left:6px;bottom:6px;padding:0 5px;height:18px;line-height:18px;border-radius:6px;background:rgba(0,0,0,.6);font-size:11px}
.snd{right:6px;bottom:6px;padding:0 5px;height:18px;line-height:18px;border-radius:6px;background:rgba(0,0,0,.6);font-size:11px}
.chk{top:4px;left:4px;width:24px;height:24px;line-height:24px;border-radius:12px;background:#25a35a;font-size:15px;display:none}
body.sel .c.on .chk{display:block}
.empty{color:#888;text-align:center;margin-top:48px;font-size:15px;line-height:1.5}
</style></head><body class="%(body)s"><div class="g">%(cells)s</div>%(empty)s
<script>
const send=u=>{location.href='app://'+u};
let selected=new Set(%(selected)s);
const paint=()=>document.querySelectorAll('.c').forEach(el=>el.classList.toggle('on',selected.has(+el.dataset.i)));
document.querySelectorAll('.c').forEach(el=>el.addEventListener('click',()=>{
  const i=+el.dataset.i;
  if(document.body.classList.contains('sel')){
    const on=!selected.has(i);on?selected.add(i):selected.delete(i);
    el.classList.toggle('on',on);send('sel/'+i+'/'+(on?1:0));
  }else send('tap/'+i);
}));
window.setSelecting=on=>{document.body.classList.toggle('sel',on);if(!on)selected.clear();paint()};
window.setSelected=a=>{selected=new Set(a);paint()};
window.getSelected=()=>JSON.stringify([...selected]);
// Images arrive after the page shows. want() lists what to load next, visible cells first;
// Python answers with put(). Animations play only on screen and are dropped when far away.
const GEN=%(gen)d,ANIM=%(anims)s,cells=[...document.querySelectorAll('.c')],
  imgs=cells.map(c=>c.querySelector('img')),still=imgs.map(m=>m.getAttribute('src')||''),
  got=still.map(s=>s?1:0),live=still.map(()=>0);
let last=Date.now();
const plan=()=>{
  const h=innerHeight,near=[],far=[],act=[];
  cells.forEach((c,i)=>{
    const r=c.getBoundingClientRect(),d=Math.max(0,-r.bottom,r.top-h);
    if(!got[i])(d<=80?near:far).push([d,i]);
    else if(ANIM[i]){
      if(d<=80){if(!live[i])act.push([d,i])}
      else if(d>h&&live[i]===1){live[i]=0;imgs[i].src=still[i]}
    }});
  const pick=(a,n)=>a.sort((x,y)=>x[0]-y[0]||x[1]-y[1]).slice(0,n).map(x=>x[1]);
  if(near.length)return [0,pick(near,6)];
  if(act.length)return [1,pick(act,1)];
  return [0,pick(far,6)];
};
window.want=()=>{const [k,w]=plan();return JSON.stringify({gen:GEN,kind:k,cells:w})};
window.put=(g,k,i,uri)=>{
  if(g!==GEN)return 0;
  last=Date.now();
  if(k){live[i]=uri?1:2;if(uri)imgs[i].src=uri}
  else{got[i]=1;still[i]=uri;if(uri)imgs[i].src=uri}
  return 1;
};
let t;addEventListener('scroll',()=>{clearTimeout(t);t=setTimeout(()=>send('scroll/'+Math.round(scrollY)),150)});
setTimeout(()=>send('need'),30);
setInterval(()=>{if(Date.now()-last>2500&&plan()[1].length){last=Date.now();send('need')}},1000);
paint();scrollTo(0,%(scroll)d);
</script></body></html>"""


def to_uri(data):
    mime = ('image/gif' if data[:4] == b'GIF8' else 'image/png' if data[:4] == b'\x89PNG'
            else 'image/webp' if data[8:12] == b'WEBP' else 'image/jpeg')
    return 'data:%s;base64,%s' % (mime, base64.b64encode(data).decode('ascii'))


CACHE_MAX_BYTES = 200 * 1024 * 1024
CELL_BG = (239, 239, 239)                # the grid cells' #efefef


def cached(path, kind, make):
    """Bytes of make(path), kept on disk until the file at path changes."""
    key = '%s|%s|%d' % (kind, os.path.relpath(path, ROOT), os.path.getsize(path))
    out = os.path.join(CACHE, hashlib.md5(key.encode('utf-8')).hexdigest())
    try:
        with open(out, 'rb') as f:
            return f.read()
    except OSError:
        pass
    t0 = time.time()
    data = make(path)
    try:
        os.makedirs(CACHE, exist_ok=True)
        with open(out + '.tmp', 'wb') as f:
            f.write(data)
        os.replace(out + '.tmp', out)
    except OSError as e:
        log('preview cache: %r' % e)
    if time.time() - t0 > 0.5:
        log('preview %s of %s: %d KB in %.1f s' % (kind, os.path.basename(path),
                                                   len(data) // 1024, time.time() - t0))
    return data


def prune_cache():
    """Drop the oldest previews when the cache grows too big, and the folder older versions used."""
    shutil.rmtree(os.path.join(INBOX_DIR, '.previews'), ignore_errors=True)
    try:
        files = [os.path.join(CACHE, n) for n in os.listdir(CACHE)]
        info = sorted((os.path.getmtime(f), os.path.getsize(f), f) for f in files)
        total = sum(i[1] for i in info)
        for _, size, f in info:
            if total <= CACHE_MAX_BYTES:
                break
            os.remove(f)
            total -= size
    except OSError:
        pass


def make_still(path, size=300):
    """A small first frame of an inbox image."""
    with open(path, 'rb') as f:
        img = open_image(f.read()).convert('RGBA')
    img.thumbnail((size, size), Image.LANCZOS)
    buf = io.BytesIO()
    if img.split()[-1].getextrema()[0] < 255:
        img.save(buf, 'PNG')
    else:
        img.convert('RGB').save(buf, 'JPEG', quality=82)
    return buf.getvalue()


def make_preview(path, rect=None, angle=0, size=180, colors=64):
    """A small copy of a GIF for the grid, at about PREVIEW_FPS.
    rect and angle: a sticker's crop and rotation,
    drawn with the sticker's margin so it lines up with its still."""
    img = Image.open(path)
    durs = []
    for i in range(getattr(img, 'n_frames', 1)):
        img.seek(i)
        durs.append(gif_ms(img))
        if sum(durs) >= MAX_ANIM_MS:         # a sticker never plays more than this
            break
    keep = pick_frames(durs, PREVIEW_FPS)
    frames = []
    for i in keep:
        img.seek(i)
        f = img.convert('RGBA')
        if rect:
            f = rotated(f, angle)
            w, h = f.size
            x0, y0 = int(round(rect[0] * w)), int(round(rect[1] * h))
            f = f.crop((x0, y0, max(x0 + 1, int(round(rect[2] * w))),
                        max(y0 + 1, int(round(rect[3] * h)))))
            inner = size * (SIZE - 2 * MARGIN) / float(SIZE)
            k = inner / max(f.size)
            f = f.resize((max(1, int(round(f.width * k))), max(1, int(round(f.height * k)))),
                         Image.BILINEAR)
            page = Image.new('RGB', (size, size), CELL_BG)
            page.paste(f, ((size - f.width) // 2, (size - f.height) // 2), f)
        else:
            f.thumbnail((size, size), Image.BILINEAR)
            page = Image.new('RGB', f.size, CELL_BG)
            page.paste(f, (0, 0), f)
        frames.append(page.quantize(colors))
    buf = io.BytesIO()
    frames[0].save(buf, 'GIF', save_all=True, append_images=frames[1:], loop=0,
                   duration=merge_durations(durs, keep))
    return buf.getvalue()


_stills = {}                             # path -> data URI, so re-renders show at once


def sticker_cell(p, st, badges):
    path = sticker_path(p, st)
    cell = {'path': path, 'badges': badges, 'still': lambda: still_bytes(path), 'anim': None}
    if p.get('animated'):
        src = st.get('src') or ''
        if src.endswith('.gif'):
            rect, angle = st.get('crop') or full_rect(), sticker_angle(st)
            cell['anim'] = lambda: cached(os.path.join(pack_dir(p), src),
                                          'anim%d %s %s' % (PREVIEW_FPS, rect, angle),
                                          lambda f: make_preview(f, rect, angle))
        elif not src:                    # no original to shrink: play the sticker itself
            cell['anim'] = lambda: read_bytes(path)
    return cell


def inbox_cell(path, badges):
    return {'path': path, 'badges': badges, 'still': lambda: cached(path, 'still', make_still),
            'anim': (lambda: cached(path, 'anim%d' % PREVIEW_FPS, make_preview)) if path.endswith('.gif') else None}


def read_bytes(path):
    with open(path, 'rb') as f:
        return f.read()


class GridWeb(ui.View):
    """A grid of images in a web view. The page shows at once with empty cells; a loader thread
    then fills in what the page asks for. Taps and selection come back through app:// links."""
    current = None                       # the newest grid: older ones stop loading

    def __init__(self, on_tap=None, on_select=None):
        self.on_tap, self.on_select = on_tap, on_select
        self.scroll = 0
        self.gen, self.cells = 0, []
        self.lock, self.loading = threading.Lock(), False
        self.wv = ui.WebView()
        self.wv.delegate = self
        self.wv.scales_page_to_fit = False
        self.add_subview(self.wv)

    def layout(self):
        self.wv.frame = self.bounds

    def render(self, cells, cols, selecting=False, selected=(), empty=''):
        """cells: dicts from sticker_cell / inbox_cell; selected: cell indices."""
        def html(i, c):
            uri = _stills.get(c['path'])
            return ('<div class="c" data-i="%d"><img decoding="async"%s>%s'
                    '<div class="b chk">\u2713</div></div>'
                    % (i, ' src="%s"' % uri if uri else '', ''.join(c['badges'])))
        self.gen, self.cells = self.gen + 1, cells
        GridWeb.current = self
        self.wv.load_html(GRID_HTML % {
            'cols': cols, 'cells': ''.join(html(i, c) for i, c in enumerate(cells)),
            'body': 'sel' if selecting else '', 'gen': self.gen,
            'anims': json.dumps([1 if c['anim'] else 0 for c in cells]),
            'selected': json.dumps(sorted(selected)), 'scroll': int(self.scroll),
            'empty': '<div class="empty">%s</div>' % empty if (empty and not cells) else ''})

    def wake(self):
        """Start the loader thread unless it's running (the page asks again if one is missed)."""
        with self.lock:
            if self.loading:
                return
            self.loading = True
        start_thread(self.load_images)

    def load_images(self):
        """Give the page the images it wants, a few at a time, until it wants nothing more.
        Its own thread, so dialogs and actions (ui.in_background) never wait for it."""
        t0, n = time.time(), 0
        try:
            while GridWeb.current is self:
                gen, cells = self.gen, self.cells
                want = json.loads(self.wv.eval_js('want()') or '{}')
                if want.get('gen') != gen or not want.get('cells'):
                    break
                kind = want['kind']
                for i in want['cells']:
                    if gen != self.gen or GridWeb.current is not self:
                        break
                    cell, uri = cells[i], ''
                    try:
                        uri = to_uri(cell['anim' if kind else 'still']())
                        if not kind:
                            _stills[cell['path']] = uri
                    except Exception as e:
                        log('grid image %s failed: %r' % (os.path.basename(cell['path']), e))
                    self.wv.eval_js('put(%d,%d,%d,"%s")' % (gen, kind, i, uri))
                    n += 1
        except Exception as e:
            log('grid loader stopped: %r' % e)
        finally:
            with self.lock:
                self.loading = False
        if n:
            log('grid: %d images loaded in %.1f s' % (n, time.time() - t0))

    def webview_should_start_load(self, webview, url, nav_type):
        if not url.startswith('app://'):
            return True
        parts = url[len('app://'):].split('/')
        try:
            if parts[0] == 'tap' and self.on_tap:
                self.on_tap(int(parts[1]))
            elif parts[0] == 'sel' and self.on_select:
                self.on_select(int(parts[1]), parts[2] == '1')
            elif parts[0] == 'scroll':
                self.scroll = float(parts[1])
                self.wake()                       # new cells came into view
            elif parts[0] == 'need':
                self.wake()
        except Exception as e:
            log('grid message %r failed: %r' % (url, e))
        return False

    @ui.in_background
    def js(self, code):
        """Run JavaScript without waiting (safe to call from button actions)."""
        try:
            self.wv.eval_js(code)
        except Exception as e:
            log('grid js failed: %r' % e)

    def selected(self):
        """Current selection as the page sees it. Call only from a background action."""
        try:
            return set(json.loads(self.wv.eval_js('getSelected()') or '[]'))
        except Exception:
            return None


def grid_cols(width, small=4, large=6):
    return small if width < 600 else large


# =====================================================================
# Image editor (crop)
# =====================================================================

def clamp(v, lo, hi):
    return max(lo, min(hi, v))


class CropCanvas(ui.View):
    """Shows the image with a crop box: drag inside to move it, drag a corner to resize."""
    GRAB = 34          # how close (points) a touch must be to grab a corner

    def __init__(self, uimg, size, rect, angle=0):
        self.uimg = uimg
        self.sw, self.sh = size          # source size; iw/ih = size after rotation
        self.rect = list(rect)
        self.square = False
        self.mode = None
        self.background_color = '#1c1c1e'
        self.set_angle(angle)

    def set_angle(self, angle):
        """Clockwise degrees. The crop box is relative to the rotated picture's bounds."""
        self.angle = angle
        a = math.radians(angle)
        c, s = abs(math.cos(a)), abs(math.sin(a))
        self.iw = self.sw * c + self.sh * s
        self.ih = self.sw * s + self.sh * c
        self.min_w = min(1.0, 32.0 / self.iw)
        self.min_h = min(1.0, 32.0 / self.ih)
        if self.square:
            self.make_square()
        self.set_needs_display()

    def disp(self):
        m = 22
        W, H = max(1, self.width - 2 * m), max(1, self.height - 2 * m)
        k = min(W / self.iw, H / self.ih)
        w, h = self.iw * k, self.ih * k
        return (self.width - w) / 2, (self.height - h) / 2, w, h

    def box(self):
        x, y, w, h = self.disp()
        r = self.rect
        return x + r[0] * w, y + r[1] * h, (r[2] - r[0]) * w, (r[3] - r[1]) * h

    def draw(self):
        x, y, w, h = self.disp()
        ui.set_color('#48484a')                 # shows transparent areas
        ui.fill_rect(x, y, w, h)
        k = w / self.iw
        with ui.GState():                       # draw the source rotated about the centre
            ui.concat_ctm(ui.Transform.translation(x + w / 2, y + h / 2))
            ui.concat_ctm(ui.Transform.rotation(math.radians(self.angle)))
            dw, dh = self.sw * k, self.sh * k
            self.uimg.draw(-dw / 2, -dh / 2, dw, dh)
        cx, cy, cw, ch = self.box()
        ui.set_color((0, 0, 0, 0.6))            # dim what gets cut away
        ui.fill_rect(x, y, w, cy - y)
        ui.fill_rect(x, cy + ch, w, y + h - cy - ch)
        ui.fill_rect(x, cy, cx - x, ch)
        ui.fill_rect(cx + cw, cy, x + w - cx - cw, ch)
        ui.set_color((1, 1, 1, 0.35))           # rule of thirds
        g = ui.Path()
        for t in (1 / 3.0, 2 / 3.0):
            g.move_to(cx + cw * t, cy)
            g.line_to(cx + cw * t, cy + ch)
            g.move_to(cx, cy + ch * t)
            g.line_to(cx + cw, cy + ch * t)
        g.line_width = 1
        g.stroke()
        ui.set_color('white')
        frame = ui.Path.rect(cx, cy, cw, ch)
        frame.line_width = 2
        frame.stroke()
        for hx, hy in ((cx, cy), (cx + cw, cy), (cx, cy + ch), (cx + cw, cy + ch)):
            ui.fill_rect(hx - 8, hy - 8, 16, 16)

    def touch_began(self, touch):
        x, y = touch.location
        cx, cy, cw, ch = self.box()
        corners = {'tl': (cx, cy), 'tr': (cx + cw, cy), 'bl': (cx, cy + ch), 'br': (cx + cw, cy + ch)}
        self.mode = None
        best = None
        for name, (hx, hy) in corners.items():
            d = max(abs(x - hx), abs(y - hy))
            if d <= self.GRAB and (best is None or d < best):
                best, self.mode = d, name
        if self.mode is None and cx <= x <= cx + cw and cy <= y <= cy + ch:
            self.mode = 'move'
        self.start = (x, y)
        self.start_rect = list(self.rect)

    def touch_moved(self, touch):
        if not self.mode:
            return
        _, _, w, h = self.disp()
        dx = (touch.location[0] - self.start[0]) / w
        dy = (touch.location[1] - self.start[1]) / h
        r = list(self.start_rect)
        if self.mode == 'move':
            rw, rh = r[2] - r[0], r[3] - r[1]
            nx, ny = clamp(r[0] + dx, 0, 1 - rw), clamp(r[1] + dy, 0, 1 - rh)
            r = [nx, ny, nx + rw, ny + rh]
        else:
            m = self.mode
            if 'l' in m:
                r[0] = clamp(r[0] + dx, 0, r[2] - self.min_w)
            else:
                r[2] = clamp(r[2] + dx, r[0] + self.min_w, 1)
            if 't' in m:
                r[1] = clamp(r[1] + dy, 0, r[3] - self.min_h)
            else:
                r[3] = clamp(r[3] + dy, r[1] + self.min_h, 1)
            if self.square:
                r = self.squared(r, m)
        self.rect = r
        self.set_needs_display()

    def touch_ended(self, touch):
        self.mode = None

    def squared(self, r, m):
        """Make r square in pixels, keeping the corner opposite the dragged one fixed."""
        pw, ph = (r[2] - r[0]) * self.iw, (r[3] - r[1]) * self.ih
        max_w = (r[2] if 'l' in m else 1 - r[0]) * self.iw
        max_h = (r[3] if 't' in m else 1 - r[1]) * self.ih
        side = min(max(pw, ph), max_w, max_h)
        if 'l' in m:
            r[0] = r[2] - side / self.iw
        else:
            r[2] = r[0] + side / self.iw
        if 't' in m:
            r[1] = r[3] - side / self.ih
        else:
            r[3] = r[1] + side / self.ih
        return r

    def make_square(self):
        r = self.rect
        pw, ph = (r[2] - r[0]) * self.iw, (r[3] - r[1]) * self.ih
        side = min(pw, ph)
        cxp, cyp = (r[0] + r[2]) / 2 * self.iw, (r[1] + r[3]) / 2 * self.ih
        x0 = clamp(cxp - side / 2, 0, self.iw - side)
        y0 = clamp(cyp - side / 2, 0, self.ih - side)
        self.rect = [x0 / self.iw, y0 / self.ih, (x0 + side) / self.iw, (y0 + side) / self.ih]
        self.set_needs_display()


class EditView(ui.View):
    def __init__(self, pack_view, idx):
        self.pack_view = pack_view
        self.pack = pack_view.pack
        self.idx = idx
        self.st = self.pack['stickers'][idx]
        self.name = 'Edit image'
        self.background_color = '#1c1c1e'
        self.src = load_source(self.pack, self.st)        # may be an animated GIF
        self.still = self.src.convert('RGBA')             # first frame for the preview
        buf = io.BytesIO()
        self.still.save(buf, 'PNG')
        uimg = ui.Image.from_data(buf.getvalue())
        self.rot90 = self.st.get('rot90', 0) % 4
        self.fine = self.st.get('fine', 0)
        self.canvas = CropCanvas(uimg, self.still.size, self.st.get('crop') or full_rect(),
                                 self.rot90 * 90 + self.fine)
        self.btn_ccw = make_button('\u21ba', self.ccw_tapped)          # rotate 90 left
        self.btn_cw = make_button('\u21bb', self.cw_tapped)            # rotate 90 right
        self.btn_ccw.font = self.btn_cw.font = ('<system-bold>', 24)
        self.slider = ui.Slider(continuous=True, action=self.slider_moved)
        self.slider.tint_color = ACCENT
        self.slider.value = 0.5 + self.fine / 90.0
        self.btn_angle = ui.Button(action=self.zero_fine, tint_color='white',
                                   font=('<system-bold>', 15))
        self.btn_square = make_button('Square', self.square_tapped)
        self.btn_reset = make_button('Reset', self.reset_tapped)
        self.btn_save = make_button('Save', self.save_tapped, filled=True)
        self.hint = ui.Label(text='Drag corners to resize, inside to move. Slide to straighten.',
                             text_color='#aaa', alignment=ui.ALIGN_CENTER, font=('<system>', 13))
        for v in (self.canvas, self.btn_ccw, self.slider, self.btn_angle, self.btn_cw,
                  self.hint, self.btn_square, self.btn_reset, self.btn_save):
            self.add_subview(v)
        self.show_angle()

    def layout(self):
        w, h, pad = self.width, self.height, 12
        bar = 46 + 2 * pad
        rot_y = h - bar - 24 - 58
        self.canvas.frame = (0, 0, w, rot_y)
        self.btn_ccw.frame = (pad, rot_y + 6, 46, 46)
        self.btn_cw.frame = (w - pad - 46, rot_y + 6, 46, 46)
        self.btn_angle.frame = (w - pad - 46 - 8 - 56, rot_y + 6, 56, 46)
        sx = pad + 46 + 10
        self.slider.frame = (sx, rot_y + 6, self.btn_angle.x - 6 - sx, 46)
        self.hint.frame = (pad, h - bar - 24, w - 2 * pad, 22)
        bw = (w - pad * 4) / 3
        for i, b in enumerate((self.btn_square, self.btn_reset, self.btn_save)):
            b.frame = (pad + i * (bw + pad), h - bar + pad, bw, 46)
        self.canvas.set_needs_display()

    # ---- rotation ----
    def angle(self):
        return self.rot90 * 90 + self.fine

    def show_angle(self):
        self.btn_angle.title = '%+d\u00b0' % self.fine if self.fine else '0\u00b0'

    def slider_moved(self, sender):
        fine = int(round((sender.value - 0.5) * 90))      # -45..+45, 1 degree steps
        if fine != self.fine:
            self.fine = fine
            self.show_angle()
            self.canvas.set_angle(self.angle())

    def zero_fine(self, sender):
        self.fine = 0
        self.slider.value = 0.5
        self.show_angle()
        self.canvas.set_angle(self.angle())

    def cw_tapped(self, sender):
        r = self.canvas.rect                                # keep the crop on the same area
        self.canvas.rect = [1 - r[3], r[0], 1 - r[1], r[2]]
        self.rot90 = (self.rot90 + 1) % 4
        self.canvas.set_angle(self.angle())

    def ccw_tapped(self, sender):
        r = self.canvas.rect
        self.canvas.rect = [r[1], 1 - r[2], r[3], 1 - r[0]]
        self.rot90 = (self.rot90 - 1) % 4
        self.canvas.set_angle(self.angle())

    def square_tapped(self, sender):
        c = self.canvas
        c.square = not c.square
        if c.square:
            c.make_square()
        sender.background_color = ACCENT if c.square else None
        sender.tint_color = 'white' if c.square else ACCENT

    def reset_tapped(self, sender):
        self.rot90, self.fine = 0, 0
        self.slider.value = 0.5
        self.show_angle()
        self.canvas.rect = full_rect()
        self.canvas.set_angle(0)

    @ui.in_background
    def save_tapped(self, sender):
        p, st = self.pack, self.st
        rect = [round(v, 5) for v in self.canvas.rect]
        busy = Busy(self, 'Saving...')
        enc = None
        try:
            enc = make_encoder(self)
            if p.get('animated'):
                busy.set('Saving animation...')
                data = encode_animated(enc, self.src if is_animated(self.src) else self.still,
                                       rect, self.angle())
            else:
                data = enc.encode(render_sticker(rotated(self.still, self.angle()), rect), 1)
            old_file, old_src = st['file'], st.get('src')
            fname = next_file(p)                          # new name: thumbnails refresh
            with open(os.path.join(pack_dir(p), fname), 'wb') as f:
                f.write(data)
            new_src = fname.rsplit('.', 1)[0] + '_src.' + (old_src.rsplit('.', 1)[-1] if old_src else 'png')
            if old_src:
                os.replace(os.path.join(pack_dir(p), old_src), os.path.join(pack_dir(p), new_src))
            else:
                new_src = save_source(p, fname, self.still)  # older sticker: keep what we cropped from
            try:
                os.remove(os.path.join(pack_dir(p), old_file))
            except OSError:
                pass
            st.update({'file': fname, 'src': new_src, 'crop': rect,
                       'rot90': self.rot90, 'fine': self.fine})
            if p.get('animated'):
                st['enc'] = ENCODING
            changed(p)
            log('edited sticker %d -> %s' % (self.idx, fname))
        except Exception as e:
            log('edit save failed: %r' % e)
            busy.close()
            if enc:
                enc.close()
            alert('Could not save', str(e))
            return
        if enc:
            enc.close()
        busy.close()
        self.pack_view.reload()
        self.navigation_view.pop_view()


# =====================================================================
# Inbox screen: new pins and shared files
# =====================================================================

class InboxView(ui.View):
    def __init__(self, app, selected=()):
        self.app = app
        self.name = 'Inbox'
        self.background_color = 'white'
        self.sel = set(selected)              # keys of selected items
        self.btn_add = make_button('Add to pack', self.add_tapped, filled=True)
        self.btn_dismiss = make_button('Dismiss', self.dismiss_tapped)
        self.info = ui.Label(font=('<system>', 14), text_color='#666')
        self.grid = GridWeb(on_select=self.grid_select)
        for v in (self.btn_add, self.btn_dismiss, self.info, self.grid):
            self.add_subview(v)
        self.right_button_items = [ui.ButtonItem(title='More', action=self.more_tapped),
                                   ui.ButtonItem(title='Sync', action=self.sync_tapped)]
        self.cols = 3
        self.reload()

    def items(self):
        return self.app.inbox['items']

    def layout(self):
        w, h, pad = self.width, self.height, 12
        bw = (w - pad * 3) / 2
        self.btn_add.frame = (pad, pad, bw, 46)
        self.btn_dismiss.frame = (pad * 2 + bw, pad, bw, 46)
        self.info.frame = (pad, pad + 52, w - 2 * pad, 22)
        self.grid.frame = (0, pad + 78, w, max(0, h - pad - 78))
        if grid_cols(w, 3, 5) != self.cols:
            self.cols = grid_cols(w, 3, 5)
            self.reload()

    def update_info(self):
        n, k = len(self.items()), len(self.sel)
        if not n:
            self.info.text = 'Empty. Tap Sync to check your board for new pins.'
        else:
            self.info.text = '%d image%s \u00b7 %d selected \u00b7 tap to select' % (
                n, '' if n == 1 else 's', k)

    def reload(self):
        items = self.items()
        self.sel &= {it['key'] for it in items}
        cells = []
        for it in items:
            badges = ['<div class="b gif">GIF</div>'] if it.get('animated') else []
            if it.get('sound'):
                badges.append('<div class="b snd">\U0001F50A</div>')
            cells.append(inbox_cell(inbox_path(it), badges))
        chosen = [i for i, it in enumerate(items) if it['key'] in self.sel]
        self.grid.render(cells, self.cols, True, chosen,
                         empty='Nothing new.<br>Tap Sync to check your Pinterest board.')
        self.update_info()
        self.app.refresh_list()

    def grid_select(self, i, on):
        items = self.items()
        if 0 <= i < len(items):
            (self.sel.add if on else self.sel.discard)(items[i]['key'])
        self.update_info()

    def sync_selection(self):
        page = self.grid.selected()               # background only
        if page is not None:
            items = self.items()
            self.sel = {items[i]['key'] for i in page if 0 <= i < len(items)}

    def selected_items(self):
        return [it for it in self.items() if it['key'] in self.sel]

    def remove_items(self, its, dismissed=False):
        inbox = self.app.inbox
        gone = {it['key'] for it in its}
        for it in its:
            for name in (it['file'], it.get('sound')):
                if name:
                    try:
                        os.remove(os.path.join(INBOX_DIR, name))
                    except OSError:
                        pass
        inbox['items'] = [it for it in inbox['items'] if it['key'] not in gone]
        if dismissed:
            pins = {k for k in gone if not k.startswith(SHARED)}     # only pins can come back
            inbox['dismissed'] = sorted(set(inbox['dismissed']) | pins)
        self.sel -= gone
        save_inbox(inbox)

    @ui.in_background
    def sync_tapped(self, sender):
        self.app.sync(self)
        self.reload()

    @ui.in_background
    def add_tapped(self, sender):
        self.sync_selection()
        its = self.selected_items()
        if not its:
            alert('Nothing selected', 'Tap images to select them first.')
            return
        pack = self.app.pick_destination('Add %d to which pack?' % len(its))
        if not pack:
            return
        room = MAX_STICKERS - len(pack['stickers'])
        if room <= 0:
            alert('That pack is full', 'WhatsApp packs hold up to 30 stickers.')
            return
        if len(its) > room:
            alert('Not enough room', '"%s" has room for %d more. Only the first %d will be added.'
                  % (pack['name'], room, room))
            its = its[:room]

        busy = Busy(self, 'Preparing encoder...')
        enc, done = None, []
        try:
            enc = make_encoder(self)
            for k, it in enumerate(its, 1):
                busy.set('Adding %d of %d to %s...' % (k, len(its), pack['name']))
                with open(inbox_path(it), 'rb') as f:
                    img = open_image(f.read())
                snd = os.path.join(INBOX_DIR, it['sound']) if it.get('sound') else None
                add_sticker(pack, img, enc, k, sound_path=snd)
                done.append(it)
                del img
                gc.collect()
        except Exception as e:
            log('inbox add failed: %r' % e)
            alert('Could not add everything', str(e))
        finally:
            if enc:
                enc.close()
            busy.close()
            if done:
                changed(pack)
                self.remove_items(done)
            self.reload()

    @ui.in_background
    def dismiss_tapped(self, sender):
        self.sync_selection()
        its = self.selected_items()
        if not its:
            alert('Nothing selected', 'Tap images to select them first.')
            return
        try:
            console.alert('Dismiss %d image%s?' % (len(its), '' if len(its) == 1 else 's'),
                          "They're removed from the inbox and won't come back on sync.",
                          'Dismiss')
        except KeyboardInterrupt:
            return
        self.remove_items(its, dismissed=True)
        self.reload()

    @ui.in_background
    def more_tapped(self, sender):
        inbox = self.app.inbox
        r = choose('Inbox', ['Select all', 'Clear selection',
                             'Change board link', 'Bring back dismissed images'])
        if r == 'Select all':
            self.sel = {it['key'] for it in self.items()}
        elif r == 'Clear selection':
            self.sel = set()
        elif r == 'Change board link':
            cur = settings().get('board_url') or DEFAULT_BOARD
            url = ask_text('Pinterest board', 'Paste the full board link '
                           '(pinterest.com/user/board, not a pin.it short link)', cur)
            if url:
                try:
                    parse_board_url(url)
                except ValueError as e:
                    alert('Not a board link', str(e))
                    return
                save_setting('board_url', url)
        elif r == 'Bring back dismissed images':
            n = len(inbox['dismissed'])
            if not n:
                alert('Nothing dismissed yet.')
                return
            gone = set(inbox['dismissed'])
            inbox['seen'] = [k for k in inbox['seen'] if k not in gone]
            inbox['dismissed'] = []
            save_inbox(inbox)
            alert('Done', 'The next sync will download the %d dismissed image%s again.'
                  % (n, '' if n == 1 else 's'))
        self.reload()


# =====================================================================
# Packs list
# =====================================================================

class PacksView(ui.View):
    def __init__(self, app):
        self.app = app
        self.name = 'Sticker packs'
        self.loading_icons = False
        self.background_color = 'white'
        self.tv = ui.TableView(flex='WH', row_height=64)
        self.tv.frame = (0, 0, self.width, self.height - 44)
        self.add_subview(self.tv)
        self.note = ui.Label(alignment=ui.ALIGN_CENTER, font=('<system>', 12), text_color='#888',
                             flex='WT', text=backup.text)       # iCloud backup status
        self.note.frame = (0, self.height - 42, self.width, 20)
        self.add_subview(self.note)

        def show(text):
            self.note.text = text
        backup.on_text = show
        self.empty = ui.Label(text='No packs yet.\nTap New to make one, or Sync to\nget images from Pinterest.',
                              number_of_lines=0, alignment=ui.ALIGN_CENTER,
                              text_color='#888', flex='WH')
        self.empty.frame = (0, 80, self.width, self.height - 80)
        self.empty.touch_enabled = False
        self.add_subview(self.empty)
        self.right_button_items = [ui.ButtonItem(title='New', action=self.new_tapped),
                                   ui.ButtonItem(title='Sync', action=self.sync_tapped)]
        self.refresh()

    def load_icons(self):
        """Read the packs' icons after the list is on screen (background thread)."""
        t0 = time.time()
        missing = [f for f in map(self.icon_path, list(self.app.packs))
                   if f and (f, 48) not in _thumbs]
        try:
            for f in missing:
                thumb(f, 48)
        finally:
            self.loading_icons = False
        if missing:
            log('%d pack icons in %.2f s' % (len(missing), time.time() - t0))
            self.refresh()

    def icon_path(self, p):
        if not p['stickers']:
            return None
        t = p.get('tray', 0)
        return sticker_path(p, p['stickers'][t if 0 <= t < len(p['stickers']) else 0])

    def refresh(self):
        n_inbox = len(self.app.inbox['items'])
        items = [{'title': '\U0001F4E5  Inbox' + (' (%d new)' % n_inbox if n_inbox else ''),
                  'accessory_type': 'disclosure_indicator'}]
        missing = False
        for p in self.app.packs:
            icon = self.icon_path(p)
            missing = missing or bool(icon and (icon, 48) not in _thumbs)
            img = _thumbs.get((icon, 48))
            n = len(p['stickers'])
            mark = '' if p.get('sent', -1) == p.get('edit', 0) else '  \u2022'
            kind = ' \u25b6' if p.get('animated') else ''
            items.append({'title': '%s%s (%d)%s' % (p['name'], kind, n, mark),
                          'image': img, 'accessory_type': 'disclosure_indicator'})
        ds = ui.ListDataSource(items)
        ds.action = self.row_tapped
        self.tv.data_source = self.tv.delegate = ds
        self.tv.reload()
        self.empty.hidden = len(items) > 1
        if missing and not self.loading_icons:
            self.loading_icons = True
            start_thread(self.load_icons)

    def row_tapped(self, ds):
        if ds.selected_row == 0:
            self.navigation_view.push_view(InboxView(self.app))
            return
        p = self.app.packs[ds.selected_row - 1]
        self.navigation_view.push_view(PackView(self.app, p))

    @ui.in_background
    def sync_tapped(self, sender):
        if self.app.sync(self):
            self.navigation_view.push_view(InboxView(self.app))

    @ui.in_background
    def new_tapped(self, sender):
        p = self.app.create_pack()
        if p:
            self.navigation_view.push_view(PackView(self.app, p))


# =====================================================================
# App
# =====================================================================

class App(object):
    def __init__(self):
        mark('rest of the script')
        self.copying = needs_copy()
        self.packs, self.inbox = [], {'items': []}
        if not self.copying:
            self.load()
        self.list = None
        self.list = PacksView(self)
        self.nav = ui.NavigationView(self.list)
        self.nav.tint_color = ACCENT
        mark('build screen')

    def load(self):
        self.packs = load_packs()
        mark('read %d packs' % len(self.packs))
        self.inbox = load_inbox()
        mark('read inbox of %d' % len(self.inbox['items']))

    @ui.in_background
    def copy_then_load(self):
        """First launch after the data moved out of iCloud. Buttons wait for it (same queue)."""
        busy, error = Busy(self.list, 'Copying your stickers to this phone...'), None
        try:
            copy_from_icloud(busy.set)
        except Exception as e:
            log('copy failed: %r' % e)
            error = str(e)
            use_root(ICLOUD_ROOT)               # work from iCloud this time, try again next launch
        try:
            self.load()
            self.refresh_list()
        finally:
            busy.close()
        if not error:
            backup.soon()
        if error:
            alert('Still using iCloud', error + '\n\nNothing was lost. The app works as before '
                  '(slowly) and tries again next time you open it.')

    def refresh_list(self):
        if self.list:
            self.list.refresh()

    def create_pack(self, animated=None):
        name = ask_text('New pack', 'Pack name, shown in WhatsApp', '')
        if not name:
            return None
        if animated is None:
            kind = choose('Pack type', ['Static stickers', 'Animated stickers (GIFs)'])
            if not kind:
                return None
            animated = kind.startswith('Animated')
        pub = settings().get('publisher') or ask_text('Publisher', 'Usually your name', 'Me')
        if not pub:
            return None
        save_setting('publisher', pub)
        p = new_pack(name[:128], pub[:128], animated)
        self.packs.append(p)
        self.refresh_list()
        return p

    def pick_destination(self, title, exclude=None, animated=None):
        """Choose a pack (or make a new one). animated=True/False limits to that type."""
        packs = [q for q in self.packs if q is not exclude and
                 (animated is None or bool(q.get('animated')) == animated)]
        labels = ['%s (%d%s)' % (q['name'], len(q['stickers']),
                                 ', animated' if q.get('animated') else '') for q in packs]
        labels.append('+ New pack')
        dest = choose(title, labels)
        if not dest:
            return None
        if dest == '+ New pack':
            return self.create_pack(animated)
        return packs[labels.index(dest)]

    def sync(self, view):
        """Download new pins into the inbox. Returns True if anything new arrived."""
        busy = Busy(view, 'Checking your Pinterest board...')
        try:
            total, ok, failed = sync_board(self.inbox, busy.set, view)
        except Exception as e:
            log('sync failed: %r' % e)
            busy.close()
            alert('Sync failed', 'Could not read the board. Check your connection and the '
                  'board link (Inbox > More).\n\n%s' % e)
            return False
        busy.close()
        self.refresh_list()
        msg = '%d new image%s downloaded.' % (ok, '' if ok == 1 else 's') if ok else 'No new pins.'
        if failed:
            msg += ' %d failed (tried again next sync).' % failed
        alert('Sync done', msg + ' %d images on the board.' % total)
        return ok > 0

    @ui.in_background
    def import_shared(self, args):
        """Bring in files shared from other apps (args: the script's arguments), then open the
        inbox with them selected."""
        if args:
            save_shared(args)
        files = take_shared()
        if not files:
            if args:
                alert('Nothing to add', 'Share an image, a GIF or a video.')
            return
        time.sleep(0.6)                         # the app's screen is still sliding in
        busy, enc, keys, errors = Busy(self.list, 'Importing...'), [], [], []

        def encoder_for_sound():
            if not enc:
                enc.append(WebEncoder(self.list))
            return enc[0]
        try:
            for k, path in enumerate(files, 1):
                busy.set('Importing %d of %d...' % (k, len(files)))
                try:
                    keys.append(import_shared_file(path, self.inbox, encoder_for_sound))
                except Exception as e:
                    log('shared: failed: %r' % e)
                    errors.append(str(e))
                gc.collect()
        finally:
            for e in enc:
                e.close()
            busy.close()
        if errors:
            alert('Could not import %d of %d' % (len(errors), len(files)), errors[0])
        if keys:
            self.refresh_list()
            self.nav.push_view(InboxView(self, keys))

    def run(self):
        args = sys.argv[1:]
        del sys.argv[1:]                        # so a rerun can't import them again
        log_launch('showing the screen')
        self.nav.present('fullscreen')
        log_launch('screen shown')
        if self.copying:
            self.copy_then_load()
        self.import_shared(args)                # same queue: waits for the copy

        def after():
            log_startup('show screen')
            time.sleep(3)                       # housekeeping stays out of the way
            prune_cache()
            if not self.copying:
                backup.soon(0)                  # finish what the last run didn't
        start_thread(after)


if __name__ == '__main__':
    if in_share_sheet():
        save_from_share_sheet()
    else:
        wait_for_pythonista()
        mark('wait for Pythonista')
        App().run()
