// Role profile fields (the columns of admin / instructor / student profile_details).
// self: the person can edit it on their own Profile page; otherwise only an administrator can.
export const PROFILE_FIELDS = {
  ADMIN: [
    { key: "phone_number", label: "Phone number", self: true, type: "tel" },
    { key: "designation", label: "Designation" },
    { key: "department", label: "Department" },
  ],
  INSTRUCTOR: [
    { key: "phone_number", label: "Phone number", self: true, type: "tel" },
    { key: "qualification", label: "Qualification", self: true, placeholder: "e.g. PhD Computer Science" },
    { key: "specialization", label: "Specialization", self: true },
    { key: "experience_years", label: "Experience (years)", self: true, type: "number", min: 0, max: 60 },
    { key: "designation", label: "Designation" },
    { key: "department", label: "Department" },
    { key: "joining_date", label: "Joining date", type: "date" },
    { key: "bio", label: "Bio", self: true, type: "textarea", wide: true },
  ],
  STUDENT: [
    { key: "phone_number", label: "Phone number", self: true, type: "tel" },
    { key: "date_of_birth", label: "Date of birth", self: true, type: "date" },
    { key: "gender", label: "Gender", self: true, type: "select", options: ["", "Female", "Male", "Other", "Prefer not to say"] },
    { key: "qualification", label: "Qualification", self: true, placeholder: "e.g. B.Tech" },
    { key: "registration_number", label: "Registration number" },
    { key: "department", label: "Department" },
    { key: "academic_year", label: "Academic year", placeholder: "e.g. 2026-27" },
    { key: "registration_date", label: "Registration date", type: "date" },
    { key: "address", label: "Address", self: true, type: "textarea", wide: true },
  ],
};

/** Values for a form: null -> "" so inputs stay controlled. */
export const formValues = (role, profile) =>
  Object.fromEntries(PROFILE_FIELDS[role].map((f) => [f.key, profile?.[f.key] ?? ""]));

/** Payload for the API: only the given fields, "" -> null for optional values, numbers parsed. */
export function payloadFrom(fields, values) {
  const out = {};
  for (const f of fields) {
    let v = values[f.key];
    if (typeof v === "string") v = v.trim();
    if (f.type === "number") v = v === "" || v === null ? null : Number(v);
    else if (v === "" && f.key !== "bio" && f.key !== "address") v = null;
    out[f.key] = v;
  }
  return out;
}
