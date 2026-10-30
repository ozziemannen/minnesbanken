import { useEffect, useState } from "react";
import { Clock } from "lucide-react";
import { toast } from "sonner";
import { Switch } from "@/components/ui/switch";
import { api, errMsg } from "@/lib/api";

const DAYS = ["Mån", "Tis", "Ons", "Tor", "Fre", "Lör", "Sön"];
const timeField = "h-11 w-full rounded-md border border-[#2A364F] bg-[#0B0F17] px-3 font-mono text-sm text-slate-100 outline-none transition-colors focus:border-orange-500 [color-scheme:dark]";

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
    try {
      const { data } = await api.put("/admin/schedule", sch);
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
      </div>
      <button onClick={save} data-testid="schedule-save-button"
        className="h-11 rounded-full bg-orange-500 px-5 text-sm font-semibold text-white transition-colors hover:bg-orange-600">Spara öppettider</button>
    </section>
  );
}
