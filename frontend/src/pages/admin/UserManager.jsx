import { useState } from "react";
import { IdCard, KeyRound, KeySquare, Pencil, Plus, Search, Trash2, UserPlus, Wand2 } from "lucide-react";
import Badge from "../../components/common/Badge";
import ConfirmDialog from "../../components/common/ConfirmDialog";
import EmptyState from "../../components/common/EmptyState";
import ErrorState from "../../components/common/ErrorState";
import Loader from "../../components/common/Loader";
import Modal from "../../components/common/Modal";
import PageHeader from "../../components/common/PageHeader";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { useApi } from "../../hooks/useApi";
import { errorMessage } from "../../services/api";
import { userService } from "../../services/userService";
import { fmtDate } from "../../utils/format";
import { generatePassword, passwordProblem } from "../../utils/password";
import CredentialsDialog from "./CredentialsDialog";
import ProfileDetailsDialog from "./ProfileDetailsDialog";
import AccessCodeDialog from "./AccessCodeDialog";

const ID_NUMBER = /^[A-Za-z0-9][A-Za-z0-9\-_/.]{2,29}$/;
const ROLE_OF = { admins: "ADMIN", instructors: "INSTRUCTOR", students: "STUDENT" };
const SUBTITLES = {
  admins: "Create, edit, activate and deactivate administrator accounts. Only administrators can add administrators.",
  instructors: "Create instructor accounts and hand over their sign-in details. Instructors cannot create accounts.",
  students: "Create student accounts and manage their access. There is no public sign-up: every student account starts here.",
};
const EMPTY = { first_name: "", last_name: "", email: "", id_number: "", password: "", invite: false, is_active: true };

