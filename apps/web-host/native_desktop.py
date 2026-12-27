"""Web Host's native calls on a computer: stand-ins for trying web apps in a normal browser.
Pickers return the files in PHOTOS, videos go through ffmpeg, the clipboard is a folder."""
import glob
import os
import shutil
import subprocess

PHOTOS = PASTEBOARD = ''


def pick(app, pattern, limit):
    out = []
    for f in sorted(sum((glob.glob(os.path.join(PHOTOS, '*.' + e)) for e in pattern), []))[:limit]:
        full, rel = app.new_tmp(os.path.splitext(f)[1].lower())
        shutil.copyfile(f, full)
        out.append({'path': rel, 'name': os.path.basename(f), 'size': os.path.getsize(full)})
    return out


def video_to_gif(app, path, fps=15, maxSide=400, maxSeconds=10):
    full, rel = app.new_tmp('.gif')
    scale = "fps=%s,scale='if(gt(iw,ih),min(%d,iw),-1)':'if(gt(iw,ih),-1,min(%d,ih))'" % (fps, maxSide, maxSide)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-t', str(maxSeconds), '-i', app.path(path),
                    '-vf', scale + ',split[a][b];[a]palettegen[p];[b][p]paletteuse', full], check=True)
    return {'path': rel}


def audio_pcm(app, path, rate=48000, maxSeconds=10):
    full, rel = app.new_tmp('.pcm')
    r = subprocess.run(['ffmpeg', '-v', 'error', '-y', '-t', str(maxSeconds), '-i', app.path(path), '-vn',
                        '-f', 's16le', '-ac', '1', '-ar', str(rate), full])
    if r.returncode or not os.path.getsize(full):
        return None
    return {'path': rel, 'rate': rate, 'samples': os.path.getsize(full) // 2}


def icon_png(app, path, size=96):
    from PIL import Image
    full, rel = app.new_tmp('.png')
    Image.open(app.path(path)).convert('RGBA').resize((size, size), Image.LANCZOS).save(full, 'PNG', optimize=True)
    return {'path': rel, 'size': os.path.getsize(full)}


def set_data(app, type, path):
    os.makedirs(PASTEBOARD, exist_ok=True)
    shutil.copyfile(app.path(path), os.path.join(PASTEBOARD, type))
    return {'size': os.path.getsize(app.path(path))}


CALLS = {
    'photos.pick': lambda app, limit=1, maxSide=0: pick(app, ('jpg', 'png', 'gif'), limit),
    'photos.pickVideo': lambda app, maxSeconds=10: (pick(app, ('mp4', 'mov'), 1) or [None])[0],
    'media.videoToGif': video_to_gif, 'media.audioPcm': audio_pcm, 'media.iconPng': icon_png,
    'clipboard.getImage': lambda app: (pick(app, ('png',), 1) or [None])[0],
    'clipboard.setData': set_data,
    'open.url': lambda app, url: log('would open %s' % url),
    'screen.keepAwake': lambda app, on: None,
    'app.insets': lambda app: {'top': 0, 'bottom': 0},
    'app.close': lambda app: None,
}
