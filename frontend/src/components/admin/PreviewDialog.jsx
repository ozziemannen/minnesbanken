import { useCallback, useRef, useState } from "react";
import { RotateCcw, Play } from "lucide-react";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import Slideshow from "@/components/player/Slideshow";
import useVolume from "@/components/player/useVolume";
import { mediaSrc } from "@/lib/api";

function PreviewVideo({ playlist, volume, onEnded, onError }) {
  const ref = useRef(null);
  useVolume(ref, volume, false, playlist.volume);
  return (
    <video ref={ref} src={mediaSrc(playlist.video_url)} autoPlay controls playsInline onEnded={onEnded} onError={onError}
      className="absolute inset-0 h-full w-full object-contain" data-testid="preview-video" />
  );
}

export function resolveDraft(d, media) {
  const byId = Object.fromEntries(media.map((m) => [m.id, m]));
  return {
    ...d,
    slides: d.slides.filter((s) => byId[s.media_id]).map((s) => ({ ...s, duration: Math.max(0.5, Number(s.duration) || 0.5), url: byId[s.media_id].url })),
    audio_url: byId[d.audio_id]?.url || null,
    video_url: byId[d.video_id]?.url || null,
    length_mode: d.audio_id ? d.length_mode : "images",
  };
}

export default function PreviewDialog({ playlist, volume, onClose }) {
  const [run, setRun] = useState(0);
  const [ended, setEnded] = useState(false);
  const [blocked, setBlocked] = useState(null);
  const [failed, setFailed] = useState(false);
  const onEnded = useCallback(() => setEnded(true), []);
  const onBlocked = useCallback((retry) => setBlocked(() => retry), []);
  const restart = () => { setEnded(false); setBlocked(null); setRun((r) => r + 1); };
  const empty = playlist.kind === "video" ? !playlist.video_url : !playlist.slides.length && !playlist.audio_url;

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-4xl border-[#2A364F] bg-[#151D2A] p-4 sm:p-6" data-testid="preview-dialog">
        <DialogHeader className="pr-8">
          <DialogTitle className="text-slate-100">Förhandsvisning · {playlist.name || "Namnlös"}</DialogTitle>
          <DialogDescription>Spelas bara upp här i mobilen – skärmen på Pi:n påverkas inte.</DialogDescription>
        </DialogHeader>
        <div className="relative aspect-video w-full overflow-hidden rounded-md bg-black" data-testid="preview-stage">
          {empty ? (
            <div className="grid h-full place-items-center text-sm text-slate-500">Inget att visa ännu</div>
          ) : playlist.kind === "video" ? (
            failed ? <div className="grid h-full place-items-center px-6 text-center text-sm text-red-300" data-testid="preview-video-error">Videon kunde inte spelas upp – prova att konvertera den till H.264 MP4.</div>
            : <PreviewVideo key={run} playlist={playlist} volume={volume} onEnded={onEnded} onError={() => setFailed(true)} />
          ) : !ended && (
            <Slideshow key={run} playlist={playlist} onEnded={onEnded} onBlocked={onBlocked} volume={volume} fading={false} />
          )}
          {ended && (
            <div className="absolute inset-0 grid place-items-center bg-black/80">
              <button onClick={restart} data-testid="preview-replay-button"
                className="flex h-11 items-center gap-2 rounded-full bg-orange-500 px-5 text-sm font-semibold text-white transition-colors hover:bg-orange-600">
                <RotateCcw className="h-4 w-4" /> Spela igen
              </button>
            </div>
          )}
          {blocked && !ended && (
            <button onClick={() => { blocked(); setBlocked(null); }} data-testid="preview-unlock-audio-button"
              className="absolute bottom-3 right-3 flex items-center gap-2 rounded-full bg-orange-500 px-4 py-2 text-xs font-semibold text-white">
              <Play className="h-3.5 w-3.5" /> Starta ljud
            </button>
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}
