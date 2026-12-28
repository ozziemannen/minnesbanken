import { useCallback, useEffect, useState } from "react";
import { Activity, ListMusic, FolderOpen, Radio, Monitor, Settings as Cog, LogOut, Tv } from "lucide-react";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api, getToken, setToken } from "@/lib/api";
import Login from "@/components/admin/Login";
import Overview from "@/components/admin/Overview";
import Playlists from "@/components/admin/Playlists";
import MediaLibrary from "@/components/admin/MediaLibrary";
import Tags from "@/components/admin/Tags";
import IdleSettings from "@/components/admin/IdleSettings";
import Settings from "@/components/admin/Settings";
import StatusPill from "@/components/admin/StatusPill";

const TABS = [
  { id: "status", label: "Översikt", icon: Activity },
  { id: "playlists", label: "Uppspelningar", icon: ListMusic },
  { id: "media", label: "Media", icon: FolderOpen },
  { id: "rfid", label: "RFID-taggar", icon: Radio },
  { id: "idle", label: "Viloläge", icon: Monitor },
  { id: "settings", label: "Inställningar", icon: Cog },
];

function useAdminData() {
  const [media, setMedia] = useState([]);
  const [playlists, setPlaylists] = useState([]);
  const [tags, setTags] = useState([]);
  const [status, setStatus] = useState(null);
  const reload = useCallback(async () => {
    const [m, p, t] = await Promise.all([api.get("/admin/media"), api.get("/admin/playlists"), api.get("/admin/tags")]);
    setMedia(m.data); setPlaylists(p.data); setTags(t.data);
  }, []);
  const reloadStatus = useCallback(async () => {
    try { setStatus((await api.get("/admin/status")).data); } catch {}
  }, []);
  const pending = media.some((m) => m.loudness_status === "pending" || m.convert_status === "pending");
  useEffect(() => {
    if (!pending) return;
    const t = setInterval(() => api.get("/admin/media").then((r) => setMedia(r.data)).catch(() => {}), 3000);
    return () => clearInterval(t);
  }, [pending]);
  useEffect(() => {
    api.post("/admin/time", { epoch_ms: Date.now() }).catch(() => {});
    reload().catch(() => {});
    reloadStatus();
    const t = setInterval(reloadStatus, 2000);
    return () => clearInterval(t);
  }, [reload, reloadStatus]);
  return { media, playlists, tags, status, reload, reloadStatus };
}

function Shell({ onLogout }) {
  const data = useAdminData();
  const [tab, setTab] = useState("status");
  return (
    <div className="grain relative min-h-screen">
      <header className="sticky top-0 z-30 border-b border-[#1E293D] bg-[#0B0F17]/80 backdrop-blur-xl">
        <div className="mx-auto flex max-w-6xl items-center gap-3 px-4 py-3 sm:px-8">
          <div className="flex items-center gap-2.5">
            <div className="grid h-8 w-8 place-items-center rounded-sm bg-orange-500 text-white"><Tv className="h-4 w-4" /></div>
            <div className="leading-tight">
              <div className="text-sm font-bold tracking-tight text-slate-100" data-testid="app-title">Mediaspelare</div>
              <div className="label-mono !text-[0.58rem]">Admin</div>
            </div>
          </div>
          <div className="ml-auto flex items-center gap-2">
            <StatusPill status={data.status} />
            <button data-testid="logout-button" onClick={onLogout} title="Logga ut"
              className="grid h-10 w-10 place-items-center rounded-full border border-[#2A364F] text-slate-400 transition-colors hover:border-orange-500 hover:text-orange-400">
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </div>
      </header>
      <Tabs value={tab} onValueChange={setTab} className="relative z-10 mx-auto max-w-6xl px-4 pb-24 pt-6 sm:px-8">
        <TabsList className="mb-8 flex h-auto w-full justify-start gap-1 overflow-x-auto rounded-none border-b border-[#1E293D] bg-transparent p-0">
          {TABS.map(({ id, label, icon: Icon }) => (
            <TabsTrigger key={id} value={id} data-testid={`tab-${id}`}
              className="shrink-0 gap-2 rounded-none border-b-2 border-transparent px-3 py-3 text-slate-400 transition-colors data-[state=active]:border-orange-500 data-[state=active]:bg-transparent data-[state=active]:text-slate-100 data-[state=active]:shadow-none">
              <Icon className="h-4 w-4" />{label}
            </TabsTrigger>
          ))}
        </TabsList>
        <TabsContent value="status"><Overview {...data} goTo={setTab} /></TabsContent>
        <TabsContent value="playlists"><Playlists {...data} /></TabsContent>
        <TabsContent value="media"><MediaLibrary {...data} /></TabsContent>
        <TabsContent value="rfid"><Tags {...data} /></TabsContent>
        <TabsContent value="idle"><IdleSettings {...data} /></TabsContent>
        <TabsContent value="settings"><Settings {...data} /></TabsContent>
      </Tabs>
    </div>
  );
}

export default function Admin() {
  const [authed, setAuthed] = useState(!!getToken());
  useEffect(() => {
    const h = () => setAuthed(false);
    window.addEventListener("ms-logout", h);
    return () => window.removeEventListener("ms-logout", h);
  }, []);
  if (!authed) return <Login onDone={() => setAuthed(true)} />;
  return <Shell onLogout={() => { setToken(null); setAuthed(false); }} />;
}
