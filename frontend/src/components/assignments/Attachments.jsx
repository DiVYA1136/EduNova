import { useEffect, useState } from "react";
import { Download, ExternalLink, FileArchive, FileText, Film, Image as ImageIcon, Link2, Plus, Trash2, X, Youtube } from "lucide-react";
import { errorMessage } from "../../services/api";
import { assignmentService, blobUrl } from "../../services/assignmentService";
import { useToast } from "../../context/ToastContext";
import { LIMIT_TEXT, uploadProblem } from "../../utils/uploadLimits";

const MAX_FILES = 10;
const FILE_ACCEPT = ".pdf,.doc,.docx,.ppt,.pptx,.txt,.md,.png,.jpg,.jpeg,.gif,.webp,.zip,.mp4,.webm,.mov";
const VIDEO = /\.(mp4|webm|mov)$/i;
const LINK_LABEL = { YOUTUBE: "YouTube", GOOGLE_DRIVE: "Google Drive", GOOGLE_DOCS: "Google Docs", WEB: "Web link" };

const fmtSize = (n) => (n == null ? "" : n < 1024 * 1024 ? `${Math.max(1, Math.round(n / 1024))} KB` : `${(n / 1024 / 1024).toFixed(1)} MB`);

function isWebLink(url) {
  try {
    const u = new URL(url.trim());
    return (u.protocol === "http:" || u.protocol === "https:") && !!u.hostname && !u.username && !u.password;
  } catch { return false; }
}

function fileIcon(name = "", type = "") {
  if (VIDEO.test(name)) return Film;
  if (type.startsWith("image/")) return ImageIcon;
  if (/\.zip$/i.test(name)) return FileArchive;
  return FileText;
}

/** Choose files and add links before saving (new assignments) or to add to an existing one.
 *  value = { files: File[], links: {url, title}[] }. existingFiles counts files already attached. */
export function AttachmentPicker({ value, onChange, existingFiles = 0, idPrefix = "att" }) {
  const [link, setLink] = useState({ url: "", title: "" });
  const [linkError, setLinkError] = useState("");
  const room = MAX_FILES - existingFiles - value.files.length;

  const addFiles = (list) => {
    const picked = Array.from(list || []);
    if (picked.length > room) setLinkError(`You can attach ${Math.max(room, 0)} more file${room === 1 ? "" : "s"} (at most ${MAX_FILES}).`);
    else setLinkError("");
    const files = [...value.files, ...picked.slice(0, Math.max(room, 0))];
    const problem = uploadProblem(files);
    if (problem) return setLinkError(problem); // the files chosen before stay as they were
    onChange({ ...value, files });
  };
  const addLink = () => {
    if (!isWebLink(link.url)) return setLinkError("Enter a full web address starting with https:// or http://");
    if (value.links.some((l) => l.url === link.url.trim())) return setLinkError("This link is already in the list.");
    setLinkError("");
    onChange({ ...value, links: [...value.links, { url: link.url.trim(), title: link.title.trim() }] });
    setLink({ url: "", title: "" });
  };

  return (
    <div className="space-y-3 rounded-xl border border-cream-300 bg-cream-50/40 p-3.5">
      <div>
        <label className="label" htmlFor={`${idPrefix}-files`}>Files (up to {MAX_FILES}: PDF, Word, PowerPoint, images, ZIP, video)</label>
        <input id={`${idPrefix}-files`} type="file" multiple className="input" accept={FILE_ACCEPT} disabled={room <= 0}
          onChange={(e) => { addFiles(e.target.files); e.target.value = ""; }} />
        <p className="mt-1 text-xs text-ink-500">{LIMIT_TEXT} ZIP files are only downloaded, never opened on the server.</p>
        {value.files.length > 0 && (
          <ul className="mt-2 space-y-1">
            {value.files.map((f, i) => (
              <li key={`${f.name}-${i}`} className="flex items-center gap-2 rounded-lg bg-cream-100 px-2.5 py-1.5 text-sm">
                <span className="min-w-0 flex-1 truncate">{f.name}</span><span className="text-xs text-ink-500">{fmtSize(f.size)}</span>
                <button type="button" className="btn-ghost btn-sm" aria-label={`Remove ${f.name}`} onClick={() => onChange({ ...value, files: value.files.filter((_, j) => j !== i) })}><X className="h-4 w-4" /></button>
              </li>
            ))}
          </ul>
        )}
      </div>
      <div>
        <p className="label">Links (YouTube, Google Drive, Google Docs or any web page)</p>
        <div className="grid gap-2 sm:grid-cols-5">
          <input aria-label="Link address" className="input sm:col-span-3" placeholder="https://…" value={link.url} onChange={(e) => setLink({ ...link, url: e.target.value })}
            onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); addLink(); } }} />
          <input aria-label="Link title (optional)" className="input" placeholder="Title (optional)" maxLength={200} value={link.title} onChange={(e) => setLink({ ...link, title: e.target.value })} />
          <button type="button" className="btn-secondary justify-center" onClick={addLink}><Plus className="h-4 w-4" /> Add link</button>
        </div>
        {value.links.length > 0 && (
          <ul className="mt-2 space-y-1">
            {value.links.map((l, i) => (
              <li key={l.url} className="flex items-center gap-2 rounded-lg bg-cream-100 px-2.5 py-1.5 text-sm">
                <Link2 className="h-4 w-4 shrink-0 text-ink-400" /><span className="min-w-0 flex-1 truncate">{l.title || l.url}</span>
                <button type="button" className="btn-ghost btn-sm" aria-label={`Remove link ${l.title || l.url}`} onClick={() => onChange({ ...value, links: value.links.filter((_, j) => j !== i) })}><X className="h-4 w-4" /></button>
              </li>
            ))}
          </ul>
        )}
      </div>
      {linkError && <p className="text-sm text-[#B42336]" role="alert">{linkError}</p>}
    </div>
  );
}

