import { Copy, History, KeySquare, Search } from "lucide-react";
import { useState } from "react";
import EmptyState from "../../components/common/EmptyState";
import ErrorState from "../../components/common/ErrorState";
import Loader from "../../components/common/Loader";
import Modal from "../../components/common/Modal";
import { useToast } from "../../context/ToastContext";
import { errorMessage } from "../../services/api";
import PageHeader from "../../components/common/PageHeader";
import { useApi } from "../../hooks/useApi";
import { userService } from "../../services/userService";
import { fmtDate, fmtDateTime } from "../../utils/format";
import AccessCodeDialog from "./AccessCodeDialog";

const LABEL = { NONE: "No code", ACTIVE: "Active", EXPIRED: "Expired", REVOKED: "Revoked" };
const TONE = { ACTIVE: "bg-[#E6F4EA] text-[#1D6E42]", EXPIRED: "bg-[#FDF4E3] text-[#8C5319]", REVOKED: "bg-[#FCE8EA] text-[#B42336]", NONE: "bg-cream-200 text-ink-700" };
const EVENT = { issued: "Code issued", regenerated: "Code regenerated", revoked: "Code revoked", verified: "Code verified", refused: "Attempt refused" };
const REASON = {
  access_code_invalid: "wrong code", access_code_expired: "expired code", access_code_revoked: "revoked code",
  access_code_wrong_role: "code for another role", access_code_missing: "sign-in without a verified code",
  access_code_mismatch: "pass belonged to another account", inactive: "account deactivated",
  TEMPORARY: "temporary", STANDARD: "standard",
};

function HistoryDialog({ account, onClose }) {
  const { data, loading, error, reload } = useApi(
    () => (account ? userService.accessCodeHistory(account.user_id) : Promise.resolve([])), [account]);
  return (
    <Modal open={!!account} title={`Verification history: ${account?.full_name || ""}`} onClose={onClose}
      footer={<button className="btn-secondary" onClick={onClose}>Close</button>}>
      {loading ? <Loader /> : error ? <ErrorState message={error} onRetry={reload} /> : data.length === 0 ? (
        <p className="text-sm text-ink-500">No code activity yet.</p>
      ) : (
        <ul className="divide-y divide-cream-200 text-sm">
          {data.map((e, i) => (
            <li key={i} className="flex flex-wrap items-baseline justify-between gap-2 py-2">
              <span className={e.event === "refused" ? "text-[#B42336]" : "text-ink-900"}>
                {EVENT[e.event] || e.event}{e.detail ? ` (${REASON[e.detail] || e.detail})` : ""}{e.by ? ` by ${e.by}` : ""}
              </span>
              <span className="text-xs text-ink-500">{fmtDateTime(e.at)}{e.ip ? ` · ${e.ip}` : ""}</span>
            </li>
          ))}
        </ul>
      )}
    </Modal>
  );
}

