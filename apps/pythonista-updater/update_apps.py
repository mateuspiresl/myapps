"""
Update Apps: pull the latest versions of my Pythonista apps from GitHub, in one tap.

Run it from Pythonista or a home-screen shortcut (Shortcuts app > Open URLs >
pythonista3://update_apps.py?action=run). For every entry in APPS it downloads the file from
the repo's main branch, replaces the local copy only if it changed, keeps the replaced file in
.app_backups/ next to this script, and shows a summary. It updates itself too.

Public repo: no setup. Private repo: on first run it asks for a GitHub token (a fine-grained
token with read-only "Contents" access to this one repo) and keeps it in Pythonista's
keychain. "Forget token" in the summary dialog clears it.

Adding an app: add a line to APPS (repo path -> local file name, relative to this script's
folder). Keep this header in step with the code; it is documentation, not a change log.
"""
import os
import time

import console
import keychain
import requests

REPO = 'mateuspiresl/myapps'        # GitHub owner/name of the apps repo
BRANCH = 'main'
APPS = {                            # repo path -> local file (next to this script)
    'apps/sticker-packs/sticker_packs.py': 'sticker_packs.py',
    'apps/pythonista-updater/update_apps.py': 'update_apps.py',
}

HERE = os.path.dirname(os.path.abspath(__file__))
BACKUPS = os.path.join(HERE, '.app_backups')
KEY_SERVICE = 'github-apps-repo'


class NeedToken(Exception):
    pass


def fetch(path, token):
    url = 'https://api.github.com/repos/%s/contents/%s?ref=%s' % (REPO, path, BRANCH)
    headers = {'Accept': 'application/vnd.github.raw', 'User-Agent': 'pythonista-update-apps'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    r = requests.get(url, headers=headers, timeout=30)
    if r.status_code in (401, 403, 404) and not token:
        raise NeedToken()               # private repo (GitHub answers 404 without a token)
    r.raise_for_status()
    return r.content


def ask_token():
    try:
        t = console.password_alert('GitHub token',
                                   'The repo %s is private. Paste a token with read-only '
                                   'Contents access to it. It is kept in the keychain.' % REPO)
    except KeyboardInterrupt:
        return None
    t = (t or '').strip()
    if t:
        keychain.set_password(KEY_SERVICE, REPO, t)
    return t or None


def update_one(repo_path, local_name, token):
    data = fetch(repo_path, token)
    local = os.path.join(HERE, local_name)
    if os.path.exists(local):
        with open(local, 'rb') as f:
            if f.read() == data:
                return 'unchanged'
        os.makedirs(BACKUPS, exist_ok=True)
        stamp = time.strftime('%Y%m%d-%H%M%S')
        os.replace(local, os.path.join(BACKUPS, '%s.%s' % (local_name, stamp)))
        status = 'updated'
    else:
        status = 'added'
    tmp = local + '.tmp'
    with open(tmp, 'wb') as f:
        f.write(data)
    os.replace(tmp, local)
    return status


def main():
    if '/' not in REPO or REPO == 'OWNER/REPO':
        console.alert('Update Apps', 'Set REPO at the top of this script first.', 'OK',
                      hide_cancel_button=True)
        return
    token = keychain.get_password(KEY_SERVICE, REPO)
    lines = []
    console.show_activity('Checking %s...' % REPO)
    try:
        for repo_path, local_name in APPS.items():
            try:
                try:
                    status = update_one(repo_path, local_name, token)
                except NeedToken:
                    console.hide_activity()
                    token = ask_token()
                    if not token:
                        lines.append('%s: skipped (no token)' % local_name)
                        continue
                    console.show_activity('Checking %s...' % REPO)
                    status = update_one(repo_path, local_name, token)
            except Exception as e:
                status = 'failed (%s)' % e
            lines.append('%s: %s' % (local_name, status))
            print(lines[-1])
    finally:
        console.hide_activity()
    try:
        choice = console.alert('Update Apps', '\n'.join(lines), 'OK', 'Forget token')
    except KeyboardInterrupt:
        return
    if choice == 2:
        keychain.delete_password(KEY_SERVICE, REPO)


if __name__ == '__main__':
    main()
