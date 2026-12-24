"""
Update Apps: see which of my Pythonista apps have new versions on GitHub, and install or
update them.

Where it lives: at the top of a "myapps" folder in Pythonista's iCloud, which mirrors the
repo's apps/ folder. Each app goes in its own subfolder and keeps its data there:

    myapps/                         (iCloud)
        update_apps.py              this script
        .app_backups/               replaced versions
        sticker-packs/sticker_packs.py
        <app>/...

To set up a phone, put this script in myapps/ and run it: it installs the apps.
Home-screen shortcut: Shortcuts app > Open URLs >
pythonista3://myapps/update_apps.py?action=run&root=icloud

Which apps (the list lives in the repo, not here)
  Any folder apps/<app>/ on main that contains a pythonista.json is a Pythonista app.
  pythonista.json: {"name": "Shown name", "install_to": "<folder under myapps>"}, both
  optional. install_to defaults to <app>; "." means myapps/ itself (used by this updater).
  Every other file in the folder is installed there, keeping subfolders. Folders without a
  pythonista.json (apps of other kinds) are ignored. Files removed from the repo are left alone
  on the phone.

What it does
  - Shows each app's state: up to date, update available (how many files, when the app last
    changed and that commit's message), or not on this phone yet.
  - When something differs: "Update all", or "Choose..." to tick the apps to update.
  - Missing folders are created. Replaced files go to .app_backups/ (path separators become "__",
    plus the date and time).
  - It lists itself like any app, so it can update itself (the new version runs next time).

How "needs an update" is decided
  Each local file's git blob hash (sha1 of "blob <size>\\0" + contents, the hash git gives a
  file) is compared with the file's hash on main, taken from one request for the repo's file
  tree. It is exact per file, so other apps' commits don't matter. A difference can also mean
  the file was edited on the phone; the backup keeps that copy.

Network (public repo, no token): 1 request for the tree, 1 per app for its pythonista.json,
1 per differing app for its last commit, 1 per file installed (GitHub's contents API, not
raw.githubusercontent.com, whose cache can lag a few minutes after a merge). Downloads are
checked against the expected hash.

Keep this header in step with the code; it is documentation, not a change log.
"""
import datetime
import hashlib
import json
import os
import time

import console
import dialogs
import requests

REPO = 'mateuspiresl/myapps'
BRANCH = 'main'
APPS_DIR = 'apps/'
MARKER = 'pythonista.json'

HERE = os.path.dirname(os.path.abspath(__file__))
BACKUPS = os.path.join(HERE, '.app_backups')
API = 'https://api.github.com/repos/%s' % REPO
HEADERS = {'User-Agent': 'pythonista-update-apps', 'Accept': 'application/vnd.github+json'}
SELF = os.path.abspath(__file__)


def blob_sha(data):
    """The hash git gives a file with these contents."""
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def remote_tree():
    """{path: blob sha} for every file on the branch."""
    r = requests.get('%s/git/trees/%s' % (API, BRANCH), params={'recursive': '1'},
                     headers=HEADERS, timeout=30)
    r.raise_for_status()
    return {e['path']: e['sha'] for e in r.json().get('tree', []) if e.get('type') == 'blob'}


def get_file(path, expect_sha=None):
    r = requests.get('%s/contents/%s' % (API, path), params={'ref': BRANCH},
                     headers=dict(HEADERS, Accept='application/vnd.github.raw'), timeout=60)
    r.raise_for_status()
    if expect_sha and blob_sha(r.content) != expect_sha:
        raise ValueError('download of %s did not match the repo version, try again' % path)
    return r.content


def last_change(path):
    """(ISO date, first line of the message) of the latest commit touching path."""
    try:
        r = requests.get('%s/commits' % API, params={'path': path, 'sha': BRANCH, 'per_page': 1},
                         headers=HEADERS, timeout=30)
        r.raise_for_status()
        c = r.json()[0]['commit']
        return c['committer']['date'], c['message'].splitlines()[0]
    except Exception:
        return None, ''


