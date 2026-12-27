import { useState } from "react";
import { Link } from "react-router-dom";
import { BookOpen, Users } from "lucide-react";
import Badge from "../../components/common/Badge";
import EmptyState from "../../components/common/EmptyState";
import ErrorState from "../../components/common/ErrorState";
import Loader from "../../components/common/Loader";
import Modal from "../../components/common/Modal";
import PageHeader from "../../components/common/PageHeader";
import CourseSelect from "../../components/courses/CourseSelect";
import { PercentBarChart } from "../../components/dashboard/PerformanceChart";
import { useApi } from "../../hooks/useApi";
import { useCourseParam } from "../../hooks/useCourseParam";
import { analyticsService } from "../../services/analyticsService";
import { courseService } from "../../services/courseService";
import { fmtDateTime, fmtPct } from "../../utils/format";
import { DIFFICULTY_LABELS, TYPE_LABELS } from "../../utils/questions";

const Topics = ({ items, tone }) => (items?.length ? <div className="flex flex-wrap gap-1">{items.map((t) => <Badge key={t} tone={tone}>{t}</Badge>)}</div> : <span className="text-ink-400">—</span>);

function AssessmentDetail({ assessmentId, onClose }) {
  const { data, loading, error } = useApi(() => analyticsService.instructorAssessment(assessmentId), [assessmentId]);
  return (
    <Modal open size="lg" title={data ? data.title : "Assessment"} onClose={onClose}>
      {loading ? <Loader /> : error ? <ErrorState message={error} /> : (
        <div className="space-y-4 text-sm">
          <div className="grid grid-cols-3 gap-3 text-center">
            {[["Attempts", data.attempts], ["Average", data.attempts ? fmtPct(data.average_score) : "—"], ["Pass rate", data.attempts ? fmtPct(data.pass_rate) : "—"]].map(([l, v]) => (
              <div key={l} className="rounded-xl border border-cream-200 bg-cream-100 p-3"><p className="text-xs text-ink-500">{l}</p><p className="font-display text-lg font-bold text-ink-900">{v}</p></div>
            ))}
          </div>
          <PercentBarChart title="Correct answers per question" subtitle="Share of answers marked correct (written answers count once reviewed)" data={data.questions.map((q) => ({ ...q, label: `Q${q.position}` }))} nameKey="label" valueKey="correct_rate" />
          <ol className="divide-y divide-cream-200 rounded-xl border border-cream-300 bg-white">
            {data.questions.map((q) => (
              <li key={q.question_id} className="flex items-start gap-3 px-3.5 py-2.5">
                <span className="text-xs font-semibold text-ink-400">Q{q.position}</span>
                <div className="min-w-0 flex-1"><p className="font-medium text-ink-900">{q.text}</p>
                  <p className="text-xs text-ink-500">{TYPE_LABELS[q.question_type]} · {DIFFICULTY_LABELS[q.difficulty]} · {q.topic} · {q.answers} answer{q.answers === 1 ? "" : "s"}</p></div>
                <span className="font-bold text-ink-900">{q.correct_rate == null ? "—" : fmtPct(q.correct_rate)}</span>
              </li>
            ))}
          </ol>
        </div>
      )}
    </Modal>
  );
}

function StudentDetail({ studentId, onClose }) {
  const { data, loading, error } = useApi(() => analyticsService.instructorStudent(studentId), [studentId]);
  return (
    <Modal open size="lg" title={data ? data.student.full_name : "Student"} onClose={onClose}>
      {loading ? <Loader /> : error ? <ErrorState message={error} /> : (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <div><p className="mb-1 text-xs font-semibold text-ink-500">Weak topics (below 50%)</p><Topics items={data.weak_topics} tone="red" /></div>
            <div><p className="mb-1 text-xs font-semibold text-ink-500">Strong topics (75% and above)</p><Topics items={data.strong_topics} tone="green" /></div>
          </div>
          <PercentBarChart title="Topic-wise score" data={data.topic_performance} nameKey="topic" />
          {data.recommendations.length > 0 && (
            <div><p className="mb-1 text-xs font-semibold text-ink-500">Recommendations shown to the student</p>
              <ul className="space-y-1">{data.recommendations.map((r) => <li key={r.id} className="banner-amber px-3.5 py-2.5 text-sm">{r.message}</li>)}</ul></div>
          )}
          <ul className="divide-y divide-cream-200 rounded-xl border border-cream-300 bg-white">
            {data.results.length === 0 && <li className="px-3 py-3 text-sm text-ink-500">No attempts yet.</li>}
            {data.results.map((r) => (
              <li key={r.attempt_id} className="flex items-center justify-between px-3.5 py-2.5 text-sm">
                <div><p className="font-semibold text-ink-900">{r.assessment_title}</p><p className="text-xs text-ink-500">{fmtDateTime(r.graded_at)}</p></div>
                <div className="flex items-center gap-2"><span className="font-bold text-ink-900">{fmtPct(r.percentage)}</span><Badge>{r.passed ? "PASSED" : "FAILED"}</Badge>
                  <Link className="btn-ghost btn-sm" to={`/instructor/results/${r.attempt_id}`}>View</Link></div>
              </li>
            ))}
          </ul>
        </div>
      )}
    </Modal>
  );
}

