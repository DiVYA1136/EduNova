import { Link } from "react-router-dom";
import { BookOpen, CheckCircle2, ClipboardCheck, Lightbulb, TrendingUp, Trophy } from "lucide-react";
import ErrorState from "../../components/common/ErrorState";
import Loader from "../../components/common/Loader";
import PageHeader from "../../components/common/PageHeader";
import StatCard from "../../components/dashboard/StatCard";
import { PercentBarChart, TrendChart } from "../../components/dashboard/PerformanceChart";
import { useAuth } from "../../context/AuthContext";
import { useApi } from "../../hooks/useApi";
import { analyticsService } from "../../services/analyticsService";
import { fmtPct } from "../../utils/format";

export default function StudentDashboard() {
  const { user } = useAuth();
  const { data, loading, error, reload } = useApi(() => Promise.all([analyticsService.student(), analyticsService.recommendations()]).then(([stats, recs]) => ({ stats, recs })));
  if (loading) return <Loader />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  const { stats, recs } = data;
  const o = stats.overview;
  return (
    <>
      <PageHeader title={`Hi, ${user.full_name.split(" ")[0]}`} subtitle="Your learning progress, calculated from your graded attempts."
        actions={<Link to="/student/assessments" className="btn-primary"><ClipboardCheck className="h-4 w-4" /> Assessments</Link>} />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        <StatCard label="Enrolled courses" value={o.enrolled_courses} icon={BookOpen} />
        <StatCard label="Completed assessments" value={o.completed_assessments} icon={CheckCircle2} tone="green" hint={`${o.available_assessments} published in your courses`} />
        <StatCard label="Average score" value={fmtPct(o.average_score)} icon={TrendingUp} tone="violet" />
        <StatCard label="Passed" value={`${o.passed} / ${o.completed_assessments}`} icon={Trophy} tone="amber" />
        <StatCard label="Pass rate" value={fmtPct(o.pass_rate)} icon={Trophy} tone="green" />
        <StatCard label="Active recommendations" value={o.active_recommendations} icon={Lightbulb} tone="red" />
      </div>
      {recs.length > 0 && (
        <div className="banner-amber mt-6 p-5">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h3 className="flex items-center gap-2 font-display text-sm font-bold text-[#6E4114]"><Lightbulb className="h-4 w-4" /> Topics to focus on</h3>
              <p className="mt-1 text-sm text-[#7C4A15]">{recs.map((r) => `${r.topic} (${fmtPct(r.score_percentage)})`).join(" · ")}</p>
            </div>
            <Link to="/student/recommendations" className="btn-secondary btn-sm shrink-0">View plan</Link>
          </div>
        </div>
      )}
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <TrendChart title="Score history" subtitle="Each point is a graded attempt" data={stats.score_trend} />
        <PercentBarChart title="Topic-wise performance" subtitle="Crimson rose bars are below 50%" data={stats.topic_performance} nameKey="topic" />
        <PercentBarChart title="Course-wise average" subtitle="Aggregate performance across enrolled courses" data={stats.course_performance.filter((c) => c.attempts)} nameKey="course_title" valueKey="average_score" threshold={null} />
      </div>
    </>
  );
}
