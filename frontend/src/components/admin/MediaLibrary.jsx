import { useRef, useState } from "react";
import { UploadCloud, Trash2, Music, Film, Image as ImageIcon } from "lucide-react";
import { toast } from "sonner";
import { api, errMsg, formatSize, mediaSrc } from "@/lib/api";
import Confirm from "@/components/admin/Confirm";
import ConvertStatus from "@/components/admin/ConvertStatus";
import { IconBtn } from "@/components/admin/Playlists";

const FILTERS = [
  { value: "all", label: "Alla" },
  { value: "image", label: "Bilder" },
  { value: "audio", label: "Ljud" },
  { value: "video", label: "Video" },
];
const ACCEPT = ".jpg,.jpeg,.png,.webp,.gif,.heic,.heif,.mp3,.wav,.ogg,.m4a,.aac,.flac,.mp4,.webm,.mov,.m4v";

function Uploader({ onDone }) {
  const ref = useRef(null);
  const [progress, setProgress] = useState(null);
  const [drag, setDrag] = useState(false);
  const upload = async (files) => {
    const list = Array.from(files || []);
    for (let i = 0; i < list.length; i++) {
      const fd = new FormData();
      fd.append("file", list[i]);
      try {
        await api.post("/admin/media", fd, {
          onUploadProgress: (e) => setProgress({ name: list[i].name, n: i + 1, of: list.length, pct: e.total ? Math.round((e.loaded / e.total) * 100) : 0 }),
        });
      } catch (e) { toast.error(`${list[i].name}: ${errMsg(e, "uppladdningen misslyckades")}`); }
    }
    setProgress(null);
    if (ref.current) ref.current.value = "";
    if (list.length) { toast.success("Uppladdning klar"); onDone(); }
  };
  return (
    <div onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
      onDrop={(e) => { e.preventDefault(); setDrag(false); upload(e.dataTransfer.files); }}
      className={`rise relative mb-8 rounded-lg border-2 border-dashed p-8 transition-colors sm:p-10 ${drag ? "border-orange-500 bg-orange-500/5" : "border-[#2A364F] bg-[#151D2A]/50"}`}
      data-testid="upload-dropzone">
      <input ref={ref} type="file" multiple accept={ACCEPT} className="hidden" onChange={(e) => upload(e.target.files)} data-testid="upload-media-input" />
      {progress ? (
        <div data-testid="upload-progress">
          <div className="mb-2 flex justify-between text-sm text-slate-300"><span className="truncate">{progress.name} ({progress.n}/{progress.of})</span><span className="font-mono text-orange-400" data-testid="upload-progress-status">{progress.pct === 100 ? "Bearbetas…" : `${progress.pct}%`}</span></div>
          <div className="h-1.5 overflow-hidden rounded-full bg-[#0B0F17]"><div className="h-full bg-orange-500 transition-[width]" style={{ width: `${progress.pct}%` }} /></div>
        </div>
      ) : (
        <div className="flex flex-wrap items-center gap-5">
          <UploadCloud className="h-9 w-9 text-orange-400" />
          <div className="flex-1">
            <div className="font-semibold text-slate-100">Ladda upp filer</div>
            <div className="mt-1 text-xs text-slate-400">Bilder JPG/PNG/WebP/HEIC · Ljud MP3/WAV/OGG/M4A · Video MP4/MOV/WebM – konverteras automatiskt för skärmen</div>
          </div>
          <button onClick={() => ref.current?.click()} data-testid="upload-select-button"
            className="h-11 rounded-full bg-orange-500 px-5 text-sm font-semibold text-white transition-colors hover:bg-orange-600">Välj filer</button>
        </div>
      )}
    </div>
  );
}

function Preview({ m }) {
  if (m.kind === "image") return <img src={mediaSrc(m.url)} alt="" loading="lazy" className="aspect-video w-full bg-black object-cover" />;
  if (m.kind === "video") return <video src={mediaSrc(m.url)} preload="metadata" muted controls className="aspect-video w-full bg-black object-contain" />;
  return (
    <div className="flex aspect-video flex-col items-center justify-center gap-3 bg-[#0B0F17] px-3">
      <Music className="h-8 w-8 text-sky-400/70" />
      <audio src={mediaSrc(m.url)} controls preload="none" className="h-8 w-full" />
    </div>
  );
}

