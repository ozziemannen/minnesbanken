import { useState } from "react";
import { ArrowUp, ArrowDown, X, Plus, Images, Film, Eye } from "lucide-react";
import { toast } from "sonner";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Slider } from "@/components/ui/slider";
import { Checkbox } from "@/components/ui/checkbox";
import { api, errMsg, mediaSrc, EFFECTS } from "@/lib/api";
import MediaPicker from "@/components/admin/MediaPicker";
import PreviewDialog, { resolveDraft } from "@/components/admin/PreviewDialog";

const EMPTY = { name: "", kind: "slideshow", audio_id: null, video_id: null, length_mode: "audio", transition_ms: 1200, volume: 100, slides: [] };

const autoLevel = (m) => (m?.suggested_level ? { volume: m.suggested_level } : {});

function Suggestion({ source, v, set }) {
  if (!source) return null;
  const st = source.loudness_status;
  if (st === "done")
    return (
      <div className="mb-3 flex flex-wrap items-center gap-2 rounded-md border border-[#1E293D] bg-[#0B0F17] px-3 py-2 text-xs text-slate-400" data-testid="level-suggestion">
        <span>Uppmätt <span className="font-mono text-slate-200">{source.loudness} LUFS</span> · förslag <span className="font-mono text-orange-400">{source.suggested_level}%</span></span>
        {v !== source.suggested_level && (
          <button type="button" onClick={() => set({ volume: source.suggested_level })} data-testid="apply-suggestion-button"
            className="ml-auto h-8 rounded-full border border-orange-500/60 px-3 font-semibold text-orange-400 transition-colors hover:bg-orange-500 hover:text-white">Använd förslag</button>
        )}
      </div>
    );
  const text = { pending: "Mäter ljudnivån…", none: "Filen saknar ljud", failed: "Ljudnivån kunde inte mätas", unavailable: "Mätning ej tillgänglig" }[st];
  return text ? <div className="mb-3 text-xs text-slate-500" data-testid="level-suggestion">{text}</div> : null;
}

function LevelField({ d, set, source }) {
  const v = d.volume ?? 100;
  return (
    <div data-testid="playlist-level">
      <div className="mb-3 flex items-center justify-between">
        <label className="label-mono">Ljudnivå för den här uppspelningen</label>
        <span className="font-mono text-xs text-orange-400" data-testid="playlist-level-value">{v}%</span>
      </div>
      <Suggestion source={source} v={v} set={set} />
      <Slider value={[v]} min={10} max={200} step={5} onValueChange={([x]) => set({ volume: x })} data-testid="playlist-level-slider" />
      <p className="mt-2 text-xs text-slate-500">100% = normal. Sänk starka spår och höj svaga så att alla låter lika starkt. Över 100% förstärks ljudet.</p>
    </div>
  );
}
const field = "h-11 w-full rounded-md border border-[#2A364F] bg-[#0B0F17] px-3 text-sm text-slate-100 outline-none transition-colors focus:border-orange-500";

function Segmented({ value, onChange, options, testid }) {
  return (
    <div className="inline-flex rounded-full border border-[#2A364F] p-1" data-testid={testid}>
      {options.map((o) => (
        <button type="button" key={o.value} onClick={() => !o.disabled && onChange(o.value)} disabled={o.disabled} data-testid={`${testid}-${o.value}`}
          className={`flex items-center gap-1.5 rounded-full px-4 py-2 text-xs font-semibold transition-colors disabled:opacity-40 ${value === o.value ? "bg-orange-500 text-white" : "text-slate-400 hover:text-slate-200"}`}>
          {o.icon}{o.label}
        </button>
      ))}
    </div>
  );
}

