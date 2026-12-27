import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import AuthInput from "../../components/auth/AuthInput";
import { authService } from "../../services/authService";
import { errorMessage } from "../../services/api";
import { passwordProblem } from "../../utils/password";
import { APP_NAME } from "../../utils/brand";
import AuthShell from "./AuthShell";

/** Handles both /reset-password and /setup-password (first-time setup for admin-created accounts). */
export default function ResetPassword({ setup = false }) {
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const [pw, setPw] = useState("");
  const [confirm, setConfirm] = useState("");
  const [done, setDone] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e) => {
    e.preventDefault();
    const problem = passwordProblem(pw);
    if (problem) return setError(problem);
    if (pw !== confirm) return setError("The two passwords don't match.");
    setBusy(true); setError("");
    try { setDone((await authService.resetPassword(token, pw)).detail); }
    catch (err) { setError(errorMessage(err)); } finally { setBusy(false); }
  };
  return (
    <AuthShell title={setup ? "Set up your password" : "Choose a new password"}
      subtitle={setup ? `Welcome to ${APP_NAME}. Pick a password to finish setting up your account.` : "Enter a new password for your account."}>
      {!token ? (
        <p className="auth-error">This link is incomplete. Open the link from your email again, or <Link className="font-semibold underline" to="/forgot-password">request a new one</Link>.</p>
      ) : done ? (
        <div className="space-y-4">
          <p className="auth-ok">{done}</p>
          <Link to="/login" className="auth-btn">Go to sign in</Link>
        </div>
      ) : (
        <form onSubmit={submit} className="space-y-4" noValidate>
          <AuthInput id="pw" type="password" label="New password" autoComplete="new-password" hint="At least 8 characters, with letters and digits."
            value={pw} onChange={(e) => setPw(e.target.value)} />
          <AuthInput id="pw2" type="password" label="Confirm password" autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} />
          {error && <p className="auth-error" role="alert">{error}{/expired|invalid/i.test(error) && <> <Link className="font-semibold underline" to="/forgot-password">Request a new link</Link></>}</p>}
          <button className="auth-btn" disabled={busy}>{busy ? "Saving…" : "Save password"}</button>
        </form>
      )}
    </AuthShell>
  );
}
