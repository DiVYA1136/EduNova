import { ArrowRight, KeyRound } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import AuthInput from "../../components/auth/AuthInput";
import { landingFor, useAuth } from "../../context/AuthContext";
import { errorMessage } from "../../services/api";
import { authService } from "../../services/authService";
import { codeRequired, signInPass } from "../../utils/signInPass";
import AuthShell from "./AuthShell";

const PAGES = {
  ADMIN: { variant: "admin", title: "Administrator verification", who: "administrator" },
  INSTRUCTOR: { variant: "instructor", title: "Instructor verification", who: "instructor" },
};

/** Step 1 of admin and instructor sign-in: the six-digit code an administrator issued. A correct code only opens
 *  the matching email/password page for 10 minutes; it never signs anyone in. */
export default function VerifyCode({ portal }) {
  const { user } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const page = PAGES[portal];
  const [code, setCode] = useState("");
  const [error, setError] = useState(location.state?.reason || "");
  const [busy, setBusy] = useState(false);

  // If this role does not need a code (admins, by default), go straight to the email/password page.
  const [opts, setOpts] = useState(null);
  useEffect(() => { authService.options().then(setOpts).catch(() => setOpts({})); }, []);

  if (user) return <Navigate to={landingFor(user)} replace />;
  if (opts === null) return null;
  if (!codeRequired(portal, opts)) return <Navigate to={`/${portal.toLowerCase()}/login${location.search}`} replace />;

  const verify = async (e) => {
    e.preventDefault();
    if (!/^\d{6}$/.test(code)) return setError("Enter the six-digit code from your administrator.");
    setBusy(true);
    setError("");
    try {
      const r = await authService.verifyAccessCode(portal, code);
      signInPass.set(portal, r.gate_token, r.expires_in_minutes);
      navigate(`${r.next}${location.search}`, { replace: true });
    } catch (err) {
      setCode("");
      setError(errorMessage(err, "Could not verify the code"));
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthShell title={page.title} subtitle={`Step 1 of 2. Enter the access code your administrator gave you.`} variant={page.variant}>
      <form onSubmit={verify} className="space-y-4" noValidate>
        <AuthInput id="access-code" icon={KeyRound} label="Six-digit access code" className="pr-12 text-center font-mono !text-xl tracking-[0.4em]"
          inputMode="numeric" autoComplete="one-time-code" maxLength={6} placeholder="••••••" value={code} autoFocus
          hint={`After the code is accepted you sign in with your ${page.who} email and password.`}
          onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))} />
        {error && <p className="auth-error" role="alert">{error}</p>}
        <button type="submit" className="auth-btn" disabled={busy}>{busy ? "Verifying…" : <>Verify code <ArrowRight className="h-5 w-5" aria-hidden="true" /></>}</button>
      </form>
      <p className="mt-4 text-center text-xs text-ink-500">
        No code, or it stopped working? Ask an administrator for a new one.
        <br /><Link to="/login" className="mt-1 inline-block auth-link">Student sign in</Link>
      </p>
    </AuthShell>
  );
}
