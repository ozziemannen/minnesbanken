import { useEffect, useMemo, useRef, useState } from "react";
import { mediaSrc } from "@/lib/api";
import useVolume from "@/components/player/useVolume";

const MOVES = ["zoom_in", "zoom_out", "pan_left", "pan_right", "pan_up", "pan_down", "drift"];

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
        const s = slides[i % n];
        const total = s.duration * 1000 + fade;
        return (
          <div key={i} className="slide-layer" style={{ animationDuration: `${fade}ms` }} data-testid={`player-slide-${i}`}>
            <img alt="" src={mediaSrc(s.url)} className="slide-img"
              style={{ animationName: `kb-${effects[i % effects.length]}`, animationDuration: `${total}ms` }} />
            {s.caption && <div className="slide-caption" data-testid={`player-caption-${i}`}><span>{s.caption}</span></div>}
          </div>
        );
      })}
      {audioUrl && <audio ref={audioRef} src={mediaSrc(audioUrl)} onEnded={mode === "audio" ? onEnded : undefined} onError={mode === "audio" ? onEnded : undefined} data-testid="player-audio" />}
    </div>
  );
}
