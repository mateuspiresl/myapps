"""Web Host's native calls on the iPhone (Pythonista 3): pickers, video, clipboard, screen, and the
web view itself. Loaded by web_host.py, which provides CallError and log. Each function in CALLS gets the
WebApp first, then the arguments from native.js by name, and runs on a background thread.

Rules kept here (they come from crashes): no completion blocks, only delegates and synchronous calls;
delegate classes have a new name at each run; UIKit calls run on the main thread; the pasteboard
and pickers wait for animations to end."""
import ctypes
import io
import os
import shutil
import sys
import threading
import time

import console
import ui
from objc_util import (CGSize, ObjCClass, ObjCInstance, create_objc_class, ns, nsurl,
                       on_main_thread)

RUN = int(time.time() * 1000)
picker_lock = threading.Lock()                   # one picker at a time


# ---------- starting ----------

FIRST_RUN = not os.environ.get('WEB_HOST_RAN')   # the environment lasts as long as the app
os.environ['WEB_HOST_RAN'] = '1'


@on_main_thread
def pythonista_screen_ready():
    app = ObjCClass('UIApplication').sharedApplication()
    if app.applicationState() != 0:
        return False
    window = app.keyWindow()
    root = window.rootViewController() if window else None
    return bool(root and root.isViewLoaded() and root.view().window())


def wait_for_pythonista(limit=6, settle=1.0):
    """When our link started Pythonista, showing a view before it has finished opening can
    close the app."""
    if not FIRST_RUN:
        return
    end, ready = time.time() + limit, False
    try:
        while not ready and time.time() < end:
            ready = pythonista_screen_ready()
            if not ready:
                time.sleep(0.1)
    except Exception as e:
        log('launch: ready check failed: %r' % e)
    log('launch: Pythonista %s' % ('is ready' if ready else 'not ready, going on'))
    time.sleep(settle)


def in_share_sheet():
    try:
        import appex
        return bool(appex.is_running_extension())
    except Exception:
        return False


def shared_items(files):
    import appex
    items = list(files)
    for read in (lambda: appex.get_attachments('public.data'), appex.get_images_data):
        if not any(isinstance(i, bytes) or os.path.isfile(str(i)) for i in items):
            try:
                items += list(read() or [])
            except Exception as e:
                log('share sheet: %r' % e)
    return items


def finish_share_sheet(n):
    import appex
    if n:
        console.alert('Saved %d item%s' % (n, '' if n == 1 else 's'), 'Open the app to use them.',
                      'OK', hide_cancel_button=True)
    else:
        console.alert('Nothing to add', 'Share an image, a GIF or a video.', 'OK',
                      hide_cancel_button=True)
    appex.finish()


# ---------- the web view ----------

SCREEN = {'view': None}


class HostView(ui.View):
    def __init__(self, host, url):
        self.host = host
        self.name = 'Web Host'
        self.background_color = 'black' if dark_mode() else 'white'
        self.web = ui.WebView(frame=self.bounds, flex='WH')
        self.web.delegate = self
        self.web.scales_page_to_fit = False
        self.add_subview(self.web)
        no_automatic_insets(self.web)
        self.web.load_url(url)

    def webview_should_start_load(self, webview, url, nav_type):
        if url.startswith(self.host.root) or url.startswith(('about:', 'blob:', 'data:')):
            return True
        if url.startswith('app://wake'):
            threading.Thread(target=self.host.wake, daemon=True).start()
        else:
            log('web view: blocked %s' % url[:200])
        return False

    def webview_did_fail_load(self, webview, code, message):
        if code != -999 and code != 102:         # cancelled, or refused above
            log('web view: load failed: %s %s' % (code, message))

    def will_close(self):
        log('closed')
        self.host.close()


def dark_mode():
    try:
        return ui.get_ui_style() == 'dark'
    except Exception:
        return False


@on_main_thread
def no_automatic_insets(web):
    """The page goes under the status bar and handles the insets itself, in CSS."""
    try:
        for v in ObjCInstance(web).subviews():
            if v.respondsToSelector_('scrollView'):
                v.scrollView().setContentInsetAdjustmentBehavior_(2)        # never
                v.scrollView().setBounces_(False)
    except Exception as e:
        log('insets: not set: %r' % e)


