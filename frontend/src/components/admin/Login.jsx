import { useState } from "react";
import { Lock, Tv } from "lucide-react";
import { api, errMsg, setToken } from "@/lib/api";

export default function Login({ onDone }) {
  const [pw, setPw] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setErr("");
    try {
      const { data } = await api.post("/auth/login", { password: pw });
      setToken(data.token);
      onDone();
    } catch (e2) {
      setErr(errMsg(e2, "Kunde inte logga in"));
    } finally { setBusy(false); }
  };
  return (
    <div className="grain relative flex min-h-screen items-end px-5 pb-16 sm:items-center sm:px-16">
      <form onSubmit={submit} className="rise relative z-10 w-full max-w-sm" data-testid="login-form">
        <div className="mb-10 grid h-12 w-12 place-items-center rounded-sm bg-orange-500 text-black"><Tv className="h-6 w-6" /></div>
        <div className="label-mono mb-3">Mediaspelare · Admin</div>
        <h1 className="mb-3 text-3xl font-bold tracking-tight text-slate-100">Logga in</h1>
        <p className="mb-10 text-sm leading-relaxed text-slate-400">Ange admin-lösenordet för att hantera uppspelningar, media och RFID-taggar.</p>
        <label className="label-mono mb-2 block" htmlFor="pw">Lösenord</label>
        <div className="relative mb-4">
          <Lock className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
          <input id="pw" type="password" autoFocus value={pw} onChange={(e) => setPw(e.target.value)} data-testid="login-password-input"
            className="h-12 w-full rounded-md border border-[#2A364F] bg-[#151D2A] pl-10 pr-3 text-slate-100 outline-none transition-colors focus:border-orange-500" />
        </div>
        {err && <div className="mb-4 text-sm text-red-400" data-testid="login-error">{err}</div>}
        <button type="submit" disabled={busy || !pw} data-testid="login-submit-button"
          className="h-12 w-full rounded-full bg-orange-500 font-semibold text-black transition-colors hover:bg-orange-600 disabled:opacity-50">
          {busy ? "Loggar in…" : "Logga in"}
        </button>
      </form>
    </div>
  );
}
