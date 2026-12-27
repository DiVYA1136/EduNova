import { Eye, EyeOff, FileText, Pencil, Plus, Trash2, Users } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import Badge from "../../components/common/Badge";
import ConfirmDialog from "../../components/common/ConfirmDialog";
import EmptyState from "../../components/common/EmptyState";
import ErrorState from "../../components/common/ErrorState";
import Loader from "../../components/common/Loader";
import Modal from "../../components/common/Modal";
import PageHeader from "../../components/common/PageHeader";
import { AttachmentList, AttachmentPicker } from "../../components/assignments/Attachments";
import CourseSelect from "../../components/courses/CourseSelect";
import { useToast } from "../../context/ToastContext";
import { useApi } from "../../hooks/useApi";
import { useCourseParam } from "../../hooks/useCourseParam";
import { errorMessage } from "../../services/api";
import { assignmentService } from "../../services/assignmentService";
import { courseService } from "../../services/courseService";
import { fmtDateTime, fromLocalInput, toLocalInput } from "../../utils/format";

const noAttach = () => ({ files: [], links: [] });
const blank = () => ({ title: "", description: "", instructions: "", due_at: "", max_marks: 100, allow_late: false, is_published: true });

export default function InstructorAssignments() {
  const toast = useToast();
  const courses = useApi(courseService.list);
  const [courseId, setCourseId] = useCourseParam(courses.data);
  const list = useApi(() => (courseId ? assignmentService.list(courseId) : Promise.resolve([])), [courseId]);
  const [editing, setEditing] = useState(null); // null | {form, id?, assignment?}
  const [attach, setAttach] = useState(noAttach()); // files and links chosen but not uploaded yet
  const [attachBusy, setAttachBusy] = useState(false);
  const [formError, setFormError] = useState("");
  const [busy, setBusy] = useState(false);
  const [toDelete, setToDelete] = useState(null);

  const save = async (e) => {
    e.preventDefault();
    const f = editing.form;
    if (!f.title.trim()) return setFormError("Title is required.");
    if (!f.due_at) return setFormError("Set a deadline.");
    const marks = Number(f.max_marks);
    if (!Number.isInteger(marks) || marks < 1 || marks > 1000) return setFormError("Maximum marks: a whole number from 1 to 1000.");
    setBusy(true); setFormError("");
    const fields = { ...f, title: f.title.trim(), max_marks: marks, due_at: fromLocalInput(f.due_at) };
    try {
      if (editing.id) {
        await assignmentService.update(editing.id, fields);
        if (attach.files.length || attach.links.length) await assignmentService.addAttachments(editing.id, attach.files, attach.links);
      } else await assignmentService.create(courseId, fields, attach.files, attach.links);
      toast.success(editing.id ? "Assignment updated" : f.is_published ? "Assignment published; students were notified" : "Assignment saved as draft");
      setEditing(null); setAttach(noAttach());
      list.reload({ silent: true });
    } catch (err) { setFormError(errorMessage(err)); } finally { setBusy(false); }
  };
  const refreshEditing = async () => {
    try {
      const a = await assignmentService.get(editing.id);
      setEditing((e) => (e ? { ...e, assignment: a } : e));
      list.reload({ silent: true });
    } catch (err) { toast.error(errorMessage(err)); }
  };
  const uploadNow = async () => {
    setAttachBusy(true); setFormError("");
    try {
      const a = await assignmentService.addAttachments(editing.id, attach.files, attach.links);
      setEditing((e) => ({ ...e, assignment: a })); setAttach(noAttach());
      toast.success("Attachments added"); list.reload({ silent: true });
    } catch (err) { setFormError(errorMessage(err)); } finally { setAttachBusy(false); }
  };
  const togglePublish = async (a) => {
    try { await assignmentService.update(a.id, { is_published: !a.is_published }); list.reload({ silent: true }); }
    catch (err) { toast.error(errorMessage(err)); }
  };

  if (courses.loading) return <Loader />;
  if (courses.error) return <ErrorState message={courses.error} onRetry={courses.reload} />;
  const set = (k, v) => setEditing({ ...editing, form: { ...editing.form, [k]: v } });
  return (
    <>
      <PageHeader title="Assignments" subtitle="Set coursework with a deadline, collect submissions and grade them."
        actions={<button className="btn-primary" disabled={!courseId} onClick={() => { setFormError(""); setAttach(noAttach()); setEditing({ form: blank() }); }}><Plus className="h-4 w-4" /> New assignment</button>} />
      <div className="mb-4"><CourseSelect courses={courses.data} value={courseId} onChange={setCourseId} /></div>
      {!courseId ? <EmptyState icon={FileText} title="Choose a course" message="Pick one of your courses to see its assignments." /> :
        list.loading ? <Loader /> : list.error ? <ErrorState message={list.error} onRetry={list.reload} /> : list.data.length === 0 ? (
          <EmptyState icon={FileText} title="No assignments yet" message="Create the first assignment for this course." />
        ) : (
          <div className="card overflow-x-auto">
            <table className="min-w-full divide-y divide-cream-300">
              <thead className="table-head"><tr>{[["Title"], ["Deadline", "hidden md:table-cell"], ["Marks", "hidden lg:table-cell"], ["Late", "hidden lg:table-cell"], ["Submissions", "hidden sm:table-cell"], ["Status"], [""]].map(([h, cls]) => <th key={h} className={`table-th ${cls || ""}`}>{h}</th>)}</tr></thead>
              <tbody className="divide-y divide-cream-200">
                {list.data.map((a) => (
                  <tr key={a.id} className="hover:bg-cream-50/70">
                    <td className="table-td"><p className="font-semibold text-ink-900">{a.title}</p>{a.attachments?.length > 0 && <p className="text-xs text-ink-500">{a.attachments.length} attachment{a.attachments.length === 1 ? "" : "s"}: {a.attachments.map((x) => x.file_name || x.title).join(", ")}</p>}
                      <p className="text-xs text-ink-500 md:hidden">Due {fmtDateTime(a.due_at)}</p>
                      <p className="text-xs text-ink-500 sm:hidden">{a.submission_count} submitted ({a.graded_count} graded)</p></td>
                    <td className="table-td hidden md:table-cell whitespace-nowrap">{fmtDateTime(a.due_at)}</td>
                    <td className="table-td hidden lg:table-cell">{a.max_marks}</td>
                    <td className="table-td hidden lg:table-cell">{a.allow_late ? "Accepted" : "Not accepted"}</td>
                    <td className="table-td hidden sm:table-cell">{a.submission_count} ({a.graded_count} graded)</td>
                    <td className="table-td"><Badge>{a.is_published ? "PUBLISHED" : "DRAFT"}</Badge></td>
                    <td className="table-td text-right">
                      <div className="flex flex-col items-end sm:flex-row sm:justify-end">
                      <Link className="btn-ghost btn-sm" to={`/instructor/assignments/${a.id}`} title="Submissions and grading"><Users className="h-4 w-4" /></Link>
                      <button className="btn-ghost btn-sm" title={a.is_published ? "Unpublish" : "Publish"} aria-label={a.is_published ? `Unpublish ${a.title}` : `Publish ${a.title}`} onClick={() => togglePublish(a)}>{a.is_published ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}</button>
                      <button className="btn-ghost btn-sm" aria-label={`Edit ${a.title}`} onClick={() => { setFormError(""); setAttach(noAttach()); setEditing({ id: a.id, assignment: a, form: { title: a.title, description: a.description, instructions: a.instructions, due_at: toLocalInput(a.due_at), max_marks: a.max_marks, allow_late: a.allow_late, is_published: a.is_published } }); }}><Pencil className="h-4 w-4" /></button>
                      <button className="btn-ghost btn-sm text-[#B42336]" aria-label={`Delete ${a.title}`} onClick={() => setToDelete(a)}><Trash2 className="h-4 w-4" /></button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

      <Modal open={!!editing} size="lg" title={editing?.id ? "Edit assignment" : "New assignment"} onClose={() => setEditing(null)}
        footer={<><button className="btn-secondary" onClick={() => setEditing(null)}>Cancel</button><button className="btn-primary" form="asg-form" disabled={busy}>{busy ? "Saving…" : "Save"}</button></>}>
        {editing && <form id="asg-form" onSubmit={save} className="space-y-4" noValidate>
          <div><label className="label" htmlFor="a-title">Title</label><input id="a-title" className="input" maxLength={200} value={editing.form.title} onChange={(e) => set("title", e.target.value)} /></div>
          <div><label className="label" htmlFor="a-desc">Description</label><textarea id="a-desc" className="input" rows={2} value={editing.form.description} onChange={(e) => set("description", e.target.value)} /></div>
          <div><label className="label" htmlFor="a-ins">Instructions</label><textarea id="a-ins" className="input" rows={4} value={editing.form.instructions} onChange={(e) => set("instructions", e.target.value)} /></div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div><label className="label" htmlFor="a-due">Deadline</label><input id="a-due" className="input" type="datetime-local" value={editing.form.due_at} onChange={(e) => set("due_at", e.target.value)} /></div>
            <div><label className="label" htmlFor="a-marks">Maximum marks</label><input id="a-marks" className="input" type="number" min={1} max={1000} value={editing.form.max_marks} onChange={(e) => set("max_marks", e.target.value)} /></div>
          </div>
          <section className="space-y-2">
            <h3 className="font-display text-sm font-bold text-ink-900">Attachments (optional)</h3>
            {editing.id && <AttachmentList assignment={editing.assignment} canRemove onRemoved={refreshEditing} />}
            <AttachmentPicker idPrefix="a-att" value={attach} onChange={setAttach}
              existingFiles={editing.id ? (editing.assignment?.attachments || []).filter((x) => x.kind === "FILE").length : 0} />
            {editing.id && (attach.files.length > 0 || attach.links.length > 0) && (
              <button type="button" className="btn-secondary btn-sm" disabled={attachBusy} onClick={uploadNow}>{attachBusy ? "Uploading…" : "Upload now"}</button>
            )}
          </section>
          <label className="flex items-center gap-2 text-sm text-ink-700"><input type="checkbox" checked={editing.form.allow_late} onChange={(e) => set("allow_late", e.target.checked)} /> Accept late submissions (marked as late)</label>
          <label className="flex items-center gap-2 text-sm text-ink-700"><input type="checkbox" checked={editing.form.is_published} onChange={(e) => set("is_published", e.target.checked)} /> Published (visible to enrolled students)</label>
          {formError && <p className="rounded-xl bg-[#FCE8EA] px-3 py-2 text-sm text-[#B42336]">{formError}</p>}
        </form>}
      </Modal>

      <ConfirmDialog open={!!toDelete} danger confirmLabel="Delete" title="Delete assignment?"
        message={`"${toDelete?.title}" will be deleted. Assignments that already have submissions cannot be deleted; unpublish them instead.`}
        onClose={() => setToDelete(null)}
        onConfirm={async () => { try { await assignmentService.remove(toDelete.id); toast.success("Assignment deleted"); list.reload({ silent: true }); } catch (err) { toast.error(errorMessage(err)); } }} />
    </>
  );
}
