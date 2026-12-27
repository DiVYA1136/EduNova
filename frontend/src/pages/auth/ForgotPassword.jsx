import { Mail } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import AuthInput from "../../components/auth/AuthInput";
import { authService } from "../../services/authService";
import { errorMessage } from "../../services/api";
import AuthShell from "./AuthShell";

export default function ForgotPassword() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e) => {
    e.preventDefault();
    if (!/^\S+@\S+\.\S+$/.test(email.trim())) return setError("Enter the email you sign in with.");
    setBusy(true); setError("");
    try { setSent((await authService.forgotPassword(email.trim())).detail); }
    catch (err) { setError(errorMessage(err)); } finally { setBusy(false); }
  };
  return (
    <AuthShell title="Forgot your password?" subtitle="We'll email you a link to choose a new one.">
      {sent ? (
        <div className="space-y-4 text-sm text-ink-700">
          <p className="auth-ok">{sent}</p>
          <p>The link works once and expires in 60 minutes. Check your spam folder if it does not arrive.</p>
        </div>
      ) : (
        <form onSubmit={submit} className="space-y-4" noValidate>
          <AuthInput id="email" type="email" icon={Mail} label="Email" autoComplete="email" placeholder="The email you sign in with"
            value={email} onChange={(e) => setEmail(e.target.value)} />
          {error && <p className="auth-error" role="alert">{error}</p>}
          <button className="auth-btn" disabled={busy}>{busy ? "Sending…" : "Send reset link"}</button>
        </form>
      )}
      <p className="mt-4 text-center text-sm text-ink-500"><Link to="/login" className="auth-link">Back to sign in</Link></p>
    </AuthShell>
  );
}