/** Shared account management screen. kind = "admins" | "instructors" | "students". */
export default function UserManager({ kind, title, singular }) {
  const toast = useToast();
  const { user: me } = useAuth();
  const role = ROLE_OF[kind];
  const isAdmins = kind === "admins";
  const idRequired = !isAdmins; // instructors and students must have an ID / roll number
  const noun = singular.toLowerCase();
  const [search, setSearch] = useState("");
  const [showInactive, setShowInactive] = useState(false);
  const { data, loading, error, reload } = useApi(
    () => userService.list(kind, { include_inactive: showInactive, search: search || undefined }),
    [kind, showInactive, search]
  );
  const [editing, setEditing] = useState(null); // null | {} (new) | user
  const [form, setForm] = useState(EMPTY);
  const [formError, setFormError] = useState("");
  const [saving, setSaving] = useState(false);
  const [toDelete, setToDelete] = useState(null);
  const [resetting, setResetting] = useState(null);
  const [creds, setCreds] = useState(null); // shown once, then discarded
  const [profileOf, setProfileOf] = useState(null);
  const [codeFor, setCodeFor] = useState(null);

  const openNew = () => { setForm({ ...EMPTY, password: generatePassword() }); setFormError(""); setEditing({}); };
  const openEdit = (u) => {
    setForm({ ...EMPTY, first_name: u.first_name || u.full_name, last_name: u.last_name || "", email: u.email, id_number: u.id_number || "", is_active: u.is_active });
    setFormError("");
    setEditing(u);
  };

  const validate = (isNew) => {
    if (!form.first_name.trim()) return "First name is required.";
    if (`${form.first_name} ${form.last_name}`.trim().length < 2) return "Enter the full name.";
    const id = form.id_number.trim();
    if (idRequired && isNew && !id) return "ID / Roll number is required.";
    if (id && !ID_NUMBER.test(id)) return "ID / Roll number must be 3-30 letters, digits, - _ / .";
    if (!/^\S+@\S+\.\S+$/.test(form.email.trim())) return "Enter a valid email.";
    if (isNew && !form.invite) return passwordProblem(form.password);
    if (!isNew && form.password) return passwordProblem(form.password);
    return "";
  };

  const save = async (e) => {
    e.preventDefault();
    const isNew = !editing.id;
    const problem = validate(isNew);
    if (problem) return setFormError(problem);
    setSaving(true);
    setFormError("");
    const base = { first_name: form.first_name.trim(), last_name: form.last_name.trim(), email: form.email.trim() };
    const id = form.id_number.trim();
    try {
      if (isNew) {
        const payload = { ...base, ...(id ? { id_number: id } : {}), ...(form.invite ? {} : { password: form.password }) };
        const created = await userService.create(kind, payload);
        if (form.invite) toast.success(`${singular} created; an invitation link to set a password was emailed`);
        // Admins and instructors also get a temporary access code, shown once (even when invited by email).
        if (!form.invite || created.access_code) setCreds({ ...created, password: form.invite ? null : form.password });
      } else {
        const payload = { ...base, is_active: form.is_active, ...(id || editing.id_number ? { id_number: id } : {}) };
        if (form.password) payload.password = form.password;
        const updated = await userService.update(kind, editing.id, payload);
        if (form.password && editing.id !== me?.id) setCreds({ ...updated, password: form.password, reset: true });
        else toast.success(`${singular} updated`);
      }
      setEditing(null);
      reload({ silent: true });
    } catch (err) {
      setFormError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  const resetWithPassword = async () => {
    const u = resetting;
    const password = generatePassword();
    try {
      const updated = await userService.update(kind, u.id, { password });
      setResetting(null);
      setCreds({ ...updated, password, reset: true });
      reload({ silent: true });
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  const resetWithLink = async () => {
    try {
      toast.success((await userService.sendSetupLink(kind, resetting.id)).detail);
      setResetting(null);
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  const actions = (u, self) => (
    <>
      {u.is_active && !self && <button className="btn-ghost btn-sm" title="Reset password" aria-label={`Reset password for ${u.full_name}`} onClick={() => setResetting(u)}>
        <KeyRound className="h-4 w-4" /></button>}
      {(kind === "instructors" || kind === "admins") && u.is_active && <button className="btn-ghost btn-sm" title="Access code" onClick={() => setCodeFor(u)} aria-label={`Access code for ${u.full_name}`}><KeySquare className="h-4 w-4" /></button>}
      <button className="btn-ghost btn-sm" title="Profile details" onClick={() => setProfileOf(u)} aria-label={`Profile details for ${u.full_name}`}><IdCard className="h-4 w-4" /></button>
      <button className="btn-ghost btn-sm" title="Edit" onClick={() => openEdit(u)} aria-label={`Edit ${u.full_name}`}><Pencil className="h-4 w-4" /></button>
      {!isAdmins && !self && <button className="btn-ghost btn-sm text-[#B42336]" title="Delete" onClick={() => setToDelete(u)} aria-label={`Delete ${u.full_name}`}><Trash2 className="h-4 w-4" /></button>}
    </>
  );
  const status = (u) => (
    <>
      <Badge>{u.is_active ? "ACTIVE" : "INACTIVE"}</Badge>
      {u.must_change_password && <p className="mt-1 text-xs text-[#8C5319]" title="Has a temporary password set by an administrator that has not been changed yet">Temporary password</p>}
    </>
  );

  const headers = ["Name", "ID / Roll no.", "Email", ...(isAdmins ? [] : [kind === "students" ? "Courses" : "Assigned courses"]), "Status", "Joined", ""];
  // Phones get a card list; on tablets the less important columns are hidden instead of forcing sideways scrolling.
  const hideOnSmall = { Email: "hidden md:table-cell", Courses: "hidden lg:table-cell", "Assigned courses": "hidden lg:table-cell", Joined: "hidden lg:table-cell" };

  return (
    <>
      <PageHeader title={title} subtitle={SUBTITLES[kind]}
        actions={<button className="btn-primary w-full justify-center sm:w-auto" onClick={openNew}><Plus className="h-4 w-4" /> Create {noun}</button>} />
      <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-ink-400" />
          <input className="input pl-9" placeholder="Search by name, email or ID" aria-label={`Search ${kind}`} value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
        <label className="flex items-center gap-2 text-sm text-ink-700">
          <input type="checkbox" checked={showInactive} onChange={(e) => setShowInactive(e.target.checked)} /> Show deactivated
        </label>
      </div>

      {loading ? <Loader /> : error ? <ErrorState message={error} onRetry={reload} /> : data.length === 0 ? (
        <EmptyState icon={UserPlus} title={`No ${kind} found`} message={search ? "Try a different search." : `Create the first ${noun}.`} />
      ) : (
        <>
        <ul className="space-y-3 sm:hidden" aria-label={`${title} list`}>
          {data.map((u) => {
            const self = u.id === me?.id;
            return (
              <li key={u.id} className="card p-4">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="font-semibold text-ink-900">{u.full_name}{self && <span className="ml-2 text-xs font-normal text-ink-400">(you)</span>}</p>
                    <p className="break-all text-xs text-ink-500">{u.email}</p>
                    {u.id_number && <p className="mt-1 font-mono text-xs text-ink-700">{u.id_number}</p>}
                  </div>
                  <div className="shrink-0 text-right">{status(u)}</div>
                </div>
                <div className="mt-3 flex items-center justify-between border-t border-cream-200 pt-2.5">
                  <p className="text-xs text-ink-500">{!isAdmins && <>{u.course_count} course{u.course_count === 1 ? "" : "s"} · </>}Joined {fmtDate(u.created_at)}</p>
                  <div className="flex">{actions(u, self)}</div>
                </div>
              </li>
            );
          })}
        </ul>
        <div className="card hidden overflow-x-auto sm:block">
          <table className="min-w-full divide-y divide-cream-300">
            <thead className="table-head">
              <tr>{headers.map((h) => <th key={h} className={`table-th ${hideOnSmall[h] || ""}`}>{h}</th>)}</tr>
            </thead>
            <tbody className="divide-y divide-cream-200">
              {data.map((u) => {
                const self = u.id === me?.id;
                return (
                  <tr key={u.id} className="hover:bg-cream-50/70">
                    <td className="table-td">
                      <p className="font-semibold text-ink-900">{u.full_name}{self && <span className="ml-2 text-xs font-normal text-ink-400">(you)</span>}</p>
                      <p className="break-all text-xs text-ink-500 md:hidden">{u.email}</p>
                    </td>
                    <td className="table-td font-mono text-xs">{u.id_number || <span className="text-ink-400">—</span>}</td>
                    <td className="table-td hidden md:table-cell">{u.email}</td>
                    {!isAdmins && <td className="table-td hidden lg:table-cell">{u.course_count}</td>}
                    <td className="table-td">{status(u)}</td>
                    <td className="table-td hidden lg:table-cell">{fmtDate(u.created_at)}</td>
                    <td className="table-td whitespace-nowrap text-right">{actions(u, self)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        </>
      )}

      <Modal open={editing !== null} title={editing?.id ? `Edit ${noun}` : `Create ${noun}`} onClose={() => setEditing(null)}
        footer={<><button className="btn-secondary" onClick={() => setEditing(null)}>Cancel</button><button className="btn-primary" form="user-form" disabled={saving}>{saving ? "Saving…" : editing?.id ? "Save" : `Create ${noun}`}</button></>}>
        <form id="user-form" onSubmit={save} className="space-y-4" noValidate>
          <div className="grid gap-4 sm:grid-cols-2">
            <div><label className="label" htmlFor="uf-first">First name</label>
              <input id="uf-first" className="input" maxLength={60} value={form.first_name} onChange={(e) => setForm({ ...form, first_name: e.target.value })} /></div>
            <div><label className="label" htmlFor="uf-last">Last name</label>
              <input id="uf-last" className="input" maxLength={60} value={form.last_name} onChange={(e) => setForm({ ...form, last_name: e.target.value })} /></div>
          </div>
          <div><label className="label" htmlFor="uf-id">ID / Roll number{idRequired ? "" : " (optional)"}</label>
            <input id="uf-id" className="input" placeholder={kind === "students" ? "e.g. CS-2026-014" : kind === "instructors" ? "e.g. EMP-1042" : ""} value={form.id_number}
              onChange={(e) => setForm({ ...form, id_number: e.target.value })} /></div>
          <div><label className="label" htmlFor="uf-email">Email</label>
            <input id="uf-email" className="input" type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></div>

          {!editing?.id ? (
            <div className="space-y-2">
              {!form.invite && (
                <div>
                  <label className="label" htmlFor="uf-pw">Temporary password</label>
                  <div className="flex gap-2">
                    <input id="uf-pw" className="input font-mono" type="text" autoComplete="off" spellCheck={false} value={form.password}
                      onChange={(e) => setForm({ ...form, password: e.target.value })} />
                    <button type="button" className="btn-secondary shrink-0" title="Generate a strong password" aria-label="Generate a strong password"
                      onClick={() => setForm({ ...form, password: generatePassword() })}><Wand2 className="h-4 w-4" /></button>
                  </div>
                  <p className="mt-1 text-xs text-ink-500">You will see the sign-in details once after saving, to hand over privately. The {noun} must change this password at first sign-in. Passwords are never emailed.</p>
                </div>
              )}
              <label className="flex items-start gap-2 text-sm text-ink-700">
                <input type="checkbox" className="mt-1" checked={form.invite} onChange={(e) => setForm({ ...form, invite: e.target.checked })} />
                <span>Instead, email the {noun} an invitation link to choose their own password</span>
              </label>
            </div>
          ) : (
            <>
              <div>
                <label className="label" htmlFor="uf-pw">New temporary password (leave blank to keep)</label>
                <input id="uf-pw" className="input font-mono" type="text" autoComplete="off" spellCheck={false} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
                <p className="mt-1 text-xs text-ink-500">{editing.id === me?.id ? "This becomes your password." : `The ${noun} must change it at their next sign-in.`}</p>
              </div>
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={form.is_active} disabled={editing.id === me?.id}
                  onChange={(e) => setForm({ ...form, is_active: e.target.checked })} /> Account active
                {editing.id === me?.id && <span className="text-xs text-ink-400">(you cannot deactivate yourself)</span>}
              </label>
            </>
          )}
          {formError && <p className="rounded-xl bg-[#FCE8EA] px-3 py-2 text-sm text-[#B42336]" role="alert">{formError}</p>}
        </form>
      </Modal>

      <Modal open={!!resetting} title="Reset password" size="sm" onClose={() => setResetting(null)}
        footer={<button className="btn-secondary" onClick={() => setResetting(null)}>Cancel</button>}>
        <p className="mb-4 text-sm text-ink-700">How should {resetting?.full_name} get a new password?</p>
        <div className="space-y-2">
          <button className="btn-primary w-full justify-center" onClick={resetWithPassword}>Generate a temporary password</button>
          <button className="btn-secondary w-full justify-center" onClick={resetWithLink}>Email a reset link instead</button>
        </div>
        <p className="mt-3 text-xs text-ink-500">A temporary password must be changed at the next sign-in. The old password stops working immediately.</p>
      </Modal>

      <AccessCodeDialog instructor={codeFor} onClose={() => setCodeFor(null)} />
      <ProfileDetailsDialog user={profileOf} onClose={() => setProfileOf(null)} />

      <CredentialsDialog creds={creds && { ...creds, role: creds.role || role }} onClose={() => setCreds(null)} />

      <ConfirmDialog open={!!toDelete} danger confirmLabel="Delete" title={`Delete ${noun}?`}
        message={`${toDelete?.full_name} will be removed. Accounts with assessment history or assigned courses are deactivated instead, so results are preserved.`}
        onClose={() => setToDelete(null)}
        onConfirm={async () => {
          try { await userService.remove(kind, toDelete.id); toast.success(`${singular} removed`); reload({ silent: true }); }
          catch (err) { toast.error(errorMessage(err)); }
        }} />
    </>
  );
}
