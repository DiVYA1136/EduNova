import { FileText } from "lucide-react";
import { useState } from "react";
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
import { MAX_MB, uploadProblem } from "../../utils/uploadLimits";
import { AttachmentList } from "../../components/assignments/Attachments";

function statusOf(a) {
  const s = a.my_submission;
  if (s?.status === "GRADED") return { label: `Graded ${Number(s.marks)}/${a.max_marks}`, tone: "green" };
  if (s) return { label: s.is_late ? "Submitted late" : "Submitted", tone: s.is_late ? "amber" : "blue" };
  if (new Date(a.due_at) < new Date()) return { label: a.allow_late ? "Overdue (late accepted)" : "Missed", tone: "red" };
  return { label: "Not submitted", tone: "slate" };
}

export default function StudentAssignments() {
  const toast = useToast();
  const { data, loading, error, reload } = useApi(assignmentService.mine);
  const [open, setOpen] = useState(null);
  const [text, setText] = useState("");
  const [file, setFile] = useState(null);
  const [formError, setFormError] = useState("");
  const [busy, setBusy] = useState(false);
  if (loading) return <Loader />;
  if (error) return <ErrorState message={error} onRetry={reload} />;

  const show = (a) => { setOpen(a); setText(a.my_submission?.text_answer || ""); setFile(null); setFormError(""); };
  const closed = open && !open.allow_late && new Date(open.due_at) < new Date();
  const locked = open?.my_submission?.status === "GRADED";
  const submit = async (e) => {
    e.preventDefault();
    if (!text.trim() && !file) return setFormError("Write an answer or attach a file.");
    const problem = file && uploadProblem([file]);
    if (problem) return setFormError(problem);
    setBusy(true); setFormError("");
    try { await assignmentService.submit(open.id, text, file); toast.success("Submitted"); setOpen(null); reload({ silent: true }); }
    catch (err) { setFormError(errorMessage(err)); } finally { setBusy(false); }
  };

  return (
    <>
      <PageHeader title="Assignments" subtitle="Coursework from your enrolled courses, soonest deadline first." />
      {data.length === 0 ? <EmptyState icon={FileText} title="No assignments" message="Assignments your instructors publish will appear here." /> : (
        <div className="card overflow-x-auto">
          <table className="min-w-full divide-y divide-cream-300">
            <thead className="table-head"><tr>{[["Assignment"], ["Course", "hidden sm:table-cell"], ["Deadline", "hidden md:table-cell"], ["Status"], [""]].map(([h, cls]) => <th key={h} className={`table-th ${cls || ""}`}>{h}</th>)}</tr></thead>
            <tbody className="divide-y divide-cream-200">
              {data.map((a) => { const st = statusOf(a); return (
                <tr key={a.id} className="hover:bg-cream-50/70">
                  <td className="table-td"><p className="font-semibold text-ink-900">{a.title}</p>
                    <p className="text-xs text-ink-500 sm:hidden">{a.course_code}</p>
                    <p className="text-xs text-ink-500 md:hidden">Due {fmtDateTime(a.due_at)}</p></td>
                  <td className="table-td hidden sm:table-cell">{a.course_code}</td>
                  <td className="table-td hidden md:table-cell whitespace-nowrap">{fmtDateTime(a.due_at)}</td>
                  <td className="table-td"><Badge tone={st.tone}>{st.label}</Badge></td>
                  <td className="table-td text-right"><button className="btn-secondary btn-sm" onClick={() => show(a)}>Open</button></td>
                </tr>
              ); })}
            </tbody>
          </table>
        </div>
      )}
      <Modal open={!!open} title={open?.title} onClose={() => setOpen(null)}
        footer={<><button className="btn-secondary" onClick={() => setOpen(null)}>Close</button>
          {!locked && !closed && <button className="btn-primary" form="sub-form" disabled={busy}>{busy ? "Submitting…" : open?.my_submission ? "Resubmit" : "Submit"}</button>}</>}>
        {open && <div className="space-y-4 text-sm">
          <p className="text-ink-500">{open.course_code} · due {fmtDateTime(open.due_at)} · out of {open.max_marks} · late submissions {open.allow_late ? "accepted (marked late)" : "not accepted"}</p>
          {open.description && <p className="text-ink-700">{open.description}</p>}
          {open.instructions && <div><p className="font-semibold text-ink-900">Instructions</p><p className="whitespace-pre-wrap text-ink-700">{open.instructions}</p></div>}
          {open.attachments?.length > 0 && <div><p className="mb-2 font-semibold text-ink-900">Resources from your instructor</p><AttachmentList assignment={open} /></div>}
          {open.my_submission?.status === "GRADED" && (
            <div className="rounded-xl border border-[#C7E5D0] bg-[#E6F4EA] p-3.5 text-[#1D6E42]"><p className="font-semibold">Marks: {Number(open.my_submission.marks)} / {open.max_marks}</p>{open.my_submission.feedback && <p className="mt-1 whitespace-pre-wrap">{open.my_submission.feedback}</p>}</div>
          )}
          {open.my_submission?.file_name && <p className="text-ink-500">Your file: {open.my_submission.file_name}</p>}
          {closed && !open.my_submission && <p className="rounded-xl bg-[#FCE8EA] px-3 py-2 text-[#B42336]">The deadline has passed and this assignment does not accept late submissions.</p>}
          {!locked && !closed && <form id="sub-form" onSubmit={submit} className="space-y-3" noValidate>
            <div><label className="label" htmlFor="s-text">Your answer</label><textarea id="s-text" className="input" rows={6} maxLength={50000} value={text} onChange={(e) => setText(e.target.value)} /></div>
            <div><label className="label" htmlFor="s-file">{open.my_submission?.file_name ? "Replace file (optional)" : "Attach a file (optional)"}</label><input id="s-file" type="file" className="input" accept=".pdf,.docx,.pptx,.txt,.md,.png,.jpg,.jpeg" onChange={(e) => setFile(e.target.files?.[0] || null)} /></div>
            <p className="text-xs text-ink-500">Files can be up to {MAX_MB} MB. You can resubmit until your work is graded.</p>
            {formError && <p className="rounded-xl bg-[#FCE8EA] px-3 py-2 text-sm text-[#B42336]">{formError}</p>}
          </form>}
        </div>}
      </Modal>
    </>
  );
}