def ago(iso):
    if not iso:
        return ''
    t = datetime.datetime.strptime(iso, '%Y-%m-%dT%H:%M:%SZ')
    s = (datetime.datetime.utcnow() - t).total_seconds()
    if s < 3600:
        return '%d min ago' % max(1, s // 60)
    if s < 86400:
        return '%d h ago' % (s // 3600)
    days = int(s // 86400)
    return 'yesterday' if days == 1 else '%d days ago' % days


def safe_join(root, rel):
    """root/rel, refusing paths that would leave root."""
    dest = os.path.abspath(os.path.join(root, *rel.split('/')))
    if dest != root and not dest.startswith(root + os.sep):
        raise ValueError('refusing to write outside myapps: %s' % rel)
    return dest


def find_apps(tree):
    """Pythonista apps on the branch: folders under apps/ that hold a pythonista.json."""
    apps = []
    for path in sorted(tree):
        parts = path.split('/')
        if len(parts) == 3 and path.startswith(APPS_DIR) and parts[2] == MARKER:
            folder = parts[1]
            prefix = APPS_DIR + folder + '/'
            try:
                meta = json.loads(get_file(path).decode('utf-8') or '{}')
            except Exception:
                meta = {}
            install_to = str(meta.get('install_to') or folder).strip('/')
            target = HERE if install_to == '.' else safe_join(HERE, install_to)
            files = {}
            for p, sha in tree.items():
                if p.startswith(prefix) and p != path:
                    files[p] = (safe_join(target, p[len(prefix):]), sha)
            apps.append({'folder': folder, 'name': meta.get('name') or folder,
                         'prefix': prefix, 'files': files})
    return apps


def check():
    apps = find_apps(remote_tree())
    for a in apps:
        stale, missing = [], 0
        for path, (local, sha) in a['files'].items():
            if not os.path.exists(local):
                missing += 1
                stale.append(path)
            else:
                with open(local, 'rb') as f:
                    if blob_sha(f.read()) != sha:
                        stale.append(path)
        a['stale'] = stale
        if not stale:
            a['state'] = 'current'
        elif missing == len(a['files']):
            a['state'] = 'new'
        else:
            a['state'] = 'update'
        if stale:
            a['date'], a['why'] = last_change(a['prefix'].rstrip('/'))
    return apps


def describe(a):
    if a['state'] == 'current':
        return '%s: up to date' % a['name']
    n = len(a['stale'])
    head = '%s: %s' % (a['name'], 'not on this phone yet' if a['state'] == 'new' else
                       'update (%d file%s)' % (n, '' if n == 1 else 's'))
    when = ago(a.get('date'))
    detail = ', '.join(x for x in (('changed ' + when) if when else '', a.get('why')) if x)
    return head + (' - %s' % detail if detail else '')


def install(a):
    for path in a['stale']:
        local, sha = a['files'][path]
        data = get_file(path, sha)
        os.makedirs(os.path.dirname(local), exist_ok=True)
        if os.path.exists(local):
            os.makedirs(BACKUPS, exist_ok=True)
            rel = os.path.relpath(local, HERE).replace(os.sep, '__')
            os.replace(local, os.path.join(BACKUPS, '%s.%s' % (rel, time.strftime('%Y%m%d-%H%M%S'))))
        tmp = local + '.tmp'
        with open(tmp, 'wb') as f:
            f.write(data)
        os.replace(tmp, local)


def alert(title, message, *buttons):
    """console.alert that returns 0 on Cancel instead of raising."""
    try:
        if buttons:
            return console.alert(title, message, *buttons)
        return console.alert(title, message, 'OK', hide_cancel_button=True)
    except KeyboardInterrupt:
        return 0


def main():
    console.show_activity('Checking %s...' % REPO)
    try:
        apps = check()
    except Exception as e:
        console.hide_activity()
        alert('Update Apps', "Couldn't read the repo.\n\n%s" % e)
        return
    console.hide_activity()
    if not apps:
        alert('Update Apps', 'No Pythonista apps found in %s (folders under apps/ with a %s).'
              % (REPO, MARKER))
        return

    pending = [a for a in apps if a['state'] != 'current']
    overview = '\n'.join(describe(a) for a in apps)
    if not pending:
        alert('All apps are up to date', overview)
        return

    choice = alert('Updates available', overview, 'Update all (%d)' % len(pending), 'Choose...')
    if choice == 1:
        chosen = pending
    elif choice == 2:
        labels = [describe(a) for a in pending]
        try:
            picked = dialogs.list_dialog('Choose apps to update', labels, multiple=True)
        except Exception:
            picked = None
        if not picked:
            return
        chosen = [a for a, label in zip(pending, labels) if label in picked]
    else:
        return

    results = []
    console.show_activity('Updating...')
    for a in chosen:
        try:
            install(a)
            results.append('%s: %s' % (a['name'], 'installed' if a['state'] == 'new' else 'updated'))
        except Exception as e:
            results.append('%s: failed (%s)' % (a['name'], e))
    console.hide_activity()
    if any(SELF in [local for local, _ in a['files'].values()] for a in chosen):
        results.append('\nUpdate Apps itself was updated: the new version runs next time.')
    alert('Done', '\n'.join(results))


if __name__ == '__main__':
    main()
