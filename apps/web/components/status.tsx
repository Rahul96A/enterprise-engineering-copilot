export function StatusBadge({ value }: { value?: string | null }) {
  const v = (value || "").toLowerCase();
  const tone =
    ["processed", "released", "approved", "active", "completed", "pass", "ok", "open"].some((x) => v.includes(x))
      ? "text-emerald-300 bg-emerald-400/10 border-emerald-400/20"
      : ["failed", "rejected", "critical", "quarantined"].some((x) => v.includes(x))
        ? "text-rose-300 bg-rose-400/10 border-rose-400/20"
        : ["pending", "queued", "conditional", "review"].some((x) => v.includes(x))
          ? "text-amber-300 bg-amber-400/10 border-amber-400/20"
          : "text-slate-300 bg-white/5 border-white/10";
  return (
    <span className={`inline-flex items-center rounded border px-1.5 py-0.5 text-[11px] font-medium uppercase tracking-wide ${tone}`}>
      {value || "—"}
    </span>
  );
}
