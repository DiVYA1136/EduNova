export default function StatCard({ label, value, icon: Icon, hint, tone = "brand" }) {
  const tones = {
    brand: "bg-brand-50 text-brand-700",
    green: "bg-[#E8F4ED] text-[#1E6B43]",
    amber: "bg-[#FAF0E1] text-[#8C5319]",
    violet: "bg-[#F3EEFB] text-[#5B3A9E]",
    red: "bg-[#FCECEF] text-[#A62C44]",
    slate: "bg-cream-200 text-ink-700",
  };
  return (
    <div className="card flex items-center gap-4 p-5 transition hover:shadow-card-hover">
      {Icon && (
        <div className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-xl ${tones[tone] || tones.brand}`}>
          <Icon className="h-5 w-5" />
        </div>
      )}
      <div className="min-w-0">
        <p className="truncate text-[11px] font-semibold uppercase tracking-wider text-ink-500">{label}</p>
        <p className="mt-0.5 font-display text-2xl font-bold tracking-tight text-ink-900">{value}</p>
        {hint && <p className="mt-0.5 truncate text-xs text-ink-400">{hint}</p>}
      </div>
    </div>
  );
}
