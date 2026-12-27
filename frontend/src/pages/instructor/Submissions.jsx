import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Inbox } from "lucide-react";
import Badge from "../../components/common/Badge";
import EmptyState from "../../components/common/EmptyState";
import ErrorState from "../../components/common/ErrorState";
import Loader from "../../components/common/Loader";
import PageHeader from "../../components/common/PageHeader";
import { useApi } from "../../hooks/useApi";
import { assessmentService } from "../../services/assessmentService";
import { fmtDateTime, fmtPct } from "../../utils/format";

export default function Submissions() {
  const { id } = useParams();
  const { data, loading, error, reload } = useApi(() => Promise.all([assessmentService.get(id), assessmentService.submissions(id)]).then(([a, rows]) => ({ a, rows })), [id]);
  if (loading) return <Loader />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  const { a, rows } = data;
  return (
    <>
      <Link to={`/instructor/assessments?course=${a.course_id}`} className="mb-3 inline-flex items-center gap-1 text-sm font-medium text-ink-500 hover:text-brand-800"><ArrowLeft className="h-4 w-4" /> Assessments</Link>
      <PageHeader title={`Submissions · ${a.title}`} subtitle={`${a.course_title} · ${rows.length} attempt(s)`} />
      {rows.length === 0 ? <EmptyState icon={Inbox} title="No submissions yet" /> : (
        <div className="card overflow-x-auto">
          <table className="min-w-full divide-y divide-cream-300">
            <thead className="table-head"><tr>{[["Student"], ["Status", "hidden sm:table-cell"], ["Full-screen exits", "hidden lg:table-cell"], ["Started", "hidden lg:table-cell"], ["Submitted", "hidden md:table-cell"], ["Score"], ["Result", "hidden sm:table-cell"], [""]].map(([h, cls]) => <th key={h} className={`table-th ${cls || ""}`}>{h}</th>)}</tr></thead>
            <tbody className="divide-y divide-cream-200">
              {rows.map((r) => (
                <tr key={r.attempt_id} className="hover:bg-cream-50/70">
                  <td className="table-td"><p className="font-semibold text-ink-900">{r.student_name}</p><p className="break-all text-xs text-ink-500">{r.student_email}</p>
                    <p className="text-xs text-ink-500 md:hidden">Submitted {fmtDateTime(r.submitted_at)}</p>
                    {r.fullscreen_exits > 0 && <p className="text-xs text-ink-500 lg:hidden">Full-screen exits: {r.fullscreen_exits}</p>}
                    <div className="mt-1 flex flex-wrap gap-1 sm:hidden"><Badge>{r.status}</Badge>{r.passed != null && <Badge>{r.passed ? "PASSED" : "FAILED"}</Badge>}</div></td>
                  <td className="table-td hidden sm:table-cell"><Badge>{r.status}</Badge></td>
                  <td className="table-td hidden lg:table-cell">{r.fullscreen_exits}{r.auto_submitted_reason === "FULLSCREEN_EXITS" && <> <Badge tone="red">auto-submitted</Badge></>}</td>
                  <td className="table-td hidden lg:table-cell">{fmtDateTime(r.started_at)}</td>
                  <td className="table-td hidden md:table-cell">{fmtDateTime(r.submitted_at)}</td>
                  <td className="table-td font-semibold text-ink-900">{r.percentage != null ? `${fmtPct(r.percentage)} (${r.score}/${r.max_score})` : "—"}</td>
                  <td className="table-td hidden sm:table-cell">{r.passed == null ? "—" : <Badge>{r.passed ? "PASSED" : "FAILED"}</Badge>}</td>
                  <td className="table-td text-right">{r.percentage != null && <Link className="btn-ghost btn-sm text-brand-700" to={`/instructor/results/${r.attempt_id}`}>View</Link>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
