---
name: myapps
description: Manage Mateus's apps repo (github.com/mateuspiresl/myapps): add a new app, change an existing one, keep the README and app list right, and push to main. Use for any work on an app that lives there or should.
---

# myapps

`mateuspiresl/myapps` (public) holds every app Mateus and Claude build together: phone apps
in Pythonista, scripts, services. It is the source of truth for their code.

```
README.md          what the repo is, conventions, the app table
LICENSE            MIT
apps/<app-name>/   one folder per app, of any kind
.claude/skills/    skills for this repo (this one, pythonista)
```

## Getting the repo

If it isn't in the session yet, attach it with `add_repo` (owner `mateuspiresl`, repo `myapps`,
access `push`), clone it and work on `main`. Read the README first: it has the conventions and
the app table.

## Pushing

**Commit and push straight to `main`. No branch or pull request is needed.** Before pushing,
`git pull --rebase` so you don't overwrite changes from another session. Write commit messages
that say what changed and why, end them with the `Co-Authored-By` line, and push only work
that was checked (below).

`main` is what the phone pulls, so a push reaches Mateus the next time he runs Update Apps.

## Adding an app

1. **Folder:** `apps/<app-name>/`, English, kebab-case (`sticker-packs`). Files in English too.
2. **Header:** the app's main file starts with a header (docstring or comment) that documents
   it: features, how it's used and launched, storage, external rules it relies on, how it works,
   optimizations worth keeping, how to test it. It describes the app as it is now, with no dates,
   versions or change log; git has the history.
3. **README:** add a row to the app table (name linking to the main file, kind, one line on
   what it does).
4. **Pythonista apps:** also add `apps/<app-name>/pythonista.json`, e.g. `{"name": "Sticker
   Packs"}`. That alone makes Update Apps find it and install every other file in the folder to
   `myapps/<app-name>/` in Pythonista's iCloud. Optional `"install_to"` changes the folder
   (`"."` puts files at the top of `myapps/`, used only by the updater). Keep runtime data
   out of the repo: apps write it next to themselves on the phone. Use the **pythonista** skill
   for building it.
   - **Web apps** (preferred for anything with screens): HTML + JavaScript in `apps/<app-name>/` with
     an `app.json`, run by `apps/web-host/`, which gives pages native calls (`native.*`). Read the headers
     of `web_host.py` and `native.js`, and use `apps/sticker-packs-web/` as the example. They need a
     `pythonista.json` too. Add missing native calls to the host, for every app to use. Test with
     `web_host.py --desktop` and a headless browser.
5. **Other kinds** (scripts, services, web pages): no marker file. Put run or deploy steps in the
   header, and anything shared in the README.
6. Check it (below), commit, push, and tell Mateus how to get it: for Pythonista apps, run
   Update Apps; the launch URL is `pythonista3://myapps/<app-name>/<script>.py?action=run&root=icloud`.

## Changing an app

1. Pull `main` and read the app's header before touching code.
2. If Mateus edited the app on his phone, ask for his file and commit it first, then work on top.
   Never work from old chat copies or attachments of the code.
3. Make the change, then rewrite the header so it still describes the app as it is.
4. Update the README row if what the app does changed. If a Pythonista app is renamed or moved,
   say that the old folder stays on the phone until he deletes it (the updater never deletes).
5. Check it, commit, push, and say in a few lines what changed, how to try it, and what's
   untested.

## Checking before you push

- Run what you can here: tests, a stubbed run, `python3 -m py_compile` at least.
- For Pythonista apps, the pythonista skill's `scripts/pythonista_stubs.py` loads a script with
  Pythonista's modules stubbed. Say plainly what only the phone can show.
- Don't commit caches, `.DS_Store`, secrets or tokens (`.gitignore` covers the usual ones).

## Pythonista work

For anything that runs in Pythonista on the iPhone (UI, iOS APIs, photos, web views, media,
the updater), load the **pythonista** skill too. It covers the runtime rules, what has crashed,
and off-device testing; this skill covers the repo.
