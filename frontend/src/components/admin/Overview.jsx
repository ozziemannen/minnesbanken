import { useState } from "react";
import { Play, Square, ScanLine, ExternalLink, Image as ImageIcon, Film, Volume2, VolumeX, Radio } from "lucide-react";
import { toast } from "sonner";
import { api, errMsg } from "@/lib/api";
import ReaderTestDialog from "@/components/admin/ReaderTestDialog";
import { Slider } from "@/components/ui/slider";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

const SCAN_MSG = {
  started: "Uppspelning startad",
  ignored: "Samma tagg spelar redan – ingenting händer",
  unknown: "Okänd tagg",
  no_playlist: "Taggen saknar kopplad uppspelning",
  learned: "Taggen fångades för inlärning",
  closed: "Utanför öppettiderna – taggen ignoreras",
  test: "Läsartest pågår – ingen uppspelning startas",
};

function NowPlaying({ status, onStop }) {
  const playing = status?.status === "playing";
  return (
    <section className="rise relative overflow-hidden rounded-lg border border-[#2A364F] bg-[#151D2A] p-6 sm:p-8" data-testid="now-playing-card">
      <div className="label-mono mb-4">{playing ? "Spelar nu" : "Skärmen visar"}</div>
      <div className="flex flex-wrap items-end gap-6">
        <div className="min-w-0 flex-1">
          <h2 className="truncate text-2xl font-bold tracking-tight text-slate-100 sm:text-3xl" data-testid="now-playing-title">
            {playing ? status.playlist_name : "Viloläge"}
          </h2>
          <p className="mt-2 text-sm text-slate-400" data-testid="now-playing-subtitle">
            {playing
              ? status.tag_name ? `Startad av taggen "${status.tag_name}"` : "Startad från admin"
              : status?.screen_off ? "Skärmen är släckt – utanför öppettiderna"
              : status?.idle ? `Visar ${status.idle.kind === "video" ? "videoloop" : "stillbild"}` : "Ingen vilobild vald – svart skärm"}
          </p>
        </div>
        {playing && (
          <button onClick={onStop} data-testid="stop-playback-button"
            className="flex h-11 items-center gap-2 rounded-full border border-red-500/60 px-5 text-sm font-semibold text-red-300 transition-colors hover:bg-red-500 hover:text-white">
            <Square className="h-4 w-4" /> Stoppa
          </button>
        )}
      </div>
      {playing && <div className="absolute bottom-0 left-0 h-0.5 w-full bg-orange-500/80" />}
    </section>
  );
}

function Simulator({ tags, onScan, lastScan }) {
  const [uid, setUid] = useState("");
  return (
    <section className="rise rounded-lg border border-[#2A364F] bg-[#151D2A] p-6" style={{ animationDelay: "80ms" }} data-testid="rfid-simulator">
      <div className="mb-1 flex items-center gap-2 text-slate-100"><ScanLine className="h-4 w-4 text-sky-400" /><h3 className="font-semibold">RFID-simulator</h3></div>
      <p className="mb-5 text-xs text-slate-400">Testa utan fysisk tagg – fungerar precis som en riktig läsning.</p>
      <div className="flex gap-2">
        <Select value={uid} onValueChange={setUid}>
          <SelectTrigger className="h-11 flex-1 bg-[#0B0F17]" data-testid="simulator-tag-select"><SelectValue placeholder="Välj tagg…" /></SelectTrigger>
          <SelectContent>
            {tags.map((t) => <SelectItem key={t.uid} value={t.uid}>{t.name} · {t.uid}</SelectItem>)}
          </SelectContent>
        </Select>
        <button disabled={!uid} onClick={() => onScan(uid)} data-testid="simulator-scan-button"
          className="h-11 rounded-full bg-sky-400 px-5 text-sm font-semibold text-black transition-colors hover:bg-sky-300 disabled:opacity-40">Skanna</button>
      </div>
      {lastScan && (
        <div className="mt-5 border-t border-[#1E293D] pt-4 text-xs text-slate-400" data-testid="last-scan-info">
          Senaste läsning: <span className="font-mono text-slate-200">{lastScan.uid}</span>{" "}
          {lastScan.known ? "" : "(okänd)"} · {new Date(lastScan.at).toLocaleTimeString("sv-SE")}
        </div>
      )}
    </section>
  );
}

function VolumeCard({ status, reloadStatus }) {
  const [vol, setVol] = useState(null);
  const value = vol ?? status?.volume ?? 80;
  const save = async (v) => {
    try { await api.put("/admin/volume", { volume: v }); reloadStatus(); } catch (e) { toast.error(errMsg(e)); }
    setVol(null);
  };
  const Icon = value === 0 ? VolumeX : Volume2;
  return (
    <section className="rise rounded-lg border border-[#2A364F] bg-[#151D2A] p-6" style={{ animationDelay: "40ms" }} data-testid="volume-card">
      <div className="mb-5 flex items-center gap-2 text-slate-100">
        <Icon className="h-4 w-4 text-orange-400" /><h3 className="font-semibold">Volym</h3>
        <span className="ml-auto font-mono text-sm text-orange-400" data-testid="volume-value">{value}%</span>
      </div>
      <Slider value={[value]} min={0} max={100} step={5} onValueChange={([v]) => setVol(v)} onValueCommit={([v]) => save(v)} data-testid="volume-slider" />
    </section>
  );
}