function SlideRow({ slide, index, total, media, onChange, onMove, onRemove }) {
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-md border border-[#1E293D] bg-[#0B0F17] p-2.5" data-testid={`slide-row-${index}`}>
      <span className="w-5 text-center font-mono text-xs text-slate-500">{index + 1}</span>
      <img src={mediaSrc(media?.url)} alt="" className="h-12 w-20 rounded-sm bg-black object-cover" />
      <div className="flex items-center gap-1.5">
        <input type="number" min="0.5" step="0.5" value={slide.duration} data-testid={`slide-duration-${index}`}
          onChange={(e) => onChange({ duration: e.target.value })}
          onBlur={() => onChange({ duration: Math.max(0.5, Number(slide.duration) || 0.5) })}
          className="h-10 w-20 rounded-md border border-[#2A364F] bg-[#151D2A] px-2 text-sm text-slate-100 outline-none focus:border-orange-500" />
        <span className="text-xs text-slate-500">sek</span>
      </div>
      <Select value={slide.effect} onValueChange={(v) => onChange({ effect: v })}>
        <SelectTrigger className="h-10 w-44 bg-[#151D2A]" data-testid={`slide-effect-${index}`}><SelectValue /></SelectTrigger>
        <SelectContent>{EFFECTS.map((e) => <SelectItem key={e.value} value={e.value}>{e.label}</SelectItem>)}</SelectContent>
      </Select>
      <div className="ml-auto flex">
        <MiniBtn disabled={index === 0} onClick={() => onMove(-1)} testid={`slide-up-${index}`}><ArrowUp className="h-4 w-4" /></MiniBtn>
        <MiniBtn disabled={index === total - 1} onClick={() => onMove(1)} testid={`slide-down-${index}`}><ArrowDown className="h-4 w-4" /></MiniBtn>
        <MiniBtn onClick={onRemove} testid={`slide-remove-${index}`}><X className="h-4 w-4" /></MiniBtn>
      </div>
      <div className="flex basis-full flex-wrap items-center gap-x-5 gap-y-2">
        <Tick label="Tillåt zoom" title="Besökaren kan zooma i bilden med två fingrar på skärmen" data-testid={`slide-zoom-${index}`} checked={!!slide.zoom}
          onCheckedChange={(v) => onChange(v === true ? { zoom: true } : { zoom: false, zoom_hint: false })} />
        <Tick label="Visa zoomsymbol" title="En liten symbol i bildens hörn visar besökaren att bilden går att zooma" data-testid={`slide-zoom-hint-${index}`}
          checked={!!slide.zoom && !!slide.zoom_hint} disabled={!slide.zoom} onCheckedChange={(v) => onChange({ zoom_hint: v === true })} />
        <input value={slide.caption || ""} maxLength={140} placeholder="Bildtext (valfri) – visas nedtill på skärmen" data-testid={`slide-caption-${index}`}
          onChange={(e) => onChange({ caption: e.target.value })}
          className="h-10 min-w-[220px] flex-1 rounded-md border border-[#2A364F] bg-[#151D2A] px-3 text-sm text-slate-100 outline-none placeholder:text-slate-600 focus:border-orange-500" />
      </div>
    </div>
  );
}

const Tick = ({ label, title, ...p }) => (
  <label title={title} className={`flex h-10 items-center gap-2 text-xs text-slate-300 ${p.disabled ? "opacity-40" : "cursor-pointer"}`}>
    <Checkbox {...p} className="h-5 w-5 border-[#2A364F] bg-[#151D2A] data-[state=checked]:border-orange-500 data-[state=checked]:bg-orange-500 data-[state=checked]:text-white" />
    {label}
  </label>
);

const MiniBtn = ({ children, testid, ...p }) => (
  <button type="button" data-testid={testid} {...p} className="grid h-10 w-9 place-items-center rounded-md text-slate-400 transition-colors hover:text-orange-400 disabled:opacity-25">{children}</button>
);

