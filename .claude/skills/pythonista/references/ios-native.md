# iOS APIs from Pythonista (objc_util and ctypes)

## Basics
- `ObjCClass('Name')`, then methods with `:` written as `_` (`initWithURL_options_`).
  `ns(obj)` converts Python to Objective-C (bytes→NSData, dict→NSDictionary);
  `nsurl('https://…')` makes a web URL; file URLs use `ObjCClass('NSURL').fileURLWithPath_(path)`.
- Structs and raw pointers: pass `argtypes=[...]` and `restype=...` as keyword arguments on the
  method call. `CGSize`, `CGRect` and `CGPoint` come from objc_util. Define others yourself:
  ```python
  class CMTime(ctypes.Structure):
      _fields_ = [('value', ctypes.c_int64), ('timescale', ctypes.c_int32),
                  ('flags', ctypes.c_uint32), ('epoch', ctypes.c_int64)]
  ```
- C functions: `lib = ctypes.CDLL('/System/Library/Frameworks/X.framework/X')`, then set
  `restype`/`argtypes` before calling (e.g. `UIKit.UIImagePNGRepresentation`,
  `CoreMedia.CMSampleBufferGetDataBuffer`).
- Objects from `copy…`/`create…` returned as `c_void_p` must be released with `CoreFoundation.CFRelease`.
- NSData to bytes: `ctypes.string_at(d.bytes(), d.length())`.
- UI calls must run on the main thread: decorate with `@on_main_thread`.

## What crashed (avoid)
- **`ObjCBlock` completion handlers** (a dismiss `completion:` and `NSItemProvider
  loadDataRepresentationForTypeIdentifier:completionHandler:`) crashed the whole app. Use
  synchronous APIs, delegates or polling. Pass `None` where a completion block is optional.
- Classes from `create_objc_class` outlive the script run. A rerun with the same class name binds
  to the old Python functions. Add a timestamp to the name.

## Recipes

System photo picker (whole library, multi-select, ordered, no permission needed to show it):
```python
def picker_didFinishPicking_(_self, _cmd, picker, results):
    res = ObjCInstance(results)
    STATE['ids'] = [str(res.objectAtIndex_(i).assetIdentifier()) for i in range(res.count())]
    ObjCInstance(picker).dismissViewControllerAnimated_completion_(True, None)
    STATE['event'].set()

@on_main_thread
def present_picker(limit):
    ctypes.cdll.LoadLibrary('/System/Library/Frameworks/PhotosUI.framework/PhotosUI')
    cls = create_objc_class('PickerDelegate%d' % int(time.time() * 1000),
                            methods=[picker_didFinishPicking_],
                            protocols=['PHPickerViewControllerDelegate'])
    conf = ObjCClass('PHPickerConfiguration').alloc().initWithPhotoLibrary_(
        ObjCClass('PHPhotoLibrary').sharedPhotoLibrary())     # so results carry asset ids
    conf.setSelectionLimit_(limit); conf.setSelection_(1)      # 1 = ordered
    conf.setFilter_(ObjCClass('PHPickerFilter').imagesFilter())
    picker = ObjCClass('PHPickerViewController').alloc().initWithConfiguration_(conf)
    STATE['delegate'] = cls.alloc().init()                     # picker holds it weakly
    picker.setDelegate_(STATE['delegate']); picker.setModalInPresentation_(True)
    vc = ObjCClass('UIApplication').sharedApplication().keyWindow().rootViewController()
    while vc.presentedViewController():
        vc = vc.presentedViewController()
    vc.presentViewController_animated_completion_(picker, True, None)
```
Wait on `STATE['event']` in a background thread, sleep about 0.8 s, then read each id with
`photos.get_asset_with_local_id(id)` (needs Full Access).

Pasteboard with a custom type (app-to-app hand-offs):
`ObjCClass('UIPasteboard').generalPasteboard().setData_forPasteboardType_(ns(data), 'com.example.type')`.
Read it back with `dataForPasteboardType_` to verify.

Open a URL / another app:
`app.openURL_options_completionHandler_(nsurl(url), ns({}), None)` on the main thread, falling back
to `webbrowser.open(url)`. (The old `openURL:` no longer works on recent iOS.)

Video frames (synchronous, no blocks; local MP4/MOV, also fragmented MP4):
```python
gen = ObjCClass('AVAssetImageGenerator').alloc().initWithAsset_(
    ObjCClass('AVURLAsset').alloc().initWithURL_options_(file_url, None))
gen.setAppliesPreferredTrackTransform_(True); gen.setMaximumSize_(CGSize(400, 400))
gen.setRequestedTimeToleranceBefore_(CMTime(0, 1, 1, 0), argtypes=[CMTime], restype=None)
cg = gen.copyCGImageAtTime_actualTime_error_(CMTime(int(t * 6000), 6000, 1, 0), None, None,
        argtypes=[CMTime, ctypes.c_void_p, ctypes.c_void_p], restype=ctypes.c_void_p)
uimg = ObjCClass('UIImage').imageWithCGImage_(cg)
png = ObjCInstance(UIKit.UIImagePNGRepresentation(uimg.ptr)); CF.CFRelease(cg)
```

Audio as PCM (any track format AVFoundation reads; it resamples and downmixes for you):
`AVAssetReader` plus `AVAssetReaderAudioMixOutput` with settings `{AVFormatIDKey: 1819304813 ('lpcm'),
AVSampleRateKey, AVNumberOfChannelsKey: 1, AVLinearPCMBitDepthKey: 16, AVLinearPCMIsFloatKey: False,
AVLinearPCMIsBigEndianKey: False, AVLinearPCMIsNonInterleaved: False}`. Then loop
`out.copyNextSampleBuffer(restype=c_void_p, argtypes=[])`, and for each buffer
`CMSampleBufferGetDataBuffer`, `CMBlockBufferGetDataLength`, `CMBlockBufferCopyDataBytes`, then `CFRelease`.
Media type for audio tracks: `asset.tracksWithMediaType_('soun')`.

Encoding audio: there's no Opus encoder in iOS reachable without blocks. Use a WebAssembly encoder in a
web view (`web-view.md`). AAC `.m4a` from iOS exporters often contains an edit list, which some
consumers reject.
