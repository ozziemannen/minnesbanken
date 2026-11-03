import { useEffect, useRef, useState } from "react";
import { Radio, CheckCircle2, HelpCircle } from "lucide-react";
import { toast } from "sonner";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { api, errMsg } from "@/lib/api";

const randomUid = () => Array.from({ length: 4 }, () => Math.floor(Math.random() * 256).toString(16).padStart(2, "0")).join("").toUpperCase();

function ReaderLine({ reader }) {
  if (!reader) return null;
  const [color, text] = reader.online ? ["text-emerald-400", `Läsaren är ansluten · chip ${reader.chip}`]
    : reader.service ? ["text-red-300", reader.error || "Läsaren svarar inte"] : ["text-slate-400", "Läsartjänsten körs inte – inga riktiga läsningar kommer fram"];
  return <p className={`text-xs leading-relaxed ${color}`} data-testid="readtest-reader-status">{text}</p>;
}

function EventRow({ e, fresh }) {
  return (
    <div data-testid={`readtest-event-${e.seq}`}
      className={`flex items-center gap-3 rounded-md border px-3 py-2.5 transition-colors duration-700 ${fresh ? "border-orange-500 bg-orange-500/10" : "border-[#1E293D] bg-[#0B0F17]"}`}>
      {e.known ? <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" /> : <HelpCircle className="h-4 w-4 shrink-0 text-amber-400" />}
      <div className="min-w-0 flex-1">
        <div className="truncate text-sm text-slate-100">{e.known ? e.name : "Okänd tagg"}</div>
        <div className="truncate text-xs text-slate-500">
          <span className="font-mono text-sky-400/90">{e.uid}</span>
          {e.known && <> · {e.playlist_name ? `startar "${e.playlist_name}"` : "ingen uppspelning kopplad"}</>}
        </div>
      </div>
      <span className="font-mono text-xs text-slate-500">{new Date(e.at).toLocaleTimeString("sv-SE")}</span>
    </div>
  );
}

export default function ReaderTestDialog({ tags, onClose }) {
  const [events, setEvents] = useState([]);
  const [reader, setReader] = useState(null);
  const [freshSeq, setFreshSeq] = useState(null);
  const [ended, setEnded] = useState(false);
  const seq = useRef(0);

  useEffect(() => {
    let alive = true;
    let t;
    const poll = async () => {
      try {
        const { data } = await api.get("/admin/rfid/test", { params: { after: seq.current } });
        if (!alive) return;
        setReader(data.reader);
        if (data.events.length) {
          seq.current = data.seq;
          setEvents((ev) => [...data.events.slice().reverse(), ...ev].slice(0, 50));
          setFreshSeq(data.seq);
        }
        if (!data.active) { setEnded(true); return; }
      } catch (e) {
        if (e?.response?.status === 401) return;
      }
      if (alive) t = setTimeout(poll, 500);
    };
    api.post("/admin/rfid/test").then(({ data }) => { seq.current = data.seq; setReader(data.reader); poll(); })
      .catch((e) => toast.error(errMsg(e)));
    return () => { alive = false; clearTimeout(t); api.delete("/admin/rfid/test").catch(() => {}); };
  }, []);

  const simulate = () => {
    const known = tags.length && Math.random() < 0.6 ? tags[Math.floor(Math.random() * tags.length)].uid : randomUid();
    api.post("/admin/rfid/simulate", { uid: known }).catch((e) => toast.error(errMsg(e)));
  };

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[90vh] w-[calc(100%-1.5rem)] max-w-lg overflow-y-auto rounded-lg border-[#2A364F] bg-[#151D2A]" data-testid="readtest-dialog">
        <DialogHeader className="pr-8">
          <DialogTitle className="text-slate-100">Läsartest</DialogTitle>
          <DialogDescription>Håll taggar mot läsaren. Varje läsning visas direkt – ingen uppspelning startas medan testet pågår.</DialogDescription>
        </DialogHeader>
        <ReaderLine reader={reader} />
        <div className="flex items-center gap-4 py-2">
          <div className="relative grid h-14 w-14 shrink-0 place-items-center">
            {!ended && <span className="scan-wave absolute inset-0 rounded-full border-2 border-orange-500" />}
            <div className="grid h-11 w-11 place-items-center rounded-full bg-orange-500/15 text-orange-400"><Radio className="h-5 w-5" /></div>
          </div>
          <div>
            <div className="text-sm font-semibold text-slate-100" data-testid="readtest-state">{ended ? "Testet avslutades (max 10 minuter)" : "Lyssnar efter taggar…"}</div>
            <div className="text-xs text-slate-400"><span className="font-mono text-orange-400" data-testid="readtest-count">{events.length}</span> läsningar · lyft och lägg tillbaka för att läsa samma tagg igen</div>
          </div>
        </div>
        <div className="space-y-2" data-testid="readtest-events">
          {events.map((e) => <EventRow key={e.seq} e={e} fresh={e.seq === freshSeq} />)}
          {!events.length && <p className="rounded-md border border-dashed border-[#2A364F] p-6 text-center text-sm text-slate-500" data-testid="readtest-empty">Inga läsningar ännu.</p>}
        </div>
        <div className="flex items-center justify-between pt-2">
          <button onClick={simulate} data-testid="readtest-simulate-button" className="text-xs text-sky-400 underline-offset-4 hover:underline">Ingen läsare? Simulera en läsning</button>
          <button onClick={onClose} data-testid="readtest-close-button"
            className="h-11 rounded-full bg-orange-500 px-5 text-sm font-semibold text-white transition-colors hover:bg-orange-600">Avsluta test</button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
