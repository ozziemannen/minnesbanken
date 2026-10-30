import { useEffect } from "react";

export const FADE_MS = 1200;

// Applies the admin volume and ramps it to silence while the playback fades out.
export default function useVolume(ref, volume, fading) {
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const target = Math.max(0, Math.min(1, (volume ?? 80) / 100));
    if (!fading) { el.volume = target; return; }
    const start = el.volume;
    const t0 = performance.now();
    const id = setInterval(() => {
      const k = Math.min(1, (performance.now() - t0) / FADE_MS);
      el.volume = start * (1 - k);
      if (k >= 1) clearInterval(id);
    }, 50);
    return () => clearInterval(id);
  }, [ref, volume, fading]);
}
