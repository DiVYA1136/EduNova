import { useState } from "react";
import { Download, FileText, Trash2 } from "lucide-react";
import { useToast } from "../../context/ToastContext";
import { errorMessage } from "../../services/api";
import { materialService } from "../../services/materialService";
import { fmtBytes, fmtDate } from "../../utils/format";
import ConfirmDialog from "../common/ConfirmDialog";
import EmptyState from "../common/EmptyState";

export default function MaterialList({ materials, canDelete = false, onDeleted }) {
  const toast = useToast();
  const [toDelete, setToDelete] = useState(null);
  const [downloading, setDownloading] = useState(null);
  if (!materials.length) return <EmptyState icon={FileText} title="No materials yet" message="Learning materials for this course will appear here." />;
  const download = async (m) => {
    setDownloading(m.id);
    try { await materialService.download(m); } catch (e) { toast.error(errorMessage(e, "Download failed")); } finally { setDownloading(null); }
  };
  return (
    <>
      <ul className="card divide-y divide-cream-200 overflow-hidden">
        {materials.map((m) => (
          <li key={m.id} className="flex flex-col gap-3 px-4 py-3.5 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex min-w-0 items-start gap-3">
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-700"><FileText className="h-4 w-4" /></div>
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold text-ink-900">{m.title}</p>
                <p className="truncate text-xs text-ink-500">
                  {m.topic && <span className="mr-2 rounded-md bg-brand-50 px-1.5 py-0.5 font-medium text-brand-700">{m.topic}</span>}
                  {m.original_filename} · {fmtBytes(m.size_bytes)} · {fmtDate(m.created_at)}
                </p>
                {m.description && <p className="mt-0.5 line-clamp-1 text-xs text-ink-400">{m.description}</p>}
              </div>
            </div>
            <div className="flex shrink-0 gap-2">
              <button className="btn-secondary btn-sm" onClick={() => download(m)} disabled={downloading === m.id}><Download className="h-3.5 w-3.5" /> {downloading === m.id ? "…" : "Download"}</button>
              {canDelete && <button className="btn-ghost btn-sm text-[#B42336]" onClick={() => setToDelete(m)} aria-label="Delete"><Trash2 className="h-4 w-4" /></button>}
            </div>
          </li>
        ))}
      </ul>
      <ConfirmDialog open={!!toDelete} danger confirmLabel="Delete" title="Delete material?" message={`"${toDelete?.title}" will be permanently removed for all students.`}
        onClose={() => setToDelete(null)}
        onConfirm={async () => { try { await materialService.remove(toDelete.id); toast.success("Material deleted"); onDeleted?.(); } catch (e) { toast.error(errorMessage(e)); } }} />
    </>
  );
}
