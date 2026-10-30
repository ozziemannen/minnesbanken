export default function TagStats({ stat }) {
  const days = stat?.days || [];
  const max = Math.max(1, ...days.map((d) => d.count));
  return (
    <div className="flex items-end gap-3" data-testid="tag-stats">
      <div className="flex h-8 items-end gap-[3px]" title="Senaste 14 dagarna">
        {(days.length ? days : Array.from({ length: 14 }, () => ({ count: 0 }))).map((d, i) => (
          <span key={d.date || i} title={d.date ? `${d.date}: ${d.count}` : undefined}
            className={`w-1.5 rounded-sm ${d.count ? "bg-orange-500" : "bg-[#2A364F]"}`}
            style={{ height: `${d.count ? 20 + (d.count / max) * 80 : 12}%` }} />
        ))}
      </div>
      <div className="text-xs leading-tight">
        <div className="text-slate-300">Idag <span className="font-mono font-semibold text-orange-400" data-testid="tag-stats-today">{stat?.today ?? 0}</span></div>
        <div className="text-slate-500">Totalt <span className="font-mono text-slate-300" data-testid="tag-stats-total">{stat?.total ?? 0}</span></div>
      </div>
    </div>
  );
}
