import { useEffect, useState } from "react";
import { BookOpen, CheckCircle2, Sparkles } from "lucide-react";
import Badge from "../../components/common/Badge";
import EmptyState from "../../components/common/EmptyState";
import ErrorState from "../../components/common/ErrorState";
import Loader from "../../components/common/Loader";
import PageHeader from "../../components/common/PageHeader";
import CourseSelect from "../../components/courses/CourseSelect";
import { useToast } from "../../context/ToastContext";
import { useApi } from "../../hooks/useApi";
import { useCourseParam } from "../../hooks/useCourseParam";
import { errorMessage } from "../../services/api";
import { answerReviewService } from "../../services/answerReviewService";
import { courseService } from "../../services/courseService";
import { fmtDateTime } from "../../utils/format";
import { TYPE_LABELS } from "../../utils/questions";

function MarkCard({ item, onMarked }) {
  const toast = useToast();
  const [marks, setMarks] = useState(item.awarded_marks ?? item.ai_suggested_marks ?? "");
  const [feedback, setFeedback] = useState(item.feedback || item.ai_feedback || "");
  const [ai, setAi] = useState({ marks: item.ai_suggested_marks, feedback: item.ai_feedback });
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  useEffect(() => { setError(""); }, [marks]);

  const suggest = async () => {
    setBusy("ai"); setError("");
    try {
      const r = await answerReviewService.suggest(item.answer_id);
      setAi({ marks: r.ai_suggested_marks, feedback: r.ai_feedback });
      if (marks === "") setMarks(r.ai_suggested_marks);
      if (!feedback) setFeedback(r.ai_feedback);
    } catch (e) { setError(errorMessage(e)); } finally { setBusy(""); }
  };
  const save = async (e) => {
    e.preventDefault();
    const n = Number(marks);
    if (marks === "" || !Number.isInteger(n) || n < 0 || n > item.max_marks) return setError(`Enter whole marks from 0 to ${item.max_marks}.`);
    setBusy("save");
    try {
      const r = await answerReviewService.mark(item.answer_id, n, feedback.trim());
      toast.success(r.result_final ? `Marked — ${item.student_name}'s result is now final (${r.percentage}%)` : "Marked");
      onMarked();
    } catch (err) { setError(errorMessage(err)); } finally { setBusy(""); }
  };
  const code = item.question_type === "CODING";
  return (
    <article className="card p-5">
      <div className="mb-2 flex flex-wrap items-center gap-1.5 text-xs text-ink-500">
        <Badge tone="blue">{TYPE_LABELS[item.question_type]}</Badge>
        <span className="font-semibold text-ink-900">{item.student_name}</span>
        <span>· {item.assessment_title} · {item.topic} · submitted {fmtDateTime(item.submitted_at)}</span>
        {item.review_status === "REVIEWED" && <Badge tone="green">marked</Badge>}
      </div>
      <p className="whitespace-pre-wrap text-sm font-medium text-ink-900">{item.question_text}</p>
      <div className="mt-3 grid gap-3 lg:grid-cols-2">
        <div>
          <p className="mb-1 text-xs font-semibold text-ink-500">Student’s answer{code && item.language ? ` (${item.language})` : ""}</p>
          <pre className={`max-h-80 overflow-auto whitespace-pre-wrap rounded-xl bg-cream-100 p-3 text-ink-900 ${code ? "font-mono text-xs" : "font-sans text-sm"}`}>{item.text_answer}</pre>
        </div>
        <div>
          <p className="mb-1 text-xs font-semibold text-ink-500">{code ? "Reference solution" : "Model answer"}</p>
          <pre className={`max-h-80 overflow-auto whitespace-pre-wrap rounded-xl bg-[#E6F4EA] p-3 text-[#1D6E42] ${code ? "font-mono text-xs" : "font-sans text-sm"}`}>{item.model_answer}</pre>
        </div>
      </div>
      {ai.marks != null && (
        <p className="mt-3 rounded-xl bg-brand-50 px-3.5 py-2.5 text-sm text-brand-900">
          <span className="font-semibold">AI suggestion: {ai.marks} / {item.max_marks}.</span> {ai.feedback}
          <span className="block text-xs text-brand-700">A suggestion only — you decide the marks. Code is read, not run.</span>
        </p>
      )}
      <form onSubmit={save} className="mt-3 flex flex-wrap items-end gap-3" noValidate>
        <div><label className="label" htmlFor={`m-${item.answer_id}`}>Marks (0–{item.max_marks})</label>
          <input id={`m-${item.answer_id}`} type="number" min={0} max={item.max_marks} className="input w-28" value={marks}
            onChange={(e) => setMarks(e.target.value === "" ? "" : Number(e.target.value))} /></div>
        <div className="min-w-[14rem] flex-1"><label className="label" htmlFor={`f-${item.answer_id}`}>Feedback for the student (optional)</label>
          <input id={`f-${item.answer_id}`} className="input" maxLength={3000} value={feedback} onChange={(e) => setFeedback(e.target.value)} /></div>
        <button type="button" className="btn-secondary" disabled={!!busy} onClick={suggest}>
          <Sparkles className="h-4 w-4" /> {busy === "ai" ? "Asking AI…" : "AI suggestion"}</button>
        <button type="submit" className="btn-primary" disabled={!!busy}>{busy === "save" ? "Saving…" : item.review_status === "REVIEWED" ? "Update marks" : "Save marks"}</button>
      </form>
      {error && <p className="mt-2 rounded-xl bg-[#FCE8EA] px-3 py-2 text-sm text-[#B42336]" role="alert">{error}</p>}
    </article>
  );
}

/** Descriptive and coding answers waiting for the instructor's marks. */
export default function AnswerReview() {
  const courses = useApi(courseService.list);
  const [courseId, setCourseId] = useCourseParam(courses.data);
  const [showMarked, setShowMarked] = useState(false);
  const queue = useApi(() => (courseId ? answerReviewService.queue(courseId, { includeReviewed: showMarked }) : Promise.resolve([])),
    [courseId, showMarked]);

  if (courses.loading) return <Loader />;
  if (courses.error) return <ErrorState message={courses.error} onRetry={courses.reload} />;
  if (!courses.data.length) return <EmptyState icon={BookOpen} title="No courses assigned" />;
  const items = queue.data || [];
  return (
    <>
      <PageHeader title="Review written answers"
        subtitle="Mark descriptive and coding answers. A student's result becomes final once all their answers are marked." />
      <div className="mb-4 flex flex-wrap items-end gap-4">
        <CourseSelect courses={courses.data} value={courseId} onChange={setCourseId} />
        <label className="flex items-center gap-2 text-sm text-ink-700">
          <input type="checkbox" checked={showMarked} onChange={(e) => setShowMarked(e.target.checked)} /> Also show answers already marked
        </label>
      </div>
      {queue.loading ? <Loader /> : queue.error ? <ErrorState message={queue.error} onRetry={queue.reload} /> : !items.length ? (
        <EmptyState icon={CheckCircle2} title="No answers waiting for marks" message="Descriptive and coding answers appear here after students submit." />
      ) : (
        <div className="space-y-3">
          <p className="text-sm text-ink-500">{items.filter((x) => x.review_status === "PENDING").length} waiting for marks</p>
          {items.map((x) => <MarkCard key={x.answer_id} item={x} onMarked={() => queue.reload({ silent: true })} />)}
        </div>
      )}
    </>
  );
}
