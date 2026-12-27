import { useMemo, useState } from "react";
import { Check, Library, PenLine, Pencil, Sparkles, Trash2, X } from "lucide-react";
import { errorMessage } from "../../services/api";
import { questionService } from "../../services/questionService";
import { OPTION_LABELS, fromLocalInput, toLocalInput } from "../../utils/format";
import {
  DIFFICULTIES, DIFFICULTY_LABELS, QUESTION_TYPES, SOURCE_LABELS, TYPE_LABELS, cleanQuestion, questionProblem, textKey,
} from "../../utils/questions";
import Badge from "../common/Badge";
import Modal from "../common/Modal";
import QuestionEditor from "./QuestionEditor";

const SOURCE_TONE = { AI: "violet", FALLBACK: "amber", MANUAL: "green" };
let nextKey = 1;

/** Typed answer key in one line (builder list). */
function AnswerKey({ q }) {
  const t = q.question_type || "MULTIPLE_CHOICE";
  if (t === "MULTIPLE_CHOICE") return (
    <ul className="mt-2 grid gap-1 sm:grid-cols-2">
      {q.options.map((o, j) => (
        <li key={j} className={`flex gap-2 rounded-lg px-2.5 py-1.5 text-xs ${j === q.correct_option ? "bg-[#E6F4EA] text-[#1D6E42] ring-1 ring-[#C7E5D0]" : "bg-cream-100 text-ink-700"}`}>
          <span className="font-semibold">{OPTION_LABELS[j]}.</span><span className="flex-1">{o}</span>{j === q.correct_option && <Check className="h-3.5 w-3.5" />}
        </li>
      ))}
    </ul>
  );
  const text = t === "TRUE_FALSE" ? (q.correct_option === 0 ? "True" : "False")
    : t === "FILL_BLANK" || t === "SHORT_ANSWER" ? (q.accepted_answers || []).join(" · ")
      : "Marked by you after submission (model answer saved)";
  return <p className="mt-1 text-xs font-medium text-[#1D6E42]">Answer: {text}</p>;
}

/** Assessment builder. Questions come from the approved question bank, AI, or are written by the instructor. New questions are
 *  only saved when the assessment is saved (the server validates them and refuses duplicates within the
 *  assessment and against questions already saved for the course). When published, only the window, answer release and
 *  description stay editable. */
