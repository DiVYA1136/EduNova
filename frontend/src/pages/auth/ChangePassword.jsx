import { useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import AuthInput from "../../components/auth/AuthInput";
import { homeFor, loginPathFor, useAuth } from "../../context/AuthContext";
import { errorMessage } from "../../services/api";
import { authService } from "../../services/authService";
import AuthShell from "./AuthShell";

/** Shown after signing in with a temporary password an administrator set. The backend blocks every other
 *  API call for this account until the password is changed, so this page is the only way forward. */
export default function ChangePassword() {
  const { user, loading, updateUser, logout } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ current: "", next: "", confirm: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (loading) return null;
  if (!user) return <Navigate to="/login" replace />;
  if (!user.must_change_password) return <Navigate to={homeFor(user.role)} replace />;

  const submit = async (e) => {
    e.preventDefault();
    if (!form.current) return setError("Enter the temporary password you were given.");
    if (form.next.length < 8 || !/[A-Za-z]/.test(form.next) || !/\d/.test(form.next))
      return setError("New password must be at least 8 characters with letters and digits.");
    if (form.next !== form.confirm) return setError("Passwords do not match.");
    setBusy(true);
    setError("");
    try {
      await authService.changePassword(form.current, form.next);
      updateUser({ ...user, must_change_password: false });
      navigate(homeFor(user.role), { replace: true });
    } catch (err) {
      setError(errorMessage(err, "Could not change the password"));
    } finally {
      setBusy(false);
    }
  };

  const field = (key, label, auto) => (
    <AuthInput id={key} label={label} type="password" autoComplete={auto} value={form[key]}
      onChange={(e) => setForm({ ...form, [key]: e.target.value })} />
  );

  return (
    <AuthShell title="Choose a new password" variant={user.role === "ADMIN" ? "admin" : user.role === "INSTRUCTOR" ? "instructor" : "student"}
      subtitle="Your account was set up with a temporary password. Choose your own before continuing.">
      <form onSubmit={submit} className="space-y-4" noValidate>
        {field("current", "Temporary password", "current-password")}
        {field("next", "New password", "new-password")}
        {field("confirm", "Confirm new password", "new-password")}
        {error && <p className="auth-error" role="alert">{error}</p>}
        <button className="auth-btn" disabled={busy}>{busy ? "Saving…" : "Save new password"}</button>
      </form>
      <button type="button" className="mt-4 w-full text-center text-xs text-ink-500 hover:text-brand-700 hover:underline"
        onClick={() => { const role = user.role; logout(); navigate(loginPathFor(role), { replace: true }); }}>
        Sign out
      </button>
    </AuthShell>
  );
}
