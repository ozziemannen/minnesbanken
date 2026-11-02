import { useEffect } from "react";

export const FADE_MS = 1200;

const graphs = new WeakMap();
let ctx = null;

// Levels above 100% need Web Audio, since an element's own volume tops out at 1.
function gainFor(el) {
  if (graphs.has(el)) return graphs.get(el);
  try {
    ctx = ctx || new (window.AudioContext || window.webkitAudioContext)();
    const gain = ctx.createGain();
    ctx.createMediaElementSource(el).connect(gain).connect(ctx.destination);
    graphs.set(el, gain);
    return gain;
  } catch {
    return null;
  }
}

// Applies master volume x per-playlist level, and ramps to silence while fading out.
export default function useVolume(ref, volume, fading, level = 100) {
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const target = Math.max(0, ((volume ?? 80) / 100) * ((level ?? 100) / 100));
    const boost = target > 1 ? gainFor(el) : graphs.get(el);
    if (boost) {
      boost.gain.value = Math.max(1, target);
      ctx?.state === "suspended" && ctx.resume().catch(() => {});
    }
    const base = Math.min(1, target);
    if (!fading) { el.volume = base; return; }
    const start = el.volume;
    const t0 = performance.now();
    const id = setInterval(() => {
      const k = Math.min(1, (performance.now() - t0) / FADE_MS);
      el.volume = start * (1 - k);
      if (k >= 1) clearInterval(id);
    }, 50);
    return () => clearInterval(id);
  }, [ref, volume, fading, level]);
}