def show(host, url):
    SCREEN['view'] = HostView(host, url)
    SCREEN['view'].present('fullscreen', hide_title_bar=True, animated=True)
    ui.delay(quick_touches, 1.0)                 # once it's in its window


@on_main_thread
def quick_touches():
    """Gestures of the views around the page (like the two-finger swipe that closes it) may hold
    touches back until they know it isn't theirs. Tell them not to. Not the window's own."""
    try:
        view, seen = ObjCInstance(SCREEN['view'].web), []
        while view and not view.isKindOfClass_(ObjCClass('UIWindow')):
            found = view.gestureRecognizers()
            for i in range(found.count() if found else 0):
                g = found.objectAtIndex_(i)
                if g.delaysTouchesBegan() or g.delaysTouchesEnded():
                    seen.append(str(g._get_objc_classname()))
                    g.setDelaysTouchesBegan_(False)
                    g.setDelaysTouchesEnded_(False)
            view = view.superview()
        log('touches: no longer delayed by %s' % (', '.join(seen) or 'anything'))
    except Exception as e:
        log('touches: %r' % e)


class Insets(ctypes.Structure):
    _fields_ = [('top', ctypes.c_double), ('left', ctypes.c_double),
                ('bottom', ctypes.c_double), ('right', ctypes.c_double)]


def app_insets(app):
    @on_main_thread
    def read():
        i = ObjCClass('UIApplication').sharedApplication().keyWindow().safeAreaInsets(
            argtypes=[], restype=Insets)
        return {'top': i.top, 'bottom': i.bottom}
    try:
        return read()
    except Exception as e:
        log('insets: unknown: %r' % e)
        return {'top': 54, 'bottom': 30}


def app_close(app):
    def later():
        SCREEN['view'].close()
    ui.delay(later, 0.2)                         # after this call has answered


def keep_awake(app, on):
    console.set_idle_timer_disabled(bool(on))


# ---------- pickers ----------

PICK = {'cls': None, 'video_cls': None, 'event': None, 'ids': None, 'path': None, 'error': None, 'delegate': None}


def dismiss(picker):
    ObjCInstance(picker).dismissViewControllerAnimated_completion_(True, None)


def picker_didFinishPicking_(_self, _cmd, picker, results):
    ids = []
    try:
        res = ObjCInstance(results)
        for i in range(res.count()):
            aid = res.objectAtIndex_(i).assetIdentifier()
            if aid:
                ids.append(str(aid))
    except Exception as e:
        PICK['error'] = str(e)
    PICK['ids'] = ids
    dismiss(picker)
    PICK['event'].set()


def imagePickerController_didFinishPickingMediaWithInfo_(_self, _cmd, picker, info):
    try:
        url = ObjCInstance(info).objectForKey_('UIImagePickerControllerMediaURL')
        shutil.copyfile(str(url.path()), PICK['target'])      # iOS may delete its file after this
        PICK['path'] = PICK['target']
    except Exception as e:
        PICK['error'] = str(e)
    dismiss(picker)
    PICK['event'].set()


def imagePickerControllerDidCancel_(_self, _cmd, picker):
    dismiss(picker)
    PICK['event'].set()


def present(controller):
    controller.setModalInPresentation_(True)     # closes with its buttons, not with a swipe
    vc = ObjCClass('UIApplication').sharedApplication().keyWindow().rootViewController()
    while vc.presentedViewController():
        vc = vc.presentedViewController()
    vc.presentViewController_animated_completion_(controller, True, None)