export default function AssessmentForm({ assessment, bank, courseId, onSubmit, formId = "assessment-form" }) {
  const published = assessment?.is_published;
  const [f, setF] = useState({
    title: assessment?.title || "", description: assessment?.description || "",
    duration_minutes: assessment?.duration_minutes ?? 30, passing_percentage: assessment?.passing_percentage ?? 50,
    available_from: toLocalInput(assessment?.available_from), available_until: toLocalInput(assessment?.available_until),
    show_answers_after: assessment?.show_answers_after || "IMMEDIATELY", max_attempts: assessment?.max_attempts ?? 1,
    difficulty: assessment?.difficulty || "",
  });
  const [selected, setSelected] = useState(assessment?.questions?.map((q) => q.id) || []); // ids of questions already saved in this assessment
  const [fresh, setFresh] = useState([]); // unsaved questions: { key, ...question, source }
  const [panel, setPanel] = useState(""); // "" | "ai"
  const [gen, setGen] = useState({ topic: "", difficulty: "MEDIUM", count: 5, question_type: "MULTIPLE_CHOICE" });
  const [pick, setPick] = useState({ search: "", type: "" });
  const [genBusy, setGenBusy] = useState(false);
  const [genMsg, setGenMsg] = useState(null); // { tone, text }
  const [writing, setWriting] = useState(undefined); // undefined closed | null new | fresh item
  const [error, setError] = useState("");

  const byId = useMemo(() => Object.fromEntries([...(assessment?.questions || []), ...bank].map((q) => [q.id, q])), [assessment, bank]);
  const usableBank = bank.filter((q) => q.status !== "REJECTED");
  // only approved questions can be added; drafts are reviewed on the Question Review page first
  const approved = bank.filter((q) => q.status === "APPROVED" && !selected.includes(q.id)
    && (!pick.type || (q.question_type || "MULTIPLE_CHOICE") === pick.type)
    && (!pick.search.trim() || `${q.text} ${q.topic}`.toLowerCase().includes(pick.search.trim().toLowerCase())));
  const items = [...selected.map((id) => ({ kind: "bank", key: `b${id}`, q: byId[id] })).filter((x) => x.q),
    ...fresh.map((q) => ({ kind: "new", key: q.key, q }))];
  const takenKeys = () => new Set(items.map((x) => textKey(x.q.text)));

  const toggleBank = (id) => setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));

  const generate = async () => {
    const count = Number(gen.count);
    if (gen.topic.trim().length < 2) return setGenMsg({ tone: "red", text: "Enter a topic." });
    if (!Number.isInteger(count) || count < 1 || count > 20) return setGenMsg({ tone: "red", text: "Number of questions must be 1–20." });
    setGenBusy(true);
    setGenMsg(null);
    try {
      const r = await questionService.generate({ course_id: courseId, topic: gen.topic.trim(), difficulty: gen.difficulty, count,
        question_type: gen.question_type, save: false });
      const taken = takenKeys();
      const added = [];
      let alreadyHere = 0;
      for (const p of r.previews) {
        const k = textKey(p.text);
        if (taken.has(k)) { alreadyHere += 1; continue; }
        taken.add(k);
        added.push({ ...p, key: `n${nextKey++}` });
      }
      setFresh((s) => [...s, ...added]);
      const parts = [`${added.length} question${added.length === 1 ? "" : "s"} added from ${r.source === "AI" ? "the AI generator" : "the offline generator"}.${added.length ? ` Check ${added.length === 1 ? "it" : "them"} below before saving.` : ""}`];
      if (r.duplicates_skipped) parts.push(`${r.duplicates_skipped} skipped because they are already in the question bank.`);
      if (alreadyHere) parts.push(`${alreadyHere} skipped because they are already in this assessment.`);
      if (r.dropped) parts.push(`${r.dropped} invalid item(s) discarded.`);
      if (r.notice && r.source !== "AI") parts.push(r.notice);
      setGenMsg({ tone: r.source === "AI" ? "green" : "amber", text: parts.join(" ") });
    } catch (err) {
      setGenMsg({ tone: "red", text: errorMessage(err, "Generation failed") });
    } finally {
      setGenBusy(false);
    }
  };

  const saveWritten = async (q) => {
    const k = textKey(q.text);
    const clash = items.find((x) => textKey(x.q.text) === k && x.key !== writing?.key);
    if (clash) throw new Error("This question is already in the assessment.");
    const inBank = usableBank.find((b) => textKey(b.text) === k && !selected.includes(b.id));
    if (inBank) throw new Error(`This question is already in the question bank (#${inBank.id}). Write a different question.`);
    if (writing) setFresh((s) => s.map((x) => (x.key === writing.key ? { ...x, ...q } : x)));
    else setFresh((s) => [...s, { ...q, source: "MANUAL", key: `n${nextKey++}` }]);
    setWriting(undefined);
  };

  const submit = async (e) => {
    e.preventDefault();
    const publish = e.nativeEvent?.submitter?.value === "publish";
    if (genBusy) return setError("Questions are still being generated. Wait for them to appear, then save.");
    const d = Number(f.duration_minutes), p = Number(f.passing_percentage), m = Number(f.max_attempts);
    if (f.title.trim().length < 2) return setError("Title is required.");
    if (!Number.isInteger(d) || d < 1 || d > 300) return setError("Duration must be 1–300 minutes.");
    if (Number.isNaN(p) || p < 0 || p > 100) return setError("Passing percentage must be 0–100.");
    if (!Number.isInteger(m) || m < 1 || m > 10) return setError("Max attempts must be 1–10.");
    if (f.available_from && f.available_until && new Date(f.available_until) <= new Date(f.available_from)) return setError("Close time must be after open time.");
    if (f.show_answers_after === "AFTER_CLOSE" && !f.available_until) return setError("“After close” needs a close time.");
    if (!published) {
      const seen = new Map();
      for (const [i, x] of items.entries()) {
        const problem = x.kind === "new" ? questionProblem(x.q) : "";
        if (problem) return setError(`Question ${i + 1}: ${problem}`);
        const k = textKey(x.q.text);
        if (seen.has(k)) return setError(`Questions ${seen.get(k) + 1} and ${i + 1} are the same question. Remove one of them.`);
        seen.set(k, i);
      }
      if (publish && items.length === 0) return setError("Add at least one question before publishing.");
    }
    setError("");
    const payload = {
      title: f.title.trim(), description: f.description, duration_minutes: d, passing_percentage: p, max_attempts: m,
      available_from: fromLocalInput(f.available_from), available_until: fromLocalInput(f.available_until), show_answers_after: f.show_answers_after,
      difficulty: f.difficulty || null,
    };
    const newQuestions = fresh.map((q) => ({ ...cleanQuestion(q), source: q.source }));
    try { await onSubmit(payload, { questionIds: selected, newQuestions }, publish); } catch (err) { setError(err.message); }
  };

  const input = (key, label, props = {}) => (
    <div><label className="label" htmlFor={`af-${key}`}>{label}</label><input id={`af-${key}`} className="input" value={f[key]} onChange={(e) => setF({ ...f, [key]: e.target.value })} {...props} /></div>
  );
  const tab = (id, icon, label) => {
    const Icon = icon;
    return (
      <button type="button" onClick={() => (id === "write" ? setWriting(null) : setPanel(panel === id ? "" : id))}
        className={`btn-secondary btn-sm ${panel === id ? "border-brand-700 bg-brand-50 text-brand-900 ring-2 ring-brand-700/15" : ""}`}><Icon className="h-4 w-4" /> {label}</button>
    );
  };

  return (
    <>
      <form id={formId} onSubmit={submit} className="space-y-4" noValidate>
        {published && <p className="banner-amber px-3.5 py-2.5 text-sm">This assessment is published. Only the description, availability window and answer release can be changed.</p>}
        {input("title", "Title", { disabled: published })}
        <div><label className="label" htmlFor="af-description">Description</label><textarea id="af-description" className="input" rows={2} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></div>
        <div className="grid gap-4 sm:grid-cols-3">
          {input("duration_minutes", "Duration (minutes)", { type: "number", min: 1, max: 300, disabled: published })}
          {input("passing_percentage", "Passing %", { type: "number", min: 0, max: 100, disabled: published })}
          {input("max_attempts", "Max attempts", { type: "number", min: 1, max: 10, disabled: published })}
        </div>
        <div className="sm:w-1/3"><label className="label" htmlFor="af-difficulty">Overall difficulty (shown to students)</label>
          <select id="af-difficulty" className="input" disabled={published} value={f.difficulty} onChange={(e) => setF({ ...f, difficulty: e.target.value })}>
            <option value="">Not set</option>{DIFFICULTIES.map((d) => <option key={d} value={d}>{DIFFICULTY_LABELS[d]}</option>)}<option value="MIXED">Mixed</option>
          </select></div>
        <div className="grid gap-4 sm:grid-cols-3">
          {input("available_from", "Opens (optional)", { type: "datetime-local" })}
          {input("available_until", "Closes (optional)", { type: "datetime-local" })}
          <div><label className="label" htmlFor="af-release">Show answers</label>
            <select id="af-release" className="input" value={f.show_answers_after} onChange={(e) => setF({ ...f, show_answers_after: e.target.value })}>
              <option value="IMMEDIATELY">Immediately after submit</option><option value="AFTER_CLOSE">After the assessment closes</option><option value="NEVER">Never</option>
            </select>
          </div>
        </div>

        {!published && (
          <section className="space-y-3 border-t border-cream-300 pt-4">
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <h3 className="font-display text-sm font-bold text-ink-900">Questions ({items.length})</h3>
              <div className="flex flex-wrap gap-2">
                {tab("bank", Library, "Add approved questions")}
                {tab("ai", Sparkles, "Generate with AI")}
                {tab("write", PenLine, "Write a question")}
              </div>
            </div>

            {panel === "bank" && (
              <div className="rounded-xl border border-brand-200 bg-brand-50/50 p-3.5">
                <div className="grid gap-3 sm:grid-cols-3">
                  <div className="sm:col-span-2"><label className="label" htmlFor="pick-search">Search approved questions</label>
                    <input id="pick-search" className="input" type="search" placeholder="Text or topic" value={pick.search} onChange={(e) => setPick({ ...pick, search: e.target.value })} /></div>
                  <div><label className="label" htmlFor="pick-type">Type</label>
                    <select id="pick-type" className="input" value={pick.type} onChange={(e) => setPick({ ...pick, type: e.target.value })}>
                      <option value="">All types</option>{QUESTION_TYPES.map((t) => <option key={t} value={t}>{TYPE_LABELS[t]}</option>)}
                    </select></div>
                </div>
                {approved.length === 0 ? (
                  <p className="mt-3 text-sm text-ink-500">No approved questions to add{pick.search || pick.type ? " for this search" : ""}. Generate questions on the AI Question Generator page and approve them on the Question Review page.</p>
                ) : (
                  <ul className="mt-3 max-h-72 space-y-1.5 overflow-y-auto">
                    {approved.slice(0, 200).map((q) => (
                      <li key={q.id} className="flex items-start gap-2 rounded-xl border border-cream-200 bg-white px-3 py-2 text-sm">
                        <button type="button" className="btn-secondary btn-sm shrink-0" onClick={() => toggleBank(q.id)}>Add</button>
                        <span className="min-w-0 flex-1"><span className="font-medium text-ink-900">{q.text}</span>
                          <span className="block text-xs text-ink-500">{TYPE_LABELS[q.question_type || "MULTIPLE_CHOICE"]} · {DIFFICULTY_LABELS[q.difficulty]} · {q.topic} · {q.marks ?? 1} mark{(q.marks ?? 1) === 1 ? "" : "s"}</span></span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}

            {panel === "ai" && (
              <div className="rounded-xl border border-brand-200 bg-[#F9F2F4] p-3.5">
                <div className="grid gap-3 sm:grid-cols-6">
                  <div className="sm:col-span-2"><label className="label" htmlFor="gen-topic">Topic</label>
                    <input id="gen-topic" className="input" placeholder="e.g. Inheritance, SQL joins" value={gen.topic} onChange={(e) => setGen({ ...gen, topic: e.target.value })} /></div>
                  <div><label className="label" htmlFor="gen-difficulty">Difficulty</label>
                    <select id="gen-difficulty" className="input" value={gen.difficulty} onChange={(e) => setGen({ ...gen, difficulty: e.target.value })}>
                      {DIFFICULTIES.map((x) => <option key={x} value={x}>{DIFFICULTY_LABELS[x]}</option>)}
                    </select></div>
                  <div><label className="label" htmlFor="gen-type">Type</label>
                    <select id="gen-type" className="input" value={gen.question_type} onChange={(e) => setGen({ ...gen, question_type: e.target.value })}>
                      {QUESTION_TYPES.map((t) => <option key={t} value={t}>{TYPE_LABELS[t]}</option>)}
                    </select></div>
                  <div><label className="label" htmlFor="gen-count">How many</label>
                    <input id="gen-count" type="number" min={1} max={20} className="input" value={gen.count} onChange={(e) => setGen({ ...gen, count: e.target.value })} /></div>
                  <div className="flex items-end"><button type="button" className="btn-primary w-full justify-center" disabled={genBusy} onClick={generate}>
                    <Sparkles className="h-4 w-4" /> {genBusy ? "Generating…" : "Generate"}</button></div>
                </div>
                <p className="mt-2 text-xs text-ink-500">Generated questions are added below for you to check and edit. Nothing is saved until you save the assessment.</p>
                {genMsg && <p role="status" className={`mt-2 rounded-xl px-3 py-2 text-sm ${{ red: "bg-[#FCE8EA] text-[#B42336]", amber: "bg-[#FDF5E8] text-[#7C4A15]", green: "bg-[#E6F4EA] text-[#1D6E42]" }[genMsg.tone]}`}>{genMsg.text}</p>}
              </div>
            )}

            {items.length === 0 ? (
              <p className="rounded-xl bg-cream-100 px-3 py-6 text-center text-sm text-ink-500">No questions yet. Add approved questions, generate them with AI, write your own, or mix them.</p>
            ) : (
              <ol className="space-y-2">
                {items.map((x, i) => {
                  const problem = x.kind === "new" ? questionProblem(x.q) : "";
                  return (
                    <li key={x.key} className={`rounded-xl border p-3.5 ${problem ? "border-[#D97A87] bg-[#FCE8EA]/50" : "border-cream-300 bg-white"}`}>
                      <div className="flex items-start gap-3">
                        <span className="mt-0.5 text-xs font-semibold text-ink-400">Q{i + 1}</span>
                        <div className="min-w-0 flex-1">
                          <div className="mb-1 flex flex-wrap gap-1">
                            {x.kind === "bank" ? <Badge tone="blue">Approved question</Badge> : <Badge tone={SOURCE_TONE[x.q.source]}>{SOURCE_LABELS[x.q.source]}</Badge>}
                            {x.kind === "new" && <Badge tone="slate">new · saved with the assessment</Badge>}
                            <Badge tone="slate">{TYPE_LABELS[x.q.question_type || "MULTIPLE_CHOICE"]}</Badge>
                            <Badge tone={{ EASY: "green", MEDIUM: "amber", HARD: "red" }[x.q.difficulty]}>{DIFFICULTY_LABELS[x.q.difficulty]}</Badge><Badge tone="blue">{x.q.topic}</Badge>
                            <Badge tone="slate">{x.q.marks ?? 1} mark{(x.q.marks ?? 1) === 1 ? "" : "s"}</Badge>
                          </div>
                          <p className="text-sm font-medium text-ink-900">{x.q.text}</p>
                          <AnswerKey q={x.q} />
                          {problem && <p className="mt-2 text-xs font-medium text-[#B42336]">{problem}</p>}
                        </div>
                        <div className="flex shrink-0 flex-col sm:flex-row">
                          {x.kind === "new" && <button type="button" className="btn-ghost btn-sm" aria-label={`Edit question ${i + 1}`} title="Edit" onClick={() => setWriting(x.q)}><Pencil className="h-4 w-4" /></button>}
                          <button type="button" className="btn-ghost btn-sm text-[#B42336]" aria-label={`Remove question ${i + 1}`} title="Remove from this assessment"
                            onClick={() => (x.kind === "bank" ? toggleBank(x.q.id) : setFresh((s) => s.filter((y) => y.key !== x.key)))}>
                            {x.kind === "bank" ? <X className="h-4 w-4" /> : <Trash2 className="h-4 w-4" />}</button>
                        </div>
                      </div>
                    </li>
                  );
                })}
              </ol>
            )}
          </section>
        )}
        {error && <p className="rounded-xl bg-[#FCE8EA] px-3 py-2 text-sm text-[#B42336]" role="alert">{error}</p>}
      </form>

      {writing !== undefined && (
        <Modal open size="lg" title={writing ? "Edit question" : "Write a question"} onClose={() => setWriting(undefined)}
          footer={<><button className="btn-secondary" onClick={() => setWriting(undefined)}>Cancel</button><button className="btn-primary" form="builder-question-form">{writing ? "Update question" : "Add to assessment"}</button></>}>
          <QuestionEditor formId="builder-question-form" initial={writing ? { ...writing, explanation: writing.explanation || "" } : undefined} onSubmit={saveWritten} />
        </Modal>
      )}
    </>
  );
}
