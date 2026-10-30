import { useRef, useState } from "react";
import { Archive, Download, Upload } from "lucide-react";
import { toast } from "sonner";
import { api, BASE, errMsg } from "@/lib/api";
import Confirm from "@/components/admin/Confirm";

const btn = "flex h-11 items-center gap-2 rounded-full border border-[#2A364F] px-5 text-sm text-slate-200 transition-colors hover:border-orange-500 hover:text-orange-400 disabled:opacity-40";

export default function BackupCard({ onRestored }) {
  const ref = useRef(null);
  const [file, setFile] = useState(null);
  const [pct, setPct] = useState(null);

  const download = async () => {
    try {
      const { data } = await api.post("/admin/backup/token");
      window.location.href = `${BASE}/api/admin/backup?t=${encodeURIComponent(data.token)}`;
    } catch (e) { toast.error(errMsg(e)); }
  };

  const restore = async () => {
    const fd = new FormData();
    fd.append("file", file);
    setPct(0);
    try {
      const { data } = await api.post("/admin/restore", fd, { onUploadProgress: (e) => e.total && setPct(Math.round((e.loaded / e.total) * 100)) });
      toast.success(`Återställt: ${data.playlists} uppspelningar, ${data.tags} taggar, ${data.media} filer`);
      onRestored?.();
    } catch (e) { toast.error(errMsg(e, "Återställningen misslyckades")); }
    setPct(null); setFile(null);
    if (ref.current) ref.current.value = "";
  };

  return (
    <section className="rise rounded-lg border border-[#2A364F] bg-[#151D2A] p-6" style={{ animationDelay: "180ms" }} data-testid="backup-card">
      <div className="mb-2 flex items-center gap-2 text-slate-100"><Archive className="h-4 w-4 text-orange-400" /><h2 className="font-semibold">Säkerhetskopia</h2></div>
      <p className="mb-5 text-xs leading-relaxed text-slate-400">Laddar ner alla uppspelningar, taggar, viloläge och mediafiler som en zip-fil. Wifi och lösenord ingår inte.</p>
      <div className="flex flex-wrap gap-2">
        <button className={btn} onClick={download} data-testid="backup-download-button"><Download className="h-4 w-4" /> Ladda ner</button>
        <input ref={ref} type="file" accept=".zip" className="hidden" onChange={(e) => setFile(e.target.files?.[0] || null)} data-testid="restore-file-input" />
        <button className={btn} onClick={() => ref.current?.click()} disabled={pct !== null} data-testid="restore-select-button"><Upload className="h-4 w-4" /> Återställ…</button>
      </div>
      {pct !== null && (
        <div className="mt-4" data-testid="restore-progress">
          <div className="mb-1 flex justify-between text-xs text-slate-400"><span>{pct < 100 ? "Laddar upp…" : "Packar upp…"}</span><span className="font-mono text-orange-400">{pct}%</span></div>
          <div className="h-1.5 overflow-hidden rounded-full bg-[#0B0F17]"><div className="h-full bg-orange-500 transition-[width]" style={{ width: `${pct}%` }} /></div>
        </div>
      )}
      {file && pct === null && (
        <Confirm title="Återställ säkerhetskopia?" text={`Allt nuvarande innehåll (uppspelningar, taggar och media) ersätts med innehållet i ${file.name}.`}
          confirmLabel="Återställ" onConfirm={restore}>
          <button className="mt-4 h-11 rounded-full bg-orange-500 px-5 text-sm font-semibold text-white transition-colors hover:bg-orange-600" data-testid="restore-confirm-open-button">
            Återställ från {file.name}
          </button>
        </Confirm>
      )}
    </section>
  );
}
