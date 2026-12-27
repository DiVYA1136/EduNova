import { useState } from "react";
import { BookOpen, Pencil, Plus, Trash2, UserMinus, Users } from "lucide-react";
import Badge from "../../components/common/Badge";
import ConfirmDialog from "../../components/common/ConfirmDialog";
import EmptyState from "../../components/common/EmptyState";
import ErrorState from "../../components/common/ErrorState";
import Loader from "../../components/common/Loader";
import Modal from "../../components/common/Modal";
import PageHeader from "../../components/common/PageHeader";
import CourseForm from "../../components/courses/CourseForm";
import { useToast } from "../../context/ToastContext";
import { useApi } from "../../hooks/useApi";
import { errorMessage } from "../../services/api";
import { courseService } from "../../services/courseService";
import { userService } from "../../services/userService";
import { fmtDate } from "../../utils/format";

function EnrollmentModal({ course, students, onClose, onChanged }) {
  const toast = useToast();
  const { data: enrolled, loading, reload } = useApi(() => courseService.enrollments(course.id), [course.id]);
  const [selected, setSelected] = useState([]);
  const [busy, setBusy] = useState(false);
  const enrolledIds = new Set((enrolled || []).map((s) => s.id));
  const available = students.filter((s) => !enrolledIds.has(s.id));

  const add = async () => {
    setBusy(true);
    try {
      await courseService.enroll(course.id, selected.map(Number));
      toast.success(`${selected.length} student(s) enrolled`);
      setSelected([]);
      await reload({ silent: true });
      onChanged();
    } catch (e) { toast.error(errorMessage(e)); } finally { setBusy(false); }
  };
  const remove = async (s) => {
    try { await courseService.unenroll(course.id, s.id); toast.success(`${s.full_name} unenrolled`); await reload({ silent: true }); onChanged(); }
    catch (e) { toast.error(errorMessage(e)); }
  };

  return (
    <Modal open title={`Enrollments · ${course.code}`} onClose={onClose} size="lg">
      <div className="mb-5">
        <label className="label">Enroll students</label>
        <div className="flex flex-col gap-2 sm:flex-row">
          <select multiple className="input h-28 flex-1" value={selected} onChange={(e) => setSelected([...e.target.selectedOptions].map((o) => o.value))}>
            {available.map((s) => <option key={s.id} value={s.id}>{s.full_name} — {s.email}</option>)}
          </select>
          <button className="btn-primary self-start" disabled={!selected.length || busy} onClick={add}><Plus className="h-4 w-4" /> Enroll</button>
        </div>
        <p className="mt-1 text-xs text-ink-400">Hold Ctrl / Cmd to select several.</p>
      </div>
      <h3 className="mb-2 font-display text-sm font-bold text-ink-900">Enrolled ({enrolled?.length ?? 0})</h3>
      {loading ? <Loader /> : enrolled.length === 0 ? <p className="text-sm text-ink-500">No students enrolled yet.</p> : (
        <ul className="divide-y divide-cream-200 rounded-xl border border-cream-300 bg-white">
          {enrolled.map((s) => (
            <li key={s.id} className="flex items-center justify-between px-3.5 py-2.5 text-sm">
              <div><p className="font-semibold text-ink-900">{s.full_name}</p><p className="text-xs text-ink-500">{s.email} · since {fmtDate(s.enrolled_at)}</p></div>
              <button className="btn-ghost btn-sm text-[#B42336]" onClick={() => remove(s)}><UserMinus className="h-4 w-4" /> Remove</button>
            </li>
          ))}
        </ul>
      )}
    </Modal>
  );
}

