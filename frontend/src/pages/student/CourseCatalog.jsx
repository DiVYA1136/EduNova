import { BookOpen, Search } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import Badge from "../../components/common/Badge";
import EmptyState from "../../components/common/EmptyState";
import ErrorState from "../../components/common/ErrorState";
import Loader from "../../components/common/Loader";
import PageHeader from "../../components/common/PageHeader";
import Pager from "../../components/common/Pager";
import { useToast } from "../../context/ToastContext";
import { useApi } from "../../hooks/useApi";
import { errorMessage } from "../../services/api";
import { catalogService, enrollmentService } from "../../services/enrollmentService";
import { fmtDateTime } from "../../utils/format";

const LIMIT = 12;

function RequestsList() {
  const toast = useToast();
  const { data, loading, error, reload } = useApi(() => enrollmentService.list({ limit: 50 }));
  if (loading) return <Loader />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!data.items.length) return <p className="text-sm text-ink-500">You have not requested any courses yet.</p>;
  const cancel = async (r) => {
    try { await enrollmentService.cancel(r.id); toast.success("Request cancelled"); reload({ silent: true }); }
    catch (e) { toast.error(errorMessage(e)); }
  };
  return (
    <div className="card overflow-x-auto">
      <table className="min-w-full divide-y divide-cream-300">
        <thead className="table-head"><tr>{[["Course"], ["Requested", "hidden md:table-cell"], ["Status"], ["Note", "hidden lg:table-cell"], [""]].map(([h, cls]) => <th key={h} className={`table-th ${cls || ""}`}>{h}</th>)}</tr></thead>
        <tbody className="divide-y divide-cream-200">
          {data.items.map((r) => (
            <tr key={r.id} className="hover:bg-cream-50/70">
              <td className="table-td"><span className="font-semibold text-ink-900">{r.course_code}</span> <span className="text-ink-500">{r.course_title}</span>
                <p className="text-xs text-ink-500 md:hidden">Requested {fmtDateTime(r.created_at)}</p>
                {r.decision_note && <p className="text-xs text-ink-700 lg:hidden">Note: {r.decision_note}</p>}</td>
              <td className="table-td hidden md:table-cell whitespace-nowrap">{fmtDateTime(r.created_at)}</td>
              <td className="table-td"><Badge tone={r.status === "PENDING" ? "amber" : undefined}>{r.status}</Badge></td>
              <td className="table-td hidden lg:table-cell text-ink-700">{r.decision_note || "—"}</td>
              <td className="table-td text-right">
                {r.status === "PENDING" && <button className="btn-ghost btn-sm text-[#B42336]" onClick={() => cancel(r)}>Cancel</button>}
                {r.status === "APPROVED" && <Link className="btn-ghost btn-sm text-brand-700" to={`/student/courses/${r.course_id}`}>Open</Link>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function CourseCatalog() {
  const toast = useToast();
  const [filters, setFilters] = useState({ q: "", category: "", difficulty: "" });
  const [query, setQuery] = useState(filters);
  const [offset, setOffset] = useState(0);
  const [tab, setTab] = useState("browse");
  const cats = useApi(() => catalogService.categories());
  const { data, loading, error, reload } = useApi(() => catalogService.list({ ...query, limit: LIMIT, offset }), [query, offset]);

  const submit = (e) => { e.preventDefault(); setOffset(0); setQuery(filters); };
  const request = async (c) => {
    try { await enrollmentService.request(c.id); toast.success(`Request sent for ${c.code}`); reload({ silent: true }); }
    catch (e) { toast.error(errorMessage(e)); }
  };

  return (
    <>
      <PageHeader title="Course catalog" subtitle="Browse published courses and request enrollment. An administrator approves each request." />
      <div className="mb-4 flex gap-2">
        {[["browse", "Browse courses"], ["requests", "My requests"]].map(([k, label]) => (
          <button key={k} className={tab === k ? "btn-primary btn-sm" : "btn-secondary btn-sm"} onClick={() => setTab(k)}>{label}</button>
        ))}
      </div>
      {tab === "requests" ? <RequestsList /> : (
        <>
          <form onSubmit={submit} className="card mb-5 grid gap-3 p-4 sm:grid-cols-4">
            <div className="relative sm:col-span-2">
              <Search className="pointer-events-none absolute left-3.5 top-2.5 h-4 w-4 text-ink-400" />
              <input className="input pl-10" placeholder="Search by course name or code" maxLength={100} value={filters.q}
                onChange={(e) => setFilters({ ...filters, q: e.target.value })} aria-label="Search courses" />
            </div>
            <select className="input" value={filters.category} onChange={(e) => setFilters({ ...filters, category: e.target.value })} aria-label="Category">
              <option value="">All categories</option>
              {(cats.data || []).map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
            <div className="flex gap-2">
              <select className="input" value={filters.difficulty} onChange={(e) => setFilters({ ...filters, difficulty: e.target.value })} aria-label="Difficulty">
                <option value="">Any level</option>
                {["EASY", "MEDIUM", "HARD"].map((d) => <option key={d} value={d}>{d[0] + d.slice(1).toLowerCase()}</option>)}
              </select>
              <button className="btn-primary shrink-0" type="submit">Search</button>
            </div>
          </form>
          {loading ? <Loader /> : error ? <ErrorState message={error} onRetry={reload} /> : data.items.length === 0 ? (
            <EmptyState icon={BookOpen} title="No courses match" message="Try a different search or clear the filters." />
          ) : (
            <>
              <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
                {data.items.map((c) => (
                  <div key={c.id} className="card flex flex-col p-6 transition hover:shadow-card-hover">
                    <div className="flex items-start justify-between gap-2">
                      <span className="text-[11px] font-bold uppercase tracking-wider text-brand-700">{c.category || "General"}</span>
                      <span className="rounded-lg bg-cream-200 px-2.5 py-0.5 text-xs font-semibold text-[#4A3E40]">{c.code}</span>
                    </div>
                    <h3 className="mt-2 font-display text-lg font-bold text-ink-900">{c.title}</h3>
                    <p className="mt-1.5 line-clamp-3 flex-1 text-sm text-ink-500">{c.description || "No description."}</p>
                    <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-ink-500">
                      {c.difficulty && <Badge>{c.difficulty}</Badge>}
                      {c.duration_weeks && <span>{c.duration_weeks} weeks</span>}
                      <span>{c.instructor ? c.instructor.full_name : "Instructor to be assigned"}</span>
                    </div>
                    <div className="mt-4 border-t border-cream-200 pt-3.5">
                      {c.enrollment_status === "APPROVED" ? <Link className="btn-secondary btn-sm w-full justify-center py-2" to={`/student/courses/${c.id}`}>Enrolled · open course</Link>
                        : c.enrollment_status === "PENDING" ? <span className="block rounded-xl bg-[#FDF4E3] py-2 text-center text-xs font-semibold text-[#8C5319]">Request pending approval</span>
                        : <button className="btn-primary btn-sm w-full justify-center py-2" onClick={() => request(c)}>
                            {c.enrollment_status === "REJECTED" || c.enrollment_status === "CANCELLED" ? "Request again" : "Request enrollment"}
                          </button>}
                    </div>
                  </div>
                ))}
              </div>
              <Pager offset={offset} limit={LIMIT} total={data.total} onChange={setOffset} />
            </>
          )}
        </>
      )}
    </>
  );
}
