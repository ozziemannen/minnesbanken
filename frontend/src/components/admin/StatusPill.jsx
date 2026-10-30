export default function StatusPill({ status }) {
  const online = status?.rfid_online;
  const learning = status?.learning;
  const color = learning ? "#F59E0B" : online ? "#10B981" : "#64748B";
  const text = learning ? "Väntar på tagg" : online ? "Läsare ansluten" : "Läsare ej ansluten";
  return (
    <div data-testid="rfid-status-pill"
      className="flex h-10 items-center gap-2 rounded-full border border-[#2A364F] bg-[#151D2A]/70 px-3.5 text-xs text-slate-300">
      <span className="relative flex h-2 w-2">
        {(online || learning) && <span className="ping-soft absolute inset-0 rounded-full" style={{ background: color }} />}
        <span className="relative h-2 w-2 rounded-full" style={{ background: color }} />
      </span>
      <span className="hidden sm:inline">{text}</span>
    </div>
  );
}
