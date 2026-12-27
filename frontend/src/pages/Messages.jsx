import { ArrowLeft, MessageSquare, Plus, Send } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import EmptyState from "../components/common/EmptyState";
import ErrorState from "../components/common/ErrorState";
import Loader from "../components/common/Loader";
import PageHeader from "../components/common/PageHeader";
import { useToast } from "../context/ToastContext";
import { useApi } from "../hooks/useApi";
import { errorMessage } from "../services/api";
import { messageService } from "../services/messageService";
import { fmtDateTime } from "../utils/format";

const THREAD_POLL_MS = 5000;
const LIST_POLL_MS = 15000;
const roleLabel = (r) => r[0] + r.slice(1).toLowerCase();

/** Direct messages. Who you can write to is decided by the server (see /messages/contacts). */
export default function Messages() {
  const toast = useToast();
  const convs = useApi(messageService.conversations);
  const reloadConvs = convs.reload; // stable (useCallback in useApi); never depend on the whole convs object
  const [contacts, setContacts] = useState(null);
  const [picking, setPicking] = useState(false);
  const [active, setActive] = useState(null); // contact {id, full_name, role, email}
  const [thread, setThread] = useState([]);
  const [threadError, setThreadError] = useState("");
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const bottom = useRef(null);
  const lastId = useRef(0);

  useEffect(() => { const t = setInterval(() => reloadConvs({ silent: true }), LIST_POLL_MS); return () => clearInterval(t); }, [reloadConvs]);

  const loadThread = useCallback(async (contact, append) => {
    try {
      const rows = await messageService.thread(contact.id, append ? lastId.current : 0);
      if (rows.length) lastId.current = rows[rows.length - 1].id;
      setThread((prev) => (append ? [...prev, ...rows] : rows));
      setThreadError("");
      if (append && rows.some((m) => !m.mine)) reloadConvs({ silent: true });
      if (!append) reloadConvs({ silent: true }); // opening a thread marks it read: refresh unread counts once
    } catch (e) { setThreadError(errorMessage(e)); }
  }, [reloadConvs]);

  useEffect(() => {
    if (!active) return undefined;
    lastId.current = 0;
    setThread([]);
    loadThread(active, false);
    const t = setInterval(() => loadThread(active, true), THREAD_POLL_MS);
    return () => clearInterval(t);
  }, [active, loadThread]);

  useEffect(() => { bottom.current?.scrollIntoView({ block: "end" }); }, [thread.length]);

  const openPicker = async () => {
    setPicking(true);
    if (!contacts) setContacts(await messageService.contacts().catch((e) => { toast.error(errorMessage(e)); return []; }));
  };
  const send = async (e) => {
    e.preventDefault();
    const body = draft.trim();
    if (!body || !active) return;
    setSending(true);
    try {
      const m = await messageService.send(active.id, body);
      lastId.current = Math.max(lastId.current, m.id);
      setThread((prev) => [...prev, m]);
      setDraft("");
      reloadConvs({ silent: true });
    } catch (err) { toast.error(errorMessage(err)); } finally { setSending(false); }
  };

  return (
    <>
      <PageHeader title="Messages" subtitle="Talk with your instructors, students, classmates and administrators." />
      <div className="card grid h-[calc(100vh-13rem)] min-h-[26rem] grid-cols-1 overflow-hidden md:grid-cols-[18rem_minmax(0,1fr)]">
        {/* conversation list: hidden on small screens while a thread is open */}
        <aside className={`${active ? "hidden md:flex" : "flex"} min-h-0 min-w-0 flex-col border-r border-cream-300 bg-white`}>
          <div className="flex items-center justify-between border-b border-cream-200 bg-cream-100/60 px-4 py-3">
            <p className="font-display text-sm font-bold text-ink-900">{picking ? "New message" : "Conversations"}</p>
            {picking ? <button className="btn-ghost btn-sm" onClick={() => setPicking(false)}>Cancel</button>
              : <button className="btn-secondary btn-sm" onClick={openPicker}><Plus className="h-4 w-4" /> New</button>}
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto">
            {picking ? (contacts === null ? <Loader /> : contacts.length === 0 ? <p className="p-4 text-sm text-ink-500">There is nobody you can message yet.</p> : (
              <ul className="divide-y divide-cream-200">
                {contacts.map((c) => (
                  <li key={c.id}><button className="w-full px-4 py-3 text-left transition hover:bg-cream-100" onClick={() => { setActive(c); setPicking(false); }}>
                    <p className="text-sm font-semibold text-ink-900">{c.full_name}</p><p className="text-xs text-ink-500">{roleLabel(c.role)} · {c.email}</p></button></li>
                ))}
              </ul>
            )) : convs.loading ? <Loader /> : convs.error ? <ErrorState message={convs.error} onRetry={convs.reload} /> : convs.data.length === 0 ? (
              <p className="p-4 text-sm text-ink-500">No conversations yet. Choose <strong>New</strong> to start one.</p>
            ) : (
              <ul className="divide-y divide-cream-200">
                {convs.data.map((c) => (
                  <li key={c.user.id}><button className={`w-full px-4 py-3 text-left transition hover:bg-cream-100 ${active?.id === c.user.id ? "bg-brand-50" : ""}`} onClick={() => setActive(c.user)}>
                    <div className="flex items-center justify-between gap-2">
                      <p className={`truncate text-sm ${c.unread ? "font-bold text-ink-900" : "font-semibold text-ink-700"}`}>{c.user.full_name}</p>
                      {c.unread > 0 && <span className="rounded-full bg-brand-900 px-2 py-0.5 text-[11px] font-semibold text-white">{c.unread}</span>}
                    </div>
                    <p className="truncate text-xs text-ink-500">{c.last_message.mine ? "You: " : ""}{c.last_message.body}</p>
                    <p className="text-[11px] text-ink-400">{roleLabel(c.user.role)} · {fmtDateTime(c.last_message.created_at)}</p>
                  </button></li>
                ))}
              </ul>
            )}
          </div>
        </aside>

        <section className={`${active ? "flex" : "hidden md:flex"} min-h-0 min-w-0 flex-col`}>
          {!active ? <div className="m-auto p-6"><EmptyState icon={MessageSquare} title="Select a conversation" message="Or choose New to message someone." /></div> : (
            <>
              <div className="flex items-center gap-2 border-b border-cream-200 bg-white px-4 py-3">
                <button className="btn-ghost btn-sm md:hidden" onClick={() => setActive(null)} aria-label="Back to conversations"><ArrowLeft className="h-4 w-4" /></button>
                <div className="min-w-0"><p className="truncate text-sm font-bold text-ink-900">{active.full_name}</p><p className="truncate text-xs text-ink-500">{roleLabel(active.role)} · {active.email}</p></div>
              </div>
              <div className="min-h-0 flex-1 space-y-2 overflow-y-auto bg-cream-50/70 p-4" aria-live="polite">
                {threadError && <p className="rounded-xl bg-[#FCE8EA] px-3 py-2 text-sm text-[#B42336]">{threadError}</p>}
                {!threadError && thread.length === 0 && <p className="text-center text-sm text-ink-500">No messages yet. Say hello.</p>}
                {thread.map((m) => (
                  <div key={m.id} className={`flex ${m.mine ? "justify-end" : "justify-start"}`}>
                    <div className={`max-w-[85%] rounded-2xl px-3.5 py-2.5 text-sm shadow-sm sm:max-w-[70%] ${m.mine ? "bg-brand-900 text-white" : "bg-white text-ink-900 ring-1 ring-cream-300"}`}>
                      <p className="whitespace-pre-wrap break-words">{m.body}</p>
                      <p className={`mt-1 text-[10px] ${m.mine ? "text-white/75" : "text-ink-400"}`}>{fmtDateTime(m.created_at)}{m.mine && m.read_at ? " · Read" : ""}</p>
                    </div>
                  </div>
                ))}
                <div ref={bottom} />
              </div>
              <form onSubmit={send} className="flex items-end gap-2 border-t border-cream-200 bg-white p-3">
                <textarea className="input min-h-[2.5rem] flex-1 resize-none" rows={2} maxLength={5000} placeholder="Write a message…" value={draft} aria-label="Message"
                  onChange={(e) => setDraft(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(e); } }} disabled={!!threadError} />
                <button className="btn-primary" disabled={sending || !draft.trim() || !!threadError} aria-label="Send"><Send className="h-4 w-4" /><span className="hidden sm:inline">Send</span></button>
              </form>
            </>
          )}
        </section>
      </div>
    </>
  );
}