function SlideshowFields({ d, set, media, byId }) {
  const [picking, setPicking] = useState(false);
  const [bulkDur, setBulkDur] = useState(6);
  const audios = media.filter((m) => m.kind === "audio");
  const setSlide = (i, patch) => set({ slides: d.slides.map((s, j) => (j === i ? { ...s, ...patch } : s)) });
  const move = (i, dir) => { const s = [...d.slides]; [s[i], s[i + dir]] = [s[i + dir], s[i]]; set({ slides: s }); };
  return (
    <>
      <div className="grid gap-5 sm:grid-cols-2">
        <div>
          <label className="label-mono mb-2 block">Ljudfil</label>
          <Select value={d.audio_id || "none"} onValueChange={(v) => set({ audio_id: v === "none" ? null : v, ...autoLevel(byId[v]) })}>
            <SelectTrigger className="h-11 bg-[#0B0F17]" data-testid="playlist-audio-select"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="none">Inget ljud</SelectItem>
              {audios.map((a) => <SelectItem key={a.id} value={a.id}>{a.name}</SelectItem>)}
            </SelectContent>
          </Select>
        </div>
        <div>
          <label className="label-mono mb-2 block">Vad styr längden?</label>
          <Segmented testid="playlist-length-mode" value={d.audio_id ? d.length_mode : "images"} onChange={(v) => set({ length_mode: v })}
            options={[{ value: "audio", label: "Ljudet", disabled: !d.audio_id }, { value: "images", label: "Bilderna" }]} />
          <p className="mt-2 text-xs text-slate-500">
            {d.audio_id && d.length_mode === "audio" ? "Bilderna loopas tills ljudet är slut." : "Uppspelningen slutar efter sista bilden."}
          </p>
        </div>
      </div>
      <div>
        <div className="mb-3 flex items-center justify-between">
          <label className="label-mono">Övergång (crossfade)</label>
          <span className="font-mono text-xs text-orange-400" data-testid="transition-value">{(d.transition_ms / 1000).toFixed(1)} s</span>
        </div>
        <Slider value={[d.transition_ms]} min={0} max={3000} step={100} onValueChange={([v]) => set({ transition_ms: v })} data-testid="transition-slider" />
      </div>
      <div>
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <label className="label-mono mr-auto">Bilder ({d.slides.length})</label>
          {d.slides.length > 1 && (
            <div className="flex items-center gap-1.5 text-xs text-slate-400">
              Alla:
              <input type="number" min="0.5" step="0.5" value={bulkDur} onChange={(e) => setBulkDur(e.target.value)} data-testid="bulk-duration-input"
                className="h-9 w-16 rounded-md border border-[#2A364F] bg-[#0B0F17] px-2 text-slate-100 outline-none focus:border-orange-500" />
              <button type="button" data-testid="bulk-duration-apply" onClick={() => set({ slides: d.slides.map((s) => ({ ...s, duration: Math.max(0.5, Number(bulkDur) || 0.5) })) })}
                className="h-9 rounded-full border border-[#2A364F] px-3 transition-colors hover:border-orange-500 hover:text-orange-400">sek</button>
            </div>
          )}
          <button type="button" onClick={() => setPicking(true)} data-testid="add-slides-button"
            className="flex h-9 items-center gap-1.5 rounded-full border border-orange-500/60 px-4 text-xs font-semibold text-orange-400 transition-colors hover:bg-orange-500 hover:text-white">
            <Plus className="h-3.5 w-3.5" /> Lägg till bilder
          </button>
        </div>
        <div className="space-y-2">
          {d.slides.map((s, i) => (
            <SlideRow key={`${s.media_id}-${i}`} slide={s} index={i} total={d.slides.length} media={byId[s.media_id]}
              onChange={(p) => setSlide(i, p)} onMove={(dir) => move(i, dir)} onRemove={() => set({ slides: d.slides.filter((_, j) => j !== i) })} />
          ))}
          {!d.slides.length && <p className="rounded-md border border-dashed border-[#2A364F] p-6 text-center text-sm text-slate-500">Inga bilder tillagda ännu.</p>}
        </div>
      </div>
      <MediaPicker open={picking} onClose={() => setPicking(false)} media={media} kind="image" multiple title="Välj bilder"
        onPick={(ids) => set({ slides: [...d.slides, ...ids.map((id) => ({ media_id: id, duration: 6, effect: "random", caption: "", zoom: false, zoom_hint: false }))] })} />
    </>
  );
}

