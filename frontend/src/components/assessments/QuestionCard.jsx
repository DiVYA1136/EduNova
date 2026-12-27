import { OPTION_LABELS } from "../../utils/format";
import { TYPE_LABELS } from "../../utils/questions";
import Badge from "../common/Badge";

/** Student view while attempting: never receives or renders the answer.
 *  `selected` is the saved answer: an option index for choice questions, text for written ones. */
export function AttemptQuestionCard({ question, index, total, selected, onSelect, onText, disabled }) {
  const type = question.question_type || "MULTIPLE_CHOICE";
  const choice = type === "MULTIPLE_CHOICE" || type === "TRUE_FALSE";
  const text = typeof selected === "string" ? selected : "";
  return (
    <div className="card p-5 sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-ink-500">
        <span className="font-semibold">Question {index} of {total}</span>
        <span className="flex flex-wrap gap-1.5">
          {type !== "MULTIPLE_CHOICE" && <Badge tone="slate">{TYPE_LABELS[type]}</Badge>}
          <Badge tone="slate">{question.marks ?? 1} mark{(question.marks ?? 1) === 1 ? "" : "s"}</Badge>
          <Badge tone="blue">{question.topic}</Badge>
        </span>
      </div>
      <p className="mt-3 whitespace-pre-wrap text-base font-medium text-ink-900">{question.text}</p>
      {choice ? (
        <div className="mt-4 space-y-2" role="radiogroup" aria-label={`Answer to question ${index}`}>
          {question.options.map((o, i) => (
            <button key={i} type="button" role="radio" aria-checked={selected === i} disabled={disabled} onClick={() => onSelect(i)}
              className={`flex w-full items-start gap-3 rounded-xl border px-4 py-3 text-left text-sm transition ${selected === i ? "border-brand-700 bg-brand-50 text-brand-950 ring-2 ring-brand-700/15" : "border-cream-300 hover:border-cream-400 hover:bg-cream-100/70"} disabled:cursor-not-allowed disabled:opacity-60`}>
              <span className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-semibold ${selected === i ? "bg-brand-900 text-white" : "bg-cream-200 text-ink-700"}`}>{type === "TRUE_FALSE" ? (i === 0 ? "T" : "F") : OPTION_LABELS[i]}</span>
              <span className="pt-0.5">{o}</span>
            </button>
          ))}
        </div>
      ) : (
        <div className="mt-4">
          <label className="label" htmlFor={`answer-${question.id}`}>
            {type === "CODING" ? `Your code (${question.language || "code"})` : "Your answer"}
          </label>
          {type === "FILL_BLANK" || type === "SHORT_ANSWER" ? (
            <input id={`answer-${question.id}`} className="input" value={text} maxLength={500} disabled={disabled}
              autoComplete="off" onChange={(e) => onText(e.target.value)} />
          ) : (
            <textarea id={`answer-${question.id}`} rows={type === "CODING" ? 12 : 8} maxLength={20000} disabled={disabled}
              spellCheck={type !== "CODING"} value={text} onChange={(e) => onText(e.target.value)}
              onKeyDown={type === "CODING" ? (e) => {
                if (e.key !== "Tab") return;              // Tab indents inside the code box instead of leaving it
                e.preventDefault();
                const el = e.target;
                const { selectionStart: s, selectionEnd: end } = el;
                onText(text.slice(0, s) + "    " + text.slice(end));
                requestAnimationFrame(() => { el.selectionStart = el.selectionEnd = s + 4; });
              } : undefined}
              className={`input ${type === "CODING" ? "font-mono text-sm" : ""}`} />
          )}
          <p className="mt-1 text-xs text-ink-500">
            {type === "DESCRIPTIVE" || type === "CODING"
              ? "Saved automatically. Your instructor marks this answer after you submit."
              : "Saved automatically. Spelling counts; capital letters do not."}
          </p>
        </div>
      )}
    </div>
  );
}
