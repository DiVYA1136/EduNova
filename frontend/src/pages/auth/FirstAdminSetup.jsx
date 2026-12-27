import { useEffect, useState } from "react";
import { Copy, Mail, User } from "lucide-react";
import { Link } from "react-router-dom";
import AuthInput from "../../components/auth/AuthInput";
import Loader from "../../components/common/Loader";
import { useToast } from "../../context/ToastContext";
import { errorMessage } from "../../services/api";
import { authService } from "../../services/authService";
import AuthShell from "./AuthShell";

const EMPTY = { token: "", full_name: "", email: "", password: "", confirm_password: "" };

/** One-time setup of the first administrator on a new deployment. The setup token lives only in the server's
 *  environment and is checked there; this page never signs anyone in. Afterwards the admin signs in like every
 *  other admin: email and password (plus an access code first, only if the server switches admin codes on). */
export default function FirstAdminSetup() {
  const toast = useToast();
  const [available, setAvailable] = useState(null);
  const [form, setForm] = useState(EMPTY);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(null);

  useEffect(() => { authService.setupStatus().then((s) => setAvailable(s.available)).catch(() => setAvailable(false)); }, []);
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    if (form.password !== form.confirm_password) return setError("Passwords do not match.");
    setBusy(true); setError("");
    try {
      const r = await authService.createFirstAdmin(form);
      setForm(EMPTY);
      setDone(r);
    } catch (err) { setError(errorMessage(err, "Setup failed")); } finally { setBusy(false); }
  };
  const copy = async () => {
    try { await navigator.clipboard.writeText(done.access_code.code); toast.success("Code copied"); }
    catch { toast.error("Copy failed; select the code and copy it manually."); }
  };

  if (available === null) return <Loader full />;
  if (done && !done.access_code) {
    return (
      <AuthShell title="First administrator created" subtitle={`Your administrator account (${done.user.email}) is ready.`} variant="admin">
        <div className="space-y-4 text-sm">
          <p className="text-ink-700">Sign in with your email and password to open the admin dashboard.</p>
          <p className="text-ink-700">Setup is now closed. You can remove <code>BOOTSTRAP_TOKEN</code> from the server&apos;s environment.</p>
          <Link to={done.next} className="auth-btn">Continue to admin sign-in</Link>
        </div>
      </AuthShell>
    );
  }
  if (done) {
    return (
      <AuthShell title="First administrator created" subtitle="Save your access code now. It will not be shown again." variant="admin">
        <div className="space-y-4 text-sm">
          <div className="rounded-xl border border-[#C7E5D0] bg-[#E6F4EA] p-4 text-center">
            <p className="mb-2 text-xs font-medium text-[#1D6E42]">Your permanent admin access code ({done.user.email})</p>
            <p className="select-all font-mono text-3xl font-bold tracking-[0.4em] text-ink-900">{done.access_code.code}</p>
            <button type="button" className="btn-secondary btn-sm mt-3" onClick={copy}><Copy className="h-4 w-4" /> Copy</button>
          </div>
          <p className="text-ink-700">You sign in like every administrator: enter this code first, then your email and password. It stays the same until an administrator regenerates or revokes it.</p>
          <p className="text-ink-700">Setup is now closed. You can remove <code>BOOTSTRAP_TOKEN</code> from the server&apos;s environment.</p>
          <Link to={done.next} className="auth-btn">Continue to admin sign-in</Link>
        </div>
      </AuthShell>
    );
  }
  if (!available) {
    return (
      <AuthShell title="Setup is not available" subtitle="The first administrator has already been set up, or setup is switched off." variant="admin">
        <p className="text-sm text-ink-700">Administrators sign in with their email and password. Ask an existing administrator if you need an account.</p>
        <Link to="/admin/login" className="auth-btn mt-4">Go to admin sign-in</Link>
      </AuthShell>
    );
  }
  return (
    <AuthShell title="Create the first administrator" subtitle="One-time setup for a new installation. You need the setup token from the server's configuration." variant="admin">
      <form onSubmit={submit} className="space-y-4" noValidate>
        <AuthInput id="setup-token" type="password" label="Setup token" autoComplete="off" value={form.token} onChange={set("token")} required />
        <AuthInput id="setup-name" icon={User} label="Full name" autoComplete="name" value={form.full_name} onChange={set("full_name")} required />
        <AuthInput id="setup-email" type="email" icon={Mail} label="Email" autoComplete="email" value={form.email} onChange={set("email")} required />
        <AuthInput id="setup-password" type="password" label="Password" autoComplete="new-password" hint="At least 8 characters, with letters and numbers."
          value={form.password} onChange={set("password")} required />
        <AuthInput id="setup-confirm" type="password" label="Confirm password" autoComplete="new-password" value={form.confirm_password} onChange={set("confirm_password")} required />
        {error && <p className="auth-error" role="alert">{error}</p>}
        <button type="submit" className="auth-btn" disabled={busy}>{busy ? "Creating…" : "Create administrator"}</button>
      </form>
    </AuthShell>
  );
}
