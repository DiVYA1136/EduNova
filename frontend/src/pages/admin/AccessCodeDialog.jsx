import { useEffect, useState } from "react";
import { Copy, KeySquare } from "lucide-react";
import Loader from "../../components/common/Loader";
import Modal from "../../components/common/Modal";
import { useToast } from "../../context/ToastContext";
import { errorMessage } from "../../services/api";
import { userService } from "../../services/userService";
import { fmtDateTime } from "../../utils/format";

const LABEL = { NONE: "No code issued", ACTIVE: "Active", EXPIRED: "Expired", REVOKED: "Revoked" };
const TONE = { ACTIVE: "bg-[#E6F4EA] text-[#1D6E42]", EXPIRED: "bg-[#FDF4E3] text-[#8C5319]", REVOKED: "bg-[#FCE8EA] text-[#B42336]", NONE: "bg-cream-200 text-ink-700" };

/** Assign / regenerate / revoke an admin's or instructor's permanent six-digit access code. A code changes only
 *  when an admin regenerates it (after confirming) or revokes it. A new code is shown exactly once. */
export default function AccessCodeDialog({ instructor, onClose, onChange }) {
  const toast = useToast();
  const [info, setInfo] = useState(null);
  const [confirming, setConfirming] = useState(false);
  const [code, setCode] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!instructor) return;
    setInfo(null); setCode(null); setError(""); setConfirming(false);
    userService.accessCode(instructor.id).then(setInfo).catch((e) => setError(errorMessage(e)));
  }, [instructor]);

  const issue = async (regenerate) => {
    setBusy(true); setError(""); setConfirming(false);
    try {
      const r = regenerate ? await userService.regenerateAccessCode(instructor.id) : await userService.assignAccessCode(instructor.id);
      setCode(r.code);
      setInfo(r);
      onChange?.();
    } catch (e) { setError(errorMessage(e)); } finally { setBusy(false); }
  };
  const revoke = async () => {
    setBusy(true); setError("");
    try {
      await userService.revokeAccessCode(instructor.id);
      setCode(null);
      setInfo(await userService.accessCode(instructor.id));
      toast.success("Access code revoked");
      onChange?.();
    } catch (e) { setError(errorMessage(e)); } finally { setBusy(false); }
  };
  const copy = async () => {
    try { await navigator.clipboard.writeText(code); toast.success("Code copied"); }
    catch { toast.error("Copy failed; select the code and copy it manually."); }
  };

  return (
    <Modal open={!!instructor} size="sm" title={`Access code: ${instructor?.full_name || ""}`} onClose={onClose}
      footer={<button className="btn-secondary" onClick={onClose}>{code ? "Done" : "Close"}</button>}>
      {!info && !error && <Loader />}
      {info && (
        <div className="space-y-4 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${TONE[info.status]}`}>{LABEL[info.status]}</span>
            {info.status === "ACTIVE" && !info.expires_at && <span className="rounded-full bg-cream-200 px-2.5 py-0.5 text-xs font-medium text-ink-700">Permanent</span>}
            {info.status !== "NONE" && <span className="text-xs text-ink-500">Issued {fmtDateTime(info.created_at)}{info.expires_at ? ` · expires ${fmtDateTime(info.expires_at)}` : ""}</span>}
          </div>
          {info.last_used_at && <p className="text-xs text-ink-500">Last used {fmtDateTime(info.last_used_at)}</p>}
          {code && (
            <div className="rounded-xl border border-[#C7E5D0] bg-[#E6F4EA] p-4 text-center">
              <p className="mb-2 text-xs font-medium text-[#1D6E42]">Give this code to the account holder privately now. It will not be shown again.</p>
              <p className="select-all font-mono text-3xl font-bold tracking-[0.4em] text-ink-900">{code}</p>
              <button type="button" className="btn-secondary btn-sm mt-3" onClick={copy}><Copy className="h-4 w-4" /> Copy</button>
            </div>
          )}
          {confirming ? (
            <div className="banner-amber p-3.5" role="alert">
              <p className="text-sm">Regenerating stops the current code working immediately. {instructor?.full_name} will need the new code to sign in. Continue?</p>
              <div className="mt-3 flex flex-wrap gap-2">
                <button type="button" className="btn-primary btn-sm" disabled={busy} onClick={() => issue(true)}>Yes, regenerate</button>
                <button type="button" className="btn-secondary btn-sm" disabled={busy} onClick={() => setConfirming(false)}>Keep current code</button>
              </div>
            </div>
          ) : (
            <div className="flex flex-wrap items-end gap-2">
              {info.status === "ACTIVE" ? (
                <button type="button" className="btn-secondary" disabled={busy} onClick={() => setConfirming(true)}>
                  <KeySquare className="h-4 w-4" /> Regenerate code</button>
              ) : (
                <button type="button" className="btn-primary" disabled={busy} onClick={() => issue(false)}>
                  <KeySquare className="h-4 w-4" /> Assign code</button>
              )}
              {info.status === "ACTIVE" && <button type="button" className="btn-ghost text-[#B42336]" disabled={busy} onClick={revoke}>Revoke</button>}
            </div>
          )}
          <p className="text-xs text-ink-500">The account holder enters this code before their email and password, every time. It stays the same until you regenerate or revoke it. Codes are stored only as a secure hash.</p>
        </div>
      )}
      {error && <p className="mt-3 rounded-xl bg-[#FCE8EA] px-3 py-2 text-sm text-[#B42336]" role="alert">{error}</p>}
    </Modal>
  );
}
