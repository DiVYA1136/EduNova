import { BookOpen, ClipboardList, FileText, Users } from "lucide-react";
import { Link } from "react-router-dom";
import ProgressBar from "../common/ProgressBar";

export default function CourseCard({ course, to, showStudents = true, progress }) {
  return (
    <Link
      to={to}
      className="card group flex flex-col p-6 transition hover:border-brand-300 hover:shadow-card-hover"
    >
      <div className="flex items-start justify-between gap-2">
        <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-brand-50 text-brand-700">
          <BookOpen className="h-5 w-5" />
        </div>
        <span className="rounded-lg bg-cream-200 px-2.5 py-1 text-xs font-semibold text-ink-700">
          {course.code}
        </span>
      </div>
      {course.category && (
        <p className="mt-4 text-[11px] font-bold uppercase tracking-wider text-brand-700">
          {course.category}
        </p>
      )}
      <h3 className={`${course.category ? "mt-1" : "mt-4"} font-display text-lg font-bold text-ink-900 group-hover:text-brand-800`}>
        {course.title}
      </h3>
      <p className="mt-1.5 line-clamp-2 flex-1 text-sm text-ink-500">
        {course.description || "No description."}
      </p>
      <p className="mt-3 text-xs text-ink-500">
        {course.instructor ? (
          <>
            Instructor: <span className="font-semibold text-ink-900">{course.instructor.full_name}</span>
          </>
        ) : (
          "No instructor assigned"
        )}
      </p>
      <div className="mt-4 flex flex-wrap gap-4 border-t border-cream-200 pt-3.5 text-xs text-ink-500">
        {showStudents && (
          <span className="flex items-center gap-1.5">
            <Users className="h-3.5 w-3.5" /> {course.student_count}
          </span>
        )}
        <span className="flex items-center gap-1.5">
          <FileText className="h-3.5 w-3.5" /> {course.material_count} materials
        </span>
        <span className="flex items-center gap-1.5">
          <ClipboardList className="h-3.5 w-3.5" /> {course.assessment_count} assessments
        </span>
      </div>
      {typeof progress === "number" && (
        <div className="mt-4">
          <ProgressBar value={progress} label="Progress" />
        </div>
      )}
    </Link>
  );
}
