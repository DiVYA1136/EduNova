import { CheckCircle2, Hourglass, XCircle } from "lucide-react";
import { fmtDateTime, fmtPct, OPTION_LABELS } from "../../utils/format";
import { TYPE_LABELS } from "../../utils/questions";
import Badge from "../common/Badge";
import { PercentBarChart } from "../dashboard/PerformanceChart";

export function ResultSummary({ result }) {
  return (
    <div className="card p-6">
      <div className="flex flex-col gap-6 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="text-sm text-ink-500">{result.course_title}</p>
          <h2 className="font-display text-xl font-bold text-ink-900">{result.assessment_title}</h2>
          <p className="mt-1 text-xs text-ink-500">Submitted {fmtDateTime(result.submitted_at)} · <Badge>{result.status}</Badge>
            {result.fullscreen_exits > 0 && <> · full-screen exits: {result.fullscreen_exits}</>}</p>
          {result.auto_submitted_reason === "FULLSCREEN_EXITS" && (
            <p className="mt-2 rounded-xl bg-[#FCE8EA] px-3 py-2 text-sm text-[#8C1B2B]">Submitted automatically after leaving full screen {result.fullscreen_exits} times.</p>
          )}
        </div>
        <div className="flex items-center gap-4">
          {result.is_final === false ? (
            <div className="flex h-24 w-24 flex-col items-center justify-center rounded-full border-8 border-[#E8D6B8] bg-[#FDF5E8]">
              <Hourglass className="h-7 w-7 text-[#8C5319]" />
            </div>
          ) : (
          <div className={`flex h-24 w-24 flex-col items-center justify-center rounded-full border-8 ${result.passed ? "border-[#6BBF8E]" : "border-[#D97A87]"}`}>
            <span className="font-display text-xl font-bold text-ink-900">{fmtPct(result.percentage)}</span>
          </div>
          )}
          <div className="text-sm">
            {result.is_final === false ? (
              <p className="text-base font-semibold text-[#8C5319]">Awaiting review</p>
            ) : (
            <p className={`flex items-center gap-1 text-base font-semibold ${result.passed ? "text-[#1D6E42]" : "text-[#B42336]"}`}>
              {result.passed ? <CheckCircle2 className="h-5 w-5" /> : <XCircle className="h-5 w-5" />} {result.passed ? "Passed" : "Not passed"}
            </p>
            )}
            <p className="text-ink-500">Pass mark {fmtPct(result.passing_percentage)}</p>
            <p className="text-ink-500">Score {result.score} / {result.max_score}{result.is_final === false ? " so far" : ""}</p>
          </div>
        </div>
      </div>
      <div className="mt-6 grid grid-cols-3 gap-3 text-center">
        <div className="rounded-xl bg-[#E6F4EA] p-3"><p className="font-display text-xl font-bold text-[#1D6E42]">{result.correct_count}</p><p className="text-xs font-medium text-[#1D6E42]">Correct</p></div>
        <div className="rounded-xl bg-[#FCE8EA] p-3"><p className="font-display text-xl font-bold text-[#B42336]">{result.incorrect_count}</p><p className="text-xs font-medium text-[#B42336]">Incorrect</p></div>
        <div className="rounded-xl bg-cream-100 p-3"><p className="font-display text-xl font-bold text-ink-700">{result.unanswered_count}</p><p className="text-xs font-medium text-ink-500">Unanswered</p></div>
      </div>
      {result.is_final === false && (
        <p className="banner-amber mt-4 px-3.5 py-2.5 text-sm">
          {result.pending_reviews} written answer{result.pending_reviews === 1 ? " is" : "s are"} waiting for your instructor’s marks
          (counted as incorrect until then). Your final score, pass/fail and topic scores appear once they are marked.
        </p>
      )}
      {result.late_answers_ignored && <p className="banner-amber mt-4 px-3.5 py-2.5 text-sm">Time had run out, so answers sent after the deadline were not counted. Your autosaved answers were graded.</p>}
    </div>
  );
}

