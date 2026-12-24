"""
Update Apps: see which of my Pythonista apps have new versions on GitHub and update them.

Where it lives: at the top of a "myapps" folder in Pythonista's iCloud, which mirrors the
repo's apps/ folder. Each app goes in its own subfolder, and keeps its data there too:

    myapps/                     (iCloud)
        update_apps.py          this script
        .app_backups/           replaced versions
        sticker-packs/sticker_packs.py
        <app-name>/<script>.py  ...

To set up a phone, put this script in myapps/ and run it: it installs the apps.
Home-screen shortcut: Shortcuts app > Open URLs >
pythonista3://myapps/update_apps.py?action=run&root=icloud

What it does
  - Checks every app in APPS against the repo's main branch and shows each one's state:
    up to date, update available (with when it last changed and that commit's message),
    not on the phone yet, or missing from the repo.
  - When something differs: "Update all", or "Choose..." to tick the apps to update.
  - Missing folders are created. Replaced files go to .app_backups/ (folder separators in the
    name become "__", plus the date and time).
  - It lists itself like any app, so it can update itself (the new version runs next time).

How "needs an update" is decided
  Each local file's git blob hash (sha1 of "blob <size>\\0" + contents, the hash git gives a
  file) is compared with the file's hash on main, taken from one request for the repo's file
  tree. It is exact per file, so other apps' commits don't matter. A difference can also mean
  the file was edited on the phone; the backup keeps that copy.

Network (public repo, no token): 1 request for the tree, 1 per differing app for its last
commit, 1 per update for the file (GitHub's contents API, not raw.githubusercontent.com, whose
cache can lag a few minutes after a merge). Downloads are checked against the expected hash.

Adding an app: add a line to APPS (repo path -> local path, relative to this script's folder;
by convention apps/<app>/<file> -> <app>/<file>).
Keep this header in step with the code; it is documentation, not a change log.
"""
import datetime
import hashlib
import os
import time

import console
import dialogs
import requests

REPO = 'mateuspiresl/myapps'
BRANCH = 'main'
APPS = {                            # repo path -> local path, relative to this script's folder
    'apps/sticker-packs/sticker_packs.py': 'sticker-packs/sticker_packs.py',
    'apps/pythonista-updater/update_apps.py': 'update_apps.py',
}

HERE = os.path.dirname(os.path.abspath(__file__))
BACKUPS = os.path.join(HERE, '.app_backups')
API = 'https://api.github.com/repos/%s' % REPO
HEADERS = {'User-Agent': 'pythonista-update-apps', 'Accept': 'application/vnd.github+json'}
SELF = os.path.basename(os.path.abspath(__file__))


def blob_sha(data):
    """The hash git gives a file with these contents."""
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def remote_tree():
    """{path: blob sha} for every file on the branch."""
    r = requests.get('%s/git/trees/%s' % (API, BRANCH), params={'recursive': '1'},
                     headers=HEADERS, timeout=30)
    r.raise_for_status()
    return {e['path']: e['sha'] for e in r.json().get('tree', []) if e.get('type') == 'blob'}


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


def check():
    """One entry per app: name, repo path, state, and for differing apps when/why it changed."""
    tree = remote_tree()
    apps = []
    for path, name in APPS.items():
        a = {'name': name, 'path': path, 'sha': tree.get(path)}
        local = os.path.join(HERE, name)
        if not a['sha']:
            a['state'] = 'missing'
        elif not os.path.exists(local):
            a['state'] = 'new'
        else:
            with open(local, 'rb') as f:
                a['state'] = 'current' if blob_sha(f.read()) == a['sha'] else 'update'
        if a['state'] in ('update', 'new'):
            a['date'], a['why'] = last_change(path)
        apps.append(a)
    return apps


def describe(a):
    if a['state'] == 'current':
        return '%s: up to date' % a['name']
    if a['state'] == 'missing':
        return '%s: not in the repo' % a['name']
    when = ago(a.get('date'))
    head = '%s: %s' % (a['name'], 'not on this phone yet' if a['state'] == 'new' else 'update')
    detail = ', '.join(x for x in (('changed ' + when) if when else '', a.get('why')) if x)
    return head + (' (%s)' % detail if detail else '')


def download(a):
    r = requests.get('%s/contents/%s' % (API, a['path']), params={'ref': BRANCH},
                     headers=dict(HEADERS, Accept='application/vnd.github.raw'), timeout=60)
    r.raise_for_status()
    if blob_sha(r.content) != a['sha']:
        raise ValueError('download did not match the repo version, try again')
    return r.content


def install(a):
    data = download(a)
    local = os.path.join(HERE, a['name'])
    os.makedirs(os.path.dirname(local), exist_ok=True)
    if os.path.exists(local):
        os.makedirs(BACKUPS, exist_ok=True)
        backup = '%s.%s' % (a['name'].replace('/', '__'), time.strftime('%Y%m%d-%H%M%S'))
        os.replace(local, os.path.join(BACKUPS, backup))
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
        alert('Update Apps', "Couldn't reach GitHub.\n\n%s" % e)
        return
    console.hide_activity()

    pending = [a for a in apps if a['state'] in ('update', 'new')]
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
    if any(a['name'] == SELF for a in chosen):
        results.append('\nUpdate Apps itself was updated: the new version runs next time.')
    alert('Done', '\n'.join(results))


if __name__ == '__main__':
    main()
