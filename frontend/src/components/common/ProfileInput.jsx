/** One role-profile field (see utils/profileFields.js). */
export default function ProfileInput({ field, value, onChange, disabled }) {
  const id = `pf-${field.key}`;
  const common = { id, className: `input${disabled ? " bg-cream-100" : ""}`, value: value ?? "", disabled, onChange: (e) => onChange(e.target.value) };
  let input;
  if (field.type === "textarea") input = <textarea rows={3} maxLength={field.key === "bio" ? 2000 : 500} {...common} />;
  else if (field.type === "select") input = (
    <select {...common}>{field.options.map((o) => <option key={o} value={o}>{o || "—"}</option>)}</select>);
  else input = <input type={field.type || "text"} min={field.min} max={field.max} placeholder={field.placeholder} {...common} />;
  return (
    <div className={field.wide ? "sm:col-span-2" : ""}>
      <label className="label" htmlFor={id}>{field.label}</label>
      {input}
    </div>
  );
}
