export default function CourseSelect({ courses, value, onChange, allowAll = false, label = "Course" }) {
  return (
    <div className="min-w-[14rem]">
      <label className="label">{label}</label>
      <select className="input" value={value ?? ""} onChange={(e) => onChange(e.target.value ? Number(e.target.value) : null)}>
        {allowAll && <option value="">All courses</option>}
        {!allowAll && !value && <option value="">Select a course…</option>}
        {courses.map((c) => <option key={c.id} value={c.id}>{c.code} — {c.title}</option>)}
      </select>
    </div>
  );
}
