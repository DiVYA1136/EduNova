import { CheckCircle2, Circle, Download, PlayCircle } from "lucide-react";
import { useState } from "react";
import ErrorState from "../common/ErrorState";
import Loader from "../common/Loader";
import ProgressBar from "../common/ProgressBar";
import { useToast } from "../../context/ToastContext";
import { useApi } from "../../hooks/useApi";
import { errorMessage } from "../../services/api";
import { contentService } from "../../services/contentService";
import { materialService } from "../../services/materialService";

/** Student view of modules and lessons, with completion tracking. */
export default function LessonViewer({ courseId }) {
  const toast = useToast();
  const { data: modules, setData, loading, error, reload } = useApi(() => contentService.modules(courseId), [courseId]);
  const [open, setOpen] = useState(null);
  if (loading) return <Loader />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (modules.length === 0) return <p className="rounded-2xl border border-dashed border-cream-400 bg-white px-4 py-6 text-center text-sm text-ink-500">Your instructor has not added lessons yet.</p>;

  const all = modules.flatMap((m) => m.lessons);
  const done = all.filter((l) => l.completed).length;
  const toggle = async (lesson) => {
    try {
      if (lesson.completed) await contentService.uncomplete(lesson.id); else await contentService.complete(lesson.id);
      setData((ms) => ms.map((m) => {
        const lessons = m.lessons.map((l) => (l.id === lesson.id ? { ...l, completed: !l.completed } : l));
        return { ...m, lessons, completed: lessons.length > 0 && lessons.every((l) => l.completed) };
      }));
    } catch (e) { toast.error(errorMessage(e)); }
  };

  return (
    <div className="space-y-3">
      <div className="card p-4"><ProgressBar value={all.length ? Math.round((100 * done) / all.length) : 0} label={`${done} of ${all.length} lessons completed`} /></div>
      {modules.map((m) => (
        <div key={m.id} className="card overflow-hidden">
          <div className="flex items-center justify-between border-b border-cream-200 bg-cream-100/60 px-4 py-3">
            <div><p className="font-semibold text-ink-900">{m.title}</p>{m.description && <p className="text-xs text-ink-500">{m.description}</p>}</div>
            {m.completed && <span className="rounded-full bg-[#E6F4EA] px-2.5 py-0.5 text-xs font-semibold text-[#1D6E42]">Module complete</span>}
          </div>
          <ul className="divide-y divide-cream-200">
            {m.lessons.map((l) => (
              <li key={l.id} className="px-4 py-3">
                <div className="flex items-start gap-3">
                  <button onClick={() => toggle(l)} className="mt-0.5 shrink-0 text-ink-400 hover:text-brand-700" aria-label={l.completed ? `Mark ${l.title} as not done` : `Mark ${l.title} as done`} aria-pressed={l.completed}>
                    {l.completed ? <CheckCircle2 className="h-5 w-5 text-[#1D6E42]" /> : <Circle className="h-5 w-5" />}
                  </button>
                  <div className="min-w-0 flex-1">
                    <button className="text-left text-sm font-semibold text-ink-900 hover:text-brand-700" onClick={() => setOpen(open === l.id ? null : l.id)} aria-expanded={open === l.id}>{l.title}</button>
                    {open === l.id && (
                      <div className="mt-2 space-y-3">
                        {l.content && <p className="whitespace-pre-wrap break-words text-sm text-ink-700">{l.content}</p>}
                        <div className="flex flex-wrap gap-2">
                          {l.video_url && <a className="btn-secondary btn-sm" href={l.video_url} target="_blank" rel="noopener noreferrer"><PlayCircle className="h-4 w-4" /> Watch video</a>}
                          {l.material && <button className="btn-secondary btn-sm" onClick={() => materialService.download(l.material).catch((e) => toast.error(errorMessage(e)))}><Download className="h-4 w-4" /> {l.material.title}</button>}
                          {!l.completed && <button className="btn-primary btn-sm" onClick={() => toggle(l)}>Mark as done</button>}
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              </li>
            ))}
            {m.lessons.length === 0 && <li className="px-4 py-3 text-sm text-ink-500">No lessons yet.</li>}
          </ul>
        </div>
      ))}
    </div>
  );
}
