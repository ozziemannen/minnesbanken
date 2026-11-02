import { useEffect, useState } from "react";
import { Clock, Plus, X } from "lucide-react";
import { toast } from "sonner";
import { Switch } from "@/components/ui/switch";
import { api, errMsg } from "@/lib/api";

const DAYS = ["Mån", "Tis", "Ons", "Tor", "Fre", "Lör", "Sön"];
const timeField = "h-11 w-full rounded-md border border-[#2A364F] bg-[#0B0F17] px-3 font-mono text-sm text-slate-100 outline-none transition-colors focus:border-orange-500 [color-scheme:dark]";
const small = "h-10 rounded-md border border-[#2A364F] bg-[#0B0F17] px-2 font-mono text-sm text-slate-100 outline-none focus:border-orange-500 [color-scheme:dark]";
const todayIso = () => new Date().toLocaleDateString("sv-SE");

function ExceptionRow({ e, i, onChange, onRemove }) {
  return (
    <div className="flex flex-wrap items-center gap-2 rounded-md border border-[#1E293D] bg-[#0B0F17]/60 p-2.5" data-testid={`exception-row-${i}`}>
      <input type="date" value={e.date} onChange={(ev) => onChange({ date: ev.target.value })} className={small} data-testid={`exception-date-${i}`} />
      <div className="inline-flex rounded-full border border-[#2A364F] p-0.5" data-testid={`exception-type-${i}`}>
        {[{ v: true, l: "Stängt" }, { v: false, l: "Specialtider" }].map((o) => (
          <button key={o.l} type="button" onClick={() => onChange({ closed: o.v })} data-testid={`exception-type-${i}-${o.v ? "closed" : "special"}`}
            className={`rounded-full px-3 py-1.5 text-xs font-semibold transition-colors ${e.closed === o.v ? "bg-orange-500 text-white" : "text-slate-400 hover:text-slate-100"}`}>{o.l}</button>
        ))}
      </div>
      {!e.closed && (
        <div className="flex items-center gap-1 text-slate-500">
          <input type="time" lang="sv-SE" value={e.on} onChange={(ev) => onChange({ on: ev.target.value })} className={small} data-testid={`exception-on-${i}`} />–
          <input type="time" lang="sv-SE" value={e.off} onChange={(ev) => onChange({ off: ev.target.value })} className={small} data-testid={`exception-off-${i}`} />
        </div>
      )}
      <input value={e.note} maxLength={60} placeholder="Anteckning, t.ex. Midsommar" onChange={(ev) => onChange({ note: ev.target.value })}
        className="h-10 min-w-0 flex-1 basis-40 rounded-md border border-[#2A364F] bg-[#0B0F17] px-3 text-sm text-slate-100 outline-none placeholder:text-slate-600 focus:border-orange-500" data-testid={`exception-note-${i}`} />
      <button type="button" onClick={onRemove} title="Ta bort" data-testid={`exception-remove-${i}`}
        className="grid h-10 w-9 place-items-center rounded-md text-slate-400 transition-colors hover:text-red-400"><X className="h-4 w-4" /></button>
    </div>
  );
}

function Exceptions({ list, onChange }) {
  const today = todayIso();
  const add = () => onChange([...list, { date: today, closed: true, on: "10:00", off: "15:00", note: "" }]);
  return (
    <div className="mb-6" data-testid="exceptions-section">
      <div className="mb-2 flex items-center">
        <div className="label-mono mr-auto">Undantagsdagar</div>
        <button type="button" onClick={add} data-testid="exception-add-button"
          className="flex h-9 items-center gap-1.5 rounded-full border border-orange-500/60 px-4 text-xs font-semibold text-orange-400 transition-colors hover:bg-orange-500 hover:text-white">
          <Plus className="h-3.5 w-3.5" /> Lägg till dag
        </button>
      </div>
      <p className="mb-3 text-xs text-slate-500">Helgdagar och specialtider går före de vanliga öppettiderna.</p>
      <div className="space-y-2">
        {list.map((e, i) => (
          <ExceptionRow key={i} e={e} i={i} onChange={(p) => onChange(list.map((x, j) => (j === i ? { ...x, ...p } : x)))}
            onRemove={() => onChange(list.filter((_, j) => j !== i))} />
        ))}
        {!list.length && <p className="rounded-md border border-dashed border-[#2A364F] p-4 text-center text-xs text-slate-500">Inga undantag inlagda.</p>}
      </div>
    </div>
  );
}

