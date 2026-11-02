import { useState } from "react";
import { Plus, Pencil, Trash2, Play, Film, Images, Music, Eye, AudioLines } from "lucide-react";
import { toast } from "sonner";
import { api, errMsg, mediaSrc } from "@/lib/api";
import PlaylistEditor from "@/components/admin/PlaylistEditor";
import Confirm from "@/components/admin/Confirm";
import PreviewDialog, { resolveDraft } from "@/components/admin/PreviewDialog";

export default function Playlists({ playlists, media, tags, reload, reloadStatus, status }) {
  const [editing, setEditing] = useState(null);
  const [preview, setPreview] = useState(null);
  const byId = Object.fromEntries(media.map((m) => [m.id, m]));

  const remove = async (p) => {
    try { await api.delete(`/admin/playlists/${p.id}`); toast.success("Uppspelningen raderades"); reload(); }
    catch (e) { toast.error(errMsg(e)); }
  };
  const autoLevelAll = async () => {
    try { const { data } = await api.post("/admin/playlists/auto-level"); toast.success(data.changed ? `${data.changed} ${data.changed === 1 ? "uppspelning" : "uppspelningar"} justerades` : "Alla nivåer stämmer redan"); reload(); }
    catch (e) { toast.error(errMsg(e)); }
  };
  const play = async (p) => {
    try { await api.post(`/admin/playlists/${p.id}/play`); toast.success(`Spelar "${p.name}"`); reloadStatus(); }
    catch (e) { toast.error(errMsg(e)); }
  };

  return (
    <div>
      <div className="mb-8 flex flex-wrap items-end gap-4">
        <div className="flex-1">
          <h1 className="text-2xl font-bold tracking-tight text-slate-100 sm:text-3xl">Uppspelningar</h1>
          <p className="mt-2 text-sm text-slate-400">Bildspel med ljud och Ken Burns-effekter, eller en videofil.</p>
        </div>
        {playlists.length > 0 && (
          <Confirm title="Utjämna ljudnivån för alla?" text="Varje uppspelning får den föreslagna nivån utifrån sin uppmätta ljudfil eller video." confirmLabel="Utjämna" onConfirm={autoLevelAll}>
            <button data-testid="auto-level-all-button"
              className="flex h-11 items-center gap-2 rounded-full border border-[#2A364F] px-4 text-sm text-slate-200 transition-colors hover:border-orange-500 hover:text-orange-400">
              <AudioLines className="h-4 w-4" /> Utjämna ljudnivåer
            </button>
          </Confirm>
        )}
        <button onClick={() => setEditing({})} data-testid="new-playlist-button"
          className="flex h-11 items-center gap-2 rounded-full bg-orange-500 px-5 text-sm font-semibold text-white transition-colors hover:bg-orange-600">
          <Plus className="h-4 w-4" /> Ny uppspelning
        </button>
      </div>
      {playlists.length === 0 && <p className="text-sm text-slate-500" data-testid="playlists-empty">Inga uppspelningar ännu.</p>}
      <div className="grid gap-4 md:grid-cols-2">
        {playlists.map((p, i) => {
          const linked = tags.filter((t) => t.playlist_id === p.id);
          const cover = p.kind === "video" ? null : byId[p.slides[0]?.media_id];
          return (
            <article key={p.id} data-testid={`playlist-card-${p.id}`} style={{ animationDelay: `${i * 50}ms` }}
              className="rise group flex overflow-hidden rounded-lg border border-[#2A364F] bg-[#151D2A] transition-colors hover:border-orange-500/50">
              <div className="relative w-28 shrink-0 bg-black sm:w-36">
                {cover ? <img src={mediaSrc(cover.url)} alt="" className="h-full w-full object-cover opacity-80" />
                  : <div className="grid h-full place-items-center text-slate-600">{p.kind === "video" ? <Film className="h-7 w-7" /> : <Images className="h-7 w-7" />}</div>}
              </div>
              <div className="flex min-w-0 flex-1 flex-col p-4">
                <div className="label-mono mb-1">{p.kind === "video" ? "Video" : "Bildspel"}</div>
                <h3 className="truncate font-semibold text-slate-100" data-testid={`playlist-name-${p.id}`}>{p.name}</h3>
                <div className="mt-1 space-y-0.5 text-xs text-slate-400">
                  {p.kind === "video" ? <div className="truncate">{byId[p.video_id]?.name || "Ingen video vald"}</div> : (
                    <>
                      <div>{p.slides.length} bilder · {p.length_mode === "audio" && p.audio_id ? "ljudet styr längden" : "bilderna styr längden"}</div>
                      <div className="flex items-center gap-1 truncate"><Music className="h-3 w-3" />{byId[p.audio_id]?.name || "Inget ljud"}</div>
                    </>
                  )}
                  <div className="text-sky-400/80">{linked.length ? `${linked.length} tagg${linked.length > 1 ? "ar" : ""} kopplade` : "Ingen tagg kopplad"}{(p.volume ?? 100) !== 100 && <span className="text-slate-400" data-testid={`playlist-level-${p.id}`}> · ljudnivå {p.volume}%</span>}</div>
                </div>
                <div className="mt-auto flex gap-1 pt-3">
                  <IconBtn onClick={() => setPreview(resolveDraft(p, media))} testid={`playlist-preview-${p.id}`} title="Förhandsvisa i mobilen"><Eye className="h-4 w-4" /></IconBtn>
                  <IconBtn onClick={() => play(p)} testid={`playlist-play-${p.id}`} title="Spela på skärmen"><Play className="h-4 w-4" /></IconBtn>
                  <IconBtn onClick={() => setEditing(p)} testid={`playlist-edit-${p.id}`} title="Redigera"><Pencil className="h-4 w-4" /></IconBtn>
                  <Confirm title={`Radera "${p.name}"?`} text="Kopplade taggar blir okopplade." onConfirm={() => remove(p)}>
                    <IconBtn testid={`playlist-delete-${p.id}`} title="Radera" danger><Trash2 className="h-4 w-4" /></IconBtn>
                  </Confirm>
                </div>
              </div>
            </article>
          );
        })}
      </div>
      {preview && <PreviewDialog playlist={preview} volume={status?.volume} onClose={() => setPreview(null)} />}
      {editing && <PlaylistEditor initial={editing} media={media} volume={status?.volume} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); reload(); }} />}
    </div>
  );
}

export function IconBtn({ children, onClick, testid, title, danger, ...rest }) {
  return (
    <button type="button" onClick={onClick} data-testid={testid} title={title} {...rest}
      className={`grid h-10 w-10 place-items-center rounded-full text-slate-400 transition-colors ${danger ? "hover:bg-red-500/15 hover:text-red-400" : "hover:bg-[#1E293B] hover:text-orange-400"}`}>
      {children}
    </button>
  );
}
