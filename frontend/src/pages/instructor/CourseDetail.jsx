import { Link, useParams } from "react-router-dom";
import { ClipboardList, FileUp } from "lucide-react";
import Badge from "../../components/common/Badge";
import ErrorState from "../../components/common/ErrorState";
import Loader from "../../components/common/Loader";
import PageHeader from "../../components/common/PageHeader";
import MaterialList from "../../components/materials/MaterialList";
import CourseContentEditor from "../../components/content/CourseContentEditor";
import ProgressBar from "../../components/common/ProgressBar";
import { contentService } from "../../services/contentService";
import { useApi } from "../../hooks/useApi";
import { assessmentService } from "../../services/assessmentService";
import { courseService } from "../../services/courseService";
import { materialService } from "../../services/materialService";
import { fmtDate } from "../../utils/format";

export default function CourseDetail() {
  const { id } = useParams();
  const { data, loading, error, reload } = useApi(() =>
    Promise.all([courseService.get(id), materialService.list(id), courseService.enrollments(id), assessmentService.list(id), contentService.courseProgress(id)])
      .then(([course, materials, students, assessments, progress]) => ({ course, materials, students, assessments, progress })), [id]);
  if (loading) return <Loader />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  const { course, materials, students, assessments, progress } = data;
  const progressOf = Object.fromEntries(progress.map((p) => [p.student_id, p]));
  return (
    <>
      <PageHeader title={`${course.code} · ${course.title}`} subtitle={course.description}
        actions={<>
          <Link className="btn-secondary" to={`/instructor/materials?course=${course.id}`}><FileUp className="h-4 w-4" /> Upload</Link>
          <Link className="btn-primary" to={`/instructor/assessments?course=${course.id}`}><ClipboardList className="h-4 w-4" /> Assessments</Link>
        </>} />
      <div className="grid gap-6 lg:grid-cols-3">
        <section className="lg:col-span-2 space-y-6">
          <CourseContentEditor courseId={Number(id)} materials={materials} />
          <div>
            <h2 className="mb-3 font-display text-sm font-bold text-ink-900">Learning materials ({materials.length})</h2>
            <MaterialList materials={materials} canDelete onDeleted={() => reload({ silent: true })} />
          </div>
          <div>
            <h2 className="mb-3 font-display text-sm font-bold text-ink-900">Assessments ({assessments.length})</h2>
            {assessments.length === 0 ? <p className="text-sm text-ink-500">No assessments yet.</p> : (
              <ul className="card divide-y divide-cream-200 overflow-hidden">
                {assessments.map((a) => (
                  <li key={a.id} className="flex items-center justify-between px-4 py-3 text-sm">
                    <div><p className="font-semibold text-ink-900">{a.title}</p><p className="text-xs text-ink-500">{a.total_questions} questions · {a.duration_minutes} min · {a.attempt_count} attempts</p></div>
                    <div className="flex items-center gap-2"><Badge>{a.is_published ? "PUBLISHED" : "DRAFT"}</Badge>
                      <Link className="btn-ghost btn-sm" to={`/instructor/assessments/${a.id}/submissions`}>Submissions</Link></div>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>
        <aside>
          <h2 className="mb-3 font-display text-sm font-bold text-ink-900">Enrolled students ({students.length})</h2>
          <ul className="card divide-y divide-cream-200 overflow-hidden">
            {students.length === 0 && <li className="px-4 py-3 text-sm text-ink-500">No students enrolled.</li>}
            {students.map((s) => (
              <li key={s.id} className="space-y-1.5 px-4 py-3 text-sm"><p className="font-semibold text-ink-900">{s.full_name}</p><p className="text-xs text-ink-500">{s.email} · {fmtDate(s.enrolled_at)}</p>
                <ProgressBar value={progressOf[s.id]?.completion_percentage ?? 0} label="Course progress" /></li>
            ))}
          </ul>
        </aside>
      </div>
    </>
  );
}