export default function ScheduleCard({ reloadStatus }) {
  const [sch, setSch] = useState(null);
  const [piTime, setPiTime] = useState(null);
  useEffect(() => {
    api.get("/admin/settings").then((r) => { setSch(r.data.schedule); setPiTime(r.data.pi_time); }).catch(() => {});
  }, []);
  if (!sch) return null;
  const set = (patch) => setSch((s) => ({ ...s, ...patch }));
  const toggleDay = (i) => set({ days: sch.days.includes(i) ? sch.days.filter((d) => d !== i) : [...sch.days, i].sort() });
  const save = async () => {
    const ok = (t) => /^([01]\d|2[0-3]):[0-5]\d$/.test(t || "");
    if (!ok(sch.on) || !ok(sch.off)) return toast.error("Ogiltig tid – ange tid som HH:MM");
    const exc = sch.exceptions || [];
    if (exc.some((e) => !/^\d{4}-\d{2}-\d{2}$/.test(e.date || ""))) return toast.error("Välj datum för alla undantagsdagar");
    if (exc.some((e) => !e.closed && (!ok(e.on) || !ok(e.off)))) return toast.error("Ogiltig specialtid – ange tid som HH:MM");
    try {
      const { data } = await api.put("/admin/schedule", sch);
      setSch(data.schedule);
      toast.success(data.screen_off ? "Sparat – skärmen är släckt just nu" : "Öppettiderna sparades");
      reloadStatus();
    } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <section className="rise mt-12 max-w-2xl rounded-lg border border-[#2A364F] bg-[#151D2A] p-6" data-testid="schedule-card">
      <div className="mb-2 flex items-center gap-2 text-slate-100">
        <Clock className="h-4 w-4 text-orange-400" /><h2 className="font-semibold">Öppettider</h2>
        <Switch className="ml-auto" checked={sch.enabled} onCheckedChange={(v) => set({ enabled: v })} data-testid="schedule-enabled-switch" />
      </div>
      <p className="mb-6 text-xs leading-relaxed text-slate-400">Utanför öppettiderna släcks skärmen och taggar ignoreras.
        {piTime && <> Pi:ns klocka: <span className="font-mono text-slate-300" data-testid="pi-time">{new Date(piTime).toLocaleString("sv-SE", { weekday: "short", hour: "2-digit", minute: "2-digit" })}</span></>}
      </p>
      <div className={sch.enabled ? "" : "pointer-events-none opacity-40"}>
        <div className="label-mono mb-2">Dagar</div>
        <div className="mb-6 flex flex-wrap gap-1.5">
          {DAYS.map((d, i) => (
            <button key={d} onClick={() => toggleDay(i)} data-testid={`schedule-day-${i}`}
              className={`h-10 w-12 rounded-full text-xs font-semibold transition-colors ${sch.days.includes(i) ? "bg-orange-500 text-white" : "border border-[#2A364F] text-slate-400 hover:text-slate-100"}`}>{d}</button>
          ))}
        </div>
        <div className="mb-6 grid grid-cols-2 gap-4">
          <div><label className="label-mono mb-2 block">Tänds</label><input type="time" lang="sv-SE" value={sch.on} onChange={(e) => set({ on: e.target.value })} className={timeField} data-testid="schedule-on-input" /></div>
          <div><label className="label-mono mb-2 block">Släcks</label><input type="time" lang="sv-SE" value={sch.off} onChange={(e) => set({ off: e.target.value })} className={timeField} data-testid="schedule-off-input" /></div>
        </div>
        <Exceptions list={sch.exceptions || []} onChange={(exceptions) => set({ exceptions })} />
      </div>
      <button onClick={save} data-testid="schedule-save-button"
        className="h-11 rounded-full bg-orange-500 px-5 text-sm font-semibold text-white transition-colors hover:bg-orange-600">Spara öppettider</button>
    </section>
  );
}