export default function StudentPerformance() {
  const courses = useApi(courseService.list);
  const [courseId, setCourseId] = useCourseParam(courses.data, { allowAll: true });
  const stats = useApi(() => analyticsService.instructor(courseId), [courseId]);
  const [student, setStudent] = useState(null);
  const [assessment, setAssessment] = useState(null);
  if (courses.loading) return <Loader />;
  if (courses.error) return <ErrorState message={courses.error} onRetry={courses.reload} />;
  if (!courses.data.length) return <EmptyState icon={BookOpen} title="No courses assigned" />;
  return (
    <>
      <PageHeader title="Student performance" subtitle="Topic-, difficulty-, assessment- and student-wise performance from graded attempts." actions={<Link className="btn-secondary" to="/instructor/reports">Reports and exports</Link>} />
      <div className="mb-6"><CourseSelect courses={courses.data} value={courseId} onChange={setCourseId} allowAll /></div>
      {stats.loading ? <Loader /> : stats.error ? <ErrorState message={stats.error} onRetry={stats.reload} /> : (
        <>
          <div className="grid gap-6 lg:grid-cols-2">
            <PercentBarChart title="Topic-wise performance" subtitle="Crimson rose bars are below 50%" data={stats.data.topic_performance} nameKey="topic" />
            <PercentBarChart title="Assessment averages" data={stats.data.assessment_performance.filter((a) => a.attempts)} nameKey="title" valueKey="average_score" threshold={null} />
            <PercentBarChart title="Difficulty-wise performance" subtitle="Share of marks earned on Basic, Intermediate and Hard questions" data={stats.data.difficulty_performance.map((d) => ({ ...d, label: DIFFICULTY_LABELS[d.difficulty] }))} nameKey="label" />
          </div>
          <h2 className="mb-3 mt-8 font-display text-sm font-bold text-ink-900">Assessments</h2>
          {stats.data.assessment_performance.length === 0 ? <p className="text-sm text-ink-500">No assessments yet.</p> : (
            <div className="card overflow-x-auto">
              <table className="min-w-full divide-y divide-cream-300">
                <thead className="table-head"><tr>{[["Assessment"], ["Attempts", "hidden sm:table-cell"], ["Average"], ["Pass rate", "hidden md:table-cell"], [""]].map(([h, cls]) => <th key={h} className={`table-th ${cls || ""}`}>{h}</th>)}</tr></thead>
                <tbody className="divide-y divide-cream-200">
                  {stats.data.assessment_performance.map((a) => (
                    <tr key={a.assessment_id} className="hover:bg-cream-50/70">
                      <td className="table-td"><p className="font-semibold text-ink-900">{a.title}</p><p className="text-xs text-ink-500">{a.course_title}{a.is_published ? "" : " · draft"}</p></td>
                      <td className="table-td hidden sm:table-cell">{a.attempts}</td>
                      <td className="table-td font-semibold text-ink-900">{a.attempts ? fmtPct(a.average_score) : "—"}</td>
                      <td className="table-td hidden md:table-cell">{a.attempts ? fmtPct(a.pass_rate) : "—"}</td>
                      <td className="table-td text-right"><button className="btn-ghost btn-sm text-brand-700" onClick={() => setAssessment(a.assessment_id)}>Question breakdown</button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <h2 className="mb-3 mt-8 font-display text-sm font-bold text-ink-900">Students</h2>
          {stats.data.student_performance.length === 0 ? <EmptyState icon={Users} title="No enrolled students" /> : (
            <div className="card overflow-x-auto">
              <table className="min-w-full divide-y divide-cream-300">
                <thead className="table-head"><tr>{[["Student"], ["Attempts", "hidden lg:table-cell"], ["Average"], ["Passed", "hidden md:table-cell"], ["Weak topics (<50%)", "hidden lg:table-cell"], ["Strong topics (≥75%)", "hidden xl:table-cell"], ["Last attempt", "hidden lg:table-cell"], [""]].map(([h, cls]) => <th key={h} className={`table-th ${cls || ""}`}>{h}</th>)}</tr></thead>
                <tbody className="divide-y divide-cream-200">
                  {stats.data.student_performance.map((s) => (
                    <tr key={s.student_id} className="hover:bg-cream-50/70">
                      <td className="table-td"><p className="font-semibold text-ink-900">{s.student_name}</p><p className="break-all text-xs text-ink-500">{s.email}</p>
                        <p className="text-xs text-ink-500 md:hidden">Passed {s.passed}/{s.attempts}</p>
                        {s.weak_topics.length > 0 && <div className="mt-1 flex flex-wrap gap-1 lg:hidden">{s.weak_topics.map((t) => <Badge key={t} tone="red">{t}</Badge>)}</div>}</td>
                      <td className="table-td hidden lg:table-cell">{s.attempts}</td>
                      <td className="table-td font-semibold text-ink-900">{s.attempts ? fmtPct(s.average_score) : "—"}</td>
                      <td className="table-td hidden md:table-cell">{s.passed}/{s.attempts}</td>
                      <td className="table-td hidden lg:table-cell"><div className="flex flex-wrap gap-1">{s.weak_topics.length ? s.weak_topics.map((t) => <Badge key={t} tone="red">{t}</Badge>) : <span className="text-ink-400">—</span>}</div></td>
                      <td className="table-td hidden xl:table-cell"><Topics items={s.strong_topics} tone="green" /></td>
                      <td className="table-td hidden lg:table-cell">{fmtDateTime(s.last_attempt)}</td>
                      <td className="table-td text-right"><button className="btn-ghost btn-sm text-brand-700" onClick={() => setStudent(s.student_id)}>Details</button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
      {student && <StudentDetail studentId={student} onClose={() => setStudent(null)} />}
      {assessment && <AssessmentDetail assessmentId={assessment} onClose={() => setAssessment(null)} />}
    </>
  );
}
