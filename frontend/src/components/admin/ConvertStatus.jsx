import { formatSize } from "@/lib/api";

const TEXT = { ok: "Rätt format – behöver inte konverteras", unavailable: "Konvertering ej tillgänglig" };

export default function ConvertStatus({ m, onConvert }) {
  const st = m.convert_status;
  if (!st) return null;
  const id = `media-convert-status-${m.id}`;
  if (st === "pending") {
    const c = m.converting;
    const pct = c?.pct != null ? ` ${c.pct} %` : "";
    return (
      <div className="text-xs text-slate-400" data-testid={id} data-state={!c ? "waiting" : c.paused ? "paused" : "running"}>
        <span className={c && !c.paused ? "animate-pulse" : ""}>
          {!c ? "Väntar på konvertering" : c.paused ? `Konverteringen pausad medan skärmen spelar${pct}` : `Konverteras för skärmen…${pct}`}
        </span>
        {c && (
          <div className="mt-1 h-1 overflow-hidden rounded-full bg-[#0B0F17]">
            <div className="h-full bg-orange-500 transition-[width] duration-700" style={{ width: `${c.pct ?? 0}%` }} data-testid={`media-convert-bar-${m.id}`} />
          </div>
        )}
      </div>
    );
  }
  const retry = st === "done" ? "Konvertera om" : st === "failed" ? "Försök igen" : null;
  return (
    <div className={`text-xs ${st === "failed" ? "text-red-400" : "text-slate-400"}`} data-testid={id} data-state={st}>
      {st === "done" && `Konverterad · original ${m.original_width}×${m.original_height} (${formatSize(m.original_size)}) sparat`}
      {st === "failed" && `Konverteringen misslyckades: ${m.convert_error || "okänt fel"}`}
      {TEXT[st]}
      {retry && <button onClick={onConvert} data-testid={`media-convert-${m.id}`} className="ml-2 text-orange-400 hover:underline">{retry}</button>}
    </div>
  );
}
