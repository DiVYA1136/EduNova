import { useState } from "react";
import { Link } from "react-router-dom";
import { BookOpen, Sparkles } from "lucide-react";
import EmptyState from "../../components/common/EmptyState";
import ErrorState from "../../components/common/ErrorState";
import Loader from "../../components/common/Loader";
import PageHeader from "../../components/common/PageHeader";
import CourseSelect from "../../components/courses/CourseSelect";
import QuestionPreview from "../../components/questions/QuestionPreview";
import { useApi } from "../../hooks/useApi";
import { useCourseParam } from "../../hooks/useCourseParam";
import { errorMessage } from "../../services/api";
import { courseService } from "../../services/courseService";
import { materialService } from "../../services/materialService";
import { questionService } from "../../services/questionService";
import { DIFFICULTIES, DIFFICULTY_LABELS, QUESTION_TYPES, TYPE_LABELS } from "../../utils/questions";

const READABLE = /\.(pdf|docx|pptx|txt|md)$/i;

export default function QuestionGenerator() {
  const courses = useApi(courseService.list);
  const [courseId, setCourseId] = useCourseParam(courses.data);
  const materials = useApi(() => (courseId ? materialService.list(courseId) : Promise.resolve([])), [courseId]);
  const [form, setForm] = useState({ topic: "", question_type: "MULTIPLE_CHOICE", difficulty: "EASY", count: 5, source_url: "" });
  const [picked, setPicked] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);
  const set = (patch) => setForm((f) => ({ ...f, ...patch }));

  const changeCourse = (id) => { setCourseId(id); setPicked([]); setResult(null); };
  const toggle = (id) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : p.length < 10 ? [...p, id] : p));

  const submit = async (e) => {
    e.preventDefault();
    const count = Number(form.count);
    if (form.topic.trim().length < 2) return setError("Enter a topic (at least 2 characters).");
    if (!Number.isInteger(count) || count < 1 || count > 20) return setError("Number of questions must be 1 to 20.");
    if (form.source_url.trim() && !/^https?:\/\//i.test(form.source_url.trim())) return setError("The link must start with http:// or https://.");
    setBusy(true); setError(""); setResult(null);
    try {
      const r = await questionService.generate({
        course_id: courseId, topic: form.topic.trim(), question_type: form.question_type, difficulty: form.difficulty, count,
        material_ids: picked, source_url: form.source_url.trim() || null, save: true,
      });
      setResult({ ...r, requested: count });
    } catch (err) {
      setError(errorMessage(err, "Generation failed"));
    } finally {
      setBusy(false);
    }
  };

  if (courses.loading) return <Loader />;
  if (courses.error) return <ErrorState message={courses.error} onRetry={courses.reload} />;
  if (!courses.data.length) return <EmptyState icon={BookOpen} title="No courses assigned" />;
  return (
    <>
      <PageHeader title="AI question generator"
        subtitle="Generate questions from a topic and your course content. They are saved as drafts: review and approve them before students can see them." />
      <div className="grid gap-6 lg:grid-cols-5">
        <form onSubmit={submit} className="card space-y-4 p-5 lg:col-span-2" noValidate>
          <CourseSelect courses={courses.data} value={courseId} onChange={changeCourse} />
          <div><label className="label" htmlFor="gen-topic">Topic</label>
            <input id="gen-topic" className="input" value={form.topic} maxLength={120} placeholder="e.g. Binary search trees"
              onChange={(e) => set({ topic: e.target.value })} /></div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div><label className="label" htmlFor="gen-type">Question type</label>
              <select id="gen-type" className="input" value={form.question_type} onChange={(e) => set({ question_type: e.target.value })}>
                {QUESTION_TYPES.map((t) => <option key={t} value={t}>{TYPE_LABELS[t]}</option>)}
              </select></div>
            <div><label className="label" htmlFor="gen-diff">Difficulty</label>
              <select id="gen-diff" className="input" value={form.difficulty} onChange={(e) => set({ difficulty: e.target.value })}>
                {DIFFICULTIES.map((d) => <option key={d} value={d}>{DIFFICULTY_LABELS[d]}</option>)}
              </select></div>
          </div>
          <div><label className="label" htmlFor="gen-count">Number of questions</label>
            <input id="gen-count" type="number" min={1} max={20} className="input w-32" value={form.count}
              onChange={(e) => set({ count: e.target.value })} /></div>
          <fieldset>
            <legend className="label">Learning material (optional)</legend>
            {materials.loading ? <Loader /> : !(materials.data || []).length ? (
              <p className="text-xs text-ink-500">No materials uploaded for this course. <Link className="font-medium text-brand-700 underline" to={`/instructor/materials?course=${courseId}`}>Upload some</Link> or generate from the topic alone.</p>
            ) : (
              <div className="max-h-48 space-y-1 overflow-y-auto rounded-xl border border-cream-300 bg-cream-50/40 p-2.5">
                {materials.data.map((m) => {
                  const readable = READABLE.test(m.original_filename || "");
                  return (
                    <label key={m.id} className={`flex items-center gap-2 rounded-lg px-1.5 py-0.5 text-sm ${readable ? "text-ink-900" : "text-ink-400"}`}>
                      <input type="checkbox" disabled={!readable} checked={picked.includes(m.id)} onChange={() => toggle(m.id)} />
                      <span className="truncate">{m.title}</span>
                      {!readable && <span className="ml-auto shrink-0 text-xs">(text can’t be read)</span>}
                    </label>
                  );
                })}
              </div>
            )}
            <p className="mt-1 text-xs text-ink-500">Text is read from PDF, Word, PowerPoint and text files. Up to 10 files.</p>
          </fieldset>
          <div><label className="label" htmlFor="gen-url">Web page link (optional)</label>
            <input id="gen-url" className="input" type="url" value={form.source_url} maxLength={500} placeholder="https://…"
              onChange={(e) => set({ source_url: e.target.value })} />
            <p className="mt-1 text-xs text-ink-500">A public article or notes page. Videos and private links can’t be read.</p></div>
          {error && <p className="rounded-xl bg-[#FCE8EA] px-3 py-2 text-sm text-[#B42336]" role="alert">{error}</p>}
          <button type="submit" className="btn-primary w-full" disabled={busy || !courseId}>
            <Sparkles className="h-4 w-4" /> {busy ? "Generating… (this can take a minute)" : "Generate questions"}
          </button>
        </form>

        <section className="space-y-3 lg:col-span-3" aria-live="polite">
          {!result && !busy && (
            <EmptyState icon={Sparkles} title="Generated questions appear here"
              message="Each one is saved as a draft. Nothing reaches students until you approve it on the Question Review page." />
          )}
          {busy && <Loader />}
          {result && (
            <>
              <div className={`rounded-2xl border px-4 py-3.5 text-sm ${result.questions.length < result.requested ? "border-[#E8D6B8] bg-[#FDF5E8] text-[#7C4A15]" : "border-[#C7E5D0] bg-[#E6F4EA] text-[#1D6E42]"}`}>
                <p className="font-semibold">Generated {result.questions.length} of {result.requested} question{result.requested === 1 ? "" : "s"} as drafts
                  {result.source === "FALLBACK" ? " (offline generator)" : ""}.</p>
                {result.notice && <p className="mt-1">{result.notice}</p>}
                <Link className="btn-primary btn-sm mt-2 inline-flex" to={`/instructor/question-review?course=${courseId}`}>Review and approve</Link>
              </div>
              {result.questions.map((q, i) => <QuestionPreview key={q.id} q={q} index={i + 1} />)}
            </>
          )}
        </section>
      </div>
    </>
  );
}
