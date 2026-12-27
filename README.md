# myapps

AI generated apps and services: small apps Mateus and Claude build together (phone apps in
Pythonista, scripts, services, whatever the job needs).

```
README.md          this file
apps/<app-name>/   one folder per app, of any kind
.claude/skills/    skills for working in this repo (loaded by Claude sessions)
```

## Conventions

- **Each app documents itself.** The app's main file starts with a header (docstring or
  comment) covering its features, how it's used, storage, external rules it relies on, how it
  works and the optimizations to keep. Read it before changing the app, and rewrite it when the
  app changes. It describes the app as it is now: no dates, versions or change logs. Git has the
  history.
- **This repo is the source of truth.** Sessions change the code here, never from old chat
  copies or attachments. If Mateus edited an app on his phone, his copy is saved here first.
- **Names in English**, folders in kebab-case (`sticker-packs`).
- **Changes are pushed straight to `main`**, no pull request needed. `main` is what the phone pulls.
- **Working here:** the `myapps` skill (`.claude/skills/myapps/`) says how to add and change apps;
  the `pythonista` skill covers Pythonista apps.

## Apps

| App | Kind | What it does |
|---|---|---|
| [sticker-packs-web](apps/sticker-packs-web/index.html) | Web app (in Web Host) | WhatsApp sticker packs: static, animated and with sound; Pinterest sync; videos and files shared from other apps; editor; iCloud backup |
| [sticker-packs](apps/sticker-packs/sticker_packs.py) | Pythonista (iPhone) | Opens the app above, for home-screen icons and the share sheet |
| [web-host](apps/web-host/web_host.py) | Pythonista (iPhone) | Runs web apps full screen and gives them native calls (photos, video, clipboard, HTTP, files) through `native.*` |
| [pythonista-updater](apps/pythonista-updater/update_apps.py) | Pythonista (iPhone) | Shows which Pythonista apps have new versions here and updates them (all or chosen) |

Add a row when you add an app.

## Pythonista apps on the phone

They live in a `myapps` folder in Pythonista's iCloud that mirrors `apps/`, with the updater on top:

```
myapps/                      (Pythonista iCloud)
  update_apps.py
  .app_backups/
  sticker-packs/sticker_packs.py   (opens the sticker app)
  sticker-packs-web/               (the sticker app; its data is in local storage)
  web-host/
  backups/                         (copies of the web apps' data)
```

- **New phone:** put `update_apps.py` in `myapps/` and run it. It installs everything else.
- **Updates:** run **Update Apps** (`pythonista3://myapps/update_apps.py?action=run&root=icloud`,
  handy as a home-screen shortcut). It compares each app's files with `main` (by git hash), shows
  what changed and when, and updates all or the ones you choose, keeping backups. It lists itself too.
- **Which apps:** every folder under `apps/` with a `pythonista.json` is a Pythonista app:
  `{"name": "Shown name", "install_to": "<folder under myapps>"}` (both optional; `install_to`
  defaults to the folder name). Its other files install to `myapps/<folder>/`. Adding an app to the
  repo is all it takes; the updater finds it.
- Details and lessons: `.claude/skills/pythonista/`.

## Web apps on the phone

A web app is a folder with an `app.json` (name, native calls and sites it may use) and its pages. Give
it a `pythonista.json` too, so Update Apps installs it next to `web-host/`, which lists and runs it. The
page calls iOS through `native.*`: see the headers of [web_host.py](apps/web-host/web_host.py) and
[native.js](apps/web-host/native.js). Launch one with
`pythonista3://myapps/web-host/web_host.py?action=run&root=icloud&argv=<app folder>`, and try it on a
computer with `python3 apps/web-host/web_host.py --desktop --photos <folder>`.
