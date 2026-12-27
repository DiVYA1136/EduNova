import { useState } from "react";
import { Link } from "react-router-dom";
import { BookOpen, CheckCircle2 } from "lucide-react";
import ConfirmDialog from "../../components/common/ConfirmDialog";
import EmptyState from "../../components/common/EmptyState";
import ErrorState from "../../components/common/ErrorState";
import Loader from "../../components/common/Loader";
import Modal from "../../components/common/Modal";
import PageHeader from "../../components/common/PageHeader";
import CourseSelect from "../../components/courses/CourseSelect";
import QuestionEditDialog from "../../components/questions/QuestionEditDialog";
import QuestionHistoryDialog from "../../components/questions/QuestionHistoryDialog";
import QuestionPreview from "../../components/questions/QuestionPreview";
import { useToast } from "../../context/ToastContext";
import { useApi } from "../../hooks/useApi";
import { useCourseParam } from "../../hooks/useCourseParam";
import { errorMessage } from "../../services/api";
import { courseService } from "../../services/courseService";
import { questionService } from "../../services/questionService";

/** Drafts (generated questions) and rejected questions waiting for a decision. */
export default function QuestionReview() {
  const toast = useToast();
  const courses = useApi(courseService.list);
  const [courseId, setCourseId] = useCourseParam(courses.data);
  const [view, setView] = useState("DRAFT");
  const list = useApi(() => (courseId ? questionService.list(courseId, { status: view }) : Promise.resolve([])), [courseId, view]);
  const [selected, setSelected] = useState([]);
  const [busyId, setBusyId] = useState(null);
  const [editing, setEditing] = useState(null);
  const [history, setHistory] = useState(null);
  const [deleting, setDeleting] = useState(null);
  const [rejecting, setRejecting] = useState(null); // { ids: [...] }
  const [reason, setReason] = useState("");

  const refresh = () => { setSelected([]); return list.reload({ silent: true }); };
  const run = async (id, fn, done) => {
    setBusyId(id);
    try { await fn(); toast.success(done); await refresh(); }
    catch (e) { toast.error(errorMessage(e)); }
    finally { setBusyId(null); }
  };
  const approve = (ids) => run(ids.length === 1 ? ids[0] : "bulk",
    () => (ids.length === 1 ? questionService.approve(ids[0]) : questionService.bulkReview(ids, "approve")),
    ids.length === 1 ? "Question approved" : `${ids.length} questions approved`);
  const confirmReject = async () => {
    const ids = rejecting.ids;
    await run(ids.length === 1 ? ids[0] : "bulk",
      () => (ids.length === 1 ? questionService.reject(ids[0], reason) : questionService.bulkReview(ids, "reject", reason)),
      ids.length === 1 ? "Question rejected" : `${ids.length} questions rejected`);
    setRejecting(null); setReason("");
  };

  if (courses.loading) return <Loader />;
  if (courses.error) return <ErrorState message={courses.error} onRetry={courses.reload} />;
  if (!courses.data.length) return <EmptyState icon={BookOpen} title="No courses assigned" />;
  const items = list.data || [];
  const allSelected = items.length > 0 && selected.length === items.length;
  return (
    <>
      <PageHeader title="Question review"
        subtitle="Check each generated question. Edit, regenerate or delete it, then approve it for use in assessments or reject it." />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <CourseSelect courses={courses.data} value={courseId} onChange={(id) => { setSelected([]); setCourseId(id); }} />
        <div className="flex rounded-xl border border-cream-300 bg-white p-1 text-sm shadow-sm" role="tablist" aria-label="Which questions">
          {[["DRAFT", "Waiting for review"], ["REJECTED", "Rejected"]].map(([v, label]) => (
            <button key={v} role="tab" aria-selected={view === v} className={`rounded-lg px-3.5 py-1.5 font-medium transition ${view === v ? "bg-brand-900 text-white shadow-sm" : "text-ink-700 hover:bg-cream-100"}`}
              onClick={() => { setSelected([]); setView(v); }}>{label}</button>
          ))}
        </div>
      </div>
      {items.length > 0 && (
        <div className="mb-3 flex flex-wrap items-center gap-2 rounded-xl border border-cream-300 bg-cream-100 px-3.5 py-2.5 text-sm">
          <label className="flex items-center gap-2 font-medium text-ink-900"><input type="checkbox" checked={allSelected}
            onChange={(e) => setSelected(e.target.checked ? items.map((q) => q.id) : [])} /> Select all ({items.length})</label>
          <span className="text-ink-500">{selected.length} selected</span>
          <button className="btn-primary btn-sm" disabled={!selected.length || busyId === "bulk"} onClick={() => approve(selected)}>Approve selected</button>
          {view === "DRAFT" && <button className="btn-secondary btn-sm" disabled={!selected.length || busyId === "bulk"} onClick={() => setRejecting({ ids: selected })}>Reject selected</button>}
        </div>
      )}
      {list.loading ? <Loader /> : list.error ? <ErrorState message={list.error} onRetry={list.reload} /> : !items.length ? (
        <EmptyState icon={CheckCircle2} title={view === "DRAFT" ? "Nothing waiting for review" : "No rejected questions"}
          message={view === "DRAFT" ? "Generated questions appear here as drafts." : undefined}
          action={view === "DRAFT" && <Link className="btn-primary btn-sm" to={`/instructor/question-generator?course=${courseId}`}>Generate questions</Link>} />
      ) : (
        <div className="space-y-3">
          {items.map((q, i) => (
            <QuestionPreview key={q.id} q={q} index={i + 1} selectable selected={selected.includes(q.id)}
              onSelect={(on) => setSelected((s) => (on ? [...s, q.id] : s.filter((x) => x !== q.id)))}>
              <button className="btn-primary btn-sm" disabled={busyId === q.id} onClick={() => approve([q.id])}>Approve</button>
              {view === "DRAFT" && <button className="btn-secondary btn-sm" disabled={busyId === q.id} onClick={() => setRejecting({ ids: [q.id] })}>Reject</button>}
              <button className="btn-secondary btn-sm" disabled={busyId === q.id} onClick={() => setEditing(q)}>Edit</button>
              <button className="btn-secondary btn-sm" disabled={busyId === q.id}
                onClick={() => run(q.id, () => questionService.regenerate(q.id), "Question regenerated")}>
                {busyId === q.id ? "Working…" : "Regenerate"}</button>
              <button className="btn-ghost btn-sm" onClick={() => setHistory(q)}>History</button>
              <button className="btn-ghost btn-sm text-[#B42336]" disabled={busyId === q.id} onClick={() => setDeleting(q)}>Delete</button>
            </QuestionPreview>
          ))}
        </div>
      )}

      <QuestionEditDialog question={editing} onClose={() => setEditing(null)} onSave={async (payload) => {
        try { await questionService.update(editing.id, payload); } catch (e) { throw new Error(errorMessage(e)); }
        toast.success("Question updated"); setEditing(null); refresh();
      }} />
      <QuestionHistoryDialog question={history} onClose={() => setHistory(null)} />
      <ConfirmDialog open={!!deleting} danger title="Delete question" confirmLabel="Delete"
        message={`Delete this question permanently? “${deleting?.text?.slice(0, 80) ?? ""}”`}
        onClose={() => setDeleting(null)}
        onConfirm={async () => {
          try { await questionService.remove(deleting.id); toast.success("Question deleted"); refresh(); }
          catch (e) { toast.error(errorMessage(e)); }
        }} />
      <Modal open={!!rejecting} size="sm" title={rejecting?.ids.length > 1 ? `Reject ${rejecting.ids.length} questions` : "Reject question"}
        onClose={() => { setRejecting(null); setReason(""); }}
        footer={<>
          <button className="btn-secondary" onClick={() => { setRejecting(null); setReason(""); }}>Cancel</button>
          <button className="btn-danger" disabled={busyId !== null} onClick={confirmReject}>Reject</button>
        </>}>
        <label className="label" htmlFor="reject-reason">Reason (optional, kept in the question history)</label>
        <textarea id="reject-reason" className="input" rows={3} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} />
      </Modal>
    </>
  );
}
