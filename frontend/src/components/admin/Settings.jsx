import { useEffect, useState } from "react";
import { Wifi, KeyRound, Power, PowerOff, RotateCcw, HardDrive } from "lucide-react";
import { toast } from "sonner";
import { api, errMsg, formatSize } from "@/lib/api";
import Confirm from "@/components/admin/Confirm";
import BackupCard from "@/components/admin/BackupCard";

const field = "h-11 w-full rounded-md border border-[#2A364F] bg-[#0B0F17] px-3 text-sm text-slate-100 outline-none transition-colors focus:border-orange-500";
const primary = "h-11 rounded-full bg-orange-500 px-5 text-sm font-semibold text-white transition-colors hover:bg-orange-600 disabled:opacity-40";

function Card({ icon: Icon, title, children, delay = 0 }) {
  return (
    <section className="rise rounded-lg border border-[#2A364F] bg-[#151D2A] p-6" style={{ animationDelay: `${delay}ms` }}>
      <div className="mb-5 flex items-center gap-2 text-slate-100"><Icon className="h-4 w-4 text-orange-400" /><h2 className="font-semibold">{title}</h2></div>
      {children}
    </section>
  );
}

function WifiCard({ s }) {
  const [ssid, setSsid] = useState(s.wifi_ssid);
  const [pw, setPw] = useState(s.wifi_password);
  const save = async () => {
    try {
      const { data } = await api.put("/admin/wifi", { ssid, password: pw });
      toast.success(data.applied ? "Sparat – wifi startar om, anslut igen med nya uppgifter" : "Sparat (tillämpas när appen körs på Pi:n)");
    } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Card icon={Wifi} title="Wifi-accesspunkt">
      <div className="space-y-4">
        <div><label className="label-mono mb-2 block">Nätverksnamn (SSID)</label><input className={field} value={ssid} maxLength={32} onChange={(e) => setSsid(e.target.value)} data-testid="wifi-ssid-input" /></div>
        <div><label className="label-mono mb-2 block">Lösenord (minst 8 tecken)</label><input className={field} value={pw} maxLength={63} onChange={(e) => setPw(e.target.value)} data-testid="wifi-password-input" /></div>
        <button className={primary} disabled={!ssid || pw.length < 8} onClick={save} data-testid="wifi-save-button">Spara wifi</button>
      </div>
    </Card>
  );
}

function PasswordCard() {
  const [cur, setCur] = useState("");
  const [nw, setNw] = useState("");
  const save = async () => {
    try { await api.put("/admin/password", { current_password: cur, new_password: nw }); toast.success("Lösenordet ändrades"); setCur(""); setNw(""); }
    catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Card icon={KeyRound} title="Admin-lösenord" delay={60}>
      <div className="space-y-4">
        <div><label className="label-mono mb-2 block">Nuvarande lösenord</label><input type="password" className={field} value={cur} onChange={(e) => setCur(e.target.value)} data-testid="current-password-input" /></div>
        <div><label className="label-mono mb-2 block">Nytt lösenord (minst 6 tecken)</label><input type="password" className={field} value={nw} onChange={(e) => setNw(e.target.value)} data-testid="new-password-input" /></div>
        <button className={primary} disabled={!cur || nw.length < 6} onClick={save} data-testid="password-save-button">Byt lösenord</button>
      </div>
    </Card>
  );
}

function SystemCard({ s }) {
  const run = async (action, msg) => {
    try { await api.post(`/admin/system/${action}`); toast.success(msg); } catch (e) { toast.error(errMsg(e)); }
  };
  const btn = "flex h-11 items-center gap-2 rounded-full border border-[#2A364F] px-5 text-sm text-slate-200 transition-colors hover:border-orange-500 hover:text-orange-400 disabled:opacity-40";
  return (
    <Card icon={HardDrive} title="System" delay={120}>
      <div className="mb-5 text-sm text-slate-400" data-testid="disk-info">Ledigt utrymme: <span className="font-mono text-slate-200">{formatSize(s.disk_free)}</span> av {formatSize(s.disk_total)}</div>
      {!s.on_pi && <p className="mb-4 text-xs text-amber-400/90" data-testid="not-on-pi-hint">Körs inte på en Raspberry Pi – systemknapparna är avstängda.</p>}
      <div className="flex flex-wrap gap-2">
        <button className={btn} disabled={!s.on_pi} onClick={() => run("restart-player", "Spelaren startas om")} data-testid="restart-player-button"><RotateCcw className="h-4 w-4" /> Starta om spelaren</button>
        <Confirm title="Starta om Raspberry Pi?" text="Wifi försvinner en stund medan Pi:n startar om." confirmLabel="Starta om" onConfirm={() => run("reboot", "Pi:n startar om")}>
          <button className={btn} disabled={!s.on_pi} data-testid="reboot-button"><Power className="h-4 w-4" /> Starta om Pi</button>
        </Confirm>
        <Confirm title="Stäng av Raspberry Pi?" text="Skärm, wifi och RFID-läsare stängs av. För att starta igen: dra ur strömkabeln och sätt i den igen. Vänta tills den gröna lampan slutat blinka innan du drar ur strömmen."
          confirmLabel="Stäng av" onConfirm={() => run("shutdown", "Pi:n stängs av – vänta ca 20 sekunder innan du drar ur strömmen")}>
          <button disabled={!s.on_pi} data-testid="shutdown-button"
            className="flex h-11 items-center gap-2 rounded-full border border-red-500/50 px-5 text-sm text-red-300 transition-colors hover:bg-red-500 hover:text-white disabled:opacity-40">
            <PowerOff className="h-4 w-4" /> Stäng av Pi
          </button>
        </Confirm>
      </div>
    </Card>
  );
}

export default function Settings({ reload, reloadStatus }) {
  const [s, setS] = useState(null);
  useEffect(() => { api.get("/admin/settings").then((r) => setS(r.data)).catch(() => {}); }, []);
  return (
    <div>
      <h1 className="mb-8 text-2xl font-bold tracking-tight text-slate-100 sm:text-3xl">Inställningar</h1>
      {s && (
        <div className="grid gap-6 lg:grid-cols-2">
          <WifiCard s={s} />
          <PasswordCard />
          <SystemCard s={s} />
          <BackupCard onRestored={() => { reload(); reloadStatus(); }} />
        </div>
      )}
    </div>
  );
}
