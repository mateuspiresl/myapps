# The web view as a tool

Pythonista's `ui.WebView` is WebKit (WKWebView). It decodes and plays formats Pillow and `ui`
can't, and it runs WebAssembly, so C libraries compiled to wasm (encoders, codecs) work without
any install. Libraries load from jsDelivr (`https://cdn.jsdelivr.net/npm/<pkg>@<exact version>/…`):
pin exact versions, and check the package's files and API with `npm view` / `npm pack` before using them.

## eval_js rules
- `eval_js` is synchronous and waits for the main thread. Call it **only from background
  threads** (`@ui.in_background` actions, worker code). On the main thread, fire and forget through
  a helper that is itself `@ui.in_background`.
- It returns strings. Exchange data as base64 text, and big payloads one item per call.
- Long jobs: start them async in JS, store the result in `window.__res[id]`, and poll from Python
  (`time.sleep(0.1)`) with a timeout:
  ```js
  window.__job=(id,arg)=>{(async()=>{try{window.__res[id]='ok:'+await work(arg)}
                                     catch(e){window.__res[id]='err:'+e}})();return 1};
  ```
- Readiness: the page sets `window.__ready=1` (or `-1` and `window.__err`) after its module
  imports. Before `load_html`ing again, set `window.__ready=0` so the old page can't answer.

## A hidden compute page
- Add the web view to a **visible** view (a 4×4 px frame with `alpha=0.02` works). Detached web views
  may not run.
- `load_html(html)` with `<script type="module">` and `await import('https://cdn.jsdelivr.net/…')`
  works (CORS is fine). Web workers from another origin: `fetch` the script text and start the
  worker from a `Blob` URL.
- Feature-detect WebAssembly SIMD (`WebAssembly.validate` on the wasm-feature-detect bytes) and load
  the SIMD build when supported. It's markedly faster.
- Memory: keep inputs compressed (PNG data URLs) and decode one at a time on a single canvas
  (`getContext('2d', {willReadFrequently: true})`). Reload the page between heavy jobs, because
  wasm memory never shrinks.
- Proven libraries:
  - `@jsquash/webp@1.5.0`: import `codec/enc/webp_enc_simd.js` or `webp_enc.js` directly (the
    package entry needs a bare import). Call `factory({noInitialRun:true})`, then
    `mod.encode(rgba, w, h, opts)`. Pass **every** option field.
  - `opus-recorder@8.0.5`: `dist/encoderWorker.min.js` (wasm inlined) as a Blob worker. Messages:
    `init` → `ready`, then `getHeaderPages`, `encode {buffers:[Float32Array]}` (equal-size chunks;
    pad the last one), `done` → `page {page}`… then `done`. Join the pages to get Ogg Opus.
- Animated WebP: encode single frames, then join them in Python (RIFF WEBP: `VP8X` with the
  animation flag, `ANIM` with loop count 0, and one `ANMF` per frame wrapping its `ALPH`/`VP8 ` chunks).

## Grids and lists with animation
- A `ui.WebView` page with a CSS grid of `<img>` (data URIs) plays GIF and animated WebP in a
  loop, scrolls natively, and handles hundreds of items. Use `loading="lazy" decoding="async"`,
  and small preview files instead of full-size animations.
- Taps back to Python: JS sets `location.href='app://tap/<i>'`. The web view's delegate catches it
  in `webview_should_start_load(self, webview, url, nav_type)` and returns `False`.
  Fast repeated messages can be dropped, so keep state (like the selection) in JS and read it with
  `eval_js` from a background action before acting on it.
- Keep the scroll position across re-renders: JS reports `scrollY` (debounced), and the next
  `load_html` scrolls back.
