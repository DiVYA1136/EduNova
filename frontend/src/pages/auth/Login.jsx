import { ArrowRight, Mail } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import AuthInput from "../../components/auth/AuthInput";
import { homeFor, landingFor, useAuth } from "../../context/AuthContext";
import { errorMessage } from "../../services/api";
import { authService } from "../../services/authService";
import { rememberedEmail } from "../../utils/rememberedEmail";
import { APP_NAME } from "../../utils/brand";
import { codeRequired, signInPass, VERIFY_PATHS } from "../../utils/signInPass";
import AuthShell from "./AuthShell";

const PAGES = {
  STUDENT: { variant: "student", title: "Welcome Back", subtitle: "Sign in to your student portal", emailLabel: "Student Email", action: "Sign In" },
  INSTRUCTOR: { variant: "instructor", title: "Instructor Login", emailLabel: "Instructor Email", action: "Log In" },
  ADMIN: { variant: "admin", title: "Admin Login", emailLabel: "Admin Email", action: "Log In" },
};

/** One sign-in page per role. portal = "STUDENT" | "INSTRUCTOR" | "ADMIN"; the backend refuses other roles. */
export default function Login({ portal = "STUDENT" }) {
  return <LoginForm key={portal} portal={portal} />; // each portal starts with its own form and remembered email
}

function LoginForm({ portal }) {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const page = PAGES[portal];
  const [form, setForm] = useState(() => ({ email: rememberedEmail.get(portal), password: "" }));
  const [remember, setRemember] = useState(() => portal === "STUDENT" || Boolean(rememberedEmail.get(portal)));
  const [error, setError] = useState(new URLSearchParams(location.search).get("expired") ? "Your session expired. Please sign in again." : "");
  const [busy, setBusy] = useState(false);
  // What the server asks for: student sign-up (off by default) and which roles need an access code first
  // (instructors yes, admins no, unless switched). The server checks the code itself either way.
  const [opts, setOpts] = useState(null);
  useEffect(() => { authService.options().then(setOpts).catch(() => setOpts({})); }, []);
  const registration = portal === "STUDENT" && Boolean(opts?.student_registration);
  const needsCode = codeRequired(portal, opts);
  const [storedPass] = useState(() => (portal === "STUDENT" ? null : signInPass.get(portal)));
  const gate = needsCode ? storedPass : null;

  if (user) return <Navigate to={landingFor(user)} replace />;

  if (portal !== "STUDENT" && opts === null) return null; // a moment, until we know whether a code comes first
  if (needsCode && !gate) return <Navigate to={`${VERIFY_PATHS[portal]}${location.search}`} replace />;

  const submit = async (e) => {
    e.preventDefault();
    if (!form.email || !form.password) return setError("Enter your email and password.");
    setBusy(true);
    setError("");
    try {
      const u = await login(form.email.trim(), form.password, portal, gate?.token);
      rememberedEmail.save(portal, remember ? form.email.trim() : "");
      if (needsCode) signInPass.clear(portal); // used up by the server
      const from = location.state?.from;
      if (u.must_change_password) navigate("/change-password", { replace: true });
      else navigate(from && from.startsWith(homeFor(u.role)) ? from : homeFor(u.role), { replace: true });
    } catch (err) {
      const msg = errorMessage(err, "Sign-in failed");
      // The pass lasts 10 minutes, works once and belongs to one account: start again from the code step.
      if (needsCode && err.response?.status === 403 && /access code/i.test(msg)) {
        signInPass.clear(portal);
        navigate(VERIFY_PATHS[portal], { replace: true, state: { reason: msg } });
        return;
      }
      setError(msg);
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthShell title={page.title} subtitle={page.subtitle} variant={page.variant}>
      <form onSubmit={submit} className="space-y-4" noValidate>
        {gate && (
          <div className="flex items-center justify-between gap-2 auth-ok">
            <span>Code verified. Step 2 of 2: sign in within 10 minutes.</span>
            <Link to={VERIFY_PATHS[portal]} className="shrink-0 text-xs font-semibold underline" onClick={() => signInPass.clear(portal)}>Use another code</Link>
          </div>
        )}
        <AuthInput id="email" type="email" icon={Mail} label={page.emailLabel} hideLabel={portal !== "STUDENT"} autoComplete="username"
          placeholder={portal === "STUDENT" ? "e.g. student@edunova.edu" : page.emailLabel} value={form.email}
          onChange={(e) => setForm({ ...form, email: e.target.value })} />
        <AuthInput id="password" type="password" label="Password" hideLabel={portal !== "STUDENT"} autoComplete="current-password"
          placeholder={portal === "STUDENT" ? "Enter your password" : "Password"} value={form.password}
          onChange={(e) => setForm({ ...form, password: e.target.value })} />
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 py-1 text-sm sm:text-base">
          <label className="flex cursor-pointer items-center gap-2.5 font-medium text-ink-900" title="Keeps your email on this device. Your password is never saved.">
            <input type="checkbox" className="h-5 w-5 rounded" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
            Remember me
          </label>
          <Link to="/forgot-password" className="auth-link">Forgot password?</Link>
        </div>
        {error && <p className="auth-error" role="alert">{error}</p>}
        <button type="submit" className="auth-btn" disabled={busy}>{busy ? "Signing in…" : <>{page.action} <ArrowRight className="h-5 w-5" aria-hidden="true" /></>}</button>
      </form>

      {portal === "STUDENT" ? (
        <>
          <p className="mt-6 border-t border-cream-300 pt-5 text-center text-sm text-ink-500">
            New to {APP_NAME}?{" "}
            <Link to="/register" className="auth-link whitespace-nowrap">{registration ? "Create an account" : "Activate your student account"}</Link>
          </p>
          <p className="mt-3 text-center text-xs text-ink-500 sm:text-sm">
            Staff: <Link to="/instructor/verify" className="auth-link">Instructor sign in</Link>
            {" · "}<Link to="/admin/login" className="auth-link">Administrator sign in</Link>
          </p>
        </>
      ) : (
        <p className="mt-4 text-center text-xs text-ink-500">
          There is no public sign-up for this role. Need an account? Contact your administrator.
          <br /><Link to="/login" className="mt-1 inline-block auth-link">Student sign in</Link>
        </p>
      )}
    </AuthShell>
  );
}
