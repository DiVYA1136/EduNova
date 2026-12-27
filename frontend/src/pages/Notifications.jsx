import { Bell } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import EmptyState from "../components/common/EmptyState";
import ErrorState from "../components/common/ErrorState";
import Loader from "../components/common/Loader";
import PageHeader from "../components/common/PageHeader";
import Pager from "../components/common/Pager";
import { useToast } from "../context/ToastContext";
import { useApi } from "../hooks/useApi";
import { errorMessage } from "../services/api";
import { notificationService } from "../services/enrollmentService";
import { fmtDateTime } from "../utils/format";

const LIMIT = 20;

export default function Notifications() {
  const toast = useToast();
  const navigate = useNavigate();
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [offset, setOffset] = useState(0);
  const { data, loading, error, reload } = useApi(
    () => notificationService.list({ unread_only: unreadOnly || undefined, limit: LIMIT, offset }), [unreadOnly, offset]);

  const markAll = async () => {
    try {
      const { updated } = await notificationService.markAllRead();
      toast.success(updated ? `Marked ${updated} as read` : "Everything is already read");
      reload({ silent: true });
    } catch (e) { toast.error(errorMessage(e)); }
  };
  const open = async (n) => {
    if (!n.is_read) await notificationService.markRead(n.id).catch(() => {});
    if (n.link) navigate(n.link); else reload({ silent: true });
  };

  return (
    <>
      <PageHeader title="Notifications" subtitle="Your notification history, newest first."
        actions={<button className="btn-secondary" onClick={markAll}>Mark all as read</button>} />
      <div className="mb-4 flex gap-2">
        {[["All", false], ["Unread", true]].map(([label, v]) => (
          <button key={label} className={unreadOnly === v ? "btn-primary btn-sm" : "btn-secondary btn-sm"}
            onClick={() => { setUnreadOnly(v); setOffset(0); }}>{label}</button>
        ))}
      </div>
      {loading ? <Loader /> : error ? <ErrorState message={error} onRetry={reload} /> : data.items.length === 0 ? (
        <EmptyState icon={Bell} title={unreadOnly ? "No unread notifications" : "No notifications yet"}
          message="Enrollment decisions, course updates and other events will appear here." />
      ) : (
        <>
          <ul className="card divide-y divide-cream-200 overflow-hidden">
            {data.items.map((n) => (
              <li key={n.id}>
                <button className={`flex w-full items-start gap-3 px-4 py-3.5 text-left transition hover:bg-cream-100 ${n.is_read ? "" : "bg-brand-50/50"}`} onClick={() => open(n)}>
                  <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${n.is_read ? "bg-transparent" : "bg-brand-900"}`} />
                  <span className="min-w-0 flex-1">
                    <span className={`block text-sm ${n.is_read ? "text-ink-700" : "font-semibold text-ink-900"}`}>{n.title}</span>
                    {n.body && <span className="mt-0.5 block text-sm text-ink-500">{n.body}</span>}
                    <span className="mt-1 block text-xs text-ink-400">{fmtDateTime(n.created_at)}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
          <Pager offset={offset} limit={LIMIT} total={data.total} onChange={setOffset} />
        </>
      )}
    </>
  );
}
