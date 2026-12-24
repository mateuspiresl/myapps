"""Load a Pythonista script on normal Python, with Pythonista's modules stubbed.

    import pythonista_stubs as ps
    app = ps.load('/path/to/app.py', data_dir='/tmp/appdata')   # module object, nothing shown
    app.some_function(...)                                        # call and check logic
    ps.pasteboard                                                 # what the app put on the pasteboard

- console, dialogs, photos, clipboard, sound, keyboard, ui and objc_util are replaced by inert
  stubs: ui.View is a plain object, @ui.in_background / @on_main_thread run inline, and
  ObjCClass returns a recorder with a working UIPasteboard and UIApplication.
- Code that drives the real UI, objc_util or a web view can't run here: replace those functions
  on the loaded module with stand-ins (e.g. ffmpeg for AVFoundation, Pillow for encoders).
- data_dir: created for you. Apps name their data paths differently, so after loading point
  them at it yourself (e.g. app.ROOT = data_dir; also any paths derived from it at import time).
"""
import importlib.util
import os
import sys
import types

pasteboard = {}
opened_urls = []
calls = []


class _Anything(object):
    """Accepts any attribute access or call and records it."""

    def __init__(self, name='obj'):
        self._name = name

    def __getattr__(self, attr):
        return _Anything('%s.%s' % (self._name, attr))

    def __call__(self, *a, **k):
        calls.append((self._name, a, k))
        return _Anything(self._name + '()')

    def __bool__(self):
        return True


class _Pasteboard(object):
    def setData_forPasteboardType_(self, data, kind):
        pasteboard[str(kind)] = data

    def dataForPasteboardType_(self, kind):
        return pasteboard.get(str(kind))

    def setString_(self, text):
        pasteboard['public.utf8-plain-text'] = text


class _Class(_Anything):
    def generalPasteboard(self):
        return _Pasteboard()

    def sharedApplication(self):
        app = _Anything('UIApplication')
        app.openURL_options_completionHandler_ = lambda url, *a, **k: opened_urls.append(url)
        return app


def _install():
    for name in ('console', 'dialogs', 'photos', 'clipboard', 'sound', 'keyboard', 'speech',
                 'keychain'):
        sys.modules[name] = _module(name)
    ui = _module('ui')
    ui.View = object
    ui.in_background = lambda f: f
    ui.delay = lambda f, t: f()

    class WebView(object):
        def load_html(self, html):
            self.html = html

        def eval_js(self, js):
            calls.append(('eval_js', js[:80], {}))
            return ''
    ui.WebView = WebView
    sys.modules['ui'] = ui

    objc = _module('objc_util')
    objc.ObjCClass = lambda name: _Class(name)
    objc.ObjCInstance = lambda ptr: _Anything('ObjCInstance')
    objc.ns = lambda x: x
    objc.nsurl = lambda u: u
    objc.on_main_thread = lambda f: f
    objc.create_objc_class = lambda name, *a, **k: _Class(name)
    objc.ObjCBlock = lambda f, *a, **k: f
    for s in ('CGSize', 'CGRect', 'CGPoint'):
        setattr(objc, s, lambda *a: a)
    sys.modules['objc_util'] = objc


def _module(name):
    m = types.ModuleType(name)
    m.__getattr__ = lambda attr: _Anything('%s.%s' % (name, attr))   # any missing name
    return m


def load(path, data_dir=None, name=None):
    """Import the script at path with stubs installed. Its `if __name__ == '__main__'` block
    does not run. Returns the module."""
    _install()
    name = name or os.path.splitext(os.path.basename(path))[0]
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    if data_dir:
        os.makedirs(data_dir, exist_ok=True)
    return mod
