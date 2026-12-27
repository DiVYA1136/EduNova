/** Same rule as the server (question_dedup.text_key): wording without case, punctuation or extra spaces. */
export const textKey = (text) =>
  (text || "").toLowerCase().replace(/[^\p{L}\p{N}_\s]+/gu, " ").replace(/\s+/g, " ").trim();

export const QUESTION_TYPES = ["MULTIPLE_CHOICE", "TRUE_FALSE", "FILL_BLANK", "SHORT_ANSWER", "DESCRIPTIVE", "CODING"];
export const TYPE_LABELS = {
  MULTIPLE_CHOICE: "Multiple choice", TRUE_FALSE: "True / False", FILL_BLANK: "Fill in the blank",
  SHORT_ANSWER: "Short answer", DESCRIPTIVE: "Descriptive", CODING: "Coding",
};
/** Stored EASY / MEDIUM / HARD, shown as Basic / Intermediate / Hard. */
export const DIFFICULTIES = ["EASY", "MEDIUM", "HARD"];
export const DIFFICULTY_LABELS = { EASY: "Basic", MEDIUM: "Intermediate", HARD: "Hard" };
export const CODING_LANGUAGES = ["python", "java", "javascript", "c", "cpp", "csharp", "sql", "go", "typescript", "other"];

/** Mirrors the server's checks for a question (normalize_question). Returns an error message or "". */
export function questionProblem(q) {
  const type = q.question_type || "MULTIPLE_CHOICE";
  if ((q.text || "").trim().length < 5) return "Question text is required (at least 5 characters).";
  if (type === "MULTIPLE_CHOICE") {
    if (!Array.isArray(q.options) || q.options.length !== 4) return "Exactly four options are required.";
    if (q.options.some((o) => !(o || "").trim())) return "All four options are required.";
    if (new Set(q.options.map((o) => o.trim().toLowerCase())).size !== 4) return "Options must be distinct.";
    if (!Number.isInteger(q.correct_option) || q.correct_option < 0 || q.correct_option > 3) return "Select the correct option.";
  } else if (type === "TRUE_FALSE") {
    if (![0, 1].includes(q.correct_option)) return "Choose whether the statement is true or false.";
  } else if (type === "FILL_BLANK" || type === "SHORT_ANSWER") {
    if (!(q.accepted_answers || []).some((a) => (a || "").trim())) return "Give at least one accepted answer.";
  } else {
    if (!(q.model_answer || "").trim()) return "Give a model answer (used when marking).";
    if (type === "CODING" && !CODING_LANGUAGES.includes(q.language)) return "Choose a programming language.";
  }
  if (!(q.topic || "").trim()) return "Topic is required.";
  if (!DIFFICULTIES.includes(q.difficulty)) return "Choose a difficulty.";
  if (q.marks !== undefined && (!Number.isInteger(Number(q.marks)) || Number(q.marks) < 1 || Number(q.marks) > 100))
    return "Marks must be a whole number from 1 to 100.";
  return "";
}

/** The payload fields for one question type (drops fields that do not apply). */
export function cleanQuestion(q) {
  const type = q.question_type || "MULTIPLE_CHOICE";
  const base = { question_type: type, text: q.text.trim(), topic: q.topic.trim(), difficulty: q.difficulty,
    explanation: (q.explanation || "").trim(), marks: Number(q.marks || 1) };
  if (type === "MULTIPLE_CHOICE") return { ...base, options: q.options.map((o) => o.trim()), correct_option: q.correct_option };
  if (type === "TRUE_FALSE") return { ...base, correct_option: q.correct_option };
  if (type === "FILL_BLANK" || type === "SHORT_ANSWER")
    return { ...base, accepted_answers: (q.accepted_answers || []).map((a) => a.trim()).filter(Boolean) };
  return { ...base, model_answer: q.model_answer.trim(), language: type === "CODING" ? q.language : null };
}

/** Short label for where a question came from. */
export const SOURCE_LABELS = { AI: "AI", FALLBACK: "Offline generator", MANUAL: "Written by instructor" };