export function ResultBreakdown({ result }) {
  return <PercentBarChart title="Topic-wise score" subtitle={result.is_final === false ? "Provisional: written answers are not marked yet" : "Share of each topic’s marks earned. Topics below 50% generate study recommendations"} data={result.topic_breakdown} nameKey="topic" />;
}

export function ResultReview({ result }) {
  if (!result.answers_released) {
    return <div className="card p-5 text-sm text-ink-700">Correct answers and explanations are not shown yet. They appear once you have no attempts left or the assessment closes, if the instructor allows it.</div>;
  }
  return (
    <div className="space-y-3">
      <h3 className="font-display text-sm font-bold text-ink-900">Answer review</h3>
      {result.review.map((r) => (
        <div key={r.question_id} className={`card border-l-4 p-5 ${r.review_status === "PENDING" ? "border-l-[#D9A75A]" : r.is_correct ? "border-l-[#2C8C57]" : "border-l-[#B42336]"}`}>
          <div className="flex flex-wrap items-center gap-2 text-xs text-ink-500"><span className="font-semibold">Q{r.position}</span><Badge tone="blue">{r.topic}</Badge>
            {r.question_type && r.question_type !== "MULTIPLE_CHOICE" && <Badge tone="slate">{TYPE_LABELS[r.question_type]}</Badge>}
            {r.selected_option == null && !r.text_answer?.trim() && <Badge tone="slate">unanswered</Badge>}
            {r.review_status === "PENDING" ? <Badge tone="amber">awaiting review</Badge>
              : r.awarded_marks != null && <span className="ml-auto font-medium text-ink-700">{r.awarded_marks} / {r.max_marks} marks</span>}</div>
          <p className="mt-1.5 text-sm font-medium text-ink-900">{r.text}</p>
          {r.question_type === "MULTIPLE_CHOICE" || r.question_type === "TRUE_FALSE" || !r.question_type ? (
          <ul className="mt-2 space-y-1">
            {r.options.map((o, i) => {
              const correct = i === r.correct_option;
              const chosen = i === r.selected_option;
              return (
                <li key={i} className={`rounded-lg px-3 py-1.5 text-sm ${correct ? "bg-[#E6F4EA] text-[#1D6E42]" : chosen ? "bg-[#FCE8EA] text-[#B42336]" : "text-ink-700"}`}>
                  <span className="font-semibold">{r.question_type === "TRUE_FALSE" ? "" : `${OPTION_LABELS[i]}.`}</span> {o} {correct && "✓"} {chosen && !correct && "(your answer)"}
                </li>
              );
            })}
          </ul>
          ) : (
            <div className="mt-2 space-y-2 text-sm">
              <div>
                <p className="text-xs font-semibold text-ink-500">Your answer</p>
                <pre className={`whitespace-pre-wrap rounded-xl bg-cream-100 px-3 py-2 text-ink-900 ${r.question_type === "CODING" ? "font-mono text-xs" : "font-sans"}`}>{r.text_answer?.trim() || "(no answer)"}</pre>
              </div>
              {(r.question_type === "FILL_BLANK" || r.question_type === "SHORT_ANSWER") && (
                <p className="text-[#1D6E42]">Accepted: <strong>{r.accepted_answers.join(" · ")}</strong></p>
              )}
              {(r.question_type === "DESCRIPTIVE" || r.question_type === "CODING") && r.model_answer && (
                <details><summary className="cursor-pointer text-ink-700">{r.question_type === "CODING" ? "Reference solution" : "Model answer"}</summary>
                  <pre className={`mt-1 whitespace-pre-wrap rounded-xl bg-[#E6F4EA] px-3 py-2 text-[#1D6E42] ${r.question_type === "CODING" ? "font-mono text-xs" : "font-sans"}`}>{r.model_answer}</pre></details>
              )}
              {r.feedback && <p className="rounded-xl bg-brand-50 px-3 py-2 text-brand-900"><span className="font-semibold">Instructor feedback:</span> {r.feedback}</p>}
            </div>
          )}
          {r.explanation && <p className="mt-2 text-xs text-ink-500"><span className="font-semibold">Explanation:</span> {r.explanation}</p>}
        </div>
      ))}
    </div>
  );
}
