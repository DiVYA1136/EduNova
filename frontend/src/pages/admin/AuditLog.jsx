import { ScrollText } from "lucide-react";
import { useState } from "react";
import EmptyState from "../../components/common/EmptyState";
import ErrorState from "../../components/common/ErrorState";
import Loader from "../../components/common/Loader";
import PageHeader from "../../components/common/PageHeader";
import Pager from "../../components/common/Pager";
import { useApi } from "../../hooks/useApi";
import { auditService } from "../../services/enrollmentService";
import { fmtDateTime } from "../../utils/format";

const LIMIT = 25;
const ENTITY_TYPES = ["", "user", "course", "enrollment_request"];

export default function AuditLog() {
  const [filters, setFilters] = useState({ entity_type: "", date_from: "", date_to: "" });
  const [query, setQuery] = useState(filters);
  const [offset, setOffset] = useState(0);
  const { data, loading, error, reload } = useApi(() => auditService.list({ ...query, limit: LIMIT, offset }), [query, offset]);
  return (
    <>
      <PageHeader title="Audit log" subtitle="Administrative and academic actions: who did what, and when. Passwords and tokens are never recorded." />
      <form className="card mb-4 grid gap-3 p-4 sm:grid-cols-4" onSubmit={(e) => { e.preventDefault(); setOffset(0); setQuery(filters); }}>
        <select className="input" value={filters.entity_type} onChange={(e) => setFilters({ ...filters, entity_type: e.target.value })} aria-label="Record type">
          {ENTITY_TYPES.map((t) => <option key={t} value={t}>{t ? t.replace("_", " ") : "All record types"}</option>)}
        </select>
        <input className="input" type="date" value={filters.date_from} onChange={(e) => setFilters({ ...filters, date_from: e.target.value })} aria-label="From date" />
        <input className="input" type="date" value={filters.date_to} onChange={(e) => setFilters({ ...filters, date_to: e.target.value })} aria-label="To date" />
        <button className="btn-primary" type="submit">Filter</button>
      </form>
      {loading ? <Loader /> : error ? <ErrorState message={error} onRetry={reload} /> : data.items.length === 0 ? (
        <EmptyState icon={ScrollText} title="No audit entries" message="Nothing was recorded for this filter." />
      ) : (
        <>
          <div className="card overflow-x-auto">
            <table className="min-w-full divide-y divide-cream-300">
              <thead className="table-head"><tr>{[["When"], ["Who", "hidden sm:table-cell"], ["Action"], ["Record", "hidden lg:table-cell"], ["Details", "hidden md:table-cell"]].map(([h, cls]) => <th key={h} className={`table-th ${cls || ""}`}>{h}</th>)}</tr></thead>
              <tbody className="divide-y divide-cream-200">
                {data.items.map((a) => (
                  <tr key={a.id} className="hover:bg-cream-50/70">
                    <td className="table-td">
                      <p className="whitespace-nowrap">{fmtDateTime(a.created_at)}</p>
                      <p className="text-xs text-ink-500 sm:hidden">{a.actor_name || "System"}</p>
                    </td>
                    <td className="table-td hidden sm:table-cell">{a.actor_name || "System"}</td>
                    <td className="table-td break-all font-mono text-xs text-ink-900">
                      {a.action}
                      <p className="mt-1 font-sans text-ink-500 lg:hidden">{a.entity_type.replace("_", " ")} #{a.entity_id ?? "—"}</p>
                    </td>
                    <td className="table-td hidden lg:table-cell whitespace-nowrap">{a.entity_type.replace("_", " ")} #{a.entity_id ?? "—"}</td>
                    <td className="table-td hidden md:table-cell max-w-md break-words font-mono text-xs text-ink-500">
                      {Object.entries(a.details).map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(", ") : v}`).join(" · ") || "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pager offset={offset} limit={LIMIT} total={data.total} onChange={setOffset} />
        </>
      )}
    </>
  );
}
