/* libwebp (WebAssembly, SIMD build). Used by encode-worker.js, and by the page if workers fail. */
import factory from './vendor/webp_enc_simd.js';

const OPTIONS = {quality: 75, target_size: 0, target_PSNR: 0, method: 4, sns_strength: 50, filter_strength: 60,
  filter_sharpness: 0, filter_type: 1, partitions: 0, segments: 4, pass: 1, show_compressed: 0, preprocessing: 0,
  autofilter: 0, partition_limit: 0, alpha_compression: 1, alpha_filtering: 1, alpha_quality: 100, lossless: 0,
  exact: 0, image_hint: 0, emulate_jpeg_size: 0, thread_level: 0, low_memory: 0, near_lossless: 100,
  use_delta_palette: 0, use_sharp_yuv: 0};
let loading = null;
export const load = () => loading || (loading = factory({noInitialRun: true}));

/** One still WebP from RGBA pixels. fast: 2-3x quicker for about 0.3 dB, for animation frames. */
export async function encode(rgba, width, height, quality, fast) {
  const lib = await load();
  const out = lib.encode(rgba, width, height, {...OPTIONS, quality, ...(fast ? {method: 2, alpha_filtering: 0} : {})});
  if (!out) throw new Error('WebP encoding failed');
  return new Uint8Array(out.buffer, out.byteOffset, out.byteLength).slice();
}