@on_main_thread
def present_photo_picker(limit):
    ctypes.cdll.LoadLibrary('/System/Library/Frameworks/PhotosUI.framework/PhotosUI')
    if PICK['cls'] is None:
        PICK['cls'] = create_objc_class('WebHostPhotoDelegate%d' % RUN,
                                        methods=[picker_didFinishPicking_],
                                        protocols=['PHPickerViewControllerDelegate'])
    conf = ObjCClass('PHPickerConfiguration').alloc().initWithPhotoLibrary_(
        ObjCClass('PHPhotoLibrary').sharedPhotoLibrary())
    conf.setSelectionLimit_(limit)
    conf.setFilter_(ObjCClass('PHPickerFilter').imagesFilter())
    try:
        conf.setSelection_(1)                    # in the order they were tapped
    except Exception:
        pass
    picker = ObjCClass('PHPickerViewController').alloc().initWithConfiguration_(conf)
    PICK['delegate'] = PICK['cls'].alloc().init()             # the picker holds it weakly
    picker.setDelegate_(PICK['delegate'])
    present(picker)


@on_main_thread
def present_video_picker(seconds):
    if PICK['video_cls'] is None:
        PICK['video_cls'] = create_objc_class(
            'WebHostVideoDelegate%d' % RUN,
            methods=[imagePickerController_didFinishPickingMediaWithInfo_,
                     imagePickerControllerDidCancel_],
            protocols=['UINavigationControllerDelegate', 'UIImagePickerControllerDelegate'])
    picker = ObjCClass('UIImagePickerController').alloc().init()
    picker.setSourceType_(0)
    picker.setMediaTypes_(ns(['public.movie']))
    picker.setAllowsEditing_(True)               # the trim screen
    picker.setVideoMaximumDuration_(float(seconds))
    picker.setVideoQuality_(3)                   # 640x480
    PICK['delegate'] = PICK['video_cls'].alloc().init()
    picker.setDelegate_(PICK['delegate'])
    present(picker)


def run_picker(show_picker):
    PICK.update(event=threading.Event(), ids=None, path=None, error=None)
    show_picker()
    PICK['event'].wait()
    time.sleep(0.6)                              # its closing animation
    if PICK['error']:
        raise CallError(PICK['error'], 'picker')


def save_image(app, img, max_side=0):
    """A PIL image as a temporary PNG (if transparent) or JPEG, as the page wants it."""
    from PIL import Image
    img = img.convert('RGBA')
    if max_side:
        img.thumbnail((max_side, max_side), Image.LANCZOS)
    clear = img.split()[-1].getextrema()[0] < 255
    full, rel = app.new_tmp('.png' if clear else '.jpg')
    if clear:
        img.save(full, 'PNG', compress_level=1)
    else:
        img.convert('RGB').save(full, 'JPEG', quality=95)
    return {'path': rel, 'name': os.path.basename(rel), 'size': os.path.getsize(full),
            'width': img.width, 'height': img.height}


def photos_pick(app, limit=1, maxSide=2048):
    import photos
    with picker_lock:
        run_picker(lambda: present_photo_picker(limit))
        ids = PICK['ids'] or []
    out = []
    for aid in ids:
        try:
            asset = photos.get_asset_with_local_id(aid)
        except Exception:
            asset = None
        if asset is None:
            raise CallError('To read the photos you pick, Pythonista needs full photo access: '
                            'Settings > Apps > Pythonista > Photos > Full Access.', 'photo-access')
        raw = b''
        try:
            raw = asset.get_image_data(original=True).getvalue()
        except Exception as e:
            log('photo: original not available: %r' % e)
        if raw[:4] == b'GIF8':
            full, rel = app.new_tmp('.gif')
            with open(full, 'wb') as f:
                f.write(raw)
            out.append({'path': rel, 'name': os.path.basename(rel), 'size': len(raw)})
        else:
            del raw
            out.append(save_image(app, asset.get_image(), maxSide))
    return out


def photos_pick_video(app, maxSeconds=10):
    with picker_lock:
        full, rel = app.new_tmp('.mov')
        PICK['target'] = full
        run_picker(lambda: present_video_picker(maxSeconds))
        if not PICK['path']:
            return None
    return {'path': rel, 'size': os.path.getsize(full)}


# ---------- clipboard and other apps ----------

def clipboard_get_image(app):
    import clipboard
    img = clipboard.get_image()
    return save_image(app, img, 2048) if img else None


