# Pythonista runtime: what works, what breaks

## Threads and dialogs
- `ui` button and ButtonItem actions, `TableView` delegates and `WebView` delegate callbacks
  run on the **main thread**. Anything that waits for the main thread deadlocks there:
  `console.alert`, `console.input_alert`, `dialogs.*`, `photos.pick_asset`, `WebView.eval_js`.
  Put such work in a method decorated with `@ui.in_background`.
- `console.alert` / `input_alert` raise `KeyboardInterrupt` on Cancel. Wrap them.
- Opening a dialog while another view is still animating away raises
  `ValueError: View is already being presented or animation is in progress`. It can leave
  Pythonista stuck until it's force-quit. Use a helper that retries:
  ```python
  def choose(title, options):
      for attempt in range(20):
          try:
              return dialogs.list_dialog(title, options)
          except ValueError as e:
              if 'already being presented' not in str(e) or attempt == 19:
                  raise
              time.sleep(0.25)
  ```
  Also wait about 0.6 s before presenting a native controller from a just-closed menu, and
  about 0.8 s after dismissing one.
- `ui.NavigationView.push_view` / `pop_view` and changing `right_button_items` work from
  background threads.

## Crashes and logging
- A hard crash (the app closes) gives no traceback. Log every risky step to a file and
  flush it so it survives:
  ```python
  def log(msg):
      with open(LOG, 'a', encoding='utf-8') as f:
          f.write('%s %s\n' % (time.strftime('%H:%M:%S'), msg)); f.flush(); os.fsync(f.fileno())
  ```
- Add timings (`in %.1f s`) and peak memory to slow steps (`resource.getrusage(RUSAGE_SELF).ru_maxrss`
  is in bytes on iOS).
- Python exceptions show Pythonista's traceback panel. Ask the user for its Stack and Vars tabs.

## Memory
- iOS closes Pythonista without warning when memory runs out. It looks like random crashes in
  heavy steps (the same input works on a retry).
- All web views in the app share one WebKit process, so a grid web view showing many large
  animations competes with a web view doing computation.
- Keep big data compressed (PNG/JPEG bytes, not raw pixels), process one item at a time,
  `list.pop()` items as you hand them on, call `gc.collect()` after big steps, and reload heavy web
  pages between jobs (WebAssembly memory only grows).

## Files
- Store app data in a folder next to the script: `os.path.dirname(os.path.abspath(__file__))`.
  Scripts in Pythonista's iCloud folder sync, and so does their data.
- Write JSON atomically (write `.tmp`, then `os.replace`).
- Never reuse a file name for different content if anything caches by path (thumbnails).

## Pillow and images
- Pillow can't write WebP, and reading WebP prints "WEBP support not installed". Decode WebP and
  HEIC with `ui.Image.from_data(raw).to_png()`, then open the PNG in Pillow.
- `ImageOps.exif_transpose` returns a single-frame copy. Skip it for animated GIFs.
- GIF frames: `img.seek(i)`, `img.info['duration']` (0–10 ms means ~100 ms in browsers),
  `img.convert('RGBA')` composites the frame.
- Fast handoff PNGs: `save(buf, 'PNG', compress_level=1)`.
- numpy is available for audio and pixel math.

## Photos
- `photos.pick_asset` only sees allowed photos when access is "Selected Photos". The system
  picker (PHPicker, see `ios-native.md`) shows the whole library without permission, but
  reading picked items by local id needs **Full Access** (Settings → Apps → Pythonista → Photos).
- `asset.get_image()` returns PIL (first frame for GIFs). `asset.get_image_data(original=True).getvalue()`
  returns the original bytes (GIFs with all frames).
- `clipboard.get_image()` gets a copied image, including subjects lifted in the Photos app
  (keeps transparency).

## UI
- `ui.ImageView` and `Button.background_image` are static. For animated images, or a fast grid
  of many images, use a `ui.WebView` (see `web-view.md`).
- Custom drawing: subclass `ui.View`, implement `draw()` with `ui.Path`, `ui.fill_rect` and
  `ui.Image.draw`. Rotate with `with ui.GState(): ui.concat_ctm(ui.Transform.translation(...))`
  then `ui.Transform.rotation(rad)` (positive angles turn clockwise on screen). Touches:
  `touch_began/moved/ended(self, touch)` with `touch.location`. Call `set_needs_display()` to redraw.
- `ui.ListDataSource` items take `title`, `image` (a small `ui.Image`; scale with `ui.ImageContext`)
  and `accessory_type`.
- Present the root `ui.NavigationView` with `present('fullscreen')`. Child views set `name`
  (the title) and `right_button_items`.

## Networking
- `requests` works with normal internet on the phone.
- Some endpoints need browser-like headers (a mobile Safari User-Agent, XHR headers, a csrf cookie).

## Launching and updating
- Home-screen icon: Shortcuts app → new shortcut → **Open URLs** →
  `pythonista3://<path/script.py>?action=run` (`&root=icloud` if in iCloud) → Add to Home Screen
  (custom icon). Relaunching works without restarting Pythonista.
- Don't use `pythonista3://?exec=<code>`: it runs a frozen copy, and `__file__` (and with it the
  data folder) breaks.
- Updating: the **Update Apps** script (`apps/pythonista-updater/update_apps.py`) finds the apps in
  the repo (folders under `apps/` with a `pythonista.json`), compares their files with `main` by git
  blob hash, lets the user update all or some, and keeps backups. Keep script names stable so
  shortcuts and data folders keep working. A script that isn't on the phone yet is imported once
  from a file sent in the chat.
