import { Link } from "react-router-dom";
import { ClipboardCheck, Clock, Play, RotateCcw } from "lucide-react";
import Badge from "../../components/common/Badge";
import EmptyState from "../../components/common/EmptyState";
import ErrorState from "../../components/common/ErrorState";
import Loader from "../../components/common/Loader";
import PageHeader from "../../components/common/PageHeader";
import { useApi } from "../../hooks/useApi";
import { assessmentService } from "../../services/assessmentService";
import { fmtDateTime, fmtPct } from "../../utils/format";
import { DIFFICULTY_LABELS } from "../../utils/questions";

export default function StudentAssessments() {
  const { data, loading, error, reload } = useApi(() => assessmentService.list());
  if (loading) return <Loader />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  return (
    <>
      <PageHeader title="Assessments" subtitle="Published assessments in your courses. The timer runs on the server once you start." />
      {data.length === 0 ? <EmptyState icon={ClipboardCheck} title="No assessments available" /> : (
        <div className="grid gap-5 md:grid-cols-2">
          {data.map((a) => {
            const canStart = a.state === "AVAILABLE";
            return (
              <div key={a.id} className="card flex flex-col p-6">
                <div className="flex items-start justify-between gap-2">
                  <div><p className="text-xs font-medium text-ink-500">{a.course_title}</p><h3 className="mt-0.5 font-display text-lg font-bold text-ink-900">{a.title}</h3></div>
                  <Badge>{a.state}</Badge>
                </div>
                <p className="mt-1.5 line-clamp-2 text-sm text-ink-500">{a.description}</p>
                <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-500">
                  <span className="flex items-center gap-1"><Clock className="h-3.5 w-3.5" /> {a.duration_minutes} min</span>
                  {a.difficulty && <span>{a.difficulty === "MIXED" ? "Mixed difficulty" : DIFFICULTY_LABELS[a.difficulty]}</span>}
                  <span>{a.total_questions} questions</span>
                  <span>Pass {fmtPct(a.passing_percentage)}</span>
                  <span>Attempts {a.attempts_used}/{a.max_attempts}</span>
                </div>
                {a.available_from && a.state === "UPCOMING" && <p className="mt-2 text-xs font-medium text-brand-700">Opens {fmtDateTime(a.available_from)}</p>}
                {a.available_until && <p className="mt-1 text-xs text-ink-500">Closes {fmtDateTime(a.available_until)}</p>}
                {a.last_result && <p className="mt-3 flex items-center gap-2 text-sm text-ink-700">Last score: <strong className="text-ink-900">{fmtPct(a.last_result.percentage)}</strong> <Badge>{a.last_result.passed ? "PASSED" : "FAILED"}</Badge></p>}
                <div className="mt-4 flex flex-wrap gap-2 border-t border-cream-200 pt-4">
                  {a.state === "IN_PROGRESS" && <Link className="btn-primary btn-sm" to={`/student/assessments/${a.id}/take`}><RotateCcw className="h-3.5 w-3.5" /> Resume</Link>}
                  {canStart && <Link className="btn-primary btn-sm" to={`/student/assessments/${a.id}/take`}><Play className="h-3.5 w-3.5" /> {a.attempts_used ? "Retake" : "Start"}</Link>}
                  {a.last_result && <Link className="btn-secondary btn-sm" to={`/student/results/${a.last_result.attempt_id}`}>View result</Link>}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </>
  );
}
