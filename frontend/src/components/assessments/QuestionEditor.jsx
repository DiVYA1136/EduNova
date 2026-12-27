import { useState } from "react";
import { OPTION_LABELS } from "../../utils/format";
import {
  CODING_LANGUAGES, DIFFICULTIES, DIFFICULTY_LABELS, QUESTION_TYPES, TYPE_LABELS, cleanQuestion, questionProblem,
} from "../../utils/questions";

const blankQuestion = {
  question_type: "MULTIPLE_CHOICE", text: "", options: ["", "", "", ""], correct_option: 0, accepted_answers: [""],
  model_answer: "", language: "python", explanation: "", topic: "", difficulty: "MEDIUM", marks: 1,
};

/** Write or edit one question of any type. `types` limits the choice; `lockType` keeps the type of an existing question. */
export default function QuestionEditor({ initial, onSubmit, formId = "question-form", types = QUESTION_TYPES, lockType = false }) {
  const [q, setQ] = useState(() => {
    const merged = { ...blankQuestion, ...(initial || {}) };
    return {
      ...merged,
      options: merged.question_type === "MULTIPLE_CHOICE" && merged.options?.length === 4 ? [...merged.options] : ["", "", "", ""],
      accepted_answers: merged.accepted_answers?.length ? [...merged.accepted_answers] : [""],
      model_answer: merged.model_answer || "", language: merged.language || "python", explanation: merged.explanation || "",
      correct_option: merged.correct_option ?? 0, marks: merged.marks ?? 1,
    };
  });
  const [error, setError] = useState("");
  const type = q.question_type;
  const set = (patch) => setQ((cur) => ({ ...cur, ...patch }));

  const submit = async (e) => {
    e.preventDefault();
    const v = questionProblem(q);
    if (v) return setError(v);
    setError("");
    try {
      await onSubmit(cleanQuestion(q));
    } catch (err) { setError(err.message); }
  };
  const setAnswer = (i, v) => { const a = [...q.accepted_answers]; a[i] = v; set({ accepted_answers: a }); };

  return (
    <form id={formId} onSubmit={submit} className="space-y-4" noValidate>
      {!lockType && types.length > 1 && (
        <div><label className="label" htmlFor={`${formId}-type`}>Question type</label>
          <select id={`${formId}-type`} className="input" value={type}
            onChange={(e) => set({ question_type: e.target.value, correct_option: 0 })}>
            {types.map((t) => <option key={t} value={t}>{TYPE_LABELS[t]}</option>)}
          </select>
        </div>
      )}
      <div><label className="label" htmlFor={`${formId}-text`}>{type === "TRUE_FALSE" ? "Statement" : "Question"}</label>
        <textarea id={`${formId}-text`} className="input" rows={3} value={q.text} onChange={(e) => set({ text: e.target.value })}
          placeholder={type === "FILL_BLANK" ? "Use ____ (four underscores) for the blank" : ""} />
      </div>

      {type === "MULTIPLE_CHOICE" && (
        <fieldset>
          <legend className="label">Options (select the correct one)</legend>
          <div className="space-y-2">
            {q.options.map((opt, i) => (
              <label key={i} className={`flex items-center gap-2 rounded-xl border px-3 py-2 ${q.correct_option === i ? "border-[#6BBF8E] bg-[#E6F4EA]" : "border-cream-300 bg-white"}`}>
                <input type="radio" name={`${formId}-correct`} checked={q.correct_option === i} onChange={() => set({ correct_option: i })} />
                <span className="w-5 text-sm font-semibold text-ink-500">{OPTION_LABELS[i]}</span>
                <input className="flex-1 bg-transparent text-sm text-ink-900 focus:outline-none" value={opt} placeholder={`Option ${OPTION_LABELS[i]}`}
                  onChange={(e) => { const options = [...q.options]; options[i] = e.target.value; set({ options }); }} />
              </label>
            ))}
          </div>
        </fieldset>
      )}

      {type === "TRUE_FALSE" && (
        <fieldset>
          <legend className="label">Correct answer</legend>
          <div className="flex gap-3">
            {["True", "False"].map((label, i) => (
              <label key={label} className={`flex items-center gap-2 rounded-xl border px-4 py-2 text-sm ${q.correct_option === i ? "border-[#6BBF8E] bg-[#E6F4EA]" : "border-cream-300 bg-white"}`}>
                <input type="radio" name={`${formId}-tf`} checked={q.correct_option === i} onChange={() => set({ correct_option: i })} /> {label}
              </label>
            ))}
          </div>
        </fieldset>
      )}

      {(type === "FILL_BLANK" || type === "SHORT_ANSWER") && (
        <fieldset>
          <legend className="label">Accepted answers</legend>
          <p className="mb-2 text-xs text-ink-500">A student’s answer is correct if it matches any of these (capital letters and extra spaces are ignored).</p>
          <div className="space-y-2">
            {q.accepted_answers.map((a, i) => (
              <div key={i} className="flex gap-2">
                <input className="input" value={a} aria-label={`Accepted answer ${i + 1}`} onChange={(e) => setAnswer(i, e.target.value)} />
                {q.accepted_answers.length > 1 && (
                  <button type="button" className="btn-ghost btn-sm" aria-label={`Remove accepted answer ${i + 1}`}
                    onClick={() => set({ accepted_answers: q.accepted_answers.filter((_, j) => j !== i) })}>Remove</button>
                )}
              </div>
            ))}
          </div>
          {q.accepted_answers.length < 10 && (
            <button type="button" className="btn-ghost btn-sm mt-2" onClick={() => set({ accepted_answers: [...q.accepted_answers, ""] })}>+ Add another answer</button>
          )}
        </fieldset>
      )}

      {(type === "DESCRIPTIVE" || type === "CODING") && (
        <>
          {type === "CODING" && (
            <div><label className="label" htmlFor={`${formId}-lang`}>Programming language</label>
              <select id={`${formId}-lang`} className="input" value={q.language} onChange={(e) => set({ language: e.target.value })}>
                {CODING_LANGUAGES.map((l) => <option key={l} value={l}>{l}</option>)}
              </select>
            </div>
          )}
          <div><label className="label" htmlFor={`${formId}-model`}>{type === "CODING" ? "Reference solution" : "Model answer"}</label>
            <textarea id={`${formId}-model`} className={`input ${type === "CODING" ? "font-mono text-sm" : ""}`} rows={type === "CODING" ? 6 : 4}
              value={q.model_answer} onChange={(e) => set({ model_answer: e.target.value })} />
            <p className="mt-1 text-xs text-ink-500">Never shown to students. Used by you (and the AI suggestion) when marking answers.</p>
          </div>
        </>
      )}

      <div><label className="label" htmlFor={`${formId}-expl`}>Explanation</label>
        <textarea id={`${formId}-expl`} className="input" rows={2} value={q.explanation} onChange={(e) => set({ explanation: e.target.value })} /></div>
      <div className="grid gap-4 sm:grid-cols-3">
        <div><label className="label" htmlFor={`${formId}-topic`}>Topic</label>
          <input id={`${formId}-topic`} className="input" value={q.topic} onChange={(e) => set({ topic: e.target.value })} /></div>
        <div><label className="label" htmlFor={`${formId}-diff`}>Difficulty</label>
          <select id={`${formId}-diff`} className="input" value={q.difficulty} onChange={(e) => set({ difficulty: e.target.value })}>
            {DIFFICULTIES.map((d) => <option key={d} value={d}>{DIFFICULTY_LABELS[d]}</option>)}
          </select>
        </div>
        <div><label className="label" htmlFor={`${formId}-marks`}>Marks</label>
          <input id={`${formId}-marks`} type="number" min={1} max={100} className="input" value={q.marks}
            onChange={(e) => set({ marks: e.target.value === "" ? "" : Number(e.target.value) })} /></div>
      </div>
      {error && <p className="rounded-xl bg-[#FCE8EA] px-3 py-2 text-sm text-[#B42336]" role="alert">{error}</p>}
    </form>
  );
}
