import { useEffect, useState } from "react";
import { Radio, CheckCircle2 } from "lucide-react";
import { toast } from "sonner";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { api, errMsg } from "@/lib/api";
import { PlaylistSelect } from "@/components/admin/Tags";

const randomUid = () => Array.from({ length: 4 }, () => Math.floor(Math.random() * 256).toString(16).padStart(2, "0")).join("").toUpperCase();

function Waiting({ expired, onRetry, onSimulate }) {
  return (
    <div className="flex flex-col items-center py-8 text-center" data-testid="learn-waiting">
      <div className="relative mb-8 grid h-24 w-24 place-items-center">
        {!expired && <><span className="scan-wave absolute inset-0 rounded-full border-2 border-amber-400" /><span className="scan-wave absolute inset-0 rounded-full border-2 border-amber-400" style={{ animationDelay: "1.1s" }} /></>}
        <div className="grid h-16 w-16 place-items-center rounded-full bg-amber-400/15 text-amber-400"><Radio className="h-7 w-7" /></div>
      </div>
      {expired ? (
        <>
          <p className="mb-4 text-sm text-slate-300">Ingen tagg lästes in.</p>
          <button onClick={onRetry} data-testid="learn-retry-button" className="h-11 rounded-full bg-orange-500 px-5 text-sm font-semibold text-black">Försök igen</button>
        </>
      ) : (
        <>
          <p className="text-base font-semibold text-slate-100">Håll taggen mot läsaren…</p>
          <p className="mt-1 text-xs text-slate-400">Väntar i upp till 90 sekunder.</p>
        </>
      )}
      <button onClick={onSimulate} data-testid="learn-simulate-button" className="mt-8 text-xs text-sky-400 underline-offset-4 hover:underline">
        Ingen läsare? Simulera en ny tagg
      </button>
    </div>
  );
}

export default function LearnTagDialog({ playlists, onClose, onSaved }) {
  const [uid, setUid] = useState(null);
  const [existing, setExisting] = useState(null);
  const [expired, setExpired] = useState(false);
  const [name, setName] = useState("");
  const [pid, setPid] = useState(null);
  const [round, setRound] = useState(0);

  useEffect(() => {
    let alive = true;
    let t;
    const poll = async () => {
      try {
        const { data } = await api.get("/admin/tags/learn");
        if (!alive) return;
        if (data.captured_uid) {
          setUid(data.captured_uid);
          setExisting(data.existing);
          setName(data.existing?.name || "");
          setPid(data.existing?.playlist_id || null);
          return;
        }
        if (!data.active) return setExpired(true);
      } catch {}
      t = setTimeout(poll, 800);
    };
    api.post("/admin/tags/learn").then(poll).catch((e) => toast.error(errMsg(e)));
    return () => { alive = false; clearTimeout(t); };
  }, [round]);

  const close = () => { if (!uid) api.delete("/admin/tags/learn").catch(() => {}); onClose(); };
  const save = async () => {
    try { await api.post("/admin/tags", { uid, name: name.trim(), playlist_id: pid }); toast.success("Taggen sparades"); onSaved(); }
    catch (e) { toast.error(errMsg(e)); }
  };

  return (
    <Dialog open onOpenChange={(o) => !o && close()}>
      <DialogContent className="max-w-md border-[#2A364F] bg-[#151D2A]" data-testid="learn-tag-dialog">
        <DialogHeader>
          <DialogTitle className="text-slate-100">Läs in ny tagg</DialogTitle>
          <DialogDescription>Nästa tagg som läses kopplas här istället för att starta uppspelning.</DialogDescription>
        </DialogHeader>
        {!uid ? (
          <Waiting expired={expired} onRetry={() => { setExpired(false); setRound((r) => r + 1); }}
            onSimulate={() => api.post("/admin/rfid/simulate", { uid: randomUid() }).catch((e) => toast.error(errMsg(e)))} />
        ) : (
          <div className="space-y-5 pt-2" data-testid="learn-captured">
            <div className="flex items-center gap-3 rounded-md border border-emerald-500/30 bg-emerald-500/10 p-3">
              <CheckCircle2 className="h-5 w-5 text-emerald-400" />
              <div>
                <div className="font-mono text-sm text-slate-100" data-testid="learn-captured-uid">{uid}</div>
                <div className="text-xs text-slate-400">{existing ? "Taggen finns redan – du kan ändra den" : "Ny tagg upptäckt"}</div>
              </div>
            </div>
            <div>
              <label className="label-mono mb-2 block">Namn</label>
              <input autoFocus value={name} onChange={(e) => setName(e.target.value)} placeholder="T.ex. Blå brickan" data-testid="learn-name-input"
                className="h-11 w-full rounded-md border border-[#2A364F] bg-[#0B0F17] px-3 text-sm text-slate-100 outline-none focus:border-orange-500" />
            </div>
            <div>
              <label className="label-mono mb-2 block">Koppla till uppspelning</label>
              <PlaylistSelect value={pid} onChange={setPid} playlists={playlists} testid="learn-playlist-select" />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button onClick={close} data-testid="learn-cancel-button" className="h-11 rounded-full px-5 text-sm text-slate-400 hover:text-slate-100">Avbryt</button>
              <button onClick={save} disabled={!name.trim()} data-testid="learn-save-button"
                className="h-11 rounded-full bg-orange-500 px-6 text-sm font-semibold text-black transition-colors hover:bg-orange-600 disabled:opacity-40">Spara tagg</button>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