def clipboard_set_data(app, type, path):
    pb = ObjCClass('UIPasteboard').generalPasteboard()
    data = ObjCClass('NSData').dataWithContentsOfFile_(app.path(path))
    if not data:
        raise CallError('No such file: %s' % path)
    pb.setData_forPasteboardType_(data, type)
    if pb.dataForPasteboardType_(type) is None:
        raise CallError('Could not put it on the clipboard.')
    return {'size': int(data.length())}


def open_url(app, url):
    if not any(url.startswith(p) for p in app.info.get('open_urls') or []):
        raise CallError('Not in app.json open_urls: %s' % url, 'forbidden')

    @on_main_thread
    def go():
        ObjCClass('UIApplication').sharedApplication().openURL_options_completionHandler_(
            nsurl(url), ns({}), None)
    try:
        go()
    except Exception as e:
        log('open: %r' % e)
        import webbrowser
        webbrowser.open(url)


# ---------- video and sound (AVFoundation) ----------

class CMTime(ctypes.Structure):
    _fields_ = [('value', ctypes.c_int64), ('timescale', ctypes.c_int32),
                ('flags', ctypes.c_uint32), ('epoch', ctypes.c_int64)]


LIBS = {}


def libs():
    if not LIBS:
        for fw in ('AVFoundation', 'CoreMedia', 'CoreFoundation', 'UIKit'):
            LIBS[fw] = ctypes.CDLL('/System/Library/Frameworks/%s.framework/%s' % (fw, fw))
        cm, cf, uk = LIBS['CoreMedia'], LIBS['CoreFoundation'], LIBS['UIKit']
        cm.CMSampleBufferGetDataBuffer.restype = ctypes.c_void_p
        cm.CMSampleBufferGetDataBuffer.argtypes = [ctypes.c_void_p]
        cm.CMBlockBufferGetDataLength.restype = ctypes.c_size_t
        cm.CMBlockBufferGetDataLength.argtypes = [ctypes.c_void_p]
        cm.CMBlockBufferCopyDataBytes.restype = ctypes.c_int32
        cm.CMBlockBufferCopyDataBytes.argtypes = [ctypes.c_void_p, ctypes.c_size_t,
                                                  ctypes.c_size_t, ctypes.c_void_p]
        cf.CFRelease.argtypes = [ctypes.c_void_p]
        uk.UIImagePNGRepresentation.restype = ctypes.c_void_p
        uk.UIImagePNGRepresentation.argtypes = [ctypes.c_void_p]
    return LIBS


def av_asset(path):
    libs()
    return ObjCClass('AVURLAsset').alloc().initWithURL_options_(
        ObjCClass('NSURL').fileURLWithPath_(path), None)


def video_seconds(asset, limit):
    try:
        d = asset.duration(argtypes=[], restype=CMTime)
        s = d.value / float(d.timescale)
        if s > 0:
            return min(s, limit)
    except Exception as e:
        log('video: length unknown: %r' % e)
    return limit                                 # frames past the end are skipped anyway


def gif_from_frames(app, frames, fps):
    """GIF times are in 1/100 s, so frame lengths alternate to keep the speed right."""
    if not frames:
        raise CallError('No frames could be read from the video.', 'video')
    ends = [int(round(100.0 * i / fps)) * 10 for i in range(len(frames) + 1)]
    full, rel = app.new_tmp('.gif')
    frames[0].save(full, 'GIF', save_all=True, append_images=frames[1:], loop=0,
                   duration=[b - a for a, b in zip(ends, ends[1:])])
    return {'path': rel, 'frames': len(frames), 'seconds': len(frames) / float(fps)}


