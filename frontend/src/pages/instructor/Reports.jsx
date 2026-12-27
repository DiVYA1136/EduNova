import { useEffect, useState } from "react";
import { ArrowDown, ArrowUp, Download, FileBarChart, RotateCcw } from "lucide-react";
import EmptyState from "../../components/common/EmptyState";
import ErrorState from "../../components/common/ErrorState";
import Loader from "../../components/common/Loader";
import PageHeader from "../../components/common/PageHeader";
import Pager from "../../components/common/Pager";
import { useToast } from "../../context/ToastContext";
import { useApi } from "../../hooks/useApi";
import { errorMessage } from "../../services/api";
import { courseService } from "../../services/courseService";
import { reportService } from "../../services/reportService";
import { fmtDateTime } from "../../utils/format";
import { DIFFICULTIES, DIFFICULTY_LABELS, QUESTION_TYPES, TYPE_LABELS } from "../../utils/questions";

const PAGE = 25;
const BANDS = [["LOW", "Low (below 50%)"], ["MEDIUM", "Medium (50–74%)"], ["HIGH", "High (75% and above)"], ["NO ATTEMPTS", "No attempts"]];
// Which filters each dataset offers, and the status values it uses.
const DATASETS = {
  students: { label: "Students", filters: ["course", "band", "dates"], dateLabel: "Enrolled" },
  courses: { label: "Courses", filters: ["band", "status", "dates"], status: ["ACTIVE", "INACTIVE"], dateLabel: "Created" },
  assignments: { label: "Assignments", filters: ["course", "status", "dates"], status: ["PUBLISHED", "DRAFT"], dateLabel: "Deadline" },
  assessments: { label: "Assessments", filters: ["course", "difficulty", "status", "band", "dates"], status: ["PUBLISHED", "DRAFT"], mixed: true, dateLabel: "Created" },
  questions: { label: "Questions", filters: ["course", "topic", "type", "difficulty", "status", "dates"], status: ["APPROVED", "DRAFT", "REJECTED"], dateLabel: "Created" },
  results: { label: "Results", filters: ["course", "difficulty", "status", "band", "dates"], status: ["PASSED", "FAILED"], dateLabel: "Graded" },
};
const EMPTY = { search: "", course_id: "", topic: "", question_type: "", difficulty: "", status: "", band: "", date_from: "", date_to: "" };

function cell(v, kind) {
  if (v === null || v === undefined || v === "") return <span className="text-ink-400">—</span>;
  if (kind === "date") return fmtDateTime(v);
  return String(v);
}

