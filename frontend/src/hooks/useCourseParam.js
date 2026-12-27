import { useEffect } from "react";
import { useSearchParams } from "react-router-dom";

/** Keep the selected course in ?course= so links and refreshes keep context. Defaults to the first course. */
export function useCourseParam(courses, { allowAll = false } = {}) {
  const [params, setParams] = useSearchParams();
  const raw = params.get("course");
  const courseId = raw ? Number(raw) : null;
  useEffect(() => {
    if (!allowAll && !courseId && courses?.length) setParams({ course: String(courses[0].id) }, { replace: true });
  }, [allowAll, courseId, courses, setParams]);
  const setCourseId = (id) => setParams(id ? { course: String(id) } : {}, { replace: true });
  return [courseId, setCourseId];
}
