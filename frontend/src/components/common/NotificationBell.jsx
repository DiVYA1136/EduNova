import { Bell } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { notificationService } from "../../services/enrollmentService";
import { fmtDateTime } from "../../utils/format";

const POLL_MS = 30000;

/** Unread badge (polled every 30 s) with a dropdown of the latest notifications. */
export default function NotificationBell({ base }) {
  const navigate = useNavigate();
  const [unread, setUnread] = useState(0);
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState(null);
  const box = useRef(null);

  const refresh = useCallback(() => notificationService.unreadCount().then(setUnread).catch(() => {}), []);
  useEffect(() => {
    refresh();
    const t = setInterval(refresh, POLL_MS);
    return () => clearInterval(t);
  }, [refresh]);
  useEffect(() => {
    if (!open) return;
    notificationService.list({ limit: 8 }).then((r) => setItems(r.items)).catch(() => setItems([]));
    const close = (e) => { if (box.current && !box.current.contains(e.target)) setOpen(false); };
    const esc = (e) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", esc); };
  }, [open]);

  const openItem = async (n) => {
    if (!n.is_read) await notificationService.markRead(n.id).catch(() => {});
    setOpen(false);
    refresh();
    if (n.link) navigate(n.link);
  };

  return (
    <div className="relative" ref={box}>
      <button
        className="relative rounded-xl p-2 text-ink-700 transition hover:bg-cream-200/70 hover:text-ink-900"
        onClick={() => setOpen((o) => !o)}
        aria-label={`Notifications${unread ? `, ${unread} unread` : ""}`}
      >
        <Bell className="h-5 w-5" />
        {unread > 0 && (
          <span className="absolute -right-0.5 -top-0.5 flex h-5 min-w-5 items-center justify-center rounded-full bg-brand-900 px-1 text-[11px] font-semibold text-white ring-2 ring-cream-50">
            {unread > 99 ? "99+" : unread}
          </span>
        )}
      </button>
      {open && (
        <div className="absolute right-0 z-30 mt-2 w-[min(22rem,calc(100vw-2rem))] overflow-hidden rounded-2xl border border-cream-300 bg-white shadow-xl">
          <div className="flex items-center justify-between border-b border-cream-200 bg-cream-100/70 px-4 py-2.5">
            <p className="text-sm font-semibold text-ink-900">Notifications</p>
            {unread > 0 && (
              <button
                className="text-xs font-semibold text-brand-700 hover:underline"
                onClick={async () => {
                  await notificationService.markAllRead();
                  refresh();
                  setItems((xs) => xs?.map((x) => ({ ...x, is_read: true })));
                }}
              >
                Mark all read
              </button>
            )}
          </div>
          <ul className="max-h-80 divide-y divide-cream-200 overflow-y-auto">
            {items === null && <li className="px-4 py-6 text-center text-sm text-ink-500">Loading…</li>}
            {items?.length === 0 && <li className="px-4 py-6 text-center text-sm text-ink-500">No notifications yet.</li>}
            {items?.map((n) => (
              <li key={n.id}>
                <button
                  className={`block w-full px-4 py-3 text-left transition hover:bg-cream-100 ${n.is_read ? "" : "bg-brand-50/60"}`}
                  onClick={() => openItem(n)}
                >
                  <p className={`text-sm ${n.is_read ? "text-ink-700" : "font-semibold text-ink-900"}`}>{n.title}</p>
                  {n.body && <p className="mt-0.5 line-clamp-2 text-xs text-ink-500">{n.body}</p>}
                  <p className="mt-1 text-[11px] text-ink-400">{fmtDateTime(n.created_at)}</p>
                </button>
              </li>
            ))}
          </ul>
          <button
            className="block w-full border-t border-cream-200 bg-cream-50/70 px-4 py-2.5 text-center text-sm font-semibold text-brand-700 transition hover:bg-cream-100"
            onClick={() => { setOpen(false); navigate(`${base}/notifications`); }}
          >
            View all
          </button>
        </div>
      )}
    </div>
  );
}
