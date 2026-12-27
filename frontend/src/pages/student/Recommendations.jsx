import { useState } from "react";
import { Link } from "react-router-dom";
import { CheckCircle2, Download, Lightbulb } from "lucide-react";
import EmptyState from "../../components/common/EmptyState";
import ErrorState from "../../components/common/ErrorState";
import Loader from "../../components/common/Loader";
import PageHeader from "../../components/common/PageHeader";
import { useToast } from "../../context/ToastContext";
import { useApi } from "../../hooks/useApi";
import { errorMessage } from "../../services/api";
import { analyticsService } from "../../services/analyticsService";
import { materialService } from "../../services/materialService";
import { fmtDate, fmtPct } from "../../utils/format";

export default function Recommendations() {
  const toast = useToast();
  const { data, loading, error, reload } = useApi(analyticsService.recommendations);
  const [busy, setBusy] = useState(null);
  if (loading) return <Loader />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  const download = async (m) => {
    setBusy(m.id);
    try { await materialService.download({ id: m.id, original_filename: `${m.title}.pdf` }); } catch (e) { toast.error(errorMessage(e)); } finally { setBusy(null); }
  };
  return (
    <>
      <PageHeader title="Personalized recommendations" subtitle="Generated from your latest attempt on each assessment, for every topic where you scored below 50%." />
      {data.length === 0 ? (
        <EmptyState icon={CheckCircle2} title="No weak topics right now" message="You are at or above 50% in every topic you have been assessed on. Keep it up!" />
      ) : (
        <div className="space-y-4">
          {data.map((r) => (
            <article key={r.id} className="card overflow-hidden">
              <div className="flex flex-col gap-2 border-b border-[#E8D6B8] bg-[#FDF5E8] px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
                <div className="flex items-center gap-3">
                  <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#FAF0E1] text-[#8C5319] ring-1 ring-[#E8D6B8]"><Lightbulb className="h-5 w-5" /></div>
                  <div><h3 className="font-display font-bold text-ink-900">{r.topic}</h3><p className="text-xs text-ink-500">{r.course_title} · updated {fmtDate(r.created_at)}</p></div>
                </div>
                <span className="self-start rounded-full bg-[#FCE8EA] px-3 py-1 text-sm font-semibold text-[#B42336] ring-1 ring-[#F5C6CB] sm:self-center">{fmtPct(r.score_percentage)}</span>
              </div>
              <div className="space-y-4 px-5 py-4">
                <p className="text-sm text-ink-700">{r.message}</p>
                <ul className="space-y-1.5">
                  {r.study_points.map((p, i) => <li key={i} className="flex gap-2 text-sm text-ink-700"><span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-brand-700" />{p}</li>)}
                </ul>
                {r.materials.length > 0 && (
                  <div>
                    <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-ink-500">Relevant course material</p>
                    <div className="flex flex-wrap gap-2">
                      {r.materials.map((m) => <button key={m.id} className="btn-secondary btn-sm" onClick={() => download(m)} disabled={busy === m.id}><Download className="h-3.5 w-3.5" /> {m.title}</button>)}
                    </div>
                  </div>
                )}
                <div className="flex gap-2">
                  <Link to={`/student/courses/${r.course_id}`} className="btn-ghost btn-sm text-brand-700">Open course</Link>
                  <Link to="/student/assessments" className="btn-ghost btn-sm text-brand-700">Practice assessments</Link>
                </div>
              </div>
            </article>
          ))}
        </div>
      )}
    </>
  );
}