export default function ManageCourses() {
  const toast = useToast();
  const { data, loading, error, reload } = useApi(() =>
    Promise.all([courseService.list(), userService.list("instructors"), userService.list("students")]).then(([courses, instructors, students]) => ({ courses, instructors, students }))
  );
  const [editing, setEditing] = useState(undefined); // undefined closed, null new, course edit
  const [enrolling, setEnrolling] = useState(null);
  const [toDelete, setToDelete] = useState(null);

  if (loading) return <Loader />;
  if (error) return <ErrorState message={error} onRetry={reload} />;

  const save = async (form) => {
    try {
      if (editing) {
        await courseService.update(editing.id, {
          title: form.title, description: form.description, category: form.category, objectives: form.objectives,
          duration_weeks: form.duration_weeks, difficulty: form.difficulty, is_published: form.is_published,
        });
        if ((editing.instructor?.id ?? null) !== form.instructor_id) await courseService.assignInstructor(editing.id, form.instructor_id);
        toast.success("Course updated");
      } else {
        await courseService.create(form);
        toast.success("Course created");
      }
      setEditing(undefined);
      reload({ silent: true });
    } catch (e) {
      throw new Error(errorMessage(e));
    }
  };

  return (
    <>
      <PageHeader title="Courses" subtitle="Create courses, assign instructors and manage enrollments."
        actions={<button className="btn-primary w-full justify-center sm:w-auto" onClick={() => setEditing(null)}><Plus className="h-4 w-4" /> New course</button>} />
      {data.courses.length === 0 ? <EmptyState icon={BookOpen} title="No courses yet" message="Create the first course." /> : (
        <div className="card overflow-x-auto">
          <table className="min-w-full divide-y divide-cream-300">
            <thead className="table-head"><tr>{[["Code"], ["Title", "hidden sm:table-cell"], ["Category", "hidden xl:table-cell"], ["Instructor", "hidden md:table-cell"], ["Students", "hidden sm:table-cell"], ["Materials", "hidden lg:table-cell"], ["Assessments", "hidden lg:table-cell"], ["Catalog", "hidden lg:table-cell"], ["Status"], [""]].map(([h, cls]) => <th key={h} className={`table-th ${cls || ""}`}>{h}</th>)}</tr></thead>
            <tbody className="divide-y divide-cream-200">
              {data.courses.map((c) => (
                <tr key={c.id} className="hover:bg-cream-50/70">
                  <td className="table-td">
                    <p className="font-semibold text-ink-900">{c.code}</p>
                    <p className="text-xs text-ink-500 sm:hidden">{c.title}</p>
                    <p className="text-xs text-ink-500 md:hidden">{c.instructor?.full_name || <span className="text-[#8C5319]">Unassigned</span>}</p>
                    <p className="text-xs text-ink-500 sm:hidden">{c.student_count} student{c.student_count === 1 ? "" : "s"}</p>
                  </td>
                  <td className="table-td hidden sm:table-cell font-medium text-ink-900">{c.title}</td>
                  <td className="table-td hidden text-ink-500 xl:table-cell">{c.category || "—"}</td>
                  <td className="table-td hidden md:table-cell">{c.instructor?.full_name || <span className="text-[#8C5319]">Unassigned</span>}</td>
                  <td className="table-td hidden sm:table-cell">{c.student_count}</td>
                  <td className="table-td hidden lg:table-cell">{c.material_count}</td>
                  <td className="table-td hidden lg:table-cell">{c.assessment_count}</td>
                  <td className="table-td hidden lg:table-cell"><Badge tone={c.is_published ? "green" : "amber"}>{c.is_published ? "PUBLISHED" : "DRAFT"}</Badge></td>
                  <td className="table-td">
                    <Badge>{c.is_active ? "ACTIVE" : "INACTIVE"}</Badge>
                    <p className="mt-1 lg:hidden"><Badge tone={c.is_published ? "green" : "amber"}>{c.is_published ? "PUBLISHED" : "DRAFT"}</Badge></p>
                  </td>
                  <td className="table-td text-right">
                    <div className="flex flex-col items-end sm:flex-row sm:justify-end">
                      <button className="btn-ghost btn-sm" onClick={() => setEnrolling(c)} title="Enrollments" aria-label={`Enrollments for ${c.code}`}><Users className="h-4 w-4" /></button>
                      <button className="btn-ghost btn-sm" onClick={() => setEditing(c)} title="Edit" aria-label={`Edit ${c.code}`}><Pencil className="h-4 w-4" /></button>
                      <button className="btn-ghost btn-sm text-[#B42336]" onClick={() => setToDelete(c)} title="Delete" aria-label={`Delete ${c.code}`}><Trash2 className="h-4 w-4" /></button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {editing !== undefined && (
        <Modal open title={editing ? `Edit ${editing.code}` : "New course"} onClose={() => setEditing(undefined)}
          footer={<><button className="btn-secondary" onClick={() => setEditing(undefined)}>Cancel</button><button className="btn-primary" form="course-form">Save</button></>}>
          <CourseForm course={editing} instructors={data.instructors} onSubmit={save} />
        </Modal>
      )}
      {enrolling && <EnrollmentModal course={enrolling} students={data.students} onClose={() => setEnrolling(null)} onChanged={() => reload({ silent: true })} />}
      <ConfirmDialog open={!!toDelete} danger confirmLabel="Delete" title="Delete course?"
        message={`${toDelete?.code} — ${toDelete?.title}. Courses with assessment history are archived (deactivated) instead of deleted.`}
        onClose={() => setToDelete(null)}
        onConfirm={async () => { try { await courseService.remove(toDelete.id); toast.success("Course removed"); reload({ silent: true }); } catch (e) { toast.error(errorMessage(e)); } }} />
    </>
  );
}
