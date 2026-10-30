import { useCallback, useEffect, useRef, useState } from "react";
import { api, mediaSrc } from "@/lib/api";
import Slideshow from "@/components/player/Slideshow";

function IdleView({ idle }) {
  if (!idle) return <div className="absolute inset-0 bg-black" data-testid="player-idle-empty" />;
  const src = mediaSrc(idle.url);
  if (idle.kind === "video")
    return (
      <video key={src} data-testid="player-idle-video" className="absolute inset-0 w-full h-full object-cover"
        src={src} autoPlay muted loop playsInline />
    );
  return <img data-testid="player-idle-image" alt="" className="absolute inset-0 w-full h-full object-cover" src={src} />;
}

function VideoView({ url, onEnded, onBlocked }) {
  const ref = useRef(null);
  useEffect(() => {
    ref.current?.play().catch(() => onBlocked(() => ref.current?.play()));
  }, [url, onBlocked]);
  return (
    <video ref={ref} data-testid="player-video" className="absolute inset-0 w-full h-full object-contain bg-black"
      src={mediaSrc(url)} playsInline onEnded={onEnded} onError={onEnded} />
  );
}

export default function Player() {
  const [snap, setSnap] = useState(null);
  const [blocked, setBlocked] = useState(null);
  const endedRef = useRef(-1);

  useEffect(() => {
    let alive = true;
    const tick = async () => {
      try {
        const { data } = await api.get("/player/state");
        if (alive) setSnap((prev) => (prev && JSON.stringify(prev) === JSON.stringify(data) ? prev : data));
      } catch {}
    };
    tick();
    const t = setInterval(tick, 600);
    return () => { alive = false; clearInterval(t); };
  }, []);

  const session = snap?.session;
  const onEnded = useCallback(() => {
    if (session == null || endedRef.current === session) return;
    endedRef.current = session;
    setSnap((s) => (s ? { ...s, status: "idle" } : s));
    api.post("/player/ended", { session }).catch(() => {});
  }, [session]);

  const onBlocked = useCallback((retry) => setBlocked(() => retry), []);

  const playing = snap?.status === "playing" && snap.playlist && endedRef.current !== session;
  const pl = snap?.playlist;

  return (
    <div className="player-root fixed inset-0 overflow-hidden" data-testid="player-root">
      <IdleView idle={snap?.idle} />
      {playing && (
        <div key={session} className="absolute inset-0 bg-black" data-testid="player-playback">
          {pl.kind === "video" ? (
            pl.video_url ? <VideoView url={pl.video_url} onEnded={onEnded} onBlocked={onBlocked} /> : <EndNow onEnded={onEnded} />
          ) : (
            <Slideshow playlist={pl} onEnded={onEnded} onBlocked={onBlocked} />
          )}
        </div>
      )}
      {blocked && (
        <button data-testid="player-unlock-audio-button" style={{ cursor: "pointer" }}
          className="absolute bottom-6 right-6 z-50 rounded-full bg-orange-500 px-5 py-3 text-sm font-semibold text-white"
          onClick={() => { blocked(); setBlocked(null); }}>
          Klicka för att aktivera ljud
        </button>
      )}
    </div>
  );
}

function EndNow({ onEnded }) {
  useEffect(() => { onEnded(); }, [onEnded]);
  return null;
}
