import { Link } from "react-router-dom";
import { Trophy } from "lucide-react";
import Badge from "../../components/common/Badge";
import EmptyState from "../../components/common/EmptyState";
import ErrorState from "../../components/common/ErrorState";
import Loader from "../../components/common/Loader";
import PageHeader from "../../components/common/PageHeader";
import { useApi } from "../../hooks/useApi";
import { assessmentService } from "../../services/assessmentService";
import { fmtDateTime, fmtPct } from "../../utils/format";

export default function MyResults() {
  const { data, loading, error, reload } = useApi(assessmentService.myResults);
  if (loading) return <Loader />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  return (
    <>
      <PageHeader title="My results" subtitle="Scores are calculated on the server when you submit." />
      {data.length === 0 ? <EmptyState icon={Trophy} title="No results yet" message="Complete an assessment to see your results." action={<Link to="/student/assessments" className="btn-primary">Browse assessments</Link>} /> : (
        <div className="card overflow-x-auto">
          <table className="min-w-full divide-y divide-cream-300">
            <thead className="table-head"><tr>{[["Assessment"], ["Course", "hidden md:table-cell"], ["Score"], ["Result", "hidden sm:table-cell"], ["Status", "hidden lg:table-cell"], ["Graded", "hidden lg:table-cell"], [""]].map(([h, cls]) => <th key={h} className={`table-th ${cls || ""}`}>{h}</th>)}</tr></thead>
            <tbody className="divide-y divide-cream-200">
              {data.map((r) => (
                <tr key={r.attempt_id} className="hover:bg-cream-50/70">
                  <td className="table-td"><p className="font-semibold text-ink-900">{r.assessment_title}</p>
                    <p className="text-xs text-ink-500 md:hidden">{r.course_title}</p>
                    <p className="mt-1 sm:hidden"><Badge tone={r.is_final === false ? "amber" : undefined}>{r.is_final === false ? "AWAITING REVIEW" : r.passed ? "PASSED" : "FAILED"}</Badge></p></td>
                  <td className="table-td hidden text-ink-500 md:table-cell">{r.course_title}</td>
                  <td className="table-td"><span className="font-bold text-ink-900">{fmtPct(r.percentage)}</span> <span className="text-xs text-ink-400">({r.score}/{r.max_score})</span></td>
                  <td className="table-td hidden sm:table-cell"><Badge tone={r.is_final === false ? "amber" : undefined}>{r.is_final === false ? "AWAITING REVIEW" : r.passed ? "PASSED" : "FAILED"}</Badge></td>
                  <td className="table-td hidden lg:table-cell"><Badge>{r.status}</Badge></td>
                  <td className="table-td hidden text-ink-500 lg:table-cell">{fmtDateTime(r.graded_at)}</td>
                  <td className="table-td text-right"><Link className="text-xs font-semibold text-brand-700 hover:text-brand-900 hover:underline" to={`/student/results/${r.attempt_id}`}>Details</Link></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
