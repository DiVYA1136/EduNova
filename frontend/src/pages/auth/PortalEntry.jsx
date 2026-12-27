import { ChevronRight, GraduationCap, Presentation, ShieldCheck } from "lucide-react";
import BrandMark from "../../components/common/BrandMark";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { authService } from "../../services/authService";
import { APP_TAGLINE, LOGIN_PATHS } from "../../utils/brand";
import { codeRequired } from "../../utils/signInPass";

const PASSWORD = "Sign in with your email and password.";
const CODE_FIRST = "Enter your access code, then your email and password.";
const ENTRIES = [
  { role: "STUDENT", icon: GraduationCap, title: "Student", tone: "bg-[#001B48] text-[#2CC3CF]" },
  { role: "INSTRUCTOR", icon: Presentation, title: "Instructor", tone: "bg-[#05423A] text-[#B3DDD6]" },
  { role: "ADMIN", icon: ShieldCheck, title: "Administrator", tone: "bg-[#FDE7E9] text-[#D81F2A]" },
];

/** Where everyone starts: pick a portal. Instructors enter their access code first; admins go straight to
 *  email and password (unless the server switches the admin code on). */
export default function PortalEntry() {
  // A new installation with no administrator yet offers the one-time setup.
  const [setup, setSetup] = useState(false);
  const [opts, setOpts] = useState(null);
  useEffect(() => {
    authService.setupStatus().then((s) => setSetup(s.available)).catch(() => {});
    authService.options().then(setOpts).catch(() => setOpts({}));
  }, []);
  return (
    <div className="flex min-h-screen items-center justify-center bg-cream-50 px-4 py-10">
      <div className="w-full max-w-md">
        <div className="mb-6 text-center">
          <div className="mb-5 flex justify-center text-ink-900"><BrandMark className="text-4xl sm:text-5xl" markClass="h-11 w-14 text-accent sm:h-14 sm:w-[4.25rem]" /></div>
          <h1 className="font-display text-2xl font-bold tracking-tight text-ink-900">Choose how to sign in</h1>
          <p className="mt-1 text-sm text-ink-500">{APP_TAGLINE}</p>
        </div>
        <ul className="space-y-3">
          {ENTRIES.map(({ role, icon: Icon, title, tone }) => {
            const text = codeRequired(role, opts) ? CODE_FIRST : PASSWORD;
            return (
            <li key={role}>
              <Link to={LOGIN_PATHS[role]} className="card flex items-center gap-4 p-4 transition hover:border-brand-300 hover:shadow-card-hover focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-700">
                <span className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl ${tone}`}><Icon className="h-5 w-5" /></span>
                <span className="min-w-0 flex-1">
                  <span className="block font-display font-bold text-ink-900">{title}</span>
                  <span className="block text-sm text-ink-500">{text}</span>
                </span>
                <ChevronRight className="h-5 w-5 shrink-0 text-ink-500" />
              </Link>
            </li>
          );})}
        </ul>
        {setup && (
          <p className="banner-amber mt-4 px-3.5 py-2.5 text-center text-sm">
            New installation with no administrator yet? <Link className="font-semibold underline" to="/setup">Create the first administrator</Link>
          </p>
        )}
        <p className="mt-6 text-center text-sm text-ink-500">New student? <Link className="auth-link" to="/register">Create an account</Link></p>
      </div>
    </div>
  );
}
