import { useState } from "react";
import { Check, Copy, ShieldAlert } from "lucide-react";
import Modal from "../../components/common/Modal";
import { APP_NAME, LOGIN_PATHS } from "../../utils/brand";

/** Shown once after an admin creates an account or resets a password, so the admin can hand the
 *  credentials over privately. The password is never stored in the browser and never emailed. */
export default function CredentialsDialog({ creds, onClose }) {
  const [copied, setCopied] = useState(false);
  if (!creds) return null;
  const url = `${window.location.origin}${LOGIN_PATHS[creds.role] || "/login"}`;
  const code = creds.access_code; // admins and instructors: their permanent six-digit code, shown only now
  const role = creds.role.charAt(0) + creds.role.slice(1).toLowerCase();
  const text = [
    `${APP_NAME} account (${role})`,
    `Name: ${creds.full_name}`,
    ...(creds.id_number ? [`ID / Roll number: ${creds.id_number}`] : []),
    `Sign in at: ${url}`,
    ...(code ? [`Access code (step 1, keep it; it does not change): ${code.code}`] : []),
    `Email: ${creds.email}`,
    ...(creds.password ? [`Temporary password: ${creds.password}`,
      "You will be asked to choose your own password when you first sign in."]
      : ["Set your password with the invitation link sent to your email."]),
  ].join("\n");

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };

  const close = () => { setCopied(false); onClose(); };
  const row = (label, value, mono) => (
    <div className="grid grid-cols-1 gap-0.5 py-2 sm:grid-cols-[9rem_minmax(0,1fr)] sm:gap-3">
      <dt className="text-xs font-semibold uppercase tracking-wide text-ink-500">{label}</dt>
      <dd className={`break-all text-sm text-ink-900 ${mono ? "font-mono" : ""}`}>{value}</dd>
    </div>
  );

  return (
    <Modal open title={creds.reset ? "Password reset: credentials" : "Account created: credentials"} onClose={close}
      footer={<>
        <button className="btn-secondary" onClick={copy}>{copied ? <><Check className="h-4 w-4" /> Copied</> : <><Copy className="h-4 w-4" /> Copy details</>}</button>
        <button className="btn-primary" onClick={close}>Done</button>
      </>}>
      <div className="banner-amber mb-3 flex gap-2 px-3.5 py-2.5 text-sm">
        <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
        <p>{code && !creds.password ? "This access code is" : code ? "This access code and password are" : "This password is"} shown
          only now. Give {code && creds.password ? "them" : "it"} to {creds.full_name} privately (in person or a direct
          message), not in a group chat or email.{creds.password ? " They must change the password when they first sign in." : ""}
          {code ? " The code is needed at every sign-in, before the email and password." : ""}</p>
      </div>
      <dl className="divide-y divide-cream-200">
        {row("Role", role)}
        {row("Name", creds.full_name)}
        {creds.id_number && row("ID / Roll number", creds.id_number, true)}
        {row("Sign-in page", url)}
        {row("Email", creds.email)}
        {code && row("Access code", <span className="flex flex-wrap items-center gap-2"><span className="select-all text-lg font-bold tracking-[0.3em]">{code.code}</span>
          <span className="text-xs font-normal text-ink-500">permanent · valid until an admin regenerates or revokes it</span></span>, true)}
        {creds.password && row("Temporary password", creds.password, true)}
      </dl>
    </Modal>
  );
}
