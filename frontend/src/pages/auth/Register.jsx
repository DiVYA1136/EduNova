import { IdCard, Mail, User } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import AuthInput from "../../components/auth/AuthInput";
import { useAuth } from "../../context/AuthContext";
import { errorMessage } from "../../services/api";
import { authService } from "../../services/authService";
import AuthShell from "./AuthShell";

const ICONS = { full_name: User, email: Mail, id_number: IdCard };

export default function Register() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ full_name: "", email: "", id_number: "", password: "", confirm: "" });
  const [open, setOpen] = useState(null); // null = checking; public sign-up is off unless the backend enables it
  useEffect(() => {
    authService.options().then((o) => setOpen(Boolean(o.student_registration))).catch(() => setOpen(false));
  }, []);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const validate = () => {
    if (form.full_name.trim().length < 2) return "Enter your full name.";
    if (!/^\S+@\S+\.\S+$/.test(form.email)) return "Enter a valid email address.";
    if (!/^[A-Za-z0-9][A-Za-z0-9\-_/.]{2,29}$/.test(form.id_number.trim()))
      return "Enter your ID / roll number (3-30 letters, digits, - _ / .).";
    if (form.password.length < 8 || !/[A-Za-z]/.test(form.password) || !/\d/.test(form.password))
      return "Password must be at least 8 characters with letters and digits.";
    if (form.password !== form.confirm) return "Passwords do not match.";
    return "";
  };

  const submit = async (e) => {
    e.preventDefault();
    const v = validate();
    if (v) return setError(v);
    setBusy(true);
    setError("");
    try {
      // No role is sent: the server always creates a student account.
      await register({
        full_name: form.full_name.trim(), email: form.email.trim(), id_number: form.id_number.trim(),
        password: form.password, confirm_password: form.confirm,
      });
      navigate("/student", { replace: true });
    } catch (err) {
      setError(errorMessage(err, "Registration failed"));
    } finally {
      setBusy(false);
    }
  };

  const field = (key, label, type = "text", auto) => (
    <AuthInput id={key} label={label} type={type} icon={ICONS[key]} autoComplete={auto} value={form[key]}
      onChange={(e) => setForm({ ...form, [key]: e.target.value })} />
  );

  if (open === null) return null;
  if (!open) {
    return (
      <AuthShell title="Registration is closed" subtitle="Student accounts are created by your administrator.">
        <p className="text-sm text-ink-700">Ask your administrator for your account. They will give you your email and a
          temporary password, which you change the first time you sign in.</p>
        <Link to="/login" className="auth-btn mt-6">Go to student sign in</Link>
      </AuthShell>
    );
  }

  return (
    <AuthShell title="Create a student account" subtitle="Instructors and admins are added by an administrator.">
      <form onSubmit={submit} className="space-y-4" noValidate>
        {field("full_name", "Full name", "text", "name")}
        {field("email", "Email", "email", "email")}
        {field("id_number", "ID / Roll number", "text", "off")}
        {field("password", "Password", "password", "new-password")}
        {field("confirm", "Confirm password", "password", "new-password")}
        {error && <p className="auth-error" role="alert">{error}</p>}
        <button className="auth-btn" disabled={busy}>{busy ? "Creating account…" : "Create account"}</button>
      </form>
      <p className="mt-4 text-center text-sm text-ink-500">
        Already registered? <Link to="/login" className="auth-link">Sign in</Link>
      </p>
    </AuthShell>
  );
}
