import { CheckCircle2, Dumbbell, XCircle } from "lucide-react";
import { useState } from "react";
import EmptyState from "../../components/common/EmptyState";
import ErrorState from "../../components/common/ErrorState";
import Loader from "../../components/common/Loader";
import PageHeader from "../../components/common/PageHeader";
import ProgressBar from "../../components/common/ProgressBar";
import CourseSelect from "../../components/courses/CourseSelect";
import { useToast } from "../../context/ToastContext";
import { useApi } from "../../hooks/useApi";
import { errorMessage } from "../../services/api";
import { courseService } from "../../services/courseService";
import { practiceService } from "../../services/practiceService";
import { OPTION_LABELS, fmtDateTime, fmtPct } from "../../utils/format";

/** Self-practice: pick a course (and topic), answer one question at a time, see the explanation at once. */
export default function Practice() {
  const toast = useToast();
  const courses = useApi(courseService.list);
  const history = useApi(practiceService.history);
  const [courseId, setCourseId] = useState(null);
  const [topics, setTopics] = useState(null);
  const [topic, setTopic] = useState("");
  const [count, setCount] = useState(5);
  const [session, setSession] = useState(null);
  const [index, setIndex] = useState(0);
  const [result, setResult] = useState(null); // answer feedback for the current question
  const [summary, setSummary] = useState(null);
  const [busy, setBusy] = useState(false);

  const chooseCourse = async (id) => {
    setCourseId(id); setTopic(""); setTopics(null);
    if (id) setTopics(await practiceService.topics(id).catch((e) => { toast.error(errorMessage(e)); return []; }));
  };
  const start = async () => {
    setBusy(true);
    try { setSession(await practiceService.start(courseId, topic, count)); setIndex(0); setResult(null); setSummary(null); }
    catch (e) { toast.error(errorMessage(e)); } finally { setBusy(false); }
  };
  const answer = async (option) => {
    if (result || busy) return;
    setBusy(true);
    try { setResult({ ...(await practiceService.answer(session.id, session.questions[index].id, option)), selected: option }); }
    catch (e) { toast.error(errorMessage(e)); } finally { setBusy(false); }
  };
  const next = async () => {
    if (index + 1 < session.questions.length) { setIndex(index + 1); setResult(null); return; }
    setBusy(true);
    try { setSummary(await practiceService.finish(session.id)); history.reload({ silent: true }); }
    catch (e) { toast.error(errorMessage(e)); } finally { setBusy(false); }
  };

  if (courses.loading) return <Loader />;
  if (courses.error) return <ErrorState message={courses.error} onRetry={courses.reload} />;

  if (session && !summary) {
    const q = session.questions[index];
    return (
      <>
        <PageHeader title="Practice" subtitle={`Question ${index + 1} of ${session.total}${session.topic ? ` · ${session.topic}` : ""} · not graded`}
          actions={<button className="btn-secondary" onClick={() => setSession(null)}>Quit</button>} />
        <div className="card mx-auto max-w-2xl p-6">
          <ProgressBar value={Math.round((100 * index) / session.total)} />
          <p className="mt-4 text-xs font-semibold uppercase tracking-wider text-brand-700">{q.topic} · {q.difficulty.toLowerCase()}</p>
          <p className="mt-1.5 whitespace-pre-wrap text-base font-medium text-ink-900">{q.text}</p>
          <div className="mt-4 space-y-2">
            {q.options.map((opt, i) => {
              const state = !result ? "" : i === result.correct_option ? "border-[#6BBF8E] bg-[#E6F4EA] text-[#1D6E42]" : i === result.selected ? "border-[#D97A87] bg-[#FCE8EA] text-[#B42336]" : "opacity-60";
              return (
                <button key={i} disabled={!!result || busy} onClick={() => answer(i)}
                  className={`flex w-full items-start gap-3 rounded-xl border border-cream-300 px-4 py-3 text-left text-sm transition hover:border-brand-400 hover:bg-cream-50 disabled:cursor-default ${state}`}>
                  <span className="font-semibold text-ink-500">{OPTION_LABELS[i]}.</span><span className="flex-1">{opt}</span>
                </button>
              );
            })}
          </div>
          {result && (
            <div className={`mt-4 rounded-xl p-4 text-sm ${result.correct ? "bg-[#E6F4EA] text-[#1D6E42]" : "bg-[#FCE8EA] text-[#B42336]"}`} aria-live="polite">
              <p className="flex items-center gap-2 font-semibold">{result.correct ? <CheckCircle2 className="h-4 w-4" /> : <XCircle className="h-4 w-4" />}
                {result.correct ? "Correct" : `Not quite: the answer is ${OPTION_LABELS[result.correct_option]}`}</p>
              {result.explanation && <p className="mt-1 whitespace-pre-wrap">{result.explanation}</p>}
              <p className="mt-2 text-xs opacity-80">Score so far: {result.score} / {result.answered}</p>
            </div>
          )}
          <div className="mt-4 flex justify-end">
            <button className="btn-primary" disabled={!result || busy} onClick={next}>{index + 1 < session.total ? "Next question" : "See my score"}</button>
          </div>
        </div>
      </>
    );
  }

  return (
    <>
      <PageHeader title="Practice" subtitle="Quiz yourself on questions from your courses. Practice scores are tracked here and never affect your grades." />
      {summary && (
        <div className="card mb-6 p-5">
          <p className="text-sm text-ink-500">Practice complete</p>
          <p className="font-display text-2xl font-bold text-ink-900">{summary.correct} / {summary.total} · {fmtPct(summary.percentage)}</p>
          <button className="btn-secondary btn-sm mt-3" onClick={() => { setSummary(null); setSession(null); }}>Practise again</button>
        </div>
      )}
      {courses.data.length === 0 ? <EmptyState icon={Dumbbell} title="No courses yet" message="Once you are enrolled in a course you can practise its questions here." /> : (
        <div className="card mb-6 grid gap-4 p-5 sm:grid-cols-4 sm:items-end">
          <div className="sm:col-span-2"><CourseSelect courses={courses.data} value={courseId} onChange={chooseCourse} /></div>
          <div><label className="label" htmlFor="p-topic">Topic</label>
            <select id="p-topic" className="input" value={topic} disabled={!topics} onChange={(e) => setTopic(e.target.value)}>
              <option value="">All topics</option>
              {(topics || []).map((t) => <option key={t.topic} value={t.topic}>{t.topic} ({t.questions})</option>)}
            </select></div>
          <div><label className="label" htmlFor="p-count">Questions</label>
            <select id="p-count" className="input" value={count} onChange={(e) => setCount(Number(e.target.value))}>
              {[5, 10, 15, 20].map((n) => <option key={n} value={n}>{n}</option>)}
            </select></div>
          {topics && topics.length === 0 && <p className="text-sm text-ink-500 sm:col-span-4">This course has no questions to practise yet.</p>}
          <div className="sm:col-span-4"><button className="btn-primary" disabled={!courseId || !topics?.length || busy} onClick={start}><Dumbbell className="h-4 w-4" /> Start practice</button></div>
        </div>
      )}
      <h2 className="mb-3 font-display text-sm font-bold text-ink-900">Your practice history</h2>
      {history.loading ? <Loader /> : history.error ? <ErrorState message={history.error} onRetry={history.reload} /> : history.data.sessions.length === 0 ? (
        <p className="text-sm text-ink-500">No finished practice sessions yet.</p>
      ) : (
        <>
          <p className="mb-3 text-sm text-ink-700">{history.data.summary.sessions} {history.data.summary.sessions === 1 ? "session" : "sessions"} · {history.data.summary.correct}/{history.data.summary.questions} correct · average {fmtPct(history.data.summary.average_percentage)}</p>
          <div className="card overflow-x-auto">
            <table className="min-w-full divide-y divide-cream-300">
              <thead className="table-head"><tr>{[["Finished"], ["Course", "hidden sm:table-cell"], ["Topic", "hidden md:table-cell"], ["Score"]].map(([h, cls]) => <th key={h} className={`table-th ${cls || ""}`}>{h}</th>)}</tr></thead>
              <tbody className="divide-y divide-cream-200">
                {history.data.sessions.map((s) => (
                  <tr key={s.id} className="hover:bg-cream-50/70"><td className="table-td"><p className="whitespace-nowrap">{fmtDateTime(s.completed_at)}</p>
                    <p className="text-xs text-ink-500 md:hidden"><span className="sm:hidden">{s.course_code} · </span>{s.topic || "All topics"}</p></td>
                    <td className="table-td hidden sm:table-cell">{s.course_code}</td>
                    <td className="table-td hidden md:table-cell">{s.topic || "All topics"}</td><td className="table-td font-semibold text-ink-900">{s.correct}/{s.total} ({fmtPct(s.percentage)})</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </>
  );
}
