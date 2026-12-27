import { BookOpen, CheckCircle2, ClipboardList, Inbox, Percent, ShieldCheck, TrendingUp, UserCog, Users } from "lucide-react";
import ErrorState from "../../components/common/ErrorState";
import Loader from "../../components/common/Loader";
import PageHeader from "../../components/common/PageHeader";
import Badge from "../../components/common/Badge";
import StatCard from "../../components/dashboard/StatCard";
import { DistributionChart, PercentBarChart } from "../../components/dashboard/PerformanceChart";
import { useApi } from "../../hooks/useApi";
import { analyticsService } from "../../services/analyticsService";
import { fmtDateTime, fmtPct } from "../../utils/format";

export default function AdminDashboard() {
  const { data, loading, error, reload } = useApi(analyticsService.admin);
  if (loading) return <Loader />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  const o = data.overview;
  const s = data.summary || {};
  const activities = data.recent_activities || [];
  return (
    <>
      <PageHeader title="Platform overview" subtitle="Live statistics calculated from the database." />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Students" value={o.total_students} icon={Users} />
        <StatCard label="Instructors" value={o.total_instructors} icon={UserCog} tone="violet" />
        <StatCard label="Courses" value={o.total_courses} icon={BookOpen} tone="green" />
        <StatCard label="Assessments" value={o.total_assessments} icon={ClipboardList} tone="amber" hint={`${o.published_assessments} published`} />
        <StatCard label="Completed attempts" value={o.completed_attempts} icon={CheckCircle2} tone="green" />
        <StatCard label="Average score" value={fmtPct(o.average_score)} icon={TrendingUp} />
        <StatCard label="Pass rate" value={fmtPct(o.pass_rate)} icon={Percent} tone="violet" />
        {s.total_admins !== undefined && <StatCard label="Administrators" value={s.total_admins} icon={ShieldCheck} hint={`${s.active_courses} active / ${s.inactive_courses} inactive courses`} />}
        {s.pending_enrollment_requests !== undefined && <StatCard label="Pending enrollment requests" value={s.pending_enrollment_requests} icon={Inbox} tone="amber" />}
        {s.inactive_users !== undefined && <StatCard label="Inactive accounts" value={s.inactive_users} icon={Users} tone="violet" hint={`${s.total_users} accounts in total`} />}
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <PercentBarChart title="Course-wise average score" data={data.course_performance.filter((c) => c.attempts)} nameKey="course_code" valueKey="average_score" />
        <PercentBarChart title="Topic-wise performance" subtitle="All graded answers; crimson rose bars are below 50%" data={data.topic_performance} nameKey="topic" />
        <DistributionChart title="Score distribution" data={data.score_distribution} />
        <div className="card overflow-hidden">
          <div className="border-b border-cream-200 bg-cream-100/60 px-5 py-4"><h3 className="font-display text-base font-bold text-ink-900">Recent results</h3></div>
          {data.recent_results.length === 0 ? (
            <p className="py-12 text-center text-sm text-ink-400">No graded attempts yet.</p>
          ) : (
            <ul className="divide-y divide-cream-200">
              {data.recent_results.map((r) => (
                <li key={r.attempt_id} className="flex items-center justify-between gap-3 px-5 py-3.5 text-sm">
                  <div className="min-w-0">
                    <p className="truncate font-semibold text-ink-900">{r.student_name}</p>
                    <p className="truncate text-xs text-ink-500">{r.assessment_title} · {fmtDateTime(r.graded_at)}</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-ink-900">{fmtPct(r.percentage)}</span>
                    <Badge>{r.passed ? "PASSED" : "FAILED"}</Badge>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
      <div className="card mt-6 overflow-hidden">
        <div className="border-b border-cream-200 bg-cream-100/60 px-5 py-4"><h3 className="font-display text-base font-bold text-ink-900">Recent activities</h3></div>
        {activities.length === 0 ? <p className="py-8 text-center text-sm text-ink-400">No activity recorded yet.</p> : (
          <ul className="divide-y divide-cream-200">
            {activities.map((a) => (
              <li key={a.audit_id} className="flex flex-wrap items-center justify-between gap-2 px-5 py-3.5 text-sm">
                <span className="text-ink-900">{a.activity_description || a.action}</span>
                <span className="text-xs text-ink-500">{a.actor_name || "System"} · {fmtDateTime(a.created_at)}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
      <div className="card mt-6 overflow-x-auto">
        <table className="min-w-full divide-y divide-cream-300">
          <thead className="table-head">
            <tr>{[["Course"], ["Instructor", "hidden md:table-cell"], ["Students", "hidden sm:table-cell"], ["Assessments", "hidden lg:table-cell"], ["Attempts", "hidden lg:table-cell"], ["Avg score"], ["Pass rate"]].map(([h, cls]) => <th key={h} className={`table-th ${cls || ""}`}>{h}</th>)}</tr>
          </thead>
          <tbody className="divide-y divide-cream-200">
            {data.course_performance.map((c) => (
              <tr key={c.course_id} className="hover:bg-cream-50/70">
                <td className="table-td">
                  <span className="font-semibold text-ink-900">{c.course_code}</span> <span className="text-ink-500">{c.course_title}</span>
                  <p className="text-xs text-ink-500 md:hidden">{c.instructor || "Unassigned"} · {c.students} student{c.students === 1 ? "" : "s"}</p>
                </td>
                <td className="table-td hidden md:table-cell">{c.instructor || <span className="text-ink-400">Unassigned</span>}</td>
                <td className="table-td hidden sm:table-cell">{c.students}</td>
                <td className="table-td hidden lg:table-cell">{c.assessments}</td>
                <td className="table-td hidden lg:table-cell">{c.attempts}</td>
                <td className="table-td font-semibold text-ink-900">{c.attempts ? fmtPct(c.average_score) : "—"}</td>
                <td className="table-td">{c.attempts ? fmtPct(c.pass_rate) : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
