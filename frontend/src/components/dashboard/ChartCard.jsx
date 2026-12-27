export default function ChartCard({ title, subtitle, children, empty, emptyText = "No data yet." }) {
  return (
    <div className="card p-6">
      <div className="mb-4">
        <h3 className="font-display text-base font-bold text-ink-900">{title}</h3>
        {subtitle && <p className="mt-0.5 text-xs text-ink-500">{subtitle}</p>}
      </div>
      {empty ? <p className="py-12 text-center text-sm text-ink-400">{emptyText}</p> : <div className="h-64">{children}</div>}
    </div>
  );
}
