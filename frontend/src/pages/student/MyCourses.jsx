import { BookOpen } from "lucide-react";
import EmptyState from "../../components/common/EmptyState";
import ErrorState from "../../components/common/ErrorState";
import Loader from "../../components/common/Loader";
import PageHeader from "../../components/common/PageHeader";
import CourseCard from "../../components/courses/CourseCard";
import { useApi } from "../../hooks/useApi";
import { Link } from "react-router-dom";
import { contentService } from "../../services/contentService";
import { courseService } from "../../services/courseService";

export default function StudentCourses() {
  const { data: raw, loading, error, reload } = useApi(() => Promise.all([courseService.list(), contentService.myProgress()]));
  if (loading) return <Loader />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  const [data, progress] = raw;
  const progressOf = Object.fromEntries(progress.map((p) => [p.course_id, p]));
  return (
    <>
      <PageHeader title="My courses" subtitle="Courses you are enrolled in." />
      {data.length === 0 ? (
        <EmptyState
          icon={BookOpen}
          title="You are not enrolled in any course"
          message="Browse the course catalog and request enrollment; an administrator approves each request."
          action={<Link className="btn-primary" to="/student/catalog">Browse the catalog</Link>}
        />
      ) : (
        <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
          {data.map((c) => (
            <CourseCard
              key={c.id}
              course={c}
              to={`/student/courses/${c.id}`}
              showStudents={false}
              progress={progressOf[c.id]?.completion_percentage ?? 0}
            />
          ))}
        </div>
      )}
    </>
  );
}
