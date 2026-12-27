import Badge from "../common/Badge";
import { OPTION_LABELS } from "../../utils/format";
import { DIFFICULTY_LABELS, SOURCE_LABELS, TYPE_LABELS } from "../../utils/questions";

/** A question with its answer key, as the instructor sees it (never used on student pages). */
export default function QuestionPreview({ q, index, children, selectable = false, selected = false, onSelect }) {
  const type = q.question_type || "MULTIPLE_CHOICE";
  return (
    <article className={`card p-5 ${selected ? "ring-2 ring-brand-700/30 border-brand-400" : ""}`}>
      <div className="flex items-start gap-3">
        {selectable && (
          <input type="checkbox" className="mt-1 h-4 w-4" checked={selected} onChange={(e) => onSelect?.(e.target.checked)}
            aria-label={`Select question ${index ?? q.id}`} />
        )}
        <div className="min-w-0 flex-1">
          <div className="mb-2 flex flex-wrap items-center gap-1.5">
            {index !== undefined && <span className="text-xs font-semibold text-ink-400">#{index}</span>}
            <Badge tone="blue">{TYPE_LABELS[type]}</Badge>
            <Badge tone={{ EASY: "green", MEDIUM: "amber", HARD: "red" }[q.difficulty]}>{DIFFICULTY_LABELS[q.difficulty]}</Badge>
            {q.status && <Badge>{q.status}</Badge>}
            <Badge tone={q.source === "AI" ? "violet" : "slate"}>{SOURCE_LABELS[q.source] || q.source}</Badge>
            <span className="text-xs text-ink-500">{q.topic} · {q.marks ?? 1} mark{(q.marks ?? 1) === 1 ? "" : "s"}</span>
            {q.in_published_assessment && <Badge tone="slate">In a published assessment</Badge>}
            {q.duplicate_of && <Badge tone="amber">Same as #{q.duplicate_of}</Badge>}
          </div>
          <p className="whitespace-pre-wrap text-sm font-medium text-ink-900">{q.text}</p>
          {type === "MULTIPLE_CHOICE" && (
            <ol className="mt-2 grid gap-1.5 sm:grid-cols-2">
              {q.options.map((o, i) => (
                <li key={i} className={`rounded-lg px-2.5 py-1.5 text-sm ${i === q.correct_option ? "bg-[#E6F4EA] font-medium text-[#1D6E42]" : "text-ink-700"}`}>
                  {OPTION_LABELS[i]}. {o}{i === q.correct_option && " ✓"}
                </li>
              ))}
            </ol>
          )}
          {type === "TRUE_FALSE" && (
            <p className="mt-2 text-sm text-[#1D6E42]">Answer: <strong>{q.correct_option === 0 ? "True" : "False"}</strong></p>
          )}
          {(type === "FILL_BLANK" || type === "SHORT_ANSWER") && (
            <p className="mt-2 text-sm text-[#1D6E42]">Accepted: <strong>{(q.accepted_answers || []).join(" · ")}</strong></p>
          )}
          {(type === "DESCRIPTIVE" || type === "CODING") && (
            <details className="mt-2 text-sm">
              <summary className="cursor-pointer text-ink-700">{type === "CODING" ? `Reference solution (${q.language})` : "Model answer"}</summary>
              <pre className={`mt-1 whitespace-pre-wrap rounded-xl bg-cream-100 p-2.5 text-ink-900 ${type === "CODING" ? "font-mono text-xs" : "font-sans"}`}>{q.model_answer}</pre>
            </details>
          )}
          {q.explanation && <p className="mt-2 text-xs text-ink-500">Why: {q.explanation}</p>}
          {children && <div className="mt-3 flex flex-wrap gap-2">{children}</div>}
        </div>
      </div>
    </article>
  );
}
