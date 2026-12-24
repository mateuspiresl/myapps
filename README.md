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
- **Changes land through pull requests** into `main`: work on a branch, open a PR, Mateus merges.
  `main` is what the phone pulls.

## Apps

| App | Kind | What it does |
|---|---|---|
| [sticker-packs](apps/sticker-packs/sticker_packs.py) | Pythonista (iPhone) | WhatsApp sticker packs: static, animated and with sound; Pinterest sync; editor |
| [pythonista-updater](apps/pythonista-updater/update_apps.py) | Pythonista (iPhone) | Shows which Pythonista apps have new versions here and updates them (all or chosen) |

Add a row when you add an app.

## Pythonista apps on the phone

- **First install:** import the script once (open the file in the Claude app, Share → Run Pythonista
  Script → import), including `update_apps.py`.
- **Updates:** run **Update Apps** (`pythonista3://update_apps.py?action=run`, handy as a
  home-screen shortcut). It compares each app in its `APPS` table with `main` (by the file's git
  hash), shows what changed and when, and updates all or the ones you choose, keeping backups.
  It lists itself too. When adding a Pythonista app, add it to `APPS`.
- Details and lessons: `.claude/skills/pythonista/`.