export default function PlaylistEditor({ initial, media, volume, onClose, onSaved }) {
  const [d, setD] = useState({ ...EMPTY, ...initial });
  const [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState(false);
  const set = (patch) => setD((x) => ({ ...x, ...patch }));
  const byId = Object.fromEntries(media.map((m) => [m.id, m]));
  const videos = media.filter((m) => m.kind === "video");

  const save = async () => {
    if (!d.name.trim()) return toast.error("Ge uppspelningen ett namn");
    if (d.kind === "video" && !d.video_id) return toast.error("Välj en videofil");
    setBusy(true);
    const slides = d.slides.map((s) => ({ ...s, duration: Math.max(0.5, Number(s.duration) || 0.5) }));
    const body = { name: d.name.trim(), kind: d.kind, audio_id: d.audio_id, video_id: d.video_id,
      length_mode: d.audio_id ? d.length_mode : "images", transition_ms: d.transition_ms, volume: d.volume ?? 100, slides };
    try {
      if (initial.id) await api.put(`/admin/playlists/${initial.id}`, body);
      else await api.post("/admin/playlists", body);
      toast.success("Uppspelningen sparades");
      onSaved();
    } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[92vh] max-w-3xl overflow-y-auto border-[#2A364F] bg-[#151D2A] p-5 sm:p-8" data-testid="playlist-editor">
        <DialogHeader><DialogTitle className="text-xl text-slate-100">{initial.id ? "Redigera uppspelning" : "Ny uppspelning"}</DialogTitle></DialogHeader>
        <div className="space-y-7 pt-2">
          <div>
            <label className="label-mono mb-2 block">Namn</label>
            <input className={field} value={d.name} onChange={(e) => set({ name: e.target.value })} placeholder="T.ex. Sommaren 1987" data-testid="playlist-name-input" />
          </div>
          <Segmented testid="playlist-kind" value={d.kind} onChange={(v) => set({ kind: v, ...autoLevel(v === "video" ? byId[d.video_id] : byId[d.audio_id]) })}
            options={[{ value: "slideshow", label: "Bildspel + ljud", icon: <Images className="h-3.5 w-3.5" /> }, { value: "video", label: "Videofil", icon: <Film className="h-3.5 w-3.5" /> }]} />
          {d.kind === "video" ? (
            <div>
              <label className="label-mono mb-2 block">Video</label>
              <Select value={d.video_id || ""} onValueChange={(v) => set({ video_id: v, ...autoLevel(byId[v]) })}>
                <SelectTrigger className="h-11 bg-[#0B0F17]" data-testid="playlist-video-select"><SelectValue placeholder="Välj videofil…" /></SelectTrigger>
                <SelectContent>{videos.map((v) => <SelectItem key={v.id} value={v.id}>{v.name}{v.convert_status === "pending" ? " (konverteras)" : ""}</SelectItem>)}</SelectContent>
              </Select>
              {!videos.length && <p className="mt-2 text-xs text-slate-500">Ladda upp en video under fliken Media först.</p>}
            </div>
          ) : <SlideshowFields d={d} set={set} media={media} byId={byId} />}
          <LevelField d={d} set={set} source={d.kind === "video" ? byId[d.video_id] : byId[d.audio_id]} />
          <div className="flex flex-wrap justify-end gap-2 border-t border-[#1E293D] pt-5">
            <button onClick={() => setPreview(resolveDraft(d, media))} data-testid="playlist-preview-button"
              className="mr-auto flex h-11 items-center gap-2 rounded-full border border-[#2A364F] px-5 text-sm text-slate-200 transition-colors hover:border-orange-500 hover:text-orange-400">
              <Eye className="h-4 w-4" /> Förhandsvisa
            </button>
            <button onClick={onClose} data-testid="playlist-cancel-button" className="h-11 rounded-full px-5 text-sm text-slate-400 transition-colors hover:text-slate-100">Avbryt</button>
            <button onClick={save} disabled={busy} data-testid="playlist-save-button"
              className="h-11 rounded-full bg-orange-500 px-6 text-sm font-semibold text-white transition-colors hover:bg-orange-600 disabled:opacity-50">
              {busy ? "Sparar…" : "Spara"}
            </button>
          </div>
        </div>
        {preview && <PreviewDialog playlist={preview} volume={volume} onClose={() => setPreview(null)} />}
      </DialogContent>
    </Dialog>
  );
}
