import { Pencil, Plus, Trash2, Video, FileText } from "lucide-react";
import { useState } from "react";
import ConfirmDialog from "../common/ConfirmDialog";
import ErrorState from "../common/ErrorState";
import Loader from "../common/Loader";
import Modal from "../common/Modal";
import { useToast } from "../../context/ToastContext";
import { useApi } from "../../hooks/useApi";
import { errorMessage } from "../../services/api";
import { contentService } from "../../services/contentService";

const EMPTY_LESSON = { title: "", content: "", video_url: "", material_id: "", position: 0 };

/** Instructor editor for a course's modules and lessons. */
export default function CourseContentEditor({ courseId, materials }) {
  const toast = useToast();
  const { data: modules, loading, error, reload } = useApi(() => contentService.modules(courseId), [courseId]);
  const [moduleForm, setModuleForm] = useState(null); // {id?, title, description, position}
  const [lessonForm, setLessonForm] = useState(null); // {moduleId, id?, ...}
  const [formError, setFormError] = useState("");
  const [busy, setBusy] = useState(false);
  const [toDelete, setToDelete] = useState(null); // {kind, item}

  const run = async (fn, ok) => {
    setBusy(true); setFormError("");
    try { await fn(); toast.success(ok); reload({ silent: true }); return true; }
    catch (e) { setFormError(errorMessage(e)); return false; } finally { setBusy(false); }
  };
  const saveModule = async (e) => {
    e.preventDefault();
    if (!moduleForm.title.trim()) return setFormError("Module title is required.");
    const payload = { title: moduleForm.title.trim(), description: moduleForm.description.trim(), position: Number(moduleForm.position) || 0 };
    if (await run(() => moduleForm.id ? contentService.updateModule(moduleForm.id, payload) : contentService.createModule(courseId, payload),
      moduleForm.id ? "Module updated" : "Module added")) setModuleForm(null);
  };
  const saveLesson = async (e) => {
    e.preventDefault();
    if (!lessonForm.title.trim()) return setFormError("Lesson title is required.");
    if (lessonForm.video_url && !/^https?:\/\/\S+$/i.test(lessonForm.video_url.trim())) return setFormError("Video link must start with http:// or https://");
    const payload = {
      title: lessonForm.title.trim(), content: lessonForm.content, video_url: lessonForm.video_url.trim(),
      material_id: lessonForm.material_id === "" ? null : Number(lessonForm.material_id), position: Number(lessonForm.position) || 0,
    };
    if (await run(() => lessonForm.id ? contentService.updateLesson(lessonForm.id, payload) : contentService.createLesson(lessonForm.moduleId, payload),
      lessonForm.id ? "Lesson updated" : "Lesson added; enrolled students were notified")) setLessonForm(null);
  };

  if (loading) return <Loader />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  return (
    <div>
      <div className="mb-3 flex items-center justify-between">
        <h2 className="font-display text-sm font-bold text-ink-900">Course content ({modules.length} modules)</h2>
        <button className="btn-secondary btn-sm" onClick={() => { setFormError(""); setModuleForm({ title: "", description: "", position: modules.length + 1 }); }}>
          <Plus className="h-4 w-4" /> Add module</button>
      </div>
      {modules.length === 0 && <p className="rounded-2xl border border-dashed border-cream-400 bg-white px-4 py-6 text-center text-sm text-ink-500">No modules yet. Add a module, then add lessons with text, a video link or a course PDF.</p>}
      <div className="space-y-3">
        {modules.map((m) => (
          <div key={m.id} className="card overflow-hidden">
            <div className="flex flex-wrap items-start justify-between gap-2 border-b border-cream-200 bg-cream-100/60 px-4 py-3">
              <div className="min-w-0"><p className="font-semibold text-ink-900">{m.title}</p>{m.description && <p className="text-xs text-ink-500">{m.description}</p>}</div>
              <div className="flex shrink-0 gap-1">
                <button className="btn-ghost btn-sm" onClick={() => { setFormError(""); setLessonForm({ ...EMPTY_LESSON, moduleId: m.id, position: m.lessons.length + 1 }); }}><Plus className="h-4 w-4" /> Lesson</button>
                <button className="btn-ghost btn-sm" aria-label={`Edit module ${m.title}`} onClick={() => { setFormError(""); setModuleForm({ id: m.id, title: m.title, description: m.description, position: m.position }); }}><Pencil className="h-4 w-4" /></button>
                <button className="btn-ghost btn-sm text-[#B42336]" aria-label={`Delete module ${m.title}`} onClick={() => setToDelete({ kind: "module", item: m })}><Trash2 className="h-4 w-4" /></button>
              </div>
            </div>
            <ul className="divide-y divide-cream-200">
              {m.lessons.length === 0 && <li className="px-4 py-3 text-sm text-ink-500">No lessons in this module.</li>}
              {m.lessons.map((l) => (
                <li key={l.id} className="flex items-center justify-between gap-2 px-4 py-2.5 text-sm">
                  <div className="min-w-0">
                    <p className="truncate font-medium text-ink-900">{l.title}</p>
                    <p className="flex flex-wrap gap-3 text-xs text-ink-500">
                      {l.video_url && <span className="inline-flex items-center gap-1"><Video className="h-3 w-3" /> Video</span>}
                      {l.material && <span className="inline-flex items-center gap-1"><FileText className="h-3 w-3" /> {l.material.title}</span>}
                      {l.content && <span>{l.content.length} characters of text</span>}
                    </p>
                  </div>
                  <div className="flex shrink-0 gap-1">
                    <button className="btn-ghost btn-sm" aria-label={`Edit lesson ${l.title}`} onClick={() => { setFormError(""); setLessonForm({ moduleId: m.id, id: l.id, title: l.title, content: l.content, video_url: l.video_url, material_id: l.material?.id ?? "", position: l.position }); }}><Pencil className="h-4 w-4" /></button>
                    <button className="btn-ghost btn-sm text-[#B42336]" aria-label={`Delete lesson ${l.title}`} onClick={() => setToDelete({ kind: "lesson", item: l })}><Trash2 className="h-4 w-4" /></button>
                  </div>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>

      <Modal open={!!moduleForm} title={moduleForm?.id ? "Edit module" : "New module"} onClose={() => setModuleForm(null)}
        footer={<><button className="btn-secondary" onClick={() => setModuleForm(null)}>Cancel</button><button className="btn-primary" form="module-form" disabled={busy}>{busy ? "Saving…" : "Save"}</button></>}>
        {moduleForm && <form id="module-form" onSubmit={saveModule} className="space-y-4" noValidate>
          <div><label className="label" htmlFor="m-title">Title</label><input id="m-title" className="input" maxLength={200} value={moduleForm.title} onChange={(e) => setModuleForm({ ...moduleForm, title: e.target.value })} placeholder="Week 1: Getting started" /></div>
          <div><label className="label" htmlFor="m-desc">Description</label><textarea id="m-desc" className="input" rows={2} maxLength={5000} value={moduleForm.description} onChange={(e) => setModuleForm({ ...moduleForm, description: e.target.value })} /></div>
          <div><label className="label" htmlFor="m-pos">Order</label><input id="m-pos" className="input w-32" type="number" min={0} value={moduleForm.position} onChange={(e) => setModuleForm({ ...moduleForm, position: e.target.value })} /></div>
          {formError && <p className="rounded-xl bg-[#FCE8EA] px-3 py-2 text-sm text-[#B42336]">{formError}</p>}
        </form>}
      </Modal>

      <Modal open={!!lessonForm} title={lessonForm?.id ? "Edit lesson" : "New lesson"} onClose={() => setLessonForm(null)}
        footer={<><button className="btn-secondary" onClick={() => setLessonForm(null)}>Cancel</button><button className="btn-primary" form="lesson-form" disabled={busy}>{busy ? "Saving…" : "Save"}</button></>}>
        {lessonForm && <form id="lesson-form" onSubmit={saveLesson} className="space-y-4" noValidate>
          <div><label className="label" htmlFor="l-title">Title</label><input id="l-title" className="input" maxLength={200} value={lessonForm.title} onChange={(e) => setLessonForm({ ...lessonForm, title: e.target.value })} /></div>
          <div><label className="label" htmlFor="l-content">Lesson text</label><textarea id="l-content" className="input" rows={6} maxLength={50000} value={lessonForm.content} onChange={(e) => setLessonForm({ ...lessonForm, content: e.target.value })} /></div>
          <div><label className="label" htmlFor="l-video">Video link (optional)</label><input id="l-video" className="input" maxLength={500} value={lessonForm.video_url} onChange={(e) => setLessonForm({ ...lessonForm, video_url: e.target.value })} placeholder="https://www.youtube.com/watch?v=..." /></div>
          <div><label className="label" htmlFor="l-mat">Attached material (optional)</label>
            <select id="l-mat" className="input" value={lessonForm.material_id} onChange={(e) => setLessonForm({ ...lessonForm, material_id: e.target.value })}>
              <option value="">— None —</option>
              {materials.map((mat) => <option key={mat.id} value={mat.id}>{mat.title} ({mat.original_filename})</option>)}
            </select>
            <p className="mt-1 text-xs text-ink-500">Upload PDFs on the Materials page first, then attach them here.</p></div>
          <div><label className="label" htmlFor="l-pos">Order</label><input id="l-pos" className="input w-32" type="number" min={0} value={lessonForm.position} onChange={(e) => setLessonForm({ ...lessonForm, position: e.target.value })} /></div>
          {formError && <p className="rounded-xl bg-[#FCE8EA] px-3 py-2 text-sm text-[#B42336]">{formError}</p>}
        </form>}
      </Modal>

      <ConfirmDialog open={!!toDelete} danger confirmLabel="Delete" title={`Delete ${toDelete?.kind}?`}
        message={toDelete?.kind === "module" ? `"${toDelete?.item.title}" and all its lessons (and students' completion marks for them) will be deleted.` : `"${toDelete?.item.title}" and students' completion marks for it will be deleted.`}
        onClose={() => setToDelete(null)}
        onConfirm={async () => {
          try {
            if (toDelete.kind === "module") await contentService.removeModule(toDelete.item.id); else await contentService.removeLesson(toDelete.item.id);
            toast.success("Deleted"); reload({ silent: true });
          } catch (e) { toast.error(errorMessage(e)); }
        }} />
    </div>
  );
}