/** The codes just assigned in bulk, shown once so the admin can hand each one over privately. */
function AssignedDialog({ rows, onClose }) {
  const toast = useToast();
  const copy = async () => {
    const text = rows.map((r) => `${r.full_name} (${r.role === "ADMIN" ? "Admin" : "Instructor"}, ${r.email}): ${r.code}`).join("\n");
    try { await navigator.clipboard.writeText(text); toast.success("Codes copied"); }
    catch { toast.error("Copy failed; select the codes and copy them manually."); }
  };
  return (
    <Modal open={!!rows} title="Codes assigned" onClose={onClose}
      footer={<button className="btn-secondary" onClick={onClose}>Done</button>}>
      {rows?.length === 0 ? <p className="text-sm text-ink-700">Every active admin and instructor already has a code. Nothing was changed.</p> : (
        <div className="space-y-3 text-sm">
          <p className="banner-amber px-3.5 py-2.5">Give each person their code privately now. These codes will not be shown again.</p>
          <ul className="divide-y divide-cream-200">
            {rows?.map((r) => (
              <li key={r.user_id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <span><span className="font-semibold text-ink-900">{r.full_name}</span>
                  <span className="block break-all text-xs text-ink-500">{r.role === "ADMIN" ? "Admin" : "Instructor"} · {r.email}</span></span>
                <span className="select-all font-mono text-lg font-bold tracking-[0.3em] text-ink-900">{r.code}</span>
              </li>
            ))}
          </ul>
          <button type="button" className="btn-secondary btn-sm" onClick={copy}><Copy className="h-4 w-4" /> Copy all</button>
        </div>
      )}
    </Modal>
  );
}

/** Every admin and instructor with the state of their access code. Codes themselves are never listed. */
export default function AccessCodes() {
  const [role, setRole] = useState("");
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [codeFor, setCodeFor] = useState(null);
  const [historyFor, setHistoryFor] = useState(null);
  const [assigned, setAssigned] = useState(null);
  const [assigning, setAssigning] = useState(false);
  const toast = useToast();
  const { data, loading, error, reload } = useApi(
    () => userService.accessCodes({ role: role || undefined, status: status || undefined, search: search.trim() || undefined }),
    [role, status, search]);
  const missing = (data || []).filter((a) => a.is_active && a.status !== "ACTIVE").length;
  const assignMissing = async () => {
    setAssigning(true);
    try { setAssigned(await userService.assignMissingAccessCodes()); reload(); }
    catch (e) { toast.error(errorMessage(e)); } finally { setAssigning(false); }
  };

  return (
    <>
      <PageHeader title="Access codes"
        subtitle="Every admin and instructor has one permanent six-digit code, entered before their email and password. It changes only when you regenerate or revoke it; a new code is shown only once."
        actions={<button className="btn-primary whitespace-nowrap" disabled={assigning} onClick={assignMissing}
          title="Give a code to every active admin and instructor who has none; existing codes stay the same">
          <KeySquare className="h-4 w-4" /> Assign missing codes{!loading && !role && !status && !search ? ` (${missing})` : ""}</button>} />
      <div className="card mb-4 grid grid-cols-1 gap-3 p-4 sm:grid-cols-3">
        <div className="relative">
          <label className="sr-only" htmlFor="ac-search">Search</label>
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-ink-400" />
          <input id="ac-search" className="input pl-9" placeholder="Name or email" value={search} maxLength={100}
            onChange={(e) => setSearch(e.target.value)} />
        </div>
        <div>
          <label className="sr-only" htmlFor="ac-role">Role</label>
          <select id="ac-role" className="input" value={role} onChange={(e) => setRole(e.target.value)}>
            <option value="">Admins and instructors</option><option value="ADMIN">Admins</option><option value="INSTRUCTOR">Instructors</option>
          </select>
        </div>
        <div>
          <label className="sr-only" htmlFor="ac-status">Code status</label>
          <select id="ac-status" className="input" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">Any code status</option>
            {Object.entries(LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </div>
      </div>
      {loading ? <Loader /> : error ? <ErrorState message={error} onRetry={reload} /> : data.length === 0 ? (
        <EmptyState icon={KeySquare} title="No matching accounts" message="Change the filters to see more accounts." />
      ) : (
        <div className="card overflow-x-auto">
          <table className="min-w-full divide-y divide-cream-300">
            <thead className="table-head"><tr>
              {[["Account"], ["Role", "hidden sm:table-cell"], ["Code"], ["Created", "hidden md:table-cell"], ["Last used", "hidden lg:table-cell"], [""]].map(([h, cls]) =>
                <th key={h || "actions"} className={`table-th ${cls || ""}`}>{h}</th>)}
            </tr></thead>
            <tbody className="divide-y divide-cream-200">
              {data.map((a) => (
                <tr key={a.user_id} className="hover:bg-cream-50/70">
                  <td className="table-td">
                    <p className="font-semibold text-ink-900">{a.full_name}</p>
                    <p className="break-all text-xs text-ink-500">{a.email}</p>
                    <p className="text-xs text-ink-500 sm:hidden">{a.role === "ADMIN" ? "Admin" : "Instructor"}</p>
                    {!a.is_active && <p className="text-xs text-[#8C5319]">Deactivated</p>}
                  </td>
                  <td className="table-td hidden sm:table-cell">{a.role === "ADMIN" ? "Admin" : "Instructor"}</td>
                  <td className="table-td">
                    <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${TONE[a.status]}`}>{LABEL[a.status]}</span>
                    {a.expires_at && a.status === "ACTIVE" && <span className="ml-1 text-xs text-ink-500">until {fmtDate(a.expires_at)}</span>}
                  </td>
                  <td className="table-td hidden text-sm md:table-cell">{a.created_at ? fmtDate(a.created_at) : "—"}</td>
                  <td className="table-td hidden text-sm lg:table-cell">{a.last_used_at ? fmtDateTime(a.last_used_at) : "—"}</td>
                  <td className="table-td whitespace-nowrap text-right">
                    {a.is_active && <button className="btn-ghost btn-sm" onClick={() => setCodeFor({ id: a.user_id, full_name: a.full_name })}
                      aria-label={`Manage access code for ${a.full_name}`}><KeySquare className="h-4 w-4" /><span className="hidden md:inline"> Manage</span></button>}
                    <button className="btn-ghost btn-sm" onClick={() => setHistoryFor(a)} aria-label={`Verification history for ${a.full_name}`}>
                      <History className="h-4 w-4" /><span className="hidden md:inline"> History</span></button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <AccessCodeDialog instructor={codeFor} onClose={() => setCodeFor(null)} onChange={reload} />
      <HistoryDialog account={historyFor} onClose={() => setHistoryFor(null)} />
      <AssignedDialog rows={assigned} onClose={() => setAssigned(null)} />
    </>
  );
}
