import { BookOpen } from "lucide-react";
import EmptyState from "../../components/common/EmptyState";
import ErrorState from "../../components/common/ErrorState";
import Loader from "../../components/common/Loader";
import PageHeader from "../../components/common/PageHeader";
import CourseCard from "../../components/courses/CourseCard";
import { useApi } from "../../hooks/useApi";
import { courseService } from "../../services/courseService";

export default function MyCourses() {
  const { data, loading, error, reload } = useApi(courseService.list);
  if (loading) return <Loader />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  return (
    <>
      <PageHeader title="My courses" subtitle="Courses assigned to you by the administrator." />
      {data.length === 0 ? <EmptyState icon={BookOpen} title="No courses assigned" message="Ask an administrator to assign you to a course." /> : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {data.map((c) => <CourseCard key={c.id} course={c} to={`/instructor/courses/${c.id}`} />)}
        </div>
      )}
    </>
  );
}
