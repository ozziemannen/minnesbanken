import { useCallback, useEffect, useRef, useState } from "react";
import { api, mediaSrc } from "@/lib/api";
import Slideshow from "@/components/player/Slideshow";
import useVolume, { FADE_MS } from "@/components/player/useVolume";

const NO_OVERLAYS = { disablePictureInPicture: true, disableRemotePlayback: true, controlsList: "nodownload nofullscreen noremoteplayback" };

function IdleView({ idle }) {
  if (!idle) return <div className="absolute inset-0 bg-black" data-testid="player-idle-empty" />;
  const src = mediaSrc(idle.url);
  if (idle.kind === "video")
    return (
      <video key={src} data-testid="player-idle-video" className="absolute inset-0 w-full h-full object-cover"
        src={src} autoPlay muted loop playsInline {...NO_OVERLAYS} />
    );
  return <img data-testid="player-idle-image" alt="" draggable={false} className="absolute inset-0 w-full h-full object-cover" src={src} />;
}

function VideoView({ url, onEnded, onBlocked, volume, fading, level }) {
  const ref = useRef(null);
  useVolume(ref, volume, fading, level);
  useEffect(() => {
    ref.current?.play().catch(() => onBlocked(() => ref.current?.play()));
  }, [url, onBlocked]);
  return (
    <video ref={ref} data-testid="player-video" className="absolute inset-0 w-full h-full object-contain bg-black"
      src={mediaSrc(url)} playsInline onEnded={onEnded} onError={onEnded} {...NO_OVERLAYS} />
  );
}

function EndNow({ onEnded }) {
  useEffect(() => { onEnded(); }, [onEnded]);
  return null;
}

function usePlayerState() {
  const [snap, setSnap] = useState(null);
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
  return [snap, setSnap];
}

export default function Player() {
  const [snap, setSnap] = usePlayerState();
  const [blocked, setBlocked] = useState(null);
  const [shown, setShown] = useState(null);
  const [fading, setFading] = useState(false);
  const endedRef = useRef(-1);
  const timer = useRef(null);

  const session = snap?.session;
  const active = snap?.status === "playing" && snap.playlist && !snap.screen_off && endedRef.current !== session;

  useEffect(() => {
    if (active) {
      if (shown?.session !== session) {
        clearTimeout(timer.current);
        setFading(false);
        setShown({ session, playlist: snap.playlist });
      }
      return;
    }
    if (shown && !fading) {
      setFading(true);
      timer.current = setTimeout(() => { setShown(null); setFading(false); }, FADE_MS);
    }
  }, [active, session, snap, shown, fading]);

  useEffect(() => () => clearTimeout(timer.current), []);

  const shownSession = shown?.session;
  const onEnded = useCallback(() => {
    if (shownSession == null || endedRef.current === shownSession) return;
    endedRef.current = shownSession;
    setSnap((s) => (s && s.session === shownSession ? { ...s, status: "idle" } : s));
    api.post("/player/ended", { session: shownSession }).catch(() => {});
  }, [shownSession, setSnap]);

  const onBlocked = useCallback((retry) => setBlocked(() => retry), []);
  const pl = shown?.playlist;
  const volume = snap?.volume;

  return (
    <div className="player-root fixed inset-0 overflow-hidden" data-testid="player-root" onContextMenu={(e) => e.preventDefault()}>
      {!snap?.screen_off && <IdleView idle={snap?.idle} />}
      {shown && (
        <div key={shown.session} className="absolute inset-0 bg-black" data-testid="player-playback" data-fading={fading ? "true" : "false"}
          style={{ opacity: fading ? 0 : 1, transition: `opacity ${FADE_MS}ms ease-in-out` }}>
          {pl.kind === "video" ? (
            pl.video_url ? <VideoView url={pl.video_url} onEnded={onEnded} onBlocked={onBlocked} volume={volume} fading={fading} level={pl.volume} /> : <EndNow onEnded={onEnded} />
          ) : (
            <Slideshow playlist={pl} onEnded={onEnded} onBlocked={onBlocked} volume={volume} fading={fading} />
          )}
        </div>
      )}
      {snap?.screen_off && <div className="absolute inset-0 z-40 bg-black" data-testid="player-screen-off" />}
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