function ReaderHealth({ status, tags }) {
  const [testing, setTesting] = useState(false);
  if (!status) return null;
  const st = status.rfid_online ? "ok" : status.rfid_service ? "error" : "offline";
  return (
    <section className="rise rounded-lg border border-[#2A364F] bg-[#151D2A] p-6" data-testid="reader-health">
      <div className="mb-3 flex items-center">
        <div className="label-mono mr-auto">RFID-läsare</div>
        <button onClick={() => setTesting(true)} data-testid="readtest-open-button"
          className="flex h-9 items-center gap-1.5 rounded-full border border-orange-500/60 px-4 text-xs font-semibold text-orange-400 transition-colors hover:bg-orange-500 hover:text-white">
          <Radio className="h-3.5 w-3.5" /> Testa läsaren
        </button>
      </div>
      {st === "ok" && (
        <>
          <p className="text-sm text-emerald-400" data-testid="reader-health-text">
            Ansluten · chip {status.rfid_chip}{status.rfid_antenna === true ? " · antenn på" : ""} · {status.rfid_reads} läsningar sedan start
          </p>
          {status.rfid_reads === 0 && (
            <p className="mt-3 text-xs leading-relaxed text-slate-400" data-testid="reader-health-hint">
              Läser inga taggar? Taggen måste vara 13,56 MHz (MIFARE/NFC) – 125 kHz-brickor fungerar inte med RC522.
              Håll den platt mot läsarens antenn (under 2 cm). Den röda lampan på läsaren är bara strömindikering.
            </p>
          )}
        </>
      )}
      {st === "error" && <p className="text-sm leading-relaxed text-red-300" data-testid="reader-health-text">{status.rfid_error}</p>}
      {st === "offline" && (
        <p className="text-sm leading-relaxed text-slate-400" data-testid="reader-health-text">
          Läsartjänsten har inte hört av sig. Kör <span className="font-mono text-slate-200">sudo ./pi/diagnos.sh</span> på Pi:n för felsökning.
        </p>
      )}
      {testing && <ReaderTestDialog tags={tags} onClose={() => setTesting(false)} />}
    </section>
  );
}

export default function Overview({ status, playlists, tags, reloadStatus }) {
  const act = async (fn, msg) => {
    try { const r = await fn(); toast.success(msg || SCAN_MSG[r.data.action] || "Klart"); reloadStatus(); }
    catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <div className="grid gap-6 lg:grid-cols-[1.6fr_1fr]">
      <div className="space-y-6">
        <NowPlaying status={status} onStop={() => act(() => api.post("/admin/stop"), "Uppspelning stoppad")} />
        <section className="rise" style={{ animationDelay: "120ms" }}>
          <div className="mb-4 flex items-center justify-between">
            <div className="label-mono">Starta direkt</div>
            <a href="/player" target="_blank" rel="noreferrer" data-testid="open-player-link"
              className="flex items-center gap-1.5 text-xs text-slate-400 transition-colors hover:text-orange-400">Öppna spelarskärmen <ExternalLink className="h-3.5 w-3.5" /></a>
          </div>
          {playlists.length === 0 && <p className="text-sm text-slate-500" data-testid="no-playlists-hint">Inga uppspelningar ännu – skapa en under fliken Uppspelningar.</p>}
          <div className="divide-y divide-[#1E293D] rounded-lg border border-[#1E293D]">
            {playlists.map((p) => (
              <div key={p.id} className="flex items-center gap-4 px-4 py-3">
                {p.kind === "video" ? <Film className="h-4 w-4 text-sky-400" /> : <ImageIcon className="h-4 w-4 text-orange-400" />}
                <div className="min-w-0 flex-1 truncate text-sm text-slate-200">{p.name}</div>
                <button onClick={() => act(() => api.post(`/admin/playlists/${p.id}/play`), `Spelar "${p.name}"`)} data-testid={`quick-play-${p.id}`}
                  className="grid h-10 w-10 place-items-center rounded-full bg-orange-500/10 text-orange-400 transition-colors hover:bg-orange-500 hover:text-white">
                  <Play className="h-4 w-4" />
                </button>
              </div>
            ))}
          </div>
        </section>
      </div>
      <div className="space-y-6">
        <ReaderHealth status={status} tags={tags} />
        <VolumeCard status={status} reloadStatus={reloadStatus} />
        <Simulator tags={tags} lastScan={status?.last_scan} onScan={(uid) => act(() => api.post("/admin/rfid/simulate", { uid }))} />
      </div>
    </div>
  );
}
