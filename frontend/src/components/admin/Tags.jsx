import { useCallback, useEffect, useState } from "react";
import { Plus, Trash2, Radio, FileSpreadsheet } from "lucide-react";
import { toast } from "sonner";
import { api, BASE, errMsg } from "@/lib/api";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import Confirm from "@/components/admin/Confirm";
import { IconBtn } from "@/components/admin/Playlists";
import LearnTagDialog from "@/components/admin/LearnTagDialog";
import TagStats from "@/components/admin/TagStats";

export function PlaylistSelect({ value, onChange, playlists, testid }) {
  return (
    <Select value={value || "none"} onValueChange={(v) => onChange(v === "none" ? null : v)}>
      <SelectTrigger className="h-10 bg-[#0B0F17]" data-testid={testid}><SelectValue /></SelectTrigger>
      <SelectContent>
        <SelectItem value="none">Ingen uppspelning</SelectItem>
        {playlists.map((p) => <SelectItem key={p.id} value={p.id}>{p.name}</SelectItem>)}
      </SelectContent>
    </Select>
  );
}

const fmt = (iso) => (iso ? new Date(iso).toLocaleString("sv-SE", { dateStyle: "short", timeStyle: "short" }) : "Aldrig");

export default function Tags({ tags, playlists, reload }) {
  const [learning, setLearning] = useState(false);
  const [stats, setStats] = useState({});
  const loadStats = useCallback(() => api.get("/admin/stats").then((r) => setStats(r.data)).catch(() => {}), []);
  useEffect(() => {
    loadStats();
    const t = setInterval(loadStats, 5000);
    return () => clearInterval(t);
  }, [loadStats, tags]);
  const exportXlsx = async () => {
    try {
      const { data } = await api.post("/admin/backup/token");
      window.location.href = `${BASE}/api/admin/stats/export?t=${encodeURIComponent(data.token)}`;
    } catch (e) { toast.error(errMsg(e)); }
  };
  const resetStats = async () => {
    try { await api.delete("/admin/stats"); toast.success("Statistiken nollställdes"); loadStats(); } catch (e) { toast.error(errMsg(e)); }
  };
  const update = async (t, patch) => {
    try { await api.put(`/admin/tags/${t.uid}`, { name: t.name, playlist_id: t.playlist_id, ...patch }); toast.success("Taggen uppdaterades"); reload(); }
    catch (e) { toast.error(errMsg(e)); }
  };
  const remove = async (t) => {
    try { await api.delete(`/admin/tags/${t.uid}`); toast.success("Taggen raderades"); reload(); }
    catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <div>
      <div className="mb-8 flex flex-wrap items-end gap-4">
        <div className="flex-1">
          <h1 className="text-2xl font-bold tracking-tight text-slate-100 sm:text-3xl">RFID-taggar</h1>
          <p className="mt-2 text-sm text-slate-400">Varje tagg startar en uppspelning. Samma tagg igen under uppspelning gör ingenting.</p>
        </div>
        {tags.length > 0 && (
          <button onClick={exportXlsx} data-testid="export-stats-button"
            className="flex h-11 items-center gap-2 rounded-full border border-[#2A364F] px-4 text-sm text-slate-200 transition-colors hover:border-orange-500 hover:text-orange-400">
            <FileSpreadsheet className="h-4 w-4" /> Exportera till Excel
          </button>
        )}
        {tags.length > 0 && (
          <Confirm title="Nollställ statistiken?" text="Alla räknare för alla taggar sätts till noll." confirmLabel="Nollställ" onConfirm={resetStats}>
            <button data-testid="reset-stats-button" className="h-11 rounded-full px-4 text-xs text-slate-400 transition-colors hover:text-slate-100">Nollställ statistik</button>
          </Confirm>
        )}
        <button onClick={() => setLearning(true)} data-testid="learn-tag-button"
          className="flex h-11 items-center gap-2 rounded-full bg-orange-500 px-5 text-sm font-semibold text-white transition-colors hover:bg-orange-600">
          <Plus className="h-4 w-4" /> Läs in ny tagg
        </button>
      </div>
      {!tags.length && (
        <div className="flex flex-col items-start gap-3 rounded-lg border border-dashed border-[#2A364F] p-8" data-testid="tags-empty">
          <Radio className="h-7 w-7 text-sky-400" />
          <p className="text-sm text-slate-400">Inga taggar ännu. Klicka på "Läs in ny tagg" och håll en tagg mot läsaren.</p>
        </div>
      )}
      <div className="space-y-3">
        {tags.map((t, i) => (
          <div key={t.uid} data-testid={`tag-row-${t.uid}`} style={{ animationDelay: `${i * 40}ms` }}
            className="rise grid items-center gap-3 rounded-lg border border-[#2A364F] bg-[#151D2A] p-4 sm:grid-cols-[1.2fr_1.2fr_auto_auto] sm:gap-6">
            <div className="min-w-0">
              <input defaultValue={t.name} data-testid={`tag-name-input-${t.uid}`}
                onBlur={(e) => e.target.value.trim() && e.target.value !== t.name && update(t, { name: e.target.value.trim() })}
                className="w-full rounded-sm border border-transparent bg-transparent py-1 font-semibold text-slate-100 outline-none transition-colors hover:border-[#2A364F] focus:border-orange-500 focus:px-2" />
              <div className="font-mono text-xs text-sky-400/80">{t.uid}</div>
              <div className="text-[0.68rem] text-slate-500">Senast läst: {fmt(t.last_seen)}</div>
            </div>
            <PlaylistSelect value={t.playlist_id} playlists={playlists} onChange={(v) => update(t, { playlist_id: v })} testid={`tag-playlist-select-${t.uid}`} />
            <TagStats stat={stats[t.uid]} />
            <Confirm title={`Radera taggen "${t.name}"?`} onConfirm={() => remove(t)}>
              <IconBtn testid={`tag-delete-${t.uid}`} title="Radera" danger><Trash2 className="h-4 w-4" /></IconBtn>
            </Confirm>
          </div>
        ))}
      </div>
      {learning && <LearnTagDialog playlists={playlists} onClose={() => setLearning(false)} onSaved={() => { setLearning(false); reload(); }} />}
    </div>
  );
}
