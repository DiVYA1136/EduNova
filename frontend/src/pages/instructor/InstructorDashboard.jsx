import { Link } from "react-router-dom";
import { BookOpen, CheckCircle2, ClipboardList, ListChecks, Percent, TrendingUp, Users } from "lucide-react";
import Badge from "../../components/common/Badge";
import ErrorState from "../../components/common/ErrorState";
import Loader from "../../components/common/Loader";
import PageHeader from "../../components/common/PageHeader";
import StatCard from "../../components/dashboard/StatCard";
import { DistributionChart, PercentBarChart } from "../../components/dashboard/PerformanceChart";
import { useAuth } from "../../context/AuthContext";
import { useApi } from "../../hooks/useApi";
import { analyticsService } from "../../services/analyticsService";
import { fmtDateTime, fmtPct } from "../../utils/format";

export default function InstructorDashboard() {
  const { user } = useAuth();
  const { data, loading, error, reload } = useApi(() => analyticsService.instructor());
  if (loading) return <Loader />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  const o = data.overview;
  return (
    <>
      <PageHeader title={`Welcome, ${user.full_name}`} subtitle="Your courses at a glance."
        actions={<Link to="/instructor/assessments" className="btn-primary"><ClipboardList className="h-4 w-4" /> Build an assessment</Link>} />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="My courses" value={o.total_courses} icon={BookOpen} />
        <StatCard label="Students" value={o.total_students} icon={Users} tone="violet" />
        <StatCard label="Assessments" value={o.total_assessments} icon={ClipboardList} tone="amber" />
        <StatCard label="Question bank" value={o.question_count} icon={ListChecks} tone="red" />
        <StatCard label="Completed attempts" value={o.completed_attempts} icon={CheckCircle2} tone="green" />
        <StatCard label="Average score" value={fmtPct(o.average_score)} icon={TrendingUp} />
        <StatCard label="Pass rate" value={fmtPct(o.pass_rate)} icon={Percent} tone="violet" />
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <PercentBarChart title="Topic-wise performance" subtitle="Across your courses; crimson rose bars are below 50%" data={data.topic_performance} nameKey="topic" />
        <PercentBarChart title="Assessment averages" data={data.assessment_performance.filter((a) => a.attempts)} nameKey="title" valueKey="average_score" />
        <DistributionChart title="Score distribution" data={data.score_distribution} />
        <div className="card overflow-hidden">
          <div className="border-b border-cream-200 bg-cream-100/60 px-5 py-4"><h3 className="font-display text-base font-bold text-ink-900">Recent submissions</h3></div>
          {data.recent_results.length === 0 ? <p className="py-12 text-center text-sm text-ink-400">No submissions yet.</p> : (
            <ul className="divide-y divide-cream-200">
              {data.recent_results.map((r) => (
                <li key={r.attempt_id}>
                  <Link to={`/instructor/results/${r.attempt_id}`} className="flex items-center justify-between gap-3 px-5 py-3.5 text-sm transition hover:bg-cream-50/70">
                    <div className="min-w-0"><p className="truncate font-semibold text-ink-900">{r.student_name}</p><p className="truncate text-xs text-ink-500">{r.assessment_title} · {fmtDateTime(r.graded_at)}</p></div>
                    <div className="flex items-center gap-2"><span className="font-bold text-ink-900">{fmtPct(r.percentage)}</span><Badge>{r.passed ? "PASSED" : "FAILED"}</Badge></div>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </>
  );
}
