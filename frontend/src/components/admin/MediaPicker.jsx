import { useState } from "react";
import { Check } from "lucide-react";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { mediaSrc } from "@/lib/api";

export default function MediaPicker({ open, onClose, media, kind, multiple, onPick, title }) {
  const items = media.filter((m) => (Array.isArray(kind) ? kind.includes(m.kind) : m.kind === kind));
  const [sel, setSel] = useState([]);
  const toggle = (id) => {
    if (!multiple) { onPick([id]); onClose(); return; }
    setSel((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));
  };
  return (
    <Dialog open={open} onOpenChange={(o) => { if (!o) { setSel([]); onClose(); } }}>
      <DialogContent className="max-h-[85vh] max-w-3xl overflow-y-auto border-[#2A364F] bg-[#151D2A]" data-testid="media-picker">
        <DialogHeader><DialogTitle className="text-slate-100">{title}</DialogTitle></DialogHeader>
        {items.length === 0 && <p className="py-8 text-sm text-slate-400">Inga filer av den här typen – ladda upp under fliken Media.</p>}
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {items.map((m) => {
            const on = sel.includes(m.id);
            return (
              <button type="button" key={m.id} onClick={() => toggle(m.id)} data-testid={`picker-item-${m.id}`}
                className={`relative overflow-hidden rounded-md border text-left transition-colors ${on ? "border-orange-500" : "border-[#2A364F] hover:border-slate-500"}`}>
                {m.kind === "image" && <img src={mediaSrc(m.url)} alt="" className="aspect-video w-full object-cover" />}
                {m.kind === "video" && <video src={mediaSrc(m.url)} preload="metadata" muted className="aspect-video w-full bg-black object-cover" />}
                {m.kind === "audio" && <div className="grid aspect-video place-items-center bg-[#0B0F17] text-3xl text-slate-600">♪</div>}
                <div className="truncate px-2 py-1.5 text-xs text-slate-300">{m.name}</div>
                {on && <span className="absolute right-2 top-2 grid h-6 w-6 place-items-center rounded-full bg-orange-500 text-white"><Check className="h-4 w-4" /></span>}
              </button>
            );
          })}
        </div>
        {multiple && (
          <div className="sticky bottom-0 flex justify-end gap-2 bg-[#151D2A] pt-3">
            <button onClick={() => { onPick(sel); setSel([]); onClose(); }} disabled={!sel.length} data-testid="picker-confirm-button"
              className="h-11 rounded-full bg-orange-500 px-5 text-sm font-semibold text-white transition-colors hover:bg-orange-600 disabled:opacity-40">
              Lägg till {sel.length || ""}
            </button>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