def video_to_gif(app, path, fps=15, maxSide=400, maxSeconds=10):
    from PIL import Image
    lib, asset = libs(), av_asset(app.path(path))
    gen = ObjCClass('AVAssetImageGenerator').alloc().initWithAsset_(asset)
    gen.setAppliesPreferredTrackTransform_(True)
    gen.setMaximumSize_(CGSize(maxSide, maxSide))
    for setter in ('setRequestedTimeToleranceBefore_', 'setRequestedTimeToleranceAfter_'):
        try:
            getattr(gen, setter)(CMTime(0, 1, 1, 0), argtypes=[CMTime], restype=None)
        except Exception as e:
            log('video: %s not set: %r' % (setter, e))
    frames = []
    for i in range(max(1, int(video_seconds(asset, maxSeconds) * fps))):
        cg = gen.copyCGImageAtTime_actualTime_error_(
            CMTime(int(i * 6000 / fps), 6000, 1, 0), None, None,
            argtypes=[CMTime, ctypes.c_void_p, ctypes.c_void_p], restype=ctypes.c_void_p)
        if not cg:
            continue
        try:
            uimg = ObjCClass('UIImage').imageWithCGImage_(cg)
            data = ObjCInstance(lib['UIKit'].UIImagePNGRepresentation(uimg.ptr))
            png = ctypes.string_at(data.bytes(), data.length())
        finally:
            lib['CoreFoundation'].CFRelease(cg)
        frames.append(Image.open(io.BytesIO(png)).convert('RGB').quantize(256))
    return gif_from_frames(app, frames, fps)


def icon_png(app, path, size=96):
    """The first frame of an image, squeezed into a size x size PNG. Pillow can't read WebP here, iOS can."""
    from PIL import Image
    with open(app.path(path), 'rb') as f:
        raw = f.read()
    try:
        img = Image.open(io.BytesIO(raw))
        img.load()
    except Exception:
        uimg = ui.Image.from_data(raw)
        if uimg is None:
            raise CallError('This image could not be read.', 'image')
        img = Image.open(io.BytesIO(uimg.to_png()))
    full, rel = app.new_tmp('.png')
    img.convert('RGBA').resize((size, size), Image.LANCZOS).save(full, 'PNG', optimize=True)
    return {'path': rel, 'size': os.path.getsize(full)}


def audio_pcm(app, path, rate=48000, maxSeconds=10):
    lib, asset = libs(), av_asset(app.path(path))
    tracks = asset.tracksWithMediaType_('soun')
    if not tracks or not tracks.count():
        return None
    reader = ObjCClass('AVAssetReader').alloc().initWithAsset_error_(asset, None)
    if not reader:
        return None
    out = ObjCClass('AVAssetReaderAudioMixOutput').assetReaderAudioMixOutputWithAudioTracks_audioSettings_(
        tracks, ns({'AVFormatIDKey': 1819304813, 'AVSampleRateKey': rate, 'AVNumberOfChannelsKey': 1,
                    'AVLinearPCMBitDepthKey': 16, 'AVLinearPCMIsFloatKey': False,
                    'AVLinearPCMIsBigEndianKey': False, 'AVLinearPCMIsNonInterleaved': False}))
    reader.addOutput_(out)
    if not reader.startReading():
        return None
    limit, size = int(maxSeconds * rate) * 2, 0
    full, rel = app.new_tmp('.pcm')
    with open(full, 'wb') as f:
        while size < limit:
            sb = out.copyNextSampleBuffer(restype=ctypes.c_void_p, argtypes=[])
            if not sb:
                break
            try:
                bb = lib['CoreMedia'].CMSampleBufferGetDataBuffer(sb)
                if bb:
                    n = lib['CoreMedia'].CMBlockBufferGetDataLength(bb)
                    buf = ctypes.create_string_buffer(n)
                    lib['CoreMedia'].CMBlockBufferCopyDataBytes(bb, 0, n, buf)
                    f.write(buf.raw[:limit - size])
                    size += n
            finally:
                lib['CoreFoundation'].CFRelease(sb)
    reader.cancelReading()
    return {'path': rel, 'rate': rate, 'samples': min(size, limit) // 2} if size else None


CALLS = {
    'photos.pick': photos_pick, 'photos.pickVideo': photos_pick_video,
    'media.videoToGif': video_to_gif, 'media.audioPcm': audio_pcm, 'media.iconPng': icon_png,
    'clipboard.getImage': clipboard_get_image, 'clipboard.setData': clipboard_set_data,
    'open.url': open_url, 'screen.keepAwake': keep_awake,
    'app.insets': app_insets, 'app.close': app_close,
}
