import { useEffect, useState } from "react";
import Loader from "../../components/common/Loader";
import Modal from "../../components/common/Modal";
import { useToast } from "../../context/ToastContext";
import { errorMessage } from "../../services/api";
import { userService } from "../../services/userService";
import ProfileInput from "../../components/common/ProfileInput";
import { PROFILE_FIELDS, formValues, payloadFrom } from "../../utils/profileFields";

/** Admin view/edit of one user's role profile (including academic and employment fields). */
export default function ProfileDetailsDialog({ user, onClose }) {
  const toast = useToast();
  const [profile, setProfile] = useState(null);
  const [values, setValues] = useState({});
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!user) return;
    setProfile(null); setError("");
    userService.profile(user.id)
      .then((p) => { setProfile(p); setValues(formValues(p.role, p)); })
      .catch((e) => setError(errorMessage(e)));
  }, [user]);

  const save = async (e) => {
    e.preventDefault();
    setSaving(true); setError("");
    try {
      await userService.updateProfile(user.id, payloadFrom(PROFILE_FIELDS[profile.role], values));
      toast.success("Profile saved");
      onClose();
    } catch (err) { setError(errorMessage(err)); } finally { setSaving(false); }
  };

  return (
    <Modal open={!!user} title={`Profile: ${user?.full_name || ""}`} onClose={onClose}
      footer={<><button className="btn-secondary" onClick={onClose}>Cancel</button>
        <button className="btn-primary" form="profile-form" disabled={saving || !profile}>{saving ? "Saving…" : "Save"}</button></>}>
      {!profile && !error && <Loader />}
      {profile && (
        <form id="profile-form" onSubmit={save} className="grid gap-4 sm:grid-cols-2" noValidate>
          <p className="text-xs text-ink-500 sm:col-span-2">
            {profile.role === "STUDENT" ? `Roll number ${profile.roll_number || "—"}` : profile.role === "INSTRUCTOR" ? `Instructor code ${profile.instructor_code || "—"}` : "Administrator"}
            {" · "}Last sign-in {profile.last_login ? new Date(profile.last_login).toLocaleString() : "not recorded yet"}
          </p>
          {PROFILE_FIELDS[profile.role].map((f) => (
            <ProfileInput key={f.key} field={f} value={values[f.key]} onChange={(v) => setValues({ ...values, [f.key]: v })} />
          ))}
        </form>
      )}
      {error && <p className="mt-3 rounded-xl bg-[#FCE8EA] px-3 py-2 text-sm text-[#B42336]" role="alert">{error}</p>}
    </Modal>
  );
}
