import { ArrowLeft, Download, Inbox } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import Badge from "../../components/common/Badge";
import EmptyState from "../../components/common/EmptyState";
import ErrorState from "../../components/common/ErrorState";
import Loader from "../../components/common/Loader";
import Modal from "../../components/common/Modal";
import PageHeader from "../../components/common/PageHeader";
import { useToast } from "../../context/ToastContext";
import { useApi } from "../../hooks/useApi";
import { errorMessage } from "../../services/api";
import { assignmentService } from "../../services/assignmentService";
import { fmtDateTime } from "../../utils/format";

export default function AssignmentSubmissions() {
  const { id } = useParams();
  const toast = useToast();
  const { data, loading, error, reload } = useApi(() => Promise.all([assignmentService.get(id), assignmentService.submissions(id)]), [id]);
  const [grading, setGrading] = useState(null); // {sub, marks, feedback}
  const [formError, setFormError] = useState("");
  const [busy, setBusy] = useState(false);
  if (loading) return <Loader />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  const [a, subs] = data;
  const save = async (e) => {
    e.preventDefault();
    const m = Number(grading.marks);
    if (grading.marks === "" || Number.isNaN(m) || m < 0 || m > a.max_marks) return setFormError(`Marks must be between 0 and ${a.max_marks}.`);
    setBusy(true); setFormError("");
    try { await assignmentService.grade(grading.sub.id, m, grading.feedback); toast.success("Graded; the student was notified"); setGrading(null); reload({ silent: true }); }
    catch (err) { setFormError(errorMessage(err)); } finally { setBusy(false); }
  };
  return (
    <>
      <Link to={`/instructor/assignments?course=${a.course_id}`} className="mb-3 inline-flex items-center gap-1 text-sm font-medium text-ink-500 hover:text-brand-800"><ArrowLeft className="h-4 w-4" /> Assignments</Link>
      <PageHeader title={a.title} subtitle={`${a.course_code} · due ${fmtDateTime(a.due_at)} · out of ${a.max_marks} · late submissions ${a.allow_late ? "accepted" : "not accepted"}`} />
      {subs.length === 0 ? <EmptyState icon={Inbox} title="No submissions yet" message="Submissions appear here as students hand in their work." /> : (
        <div className="space-y-3">
          {subs.map((s) => (
            <div key={s.id} className="card p-5">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div><p className="font-semibold text-ink-900">{s.student_name}</p><p className="text-xs text-ink-500">{s.student_email} · submitted {fmtDateTime(s.submitted_at)}</p></div>
                <div className="flex items-center gap-2">
                  {s.is_late && <Badge tone="amber">LATE</Badge>}
                  <Badge tone={s.status === "GRADED" ? "green" : "blue"}>{s.status === "GRADED" ? `GRADED ${Number(s.marks)}/${a.max_marks}` : "SUBMITTED"}</Badge>
                  <button className="btn-primary btn-sm" onClick={() => { setFormError(""); setGrading({ sub: s, marks: s.marks ?? "", feedback: s.feedback }); }}>{s.status === "GRADED" ? "Regrade" : "Grade"}</button>
                </div>
              </div>
              {s.text_answer && <p className="mt-3 whitespace-pre-wrap break-words rounded-xl bg-cream-100 p-3 text-sm text-ink-700">{s.text_answer}</p>}
              {s.file_name && <button className="btn-secondary btn-sm mt-3" onClick={() => assignmentService.downloadSubmission(s).catch((err) => toast.error(errorMessage(err)))}><Download className="h-4 w-4" /> {s.file_name}</button>}
              {s.feedback && <p className="mt-3 text-sm text-ink-700"><span className="font-semibold">Feedback:</span> {s.feedback}</p>}
            </div>
          ))}
        </div>
      )}
      <Modal open={!!grading} title={`Grade · ${grading?.sub.student_name}`} onClose={() => setGrading(null)}
        footer={<><button className="btn-secondary" onClick={() => setGrading(null)}>Cancel</button><button className="btn-primary" form="grade-form" disabled={busy}>{busy ? "Saving…" : "Save grade"}</button></>}>
        {grading && <form id="grade-form" onSubmit={save} className="space-y-4" noValidate>
          <div><label className="label" htmlFor="g-marks">Marks (out of {a.max_marks})</label><input id="g-marks" className="input w-40" type="number" min={0} max={a.max_marks} step="0.5" value={grading.marks} onChange={(e) => setGrading({ ...grading, marks: e.target.value })} /></div>
          <div><label className="label" htmlFor="g-fb">Feedback</label><textarea id="g-fb" className="input" rows={4} maxLength={10000} value={grading.feedback} onChange={(e) => setGrading({ ...grading, feedback: e.target.value })} /></div>
          {formError && <p className="rounded-xl bg-[#FCE8EA] px-3 py-2 text-sm text-[#B42336]">{formError}</p>}
        </form>}
      </Modal>
    </>
  );
}
