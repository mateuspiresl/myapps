"""
Sticker Packs: opens the app, which is a web page (apps/sticker-packs-web/) run by Web Host
(apps/web-host/). This script keeps the address that home-screen icons and the share-sheet shortcut use:
    pythonista3://myapps/sticker-packs/sticker_packs.py?action=run&root=icloud
Files shared to it (Shortcuts: Run Pythonista Script, Input Files = Shortcut Input, Run in Pythonista on)
go to the app's inbox.
"""
import importlib.util
import os
import sys

APP = 'sticker-packs-web'
APPS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOST = os.path.join(APPS, 'web-host', 'web_host.py')


def main():
    if not all(os.path.exists(f) for f in (HOST, os.path.join(APPS, APP, 'app.json'))):
        import console
        console.alert('Almost there', 'Run Update Apps and update everything, then open this again.',
                      'OK', hide_cancel_button=True)
        return
    sys.argv[1:] = [APP] + sys.argv[1:]
    spec = importlib.util.spec_from_file_location('web_host', HOST)
    host = importlib.util.module_from_spec(spec)
    sys.modules['web_host'] = host               # kept: its threads go on after this script ends
    spec.loader.exec_module(host)
    host.main_ios()


if __name__ == '__main__':
    main()
