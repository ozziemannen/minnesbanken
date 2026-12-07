import { useEffect, useMemo, useRef, useState } from "react";
import { mediaSrc } from "@/lib/api";
import useVolume from "@/components/player/useVolume";
import usePinchZoom from "@/components/player/usePinchZoom";

const MOVES = ["zoom_in", "zoom_out", "pan_left", "pan_right", "pan_up", "pan_down", "drift"];

// Each slide is a new instance, so any pinch-zoom starts over when the next picture appears.
function Slide({ s, i, fade, effect }) {
  const { ref, handlers } = usePinchZoom(!!s.zoom);
  return (
    <div className={`slide-layer${s.zoom ? " slide-zoomable" : ""}`} style={{ animationDuration: `${fade}ms` }}
      data-testid={`player-slide-${i}`} data-zoom={s.zoom ? "on" : "off"} {...handlers}>
      <div ref={ref} className="slide-zoom" data-testid={`player-zoom-${i}`}>
        <img alt="" src={mediaSrc(s.url)} className="slide-img" draggable={false}
          style={{ animationName: `kb-${effect}`, animationDuration: `${s.duration * 1000 + fade}ms` }} />
      </div>
      {s.caption && <div className="slide-caption" data-testid={`player-caption-${i}`}><span>{s.caption}</span></div>}
      {s.zoom && s.zoom_hint && (
        <div className="slide-zoom-hint" data-testid={`player-zoom-hint-${i}`} aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
            <path d="M15.5 3.5h5v5M20.5 3.5l-4.3 4.3M8.5 20.5h-5v-5M3.5 20.5l4.3-4.3" />
            <circle cx="14.4" cy="9.6" r="1.9" /><circle cx="9.6" cy="14.4" r="1.9" />
          </svg>
        </div>
      )}
    </div>
  );
}

export default function Slideshow({ playlist, onEnded, onBlocked, volume, fading }) {
  const slides = playlist.slides;
  const n = slides.length;
  const audioUrl = playlist.audio_url;
  const mode = audioUrl ? playlist.length_mode : "images";
  const fade = playlist.transition_ms ?? 1200;
  const [step, setStep] = useState(0);
  const audioRef = useRef(null);
  useVolume(audioRef, volume, fading, playlist.volume);

  const effects = useMemo(
    () => Array.from({ length: 4096 }, (_, i) => {
      const e = n ? slides[i % n].effect : "none";
      return e === "random" ? MOVES[(i * 7 + Math.floor(Math.random() * MOVES.length)) % MOVES.length] : e;
    }),
    [slides, n]
  );

  useEffect(() => {
    if (!audioUrl) return;
    audioRef.current?.play().catch(() => onBlocked(() => audioRef.current?.play()));
  }, [audioUrl, onBlocked]);

  useEffect(() => {
    if (!n) {
      if (mode === "images") onEnded();
      return;
    }
    const slide = slides[step % n];
    const t = setTimeout(() => {
      if (fading) return;
      if (mode === "images" && step + 1 >= n) onEnded();
      else setStep(step + 1);
    }, slide.duration * 1000);
    return () => clearTimeout(t);
  }, [step, n, slides, mode, onEnded, fading]);

  const layers = step > 0 ? [step - 1, step] : [step];

  return (
    <div className="absolute inset-0 bg-black" data-testid="player-slideshow">
      {n > 0 && layers.map((i) => {
        return <Slide key={i} i={i} s={slides[i % n]} fade={fade} effect={effects[i % effects.length]} />;
      })}
      {audioUrl && <audio ref={audioRef} src={mediaSrc(audioUrl)} onEnded={mode === "audio" ? onEnded : undefined} onError={mode === "audio" ? onEnded : undefined} data-testid="player-audio" />}
    </div>
  );
}
