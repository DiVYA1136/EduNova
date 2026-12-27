import { Link, useParams } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import ErrorState from "../../components/common/ErrorState";
import Loader from "../../components/common/Loader";
import PageHeader from "../../components/common/PageHeader";
import MaterialList from "../../components/materials/MaterialList";
import LessonViewer from "../../components/content/LessonViewer";
import { useApi } from "../../hooks/useApi";
import { courseService } from "../../services/courseService";
import { materialService } from "../../services/materialService";

export default function LearningMaterials() {
  const { id } = useParams();
  const { data, loading, error, reload } = useApi(() => Promise.all([courseService.get(id), materialService.list(id)]).then(([course, materials]) => ({ course, materials })), [id]);
  if (loading) return <Loader />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  const topics = [...new Set(data.materials.map((m) => m.topic || "General"))];
  return (
    <>
      <Link to="/student/courses" className="mb-3 inline-flex items-center gap-1 text-sm font-medium text-ink-500 hover:text-brand-800"><ArrowLeft className="h-4 w-4" /> My courses</Link>
      <PageHeader title={`${data.course.code} · ${data.course.title}`} subtitle={data.course.instructor ? `Instructor: ${data.course.instructor.full_name}` : data.course.description}
        actions={<Link className="btn-secondary" to="/student/assessments">Assessments</Link>} />
      <section className="mb-8">
        <h2 className="mb-3 font-display text-sm font-bold text-ink-900">Lessons</h2>
        <LessonViewer courseId={Number(id)} />
      </section>
      <h2 className="mb-3 font-display text-sm font-bold text-ink-900">All learning materials</h2>
      {data.materials.length === 0 ? <MaterialList materials={[]} /> : topics.map((t) => (
        <section key={t} className="mb-6">
          <h2 className="mb-2 text-sm font-semibold text-ink-700">{t}</h2>
          <MaterialList materials={data.materials.filter((m) => (m.topic || "General") === t)} />
        </section>
      ))}
    </>
  );
}
