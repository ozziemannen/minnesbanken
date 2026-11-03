export default function StatusPill({ status }) {
  const learning = status?.learning;
  const state = learning ? "learning" : status?.rfid_online ? "online" : status?.rfid_service ? "nochip" : "offline";
  const { color, text } = {
    learning: { color: "#F59E0B", text: "Väntar på tagg" },
    online: { color: "#10B981", text: "Läsare ansluten" },
    nochip: { color: "#EF4444", text: status?.rfid_chip && status?.rfid_antenna === false ? "Antennfel" : "Läsaren svarar inte" },
    offline: { color: "#64748B", text: "Läsartjänsten körs inte" },
  }[state];
  return (
    <div data-testid="rfid-status-pill" data-state={state} title={state === "nochip" ? status?.rfid_error || text : text}
      className="flex h-10 items-center gap-2 rounded-full border border-[#2A364F] bg-[#151D2A]/70 px-3.5 text-xs text-slate-300">
      <span className="relative flex h-2 w-2">
        {(state === "online" || learning) && <span className="ping-soft absolute inset-0 rounded-full" style={{ background: color }} />}
        <span className="relative h-2 w-2 rounded-full" style={{ background: color }} />
      </span>
      <span className="hidden sm:inline">{text}</span>
    </div>
  );
}
