---
name: pythonista
description: Build, fix or extend Python apps that run in Pythonista 3 on iPhone/iPad (ui screens, iOS APIs via objc_util, web views, photos, media). Covers delivering scripts to the phone and testing off-device.
---

# Pythonista apps

Pythonista 3 runs Python scripts on iOS with its own modules (`ui`, `console`, `dialogs`,
`photos`, `clipboard`, `objc_util`, `sound`, `requests`, Pillow, numpy). You write the code
in the cloud workspace, the user runs it on the phone, and only they can see it run. Plan for that:
every change ships blind, and their reports are your only feedback.

## Where each app's code lives

This skill lives in Mateus's apps repo (`.claude/skills/pythonista/`). Each app is in
`apps/<app-name>/`, and the repo's README lists them and its conventions. The repo is the
source of truth: read and change the code there, never from attachments or old chat copies.
If Mateus edited an app on his phone, ask for his file and commit it first, then work on top.

- **Get the repo:** if it isn't in the session yet, attach it with `add_repo` (push access) and
  clone it.
- **Phone layout:** Pythonista's iCloud has a `myapps/` folder mirroring `apps/`
  (`myapps/<app>/<script>.py`, each app's data next to it), with `myapps/update_apps.py` on top.
- **Phone updates:** the **Update Apps** script (`apps/pythonista-updater/update_apps.py`) finds
  every folder under `apps/` that has a `pythonista.json`, shows which differ from `main` and
  updates all or the chosen ones. A new Pythonista app needs a line
  there, plus a row in the README's app table.

## Working on an app

1. **Get the script** from the repo (above).
2. **Read its header first.** Each app documents itself in its top docstring: features,
   storage, external rules, how it works, optimizations to keep, how to test. If an app has
   no header, write one as part of your first change.
3. **Read the references** for what you're touching:
   - `references/pythonista-runtime.md`: threads, dialogs, crashes, memory, Pillow, UI, launching.
   - `references/ios-native.md`: objc_util patterns (photo picker, AVFoundation video and audio,
     pasteboard, open URL, C functions, structs) and what crashed.
   - `references/web-view.md`: the hidden web view as a compute engine (WebAssembly encoders
     from jsDelivr), web-view grids with `app://` links, `eval_js` rules.
4. **Change with care.** Make focused, exact edits, and keep the app's style.
   - Add a `log()` line (flushed to a file) to every step that can fail on the device. A crash
     leaves no traceback, so the log is the only trace.
   - Show errors to the user with an alert, not a traceback.
5. **Test off-device.** `scripts/pythonista_stubs.py` loads the script on normal Python with
   Pythonista's modules stubbed, so you can call its functions and check outputs.
   - Replace iPhone-only pieces with stand-ins: ffmpeg for AVFoundation media, Pillow for
     encoders, a fake pasteboard.
   - Say plainly what only ran on stand-ins: `objc_util` calls, `ui` drawing and web-view JS.
6. **Update the header** so it describes the app as it is now: features, storage, how it works,
   optimizations. It's documentation, not a change log: no dates, versions or before/after notes.
7. **Deliver:** commit and push following the repo's README (it says whether changes go
   straight to `main` or through a pull request). Mateus then runs **Update Apps** on the phone.
   A new Pythonista app needs a `pythonista.json` in its folder (`{"name": "..."}`) and a row in
   the README's app table; Update Apps then finds and installs it.
   - **If a previous run got stuck:** force-quit Pythonista first.
   - **In your message:** say in a few lines what changed, how to try it, and what's untested.
   - **When something fails:** ask for the last lines of the app's log, or a screenshot of the
     traceback (Stack and Vars tabs).

## Rules that prevent the usual failures

- Dialogs, pickers and `eval_js` never run on the main thread (button actions run there).
  Decorate actions with `@ui.in_background`.
- Never open a dialog while another view is still animating. Wait, or retry on
  `ValueError: ... already being presented` (see the runtime reference).
- Avoid `ObjCBlock` completion handlers: they crashed the app. Use synchronous APIs,
  delegates via `create_objc_class` (unique class name per run) or polling.
- Pillow in Pythonista can't write WebP (and may not read it). Use iOS decoding
  (`ui.Image.from_data`) to read, and a WebAssembly encoder in a web view to write.
- `ui.ImageView` shows only the first frame of a GIF or animated WebP. Use a web view.
- Memory runs out silently: iOS just closes Pythonista. Keep big data compressed, process one
  item at a time, free as you go, and reload heavy web pages between jobs.
- Launch apps from a Shortcuts **Open URLs** action with `pythonista3://<script>.py?action=run`
  (`&root=icloud` for iCloud scripts). Never use `?exec=` URLs.

## Sandbox notes (your workspace, not the phone)

- Running third-party JS (WebAssembly encoders) in node or headless Chrome has been blocked by
  safety checks. Don't route around a block: review the JS carefully and say it's untested.
- GitHub raw files can be fetched with `curl` from the shell when WebFetch only has a stale
  cached copy. Other sites (APIs, CDNs, media hosts) need to be on the allowed-domains list in
  the user's Claude settings.
- ffmpeg and ffprobe are available, and are good stand-ins for AVFoundation and for checking
  media files the app produces.
