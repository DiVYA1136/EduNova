import { LogIn } from "lucide-react";
import { useState } from "react";
import EmptyState from "../../components/common/EmptyState";
import ErrorState from "../../components/common/ErrorState";
import Loader from "../../components/common/Loader";
import PageHeader from "../../components/common/PageHeader";
import Pager from "../../components/common/Pager";
import { useApi } from "../../hooks/useApi";
import { userService } from "../../services/userService";
import { fmtDateTime } from "../../utils/format";

const LIMIT = 25;
const STATUSES = ["", "SUCCESS", "FAILED", "BLOCKED"];
const TONE = { SUCCESS: "bg-[#E6F4EA] text-[#1D6E42]", FAILED: "bg-[#FCE8EA] text-[#B42336]", BLOCKED: "bg-[#FDF4E3] text-[#8C5319]" };

/** Every sign-in attempt (public.login_history). Emails typed in failed attempts and passwords are never stored. */
export default function LoginHistory() {
  const [status, setStatus] = useState("");
  const [offset, setOffset] = useState(0);
  const { data, loading, error, reload } = useApi(
    () => userService.loginHistory({ login_status: status || undefined, limit: LIMIT, offset }), [status, offset]);
  return (
    <>
      <PageHeader title="Login history" subtitle="Sign-ins, sign-outs and refused attempts. Passwords are never recorded; attempts with an unknown email are kept without the email." />
      <div className="card mb-4 flex flex-wrap items-center gap-3 p-4">
        <label className="text-sm font-medium text-ink-700" htmlFor="lh-status">Status</label>
        <select id="lh-status" className="input w-48" value={status} onChange={(e) => { setOffset(0); setStatus(e.target.value); }}>
          {STATUSES.map((s) => <option key={s} value={s}>{s ? s[0] + s.slice(1).toLowerCase() : "All attempts"}</option>)}
        </select>
      </div>
      {loading ? <Loader /> : error ? <ErrorState message={error} onRetry={reload} /> : data.items.length === 0 ? (
        <EmptyState icon={LogIn} title="No sign-ins recorded" message="Sign-in activity appears here from the next sign-in onwards." />
      ) : (
        <>
          <div className="card overflow-x-auto">
            <table className="min-w-full divide-y divide-cream-300">
              <thead className="table-head"><tr>{[["When"], ["User"], ["Status"], ["Portal", "hidden md:table-cell"], ["Signed out", "hidden lg:table-cell"], ["IP address", "hidden lg:table-cell"]].map(([h, cls]) => <th key={h} className={`table-th ${cls || ""}`}>{h}</th>)}</tr></thead>
              <tbody className="divide-y divide-cream-200">
                {data.items.map((l) => (
                  <tr key={l.login_id} className="hover:bg-cream-50/70">
                    <td className="table-td whitespace-nowrap">{fmtDateTime(l.login_time)}</td>
                    <td className="table-td">
                      {l.full_name ? <><p className="font-semibold text-ink-900">{l.full_name}</p><p className="text-xs text-ink-500">{l.email} · {l.role?.toLowerCase()}</p></>
                        : <span className="text-ink-400">Unknown account</span>}
                    </td>
                    <td className="table-td">
                      <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${TONE[l.login_status] || ""}`}>{l.login_status}</span>
                      {l.failure_reason && <p className="mt-1 text-xs text-ink-500">{l.failure_reason.replace(/_/g, " ")}</p>}
                    </td>
                    <td className="table-td hidden md:table-cell">{l.portal || "—"}</td>
                    <td className="table-td hidden lg:table-cell whitespace-nowrap">{l.logout_time ? fmtDateTime(l.logout_time) : "—"}</td>
                    <td className="table-td hidden lg:table-cell font-mono text-xs">{l.ip_address || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pager offset={offset} limit={LIMIT} total={data.total} onChange={setOffset} />
        </>
      )}
    </>
  );
}
