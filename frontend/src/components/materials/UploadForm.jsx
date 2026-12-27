import { useRef, useState } from "react";
import { Upload } from "lucide-react";
import { useToast } from "../../context/ToastContext";
import { errorMessage } from "../../services/api";
import { materialService } from "../../services/materialService";
import { MAX_MB } from "../../utils/uploadLimits";

const ACCEPT = ".pdf,.docx,.pptx,.txt,.md,.png,.jpg,.jpeg";

export default function UploadForm({ courseId, onUploaded }) {
  const toast = useToast();
  const fileRef = useRef(null);
  const [form, setForm] = useState({ title: "", topic: "", description: "" });
  const [file, setFile] = useState(null);
  const [progress, setProgress] = useState(null);
  const [error, setError] = useState("");

  const submit = async (e) => {
    e.preventDefault();
    if (!courseId) return setError("Select a course first.");
    if (form.title.trim().length < 2) return setError("Title is required.");
    if (!file) return setError("Choose a file to upload.");
    const ext = `.${file.name.split(".").pop().toLowerCase()}`;
    if (!ACCEPT.split(",").includes(ext)) return setError(`File type ${ext} is not allowed.`);
    if (file.size > MAX_MB * 1024 * 1024) return setError(`File exceeds ${MAX_MB} MB.`);
    setError("");
    const fd = new FormData();
    fd.append("course_id", courseId);
    fd.append("title", form.title.trim());
    fd.append("topic", form.topic.trim());
    fd.append("description", form.description.trim());
    fd.append("file", file);
    setProgress(0);
    try {
      await materialService.upload(fd, setProgress);
      toast.success("Material uploaded");
      setForm({ title: "", topic: "", description: "" });
      setFile(null);
      if (fileRef.current) fileRef.current.value = "";
      onUploaded?.();
    } catch (err) {
      setError(errorMessage(err, "Upload failed"));
    } finally {
      setProgress(null);
    }
  };

  return (
    <form onSubmit={submit} className="card space-y-4 p-5" noValidate>
      <h3 className="font-display text-sm font-bold text-ink-900">Upload learning material</h3>
      <div className="grid gap-4 sm:grid-cols-2">
        <div><label className="label">Title</label><input className="input" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="Week 3 – Inheritance" /></div>
        <div><label className="label">Topic</label><input className="input" value={form.topic} onChange={(e) => setForm({ ...form, topic: e.target.value })} placeholder="OOP" /></div>
      </div>
      <div><label className="label">Description</label><textarea className="input" rows={2} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></div>
      <div>
        <label className="label">File</label>
        <input ref={fileRef} type="file" accept={ACCEPT} onChange={(e) => setFile(e.target.files?.[0] || null)}
          className="block w-full text-sm text-ink-500 file:mr-3 file:rounded-xl file:border file:border-brand-200 file:bg-brand-50 file:px-3.5 file:py-2 file:text-sm file:font-semibold file:text-brand-900 hover:file:bg-brand-100" />
        <p className="mt-1 text-xs text-ink-400">PDF, DOCX, PPTX, TXT, MD, PNG or JPG · up to {MAX_MB} MB</p>
      </div>
      {progress !== null && (
        <div className="h-2 overflow-hidden rounded-full bg-[#EFE7DA]"><div className="h-full bg-brand-900 transition-all" style={{ width: `${progress}%` }} /></div>
      )}
      {error && <p className="rounded-xl bg-[#FCE8EA] px-3 py-2 text-sm text-[#B42336]">{error}</p>}
      <button className="btn-primary" disabled={progress !== null}><Upload className="h-4 w-4" /> {progress !== null ? `Uploading ${progress}%` : "Upload"}</button>
    </form>
  );
}
