import { useState } from "react";

/** Admin course form. `course` null → create (code editable). */
export default function CourseForm({ course, instructors, onSubmit, formId = "course-form" }) {
  const [form, setForm] = useState({
    code: course?.code || "", title: course?.title || "", description: course?.description || "",
    category: course?.category || "", instructor_id: course?.instructor?.id ?? "",
    objectives: course?.objectives || "", duration_weeks: course?.duration_weeks ?? "",
    difficulty: course?.difficulty || "", is_published: course?.is_published ?? true,
  });
  const [error, setError] = useState("");
  const submit = async (e) => {
    e.preventDefault();
    if (!course && !/^[A-Za-z0-9_-]{2,20}$/.test(form.code)) return setError("Code: 2–20 letters, digits, - or _.");
    if (form.title.trim().length < 2) return setError("Title is required.");
    if (form.category.trim().length > 60) return setError("Category: at most 60 characters.");
    const weeks = form.duration_weeks === "" ? null : Number(form.duration_weeks);
    if (weeks !== null && (!Number.isInteger(weeks) || weeks < 1 || weeks > 520)) return setError("Duration: a whole number of weeks from 1 to 520.");
    setError("");
    try {
      await onSubmit({
        ...form, title: form.title.trim(), category: form.category.trim(), objectives: form.objectives.trim(),
        duration_weeks: weeks, difficulty: form.difficulty || null,
        instructor_id: form.instructor_id === "" ? null : Number(form.instructor_id),
      });
    } catch (err) {
      setError(err.message);
    }
  };
  return (
    <form id={formId} onSubmit={submit} className="space-y-4" noValidate>
      <div className="grid gap-4 sm:grid-cols-3">
        <div>
          <label className="label">Code</label>
          <input className="input uppercase" disabled={!!course} value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} placeholder="JAVA101" />
        </div>
        <div className="sm:col-span-2">
          <label className="label">Title</label>
          <input className="input" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="Java Programming" />
        </div>
      </div>
      <div>
        <label className="label">Category</label>
        <input className="input" maxLength={60} value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} placeholder="Programming" />
      </div>
      <div>
        <label className="label">Description</label>
        <textarea className="input" rows={3} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
      </div>
      <div>
        <label className="label">Learning objectives</label>
        <textarea className="input" rows={3} maxLength={5000} value={form.objectives} onChange={(e) => setForm({ ...form, objectives: e.target.value })} placeholder="One objective per line" />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <label className="label">Duration (weeks)</label>
          <input className="input" type="number" min={1} max={520} value={form.duration_weeks} onChange={(e) => setForm({ ...form, duration_weeks: e.target.value })} placeholder="e.g. 8" />
        </div>
        <div>
          <label className="label">Difficulty</label>
          <select className="input" value={form.difficulty} onChange={(e) => setForm({ ...form, difficulty: e.target.value })}>
            <option value="">— Not set —</option>
            <option value="EASY">Beginner</option>
            <option value="MEDIUM">Intermediate</option>
            <option value="HARD">Advanced</option>
          </select>
        </div>
      </div>
      <label className="flex items-center gap-2 text-sm text-ink-700">
        <input type="checkbox" className="h-4 w-4 rounded border-cream-400" checked={form.is_published} onChange={(e) => setForm({ ...form, is_published: e.target.checked })} />
        Published (visible in the student course catalog)
      </label>
      <div>
        <label className="label">Instructor</label>
        <select className="input" value={form.instructor_id} onChange={(e) => setForm({ ...form, instructor_id: e.target.value })}>
          <option value="">— Unassigned —</option>
          {instructors.map((i) => <option key={i.id} value={i.id}>{i.full_name}</option>)}
        </select>
      </div>
      {error && <p className="rounded-xl bg-[#FCE8EA] px-3 py-2 text-sm text-[#B42336]">{error}</p>}
    </form>
  );
}
