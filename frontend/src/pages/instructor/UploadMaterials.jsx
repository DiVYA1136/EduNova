import { BookOpen } from "lucide-react";
import EmptyState from "../../components/common/EmptyState";
import ErrorState from "../../components/common/ErrorState";
import Loader from "../../components/common/Loader";
import PageHeader from "../../components/common/PageHeader";
import CourseSelect from "../../components/courses/CourseSelect";
import MaterialList from "../../components/materials/MaterialList";
import UploadForm from "../../components/materials/UploadForm";
import { useApi } from "../../hooks/useApi";
import { useCourseParam } from "../../hooks/useCourseParam";
import { courseService } from "../../services/courseService";
import { materialService } from "../../services/materialService";

export default function UploadMaterials() {
  const courses = useApi(courseService.list);
  const [courseId, setCourseId] = useCourseParam(courses.data);
  const materials = useApi(() => (courseId ? materialService.list(courseId) : Promise.resolve([])), [courseId]);
  if (courses.loading) return <Loader />;
  if (courses.error) return <ErrorState message={courses.error} onRetry={courses.reload} />;
  if (!courses.data.length) return <EmptyState icon={BookOpen} title="No courses assigned" />;
  return (
    <>
      <PageHeader title="Learning materials" subtitle="Upload files for your students. Only enrolled students can download them." />
      <div className="mb-6"><CourseSelect courses={courses.data} value={courseId} onChange={setCourseId} /></div>
      <div className="grid gap-6 lg:grid-cols-5">
        <div className="lg:col-span-2"><UploadForm courseId={courseId} onUploaded={() => materials.reload({ silent: true })} /></div>
        <div className="lg:col-span-3">
          {materials.loading ? <Loader /> : materials.error ? <ErrorState message={materials.error} onRetry={materials.reload} /> :
            <MaterialList materials={materials.data} canDelete onDeleted={() => materials.reload({ silent: true })} />}
        </div>
      </div>
    </>
  );
}
