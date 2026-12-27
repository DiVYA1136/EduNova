export default function ProgressBar({ value, label }) {
  const v = Math.max(0, Math.min(100, Number(value) || 0));
  return (
    <div>
      {label && (
        <div className="mb-1.5 flex justify-between text-xs">
          <span className="font-medium text-ink-500">{label}</span>
          <span className="font-bold text-ink-900">{v}%</span>
        </div>
      )}
      <div
        className="h-2 overflow-hidden rounded-full bg-[#EFE7DA]"
        role="progressbar"
        aria-valuenow={v}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label={label || "Progress"}
      >
        <div className="h-full rounded-full bg-brand-900 transition-all" style={{ width: `${v}%` }} />
      </div>
    </div>
  );
}