const KIND_ICON = { image: ImageIcon, audio: Music, video: Film };

function Loudness({ m, onRemeasure }) {
  const st = m.loudness_status;
  if (st === "done")
    return <div className="font-mono text-xs text-sky-400" data-testid={`media-loudness-${m.id}`}>{m.loudness} LUFS · förslag {m.suggested_level}%</div>;
  const text = { pending: "Mäter ljudnivå…", none: "Inget ljud", failed: "Kunde inte mätas", unavailable: "Mätning ej tillgänglig" }[st] || "Ej mätt";
  return (
    <div className="flex items-center gap-2 text-xs text-slate-400" data-testid={`media-loudness-${m.id}`}>
      <span className={st === "pending" ? "animate-pulse" : ""}>{text}</span>
      {st !== "pending" && <button onClick={onRemeasure} data-testid={`media-remeasure-${m.id}`} className="text-orange-400 hover:underline">Mät igen</button>}
    </div>
  );
}

export default function MediaLibrary({ media, reload }) {
  const [filter, setFilter] = useState("all");
  const items = media.filter((m) => filter === "all" || m.kind === filter);
  const remove = async (m) => {
    try { await api.delete(`/admin/media/${m.id}`); toast.success("Filen raderades"); reload(); }
    catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <div>
      <h1 className="text-2xl font-bold tracking-tight text-slate-100 sm:text-3xl">Media</h1>
      <p className="mb-6 mt-2 text-sm text-slate-400">Stora bilder skalas automatiskt ner för att Pi:n ska orka Ken Burns-effekterna, och iPhone-bilder i HEIC-format görs om till JPG. Filmer konverteras i bakgrunden till 720p så att de spelas mjukt – originalet sparas.</p>
      <Uploader onDone={reload} />
      <div className="mb-5 flex gap-1 overflow-x-auto">
        {FILTERS.map((f) => (
          <button key={f.value} onClick={() => setFilter(f.value)} data-testid={`media-filter-${f.value}`}
            className={`h-9 shrink-0 rounded-full px-4 text-xs font-semibold transition-colors ${filter === f.value ? "bg-slate-100 text-black" : "text-slate-400 hover:text-slate-100"}`}>
            {f.label} <span className="opacity-60">{f.value === "all" ? media.length : media.filter((m) => m.kind === f.value).length}</span>
          </button>
        ))}
      </div>
      {!items.length && <p className="text-sm text-slate-500" data-testid="media-empty">Inga filer här ännu.</p>}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {items.map((m) => {
          const Icon = KIND_ICON[m.kind];
          return (
            <div key={m.id} className="overflow-hidden rounded-lg border border-[#2A364F] bg-[#151D2A]" data-testid={`media-card-${m.id}`}>
              <Preview m={m} />
              <div className="flex items-center gap-2 p-3">
                <Icon className="h-4 w-4 shrink-0 text-slate-500" />
                <div className="min-w-0 flex-1">
                  <div className="truncate text-sm text-slate-200">{m.name}</div>
                  <div className="font-mono text-[0.68rem] text-slate-500">{formatSize(m.size)}{m.width ? ` · ${m.width}×${m.height}` : ""}</div>
                  {m.kind !== "image" && <Loudness m={m} onRemeasure={() => api.post(`/admin/media/${m.id}/measure`).then(reload).catch((e) => toast.error(errMsg(e)))} />}
                  {m.kind === "video" && <ConvertStatus m={m} onConvert={() => api.post(`/admin/media/${m.id}/convert`).then(reload).catch((e) => toast.error(errMsg(e)))} />}
                </div>
                <Confirm title={`Radera "${m.name}"?`} text="Filen tas även bort från uppspelningar som använder den." onConfirm={() => remove(m)}>
                  <IconBtn testid={`media-delete-${m.id}`} title="Radera" danger><Trash2 className="h-4 w-4" /></IconBtn>
                </Confirm>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
