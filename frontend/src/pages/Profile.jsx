import { useEffect, useRef, useState } from "react";
import { Camera, Trash2, UserRound } from "lucide-react";
import Loader from "../components/common/Loader";
import PageHeader from "../components/common/PageHeader";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { authService } from "../services/authService";
import { errorMessage } from "../services/api";
import { passwordProblem } from "../utils/password";
import ProfileInput from "../components/common/ProfileInput";
import { PROFILE_FIELDS, formValues, payloadFrom } from "../utils/profileFields";

const fmt = (d) => (d ? new Date(d).toLocaleString() : "—");

export default function Profile() {
  const { user, updateUser } = useAuth();
  const toast = useToast();
  const [profile, setProfile] = useState(null);
  const [loadError, setLoadError] = useState("");
  const [names, setNames] = useState({ first_name: user.first_name || user.full_name, last_name: user.last_name || "" });
  const [values, setValues] = useState({});
  const [saving, setSaving] = useState(false);
  const [photo, setPhoto] = useState(null);
  const [logins, setLogins] = useState([]);
  const fileRef = useRef(null);
  const [pw, setPw] = useState({ current: "", next: "", confirm: "" });
  const [pwError, setPwError] = useState("");
  const [savingPw, setSavingPw] = useState(false);
  const fields = PROFILE_FIELDS[user.role];

  const show = (p) => {
    setProfile(p);
    setValues(formValues(user.role, p));
    setNames({ first_name: p.first_name, last_name: p.last_name });
  };
  useEffect(() => {
    authService.myProfile().then(show).catch((e) => setLoadError(errorMessage(e)));
    authService.myLogins().then(setLogins).catch(() => setLogins([]));
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!profile?.profile_image) { setPhoto(null); return undefined; }
    let url;
    authService.photoUrl(profile.profile_image).then((u) => { url = u; setPhoto(u); }).catch(() => setPhoto(null));
    return () => url && URL.revokeObjectURL(url);
  }, [profile?.profile_image]);

  const save = async (e) => {
    e.preventDefault();
    if (!names.first_name.trim()) return toast.error("First name is required.");
    setSaving(true);
    try {
      const p = await authService.updateMyProfile({ first_name: names.first_name.trim(), last_name: names.last_name.trim(),
        ...payloadFrom(fields.filter((f) => f.self), values) });
      show(p);
      updateUser({ ...user, first_name: p.first_name, last_name: p.last_name, full_name: p.full_name });
      toast.success("Profile updated");
    } catch (err) { toast.error(errorMessage(err)); } finally { setSaving(false); }
  };
  const upload = async (file) => {
    if (!file) return;
    if (file.size > 2 * 1024 * 1024) return toast.error("Profile photo must be 2 MB or smaller.");
    try { show(await authService.uploadPhoto(file)); toast.success("Photo updated"); }
    catch (err) { toast.error(errorMessage(err)); } finally { if (fileRef.current) fileRef.current.value = ""; }
  };
  const removePhoto = async () => {
    try { await authService.removePhoto(); setProfile({ ...profile, profile_image: null }); toast.success("Photo removed"); }
    catch (err) { toast.error(errorMessage(err)); }
  };
  const savePw = async (e) => {
    e.preventDefault();
    if (!pw.current) return setPwError("Enter your current password.");
    const problem = passwordProblem(pw.next);
    if (problem) return setPwError(problem);
    if (pw.next !== pw.confirm) return setPwError("The new passwords don't match.");
    setSavingPw(true); setPwError("");
    try {
      await authService.changePassword(pw.current, pw.next);
      setPw({ current: "", next: "", confirm: "" });
      toast.success("Password changed");
    } catch (err) { setPwError(errorMessage(err)); } finally { setSavingPw(false); }
  };

  if (loadError) return <p className="rounded-xl bg-[#FCE8EA] px-3.5 py-2.5 text-sm text-[#B42336]" role="alert">{loadError}</p>;
  if (!profile) return <Loader />;
  const idLabel = user.role === "STUDENT" ? "Roll number" : user.role === "INSTRUCTOR" ? "Instructor code" : null;
  const idValue = user.role === "STUDENT" ? profile.roll_number : profile.instructor_code;

  return (
    <>
      <PageHeader title="My profile" subtitle="Your personal details, photo, sign-in activity and password." />
      <form onSubmit={save} className="card mb-6 space-y-6 p-6" noValidate>
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center">
          <div className="flex h-20 w-20 shrink-0 items-center justify-center overflow-hidden rounded-full border border-brand-200 bg-brand-50">
            {photo ? <img src={photo} alt="Profile" className="h-full w-full object-cover" /> : <UserRound className="h-10 w-10 text-brand-700" />}
          </div>
          <div className="flex flex-wrap gap-2">
            <input ref={fileRef} type="file" accept="image/png,image/jpeg" className="hidden" id="photo" onChange={(e) => upload(e.target.files?.[0])} />
            <label htmlFor="photo" className="btn-secondary btn-sm cursor-pointer"><Camera className="h-4 w-4" /> {profile.profile_image ? "Change photo" : "Upload photo"}</label>
            {profile.profile_image && <button type="button" className="btn-ghost btn-sm text-[#B42336]" onClick={removePhoto}><Trash2 className="h-4 w-4" /> Remove</button>}
            <p className="w-full text-xs text-ink-500">PNG or JPEG, up to 2 MB.</p>
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div><label className="label" htmlFor="first">First name</label>
            <input id="first" className="input" maxLength={60} value={names.first_name} onChange={(e) => setNames({ ...names, first_name: e.target.value })} /></div>
          <div><label className="label" htmlFor="last">Last name</label>
            <input id="last" className="input" maxLength={60} value={names.last_name} onChange={(e) => setNames({ ...names, last_name: e.target.value })} /></div>
          <div><label className="label">Email</label><input className="input bg-cream-100" value={profile.email} disabled /></div>
          <div><label className="label">Role</label><input className="input bg-cream-100" value={user.role[0] + user.role.slice(1).toLowerCase()} disabled /></div>
          {idLabel && <div><label className="label">{idLabel}</label><input className="input bg-cream-100" value={idValue || "—"} disabled /></div>}
          <div><label className="label">Account status</label><input className="input bg-cream-100" value={profile.account_status} disabled /></div>
          {fields.map((f) => (
            <ProfileInput key={f.key} field={f} value={values[f.key]} disabled={!f.self}
              onChange={(v) => setValues({ ...values, [f.key]: v })} />
          ))}
        </div>
        <p className="text-xs text-ink-500">Greyed-out details (email, role, ID and institutional fields) are managed by an administrator.</p>
        <button className="btn-primary" disabled={saving}>{saving ? "Saving…" : "Save profile"}</button>
      </form>

      <div className="grid gap-6 lg:grid-cols-2">
        <form onSubmit={savePw} className="card space-y-4 p-6" noValidate>
          <h2 className="font-display font-bold text-ink-900">Change password</h2>
          <div><label className="label" htmlFor="cur">Current password</label>
            <input id="cur" type="password" autoComplete="current-password" className="input" value={pw.current} onChange={(e) => setPw({ ...pw, current: e.target.value })} /></div>
          <div><label className="label" htmlFor="new">New password</label>
            <input id="new" type="password" autoComplete="new-password" className="input" value={pw.next} onChange={(e) => setPw({ ...pw, next: e.target.value })} />
            <p className="mt-1 text-xs text-ink-500">At least 8 characters, with letters and digits.</p></div>
          <div><label className="label" htmlFor="conf">Confirm new password</label>
            <input id="conf" type="password" autoComplete="new-password" className="input" value={pw.confirm} onChange={(e) => setPw({ ...pw, confirm: e.target.value })} /></div>
          {pwError && <p className="rounded-xl bg-[#FCE8EA] px-3 py-2 text-sm text-[#B42336]">{pwError}</p>}
          <button className="btn-primary" disabled={savingPw}>{savingPw ? "Saving…" : "Change password"}</button>
        </form>
        <div className="card p-6">
          <h2 className="mb-1 font-display font-bold text-ink-900">Recent sign-ins</h2>
          <p className="mb-4 text-xs text-ink-500">Last sign-in: {fmt(profile.last_login)}</p>
          {logins.length === 0 ? <p className="text-sm text-ink-500">No sign-ins recorded yet.</p> : (
            <ul className="divide-y divide-cream-200 text-sm">
              {logins.slice(0, 8).map((l) => (
                <li key={l.login_id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                  <span className="text-ink-700">{fmt(l.login_time)}</span>
                  <span className={l.login_status === "SUCCESS" ? "font-medium text-[#1D6E42]" : "font-medium text-[#B42336]"}>
                    {l.login_status === "SUCCESS" ? (l.logout_time ? `Signed out ${new Date(l.logout_time).toLocaleTimeString()}` : "Signed in") : `Failed (${(l.failure_reason || "").replace(/_/g, " ")})`}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </>
  );
}
