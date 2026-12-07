import { useRef } from "react";

const MAX = 4;
const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

// Two-finger zoom and one-finger pan; handlers go on the fixed frame, ref on the element that is scaled.
export default function usePinchZoom(enabled) {
  const ref = useRef(null);
  const g = useRef({ pts: new Map(), s: 1, x: 0, y: 0, base: null });
  if (!enabled) return { ref, handlers: {} };

  const frame = (e) => {
    const st = g.current;
    const box = e.currentTarget.getBoundingClientRect();
    const [a, b = a] = [...st.pts.values()];
    return { box, mx: (a.x + b.x) / 2 - box.left, my: (a.y + b.y) / 2 - box.top, d: Math.hypot(a.x - b.x, a.y - b.y) };
  };

  const rebase = (e) => {
    const st = g.current;
    if (!st.pts.size) { st.base = null; return; }
    const { mx, my, d } = frame(e);
    st.base = { d, s: st.s, cx: (mx - st.x) / st.s, cy: (my - st.y) / st.s };
  };

  const move = (e) => {
    const st = g.current;
    if (!st.pts.has(e.pointerId) || !st.base) return;
    st.pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
    const { box, mx, my, d } = frame(e);
    if (st.base.d > 0 && d > 0) st.s = clamp((st.base.s * d) / st.base.d, 1, MAX);
    st.x = clamp(mx - st.base.cx * st.s, box.width * (1 - st.s), 0);
    st.y = clamp(my - st.base.cy * st.s, box.height * (1 - st.s), 0);
    const el = ref.current;
    if (!el) return;
    el.style.transform = st.s > 1 ? `translate3d(${st.x}px, ${st.y}px, 0) scale(${st.s})` : "";
    el.dataset.scale = st.s.toFixed(2);
  };

  const down = (e) => { g.current.pts.set(e.pointerId, { x: e.clientX, y: e.clientY }); rebase(e); };
  const up = (e) => { if (g.current.pts.delete(e.pointerId)) rebase(e); };

  return { ref, handlers: { onPointerDown: down, onPointerMove: move, onPointerUp: up, onPointerCancel: up, onPointerLeave: up } };
}