export default function Reports() {
  const toast = useToast();
  const courses = useApi(courseService.list);
  const [dataset, setDataset] = useState("students");
  const [f, setF] = useState(EMPTY);
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState({ key: "", order: "asc" });
  const [offset, setOffset] = useState(0);
  const [exporting, setExporting] = useState("");

  useEffect(() => {                       // search after typing stops
    const t = setTimeout(() => { setF((x) => ({ ...x, search })); setOffset(0); }, 350);
    return () => clearTimeout(t);
  }, [search]);

  const params = { ...f, sort: sort.key, order: sort.order, offset, limit: PAGE };
  const report = useApi(() => reportService.get(dataset, params), [dataset, JSON.stringify(params)]);
  const meta = DATASETS[dataset];
  const has = (k) => meta.filters.includes(k);
  const set = (k, v) => { setF({ ...f, [k]: v }); setOffset(0); };

  const pickDataset = (d) => { setDataset(d); setF(EMPTY); setSearch(""); setSort({ key: "", order: "asc" }); setOffset(0); };
  const reset = () => { setF(EMPTY); setSearch(""); setSort({ key: "", order: "asc" }); setOffset(0); };
  const toggleSort = (key) => { setSort((s) => (s.key === key ? { key, order: s.order === "asc" ? "desc" : "asc" } : { key, order: "asc" })); setOffset(0); };
  const download = async (format) => {
    setExporting(format);
    try { await reportService.export(dataset, params, format); }
    catch (err) { toast.error(errorMessage(err, "Export failed")); } finally { setExporting(""); }
  };

  if (courses.loading) return <Loader />;
  if (courses.error) return <ErrorState message={courses.error} onRetry={courses.reload} />;
  const data = report.data;
  const filtered = Object.values(f).some(Boolean) || sort.key;

  return (
    <>
      <PageHeader title="Reports" subtitle="Search, filter and sort your course data, then export exactly what you see as CSV, Excel or PDF."
        actions={<div className="flex flex-wrap gap-2">
          {[["csv", "CSV"], ["xlsx", "Excel"], ["pdf", "PDF"]].map(([fmt, label]) => (
            <button key={fmt} className="btn-secondary" disabled={!!exporting || !data?.total} onClick={() => download(fmt)}>
              <Download className="h-4 w-4" /> {exporting === fmt ? "Preparing…" : label}</button>
          ))}
        </div>} />

      <div className="mb-4 flex flex-wrap gap-2" role="tablist" aria-label="Report">
        {Object.entries(DATASETS).map(([key, d]) => (
          <button key={key} role="tab" aria-selected={dataset === key} onClick={() => pickDataset(key)}
            className={dataset === key ? "btn-primary btn-sm" : "btn-secondary btn-sm"}>{d.label}</button>
        ))}
      </div>

      <div className="card mb-4 grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="sm:col-span-2"><label className="label" htmlFor="r-search">Search</label>
          <input id="r-search" type="search" className="input" placeholder="Name, title, topic…" value={search} onChange={(e) => setSearch(e.target.value)} /></div>
        {has("course") && <div><label className="label" htmlFor="r-course">Course</label>
          <select id="r-course" className="input" value={f.course_id} onChange={(e) => set("course_id", e.target.value)}>
            <option value="">All my courses</option>{(courses.data || []).map((c) => <option key={c.id} value={c.id}>{c.code} · {c.title}</option>)}
          </select></div>}
        {has("topic") && <div><label className="label" htmlFor="r-topic">Topic</label>
          <input id="r-topic" className="input" placeholder="Exact topic" value={f.topic} onChange={(e) => set("topic", e.target.value)} /></div>}
        {has("type") && <div><label className="label" htmlFor="r-type">Type</label>
          <select id="r-type" className="input" value={f.question_type} onChange={(e) => set("question_type", e.target.value)}>
            <option value="">All types</option>{QUESTION_TYPES.map((t) => <option key={t} value={t}>{TYPE_LABELS[t]}</option>)}
          </select></div>}
        {has("difficulty") && <div><label className="label" htmlFor="r-diff">Difficulty</label>
          <select id="r-diff" className="input" value={f.difficulty} onChange={(e) => set("difficulty", e.target.value)}>
            <option value="">Any difficulty</option>{DIFFICULTIES.map((d) => <option key={d} value={d}>{DIFFICULTY_LABELS[d]}</option>)}
            {meta.mixed && <option value="MIXED">Mixed</option>}
          </select></div>}
        {has("status") && <div><label className="label" htmlFor="r-status">Status</label>
          <select id="r-status" className="input" value={f.status} onChange={(e) => set("status", e.target.value)}>
            <option value="">Any status</option>{meta.status.map((s) => <option key={s} value={s}>{s.charAt(0) + s.slice(1).toLowerCase()}</option>)}
          </select></div>}
        {has("band") && <div><label className="label" htmlFor="r-band">Performance</label>
          <select id="r-band" className="input" value={f.band} onChange={(e) => set("band", e.target.value)}>
            <option value="">Any performance</option>{BANDS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select></div>}
        {has("dates") && <>
          <div><label className="label" htmlFor="r-from">{meta.dateLabel} from</label>
            <input id="r-from" type="date" className="input" value={f.date_from} onChange={(e) => set("date_from", e.target.value)} /></div>
          <div><label className="label" htmlFor="r-to">{meta.dateLabel} to</label>
            <input id="r-to" type="date" className="input" value={f.date_to} min={f.date_from || undefined} onChange={(e) => set("date_to", e.target.value)} /></div>
        </>}
        <div className="flex items-end"><button className="btn-ghost" disabled={!filtered && !search} onClick={reset}><RotateCcw className="h-4 w-4" /> Clear filters</button></div>
      </div>

      {report.loading && !data ? <Loader /> : report.error ? <ErrorState message={report.error} onRetry={report.reload} /> :
        !data || data.total === 0 ? (
          <EmptyState icon={FileBarChart} title="Nothing to show" message={filtered || search ? "No rows match these filters. Clear them or try another search." : "There is no data for this report yet."} />
        ) : (
          <>
            <p className="mb-2 text-sm text-ink-500">{data.total} row{data.total === 1 ? "" : "s"}. Click a column heading to sort.</p>
            <div className="card overflow-x-auto">
              <table className="min-w-full divide-y divide-cream-300 text-sm">
                <thead className="table-head"><tr>
                  {data.columns.map((c) => (
                    <th key={c.key} className="table-th whitespace-nowrap" aria-sort={sort.key === c.key ? (sort.order === "asc" ? "ascending" : "descending") : "none"}>
                      <button className="inline-flex items-center gap-1 hover:text-ink-900" onClick={() => toggleSort(c.key)}>
                        {c.label}{sort.key === c.key && (sort.order === "asc" ? <ArrowUp className="h-3 w-3" /> : <ArrowDown className="h-3 w-3" />)}
                      </button>
                    </th>
                  ))}
                </tr></thead>
                <tbody className="divide-y divide-cream-200">
                  {data.rows.map((r, i) => (
                    <tr key={i} className="hover:bg-cream-50/70">{data.columns.map((c) => (
                      <td key={c.key} className={`table-td ${c.key === "text" ? "min-w-[16rem] max-w-md" : c.kind === "number" ? "text-right tabular-nums" : ""}`}>{cell(r[c.key], c.kind)}</td>
                    ))}</tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pager offset={offset} limit={PAGE} total={data.total} onChange={setOffset} />
          </>
        )}
    </>
  );
}
