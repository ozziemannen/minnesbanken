import { useEffect, useState } from "react";
import { Check, MonitorOff } from "lucide-react";
import { toast } from "sonner";
import { api, errMsg, mediaSrc } from "@/lib/api";
import ScheduleCard from "@/components/admin/ScheduleCard";

export default function IdleSettings({ media, reloadStatus }) {
  const [current, setCurrent] = useState(undefined);
  const items = media.filter((m) => m.kind === "image" || m.kind === "video");
  useEffect(() => { api.get("/admin/settings").then((r) => setCurrent(r.data.idle_media_id)).catch(() => {}); }, []);
  const choose = async (id) => {
    try { await api.put("/admin/idle", { media_id: id }); setCurrent(id); toast.success("Viloläget uppdaterades"); reloadStatus(); }
    catch (e) { toast.error(errMsg(e)); }
  };
  const sel = items.find((m) => m.id === current);
  return (
    <div>
      <h1 className="text-2xl font-bold tracking-tight text-slate-100 sm:text-3xl">Viloläge</h1>
      <p className="mb-8 mt-2 text-sm text-slate-400">Det här visas på skärmen när ingenting spelas. Videor loopas utan ljud.</p>
      <div className="rise mb-10 aspect-video max-w-2xl overflow-hidden rounded-lg border border-[#2A364F] bg-black" data-testid="idle-preview">
        {sel?.kind === "image" && <img src={mediaSrc(sel.url)} alt="" className="h-full w-full object-cover" />}
        {sel?.kind === "video" && <video key={sel.id} src={mediaSrc(sel.url)} autoPlay muted loop playsInline className="h-full w-full object-cover" />}
        {!sel && <div className="grid h-full place-items-center text-slate-600"><MonitorOff className="h-10 w-10" /></div>}
      </div>
      <div className="label-mono mb-4">Välj bild eller video</div>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        <button onClick={() => choose(null)} data-testid="idle-choose-none"
          className={`relative grid aspect-video place-items-center rounded-md border text-xs text-slate-400 transition-colors ${!current ? "border-orange-500" : "border-[#2A364F] hover:border-slate-500"}`}>
          Svart skärm
          {!current && <Badge />}
        </button>
        {items.map((m) => (
          <button key={m.id} onClick={() => choose(m.id)} data-testid={`idle-choose-${m.id}`} title={m.name}
            className={`relative overflow-hidden rounded-md border transition-colors ${current === m.id ? "border-orange-500" : "border-[#2A364F] hover:border-slate-500"}`}>
            {m.kind === "image" ? <img src={mediaSrc(m.url)} alt="" className="aspect-video w-full object-cover" />
              : <video src={mediaSrc(m.url)} preload="metadata" muted className="aspect-video w-full bg-black object-cover" />}
            <span className="absolute bottom-1 left-1 rounded-sm bg-black/70 px-1.5 py-0.5 font-mono text-[0.6rem] uppercase text-slate-300">{m.kind === "video" ? "Video" : "Bild"}</span>
            {current === m.id && <Badge />}
          </button>
        ))}
      </div>
      <ScheduleCard reloadStatus={reloadStatus} />
    </div>
  );
}

const Badge = () => <span className="absolute right-2 top-2 grid h-6 w-6 place-items-center rounded-full bg-orange-500 text-white"><Check className="h-4 w-4" /></span>;
