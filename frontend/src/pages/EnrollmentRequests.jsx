import { Inbox } from "lucide-react";
import { useState } from "react";
import Badge from "../components/common/Badge";
import EmptyState from "../components/common/EmptyState";
import ErrorState from "../components/common/ErrorState";
import Loader from "../components/common/Loader";
import Modal from "../components/common/Modal";
import PageHeader from "../components/common/PageHeader";
import Pager from "../components/common/Pager";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { useApi } from "../hooks/useApi";
import { errorMessage } from "../services/api";
import { enrollmentService } from "../services/enrollmentService";
import { fmtDateTime } from "../utils/format";

const LIMIT = 20;

/** Admin: decide requests. Instructor: read-only view of requests for their own courses. */
export default function EnrollmentRequests() {
  const { user } = useAuth();
  const isAdmin = user.role === "ADMIN";
  const toast = useToast();
  const [status, setStatus] = useState("PENDING");
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [deciding, setDeciding] = useState(null); // {req, action}
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const { data, loading, error, reload } = useApi(
    () => enrollmentService.list({ status, q: query, limit: LIMIT, offset }), [status, query, offset]);

  const decide = async () => {
    setBusy(true);
    try {
      await enrollmentService[deciding.action](deciding.req.id, note.trim());
      toast.success(deciding.action === "approve" ? "Request approved; the course is now in the student's My Courses" : "Request rejected");
      setDeciding(null);
      reload({ silent: true });
    } catch (e) { toast.error(errorMessage(e)); } finally { setBusy(false); }
  };

  return (
    <>
      <PageHeader title="Enrollment requests"
        subtitle={isAdmin ? "Approve or reject student requests, and review the enrollment history." : "Requests to join your courses. An administrator makes the decision."} />
      <div className="card mb-4 flex flex-wrap items-center gap-2 p-4">
        {["PENDING", "APPROVED", "REJECTED", "CANCELLED", ""].map((s) => (
          <button key={s || "all"} className={status === s ? "btn-primary btn-sm" : "btn-secondary btn-sm"}
            onClick={() => { setStatus(s); setOffset(0); }}>{s ? s[0] + s.slice(1).toLowerCase() : "All"}</button>
        ))}
        <form className="ml-auto flex w-full gap-2 sm:w-auto" onSubmit={(e) => { e.preventDefault(); setOffset(0); setQuery(q.trim()); }}>
          <input className="input" placeholder="Student or course" maxLength={100} value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search requests" />
          <button className="btn-secondary" type="submit">Search</button>
        </form>
      </div>
      {loading ? <Loader /> : error ? <ErrorState message={error} onRetry={reload} /> : data.items.length === 0 ? (
        <EmptyState icon={Inbox} title="No requests" message="Nothing matches this filter." />
      ) : (
        <>
          <div className="card overflow-x-auto">
            <table className="min-w-full divide-y divide-cream-300">
              <thead className="table-head"><tr>{["Student", "Course", "Requested", "Status", "Message / note", isAdmin ? "" : null].filter((h) => h !== null).map((h) => <th key={h} className="table-th">{h}</th>)}</tr></thead>
              <tbody className="divide-y divide-cream-200">
                {data.items.map((r) => (
                  <tr key={r.id} className="hover:bg-cream-50/70">
                    <td className="table-td"><p className="font-semibold text-ink-900">{r.student_name}</p><p className="text-xs text-ink-500">{r.student_email}</p></td>
                    <td className="table-td"><span className="font-semibold text-ink-900">{r.course_code}</span> <span className="text-ink-500">{r.course_title}</span></td>
                    <td className="table-td whitespace-nowrap">{fmtDateTime(r.created_at)}</td>
                    <td className="table-td"><Badge tone={r.status === "PENDING" ? "amber" : undefined}>{r.status}</Badge></td>
                    <td className="table-td max-w-xs text-ink-700">{r.decision_note || r.message || "—"}</td>
                    {isAdmin && (
                      <td className="table-td whitespace-nowrap text-right">
                        {r.status === "PENDING" && <>
                          <button className="btn-primary btn-sm" onClick={() => { setNote(""); setDeciding({ req: r, action: "approve" }); }}>Approve</button>{" "}
                          <button className="btn-secondary btn-sm text-[#B42336]" onClick={() => { setNote(""); setDeciding({ req: r, action: "reject" }); }}>Reject</button>
                        </>}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pager offset={offset} limit={LIMIT} total={data.total} onChange={setOffset} />
        </>
      )}
      {deciding && (
        <Modal open title={`${deciding.action === "approve" ? "Approve" : "Reject"} request · ${deciding.req.course_code}`} onClose={() => setDeciding(null)}
          footer={<><button className="btn-secondary" onClick={() => setDeciding(null)}>Cancel</button>
            <button className={deciding.action === "approve" ? "btn-primary" : "btn-danger"} disabled={busy} onClick={decide}>{busy ? "Saving…" : deciding.action === "approve" ? "Approve" : "Reject"}</button></>}>
          <p className="text-sm text-ink-700">{deciding.req.student_name} asked to join {deciding.req.course_title}.</p>
          <label className="label mt-4">Note to the student (optional)</label>
          <textarea className="input" rows={3} maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)} />
        </Modal>
      )}
    </>
  );
}
