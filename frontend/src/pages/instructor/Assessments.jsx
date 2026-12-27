import { useState } from "react";
import { Link } from "react-router-dom";
import { BookOpen, ClipboardList, Eye, EyeOff, Pencil, Plus, Send, Trash2, Users } from "lucide-react";
import Badge from "../../components/common/Badge";
import ConfirmDialog from "../../components/common/ConfirmDialog";
import EmptyState from "../../components/common/EmptyState";
import ErrorState from "../../components/common/ErrorState";
import Loader from "../../components/common/Loader";
import Modal from "../../components/common/Modal";
import PageHeader from "../../components/common/PageHeader";
import AssessmentForm from "../../components/assessments/AssessmentForm";
import CourseSelect from "../../components/courses/CourseSelect";
import { useToast } from "../../context/ToastContext";
import { useApi } from "../../hooks/useApi";
import { useCourseParam } from "../../hooks/useCourseParam";
import { errorMessage } from "../../services/api";
import { assessmentService } from "../../services/assessmentService";
import { courseService } from "../../services/courseService";
import { questionService } from "../../services/questionService";
import { fmtDateTime, fmtPct } from "../../utils/format";

export default function Assessments() {
  const toast = useToast();
  const courses = useApi(courseService.list);
  const [courseId, setCourseId] = useCourseParam(courses.data);
  const list = useApi(() => (courseId ? assessmentService.list(courseId) : Promise.resolve([])), [courseId]);
  const [editing, setEditing] = useState(undefined); // undefined | null (new) | full assessment
  const [bank, setBank] = useState([]);
  const [confirm, setConfirm] = useState(null);

  if (courses.loading) return <Loader />;
  if (courses.error) return <ErrorState message={courses.error} onRetry={courses.reload} />;
  if (!courses.data.length) return <EmptyState icon={BookOpen} title="No courses assigned" />;

  const open = async (a) => {
    try {
      const [qs, full] = await Promise.all([questionService.list(courseId), a ? assessmentService.get(a.id) : null]);
      setBank(qs);
      setEditing(full);
    } catch (e) { toast.error(errorMessage(e)); }
  };

  const save = async (payload, { questionIds, newQuestions }, publish) => {
    try {
      if (editing) {
        const changes = editing.is_published
          ? { description: payload.description, available_from: payload.available_from, available_until: payload.available_until, show_answers_after: payload.show_answers_after }
          : payload;
        await assessmentService.update(editing.id, changes);
        if (!editing.is_published) await assessmentService.setQuestions(editing.id, questionIds, newQuestions);
        if (publish && !editing.is_published) await assessmentService.publish(editing.id);
        toast.success(publish && !editing.is_published ? "Assessment saved and published" : "Assessment saved");
      } else {
        await assessmentService.create({ ...payload, course_id: courseId, question_ids: questionIds, new_questions: newQuestions, publish });
        toast.success(publish ? "Assessment created and published" : "Assessment saved as draft");
      }
      setEditing(undefined);
      list.reload({ silent: true });
    } catch (e) { throw new Error(errorMessage(e)); }
  };

  const run = (title, message, fn, ok, danger = false) => setConfirm({ title, message, danger, onConfirm: async () => {
    try { await fn(); toast.success(ok); list.reload({ silent: true }); } catch (e) { toast.error(errorMessage(e)); }
  } });

  return (
    <>
      <PageHeader title="Assessments" subtitle="Build timed assessments from approved questions, AI-generated questions, your own questions, or a mix."
        actions={<>
          <Link className="btn-secondary" to={`/instructor/answer-review${courseId ? `?course=${courseId}` : ""}`}>Review written answers</Link>
          <button className="btn-primary" onClick={() => open(null)} disabled={!courseId}><Plus className="h-4 w-4" /> New assessment</button>
        </>} />
      <div className="mb-4"><CourseSelect courses={courses.data} value={courseId} onChange={setCourseId} /></div>
      {list.loading ? <Loader /> : list.error ? <ErrorState message={list.error} onRetry={list.reload} /> : list.data.length === 0 ? (
        <EmptyState icon={ClipboardList} title="No assessments yet" message="Create one with AI-generated questions, your own, or both." />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {list.data.map((a) => (
            <div key={a.id} className="card flex flex-col p-6">
              <div className="flex items-start justify-between gap-2">
                <h3 className="font-display text-lg font-bold text-ink-900">{a.title}</h3>
                <Badge>{a.is_published ? "PUBLISHED" : "DRAFT"}</Badge>
              </div>
              <p className="mt-1 line-clamp-2 text-sm text-ink-500">{a.description || "No description."}</p>
              <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-2 text-xs text-ink-700 sm:grid-cols-3">
                <div><dt className="text-ink-400">Questions</dt><dd className="font-semibold text-ink-900">{a.total_questions}</dd></div>
                <div><dt className="text-ink-400">Duration</dt><dd className="font-semibold text-ink-900">{a.duration_minutes} min</dd></div>
                <div><dt className="text-ink-400">Pass mark</dt><dd className="font-semibold text-ink-900">{fmtPct(a.passing_percentage)}</dd></div>
                <div><dt className="text-ink-400">Opens</dt><dd className="font-semibold text-ink-900">{a.available_from ? fmtDateTime(a.available_from) : "Immediately"}</dd></div>
                <div><dt className="text-ink-400">Closes</dt><dd className="font-semibold text-ink-900">{a.available_until ? fmtDateTime(a.available_until) : "No limit"}</dd></div>
                <div><dt className="text-ink-400">Attempts</dt><dd className="font-semibold text-ink-900">{a.attempt_count}</dd></div>
              </dl>
              <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-cream-200 pt-3.5">
                <button className="btn-secondary btn-sm" onClick={() => open(a)}><Pencil className="h-3.5 w-3.5" /> Edit</button>
                {!a.is_published && <button className="btn-primary btn-sm" disabled={!a.total_questions} onClick={() => run("Publish assessment?", "Enrolled students will be able to start it during its availability window. Questions are locked after publishing.", () => assessmentService.publish(a.id), "Assessment published")}><Send className="h-3.5 w-3.5" /> Publish</button>}
                {a.is_published && a.attempt_count === 0 && <button className="btn-secondary btn-sm" onClick={() => run("Unpublish assessment?", "Students will no longer see it.", () => assessmentService.unpublish(a.id), "Assessment unpublished")}><EyeOff className="h-3.5 w-3.5" /> Unpublish</button>}
                <Link className="btn-ghost btn-sm" to={`/instructor/assessments/${a.id}/submissions`}><Users className="h-3.5 w-3.5" /> Submissions</Link>
                {a.attempt_count === 0 && <button className="btn-ghost btn-sm text-[#B42336]" onClick={() => run("Delete assessment?", `"${a.title}" will be permanently deleted.`, () => assessmentService.remove(a.id), "Assessment deleted", true)}><Trash2 className="h-3.5 w-3.5" /> Delete</button>}
                {a.is_published && <span className="ml-auto flex items-center gap-1 text-xs text-ink-400"><Eye className="h-3.5 w-3.5" /> visible to students</span>}
              </div>
            </div>
          ))}
        </div>
      )}
      {editing !== undefined && (
        <Modal open size="xl" title={editing ? `Edit · ${editing.title}` : "New assessment"} onClose={() => setEditing(undefined)}
          footer={<>
            <button className="btn-secondary" onClick={() => setEditing(undefined)}>Cancel</button>
            <button className="btn-secondary" form="assessment-form" value="draft">{editing?.is_published ? "Save changes" : "Save as draft"}</button>
            {!editing?.is_published && <button className="btn-primary" form="assessment-form" value="publish"><Send className="h-4 w-4" /> Save &amp; publish</button>}
          </>}>
          <AssessmentForm assessment={editing} bank={bank} courseId={courseId} onSubmit={save} />
        </Modal>
      )}
      <ConfirmDialog open={!!confirm} {...(confirm || {})} confirmLabel="Confirm" onClose={() => setConfirm(null)} />
    </>
  );
}