/** A video attachment played in the page (fetched with the sign-in token, never a public address). */
function VideoPlayer({ assignment, att }) {
  const [src, setSrc] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    let url = "";
    let live = true;
    blobUrl(assignmentService.attachmentUrl(assignment, att))
      .then((u) => { url = u; if (live) setSrc(u); else URL.revokeObjectURL(u); })
      .catch((err) => live && setError(errorMessage(err, "Could not load the video")));
    return () => { live = false; if (url) URL.revokeObjectURL(url); };
  }, [assignment, att]);
  if (error) return <p className="text-sm text-[#B42336]">{error}</p>;
  if (!src) return <p className="text-sm text-ink-500">Loading video…</p>;
  return <video controls preload="metadata" className="mt-2 max-h-80 w-full rounded-lg bg-black" src={src}><track kind="captions" /></video>;
}

/** Files and links of an assignment. Instructors may remove them (onRemoved is called after a removal). */
export function AttachmentList({ assignment, canRemove = false, onRemoved }) {
  const toast = useToast();
  const [playing, setPlaying] = useState(null);
  const [busy, setBusy] = useState(null);
  const items = assignment.attachments || [];
  if (items.length === 0) return null;

  const remove = async (att) => {
    setBusy(att.id);
    try { await assignmentService.removeAttachment(assignment.id, att.id); toast.success("Attachment removed"); onRemoved?.(); }
    catch (err) { toast.error(errorMessage(err)); } finally { setBusy(null); }
  };

  return (
    <ul className="space-y-2">
      {items.map((att) => {
        const Icon = att.kind === "LINK" ? (att.link_type === "YOUTUBE" ? Youtube : Link2) : fileIcon(att.file_name, att.content_type);
        const video = att.kind === "FILE" && VIDEO.test(att.file_name || "");
        return (
          <li key={att.id} className="rounded-xl border border-cream-300 bg-white px-3.5 py-2.5">
            <div className="flex flex-wrap items-center gap-2">
              <Icon className="h-4 w-4 shrink-0 text-brand-700" />
              <span className="min-w-0 flex-1 break-words text-sm font-medium text-ink-900">
                {att.kind === "LINK" ? att.title : att.file_name}
                <span className="ml-2 text-xs font-normal text-ink-500">{att.kind === "LINK" ? LINK_LABEL[att.link_type] : fmtSize(att.size)}</span>
              </span>
              {att.kind === "LINK" ? (
                <a className="btn-secondary btn-sm" href={att.url} target="_blank" rel="noopener noreferrer"><ExternalLink className="h-4 w-4" /> Open</a>
              ) : (
                <>
                  {video && <button type="button" className="btn-secondary btn-sm" onClick={() => setPlaying(playing === att.id ? null : att.id)}><Film className="h-4 w-4" /> {playing === att.id ? "Hide video" : "Play"}</button>}
                  <button type="button" className="btn-secondary btn-sm" onClick={() => assignmentService.downloadAttachmentFile(assignment, att).catch((err) => toast.error(errorMessage(err)))}><Download className="h-4 w-4" /> Download</button>
                </>
              )}
              {canRemove && <button type="button" className="btn-ghost btn-sm text-[#B42336]" disabled={busy === att.id} aria-label={`Remove ${att.file_name || att.title}`} onClick={() => remove(att)}><Trash2 className="h-4 w-4" /></button>}
            </div>
            {video && playing === att.id && <VideoPlayer assignment={assignment} att={att} />}
          </li>
        );
      })}
    </ul>
  );
}
