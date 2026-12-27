import { useEffect, useMemo, useState } from "react";
import { BookOpen, Library, Plus } from "lucide-react";
import ConfirmDialog from "../../components/common/ConfirmDialog";
import EmptyState from "../../components/common/EmptyState";
import ErrorState from "../../components/common/ErrorState";
import Loader from "../../components/common/Loader";
import PageHeader from "../../components/common/PageHeader";
import Pager from "../../components/common/Pager";
import CourseSelect from "../../components/courses/CourseSelect";
import QuestionEditDialog from "../../components/questions/QuestionEditDialog";
import QuestionHistoryDialog from "../../components/questions/QuestionHistoryDialog";
import QuestionPreview from "../../components/questions/QuestionPreview";
import { useToast } from "../../context/ToastContext";
import { useApi } from "../../hooks/useApi";
import { useCourseParam } from "../../hooks/useCourseParam";
import { errorMessage } from "../../services/api";
import { courseService } from "../../services/courseService";
import { questionService } from "../../services/questionService";
import { DIFFICULTIES, DIFFICULTY_LABELS, QUESTION_TYPES, SOURCE_LABELS, TYPE_LABELS } from "../../utils/questions";

const PAGE = 20;
const RANK = { EASY: 0, MEDIUM: 1, HARD: 2 };
const SORTS = {
  topic: ["Topic", (a, b) => a.topic.localeCompare(b.topic) || a.id - b.id],
  newest: ["Newest first", (a, b) => b.id - a.id],
  oldest: ["Oldest first", (a, b) => a.id - b.id],
  difficulty: ["Difficulty (Basic → Hard)", (a, b) => RANK[a.difficulty] - RANK[b.difficulty] || a.id - b.id],
  marks: ["Marks (high → low)", (a, b) => (b.marks ?? 1) - (a.marks ?? 1) || a.id - b.id],
};

export default function QuestionBank() {
  const toast = useToast();
  const courses = useApi(courseService.list);
  const [courseId, setCourseId] = useCourseParam(courses.data);
  const [f, setF] = useState({ status: "APPROVED", question_type: "", difficulty: "", source: "", search: "" });
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState("topic");
  const [page, setPage] = useState(1);
  const list = useApi(() => (courseId ? questionService.list(courseId, f) : Promise.resolve([])), [courseId, JSON.stringify(f)]);
  const [editing, setEditing] = useState(null);
  const [history, setHistory] = useState(null);
  const [deleting, setDeleting] = useState(null);

  // search as you type, without a request per key press
  useEffect(() => {
    const t = setTimeout(() => setF((cur) => (cur.search === search ? cur : { ...cur, search })), 350);
    return () => clearTimeout(t);
  }, [search]);
  useEffect(() => setPage(1), [courseId, f, sort]);

  const sorted = useMemo(() => [...(list.data || [])].sort(SORTS[sort][1]), [list.data, sort]);
  const shown = sorted.slice((page - 1) * PAGE, page * PAGE);
  const setFilter = (patch) => setF((cur) => ({ ...cur, ...patch }));
  const filtered = f.question_type || f.difficulty || f.source || f.search || f.status !== "APPROVED";

  const save = async (payload) => {
    try {
      if (editing === "new") await questionService.create({ ...payload, course_id: courseId });
      else await questionService.update(editing.id, payload);
    } catch (e) { throw new Error(errorMessage(e)); }
    toast.success(editing === "new" ? "Question added to the bank (approved)" : "Question updated");
    setEditing(null);
    list.reload({ silent: true });
  };

  if (courses.loading) return <Loader />;
  if (courses.error) return <ErrorState message={courses.error} onRetry={courses.reload} />;
  if (!courses.data.length) return <EmptyState icon={BookOpen} title="No courses assigned" />;
  return (
    <>
      <PageHeader title="Question bank" subtitle="Every question of the course. Approved questions can be used in assessments."
        actions={<button className="btn-primary" disabled={!courseId} onClick={() => setEditing("new")}><Plus className="h-4 w-4" /> Write a question</button>} />
      <div className="card mb-4 grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-6">
        <div className="sm:col-span-2"><CourseSelect courses={courses.data} value={courseId} onChange={setCourseId} /></div>
        <div className="sm:col-span-2 lg:col-span-4"><label className="label" htmlFor="qb-search">Search</label>
          <input id="qb-search" className="input" type="search" placeholder="Question text or topic" value={search} maxLength={200}
            onChange={(e) => setSearch(e.target.value)} /></div>
        <div><label className="label" htmlFor="qb-status">Status</label>
          <select id="qb-status" className="input" value={f.status} onChange={(e) => setFilter({ status: e.target.value })}>
            <option value="">All</option><option value="APPROVED">Approved</option><option value="DRAFT">Draft</option><option value="REJECTED">Rejected</option>
          </select></div>
        <div><label className="label" htmlFor="qb-type">Type</label>
          <select id="qb-type" className="input" value={f.question_type} onChange={(e) => setFilter({ question_type: e.target.value })}>
            <option value="">All types</option>{QUESTION_TYPES.map((t) => <option key={t} value={t}>{TYPE_LABELS[t]}</option>)}
          </select></div>
        <div><label className="label" htmlFor="qb-diff">Difficulty</label>
          <select id="qb-diff" className="input" value={f.difficulty} onChange={(e) => setFilter({ difficulty: e.target.value })}>
            <option value="">All levels</option>{DIFFICULTIES.map((d) => <option key={d} value={d}>{DIFFICULTY_LABELS[d]}</option>)}
          </select></div>
        <div><label className="label" htmlFor="qb-source">Source</label>
          <select id="qb-source" className="input" value={f.source} onChange={(e) => setFilter({ source: e.target.value })}>
            <option value="">All sources</option>{Object.entries(SOURCE_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select></div>
        <div><label className="label" htmlFor="qb-sort">Sort by</label>
          <select id="qb-sort" className="input" value={sort} onChange={(e) => setSort(e.target.value)}>
            {Object.entries(SORTS).map(([k, [label]]) => <option key={k} value={k}>{label}</option>)}
          </select></div>
        <div className="flex items-end">
          <button className="btn-ghost btn-sm" disabled={!filtered} onClick={() => { setSearch(""); setF({ status: "APPROVED", question_type: "", difficulty: "", source: "", search: "" }); }}>Clear filters</button>
        </div>
      </div>
      {list.loading ? <Loader /> : list.error ? <ErrorState message={list.error} onRetry={list.reload} /> : !sorted.length ? (
        <EmptyState icon={Library} title={filtered ? "No questions match these filters" : "No approved questions yet"}
          message={filtered ? "Change or clear the filters." : "Write a question, or generate some and approve them on the Question Review page."} />
      ) : (
        <>
          <p className="mb-2 text-sm text-ink-500">{sorted.length} question{sorted.length === 1 ? "" : "s"}</p>
          <div className="space-y-3">
            {shown.map((q, i) => (
              <QuestionPreview key={q.id} q={q} index={(page - 1) * PAGE + i + 1}>
                {!q.in_published_assessment && <button className="btn-secondary btn-sm" onClick={() => setEditing(q)}>Edit</button>}
                <button className="btn-ghost btn-sm" onClick={() => setHistory(q)}>History</button>
                {!q.in_published_assessment && <button className="btn-ghost btn-sm text-[#B42336]" onClick={() => setDeleting(q)}>Delete</button>}
              </QuestionPreview>
            ))}
          </div>
          <Pager offset={(page - 1) * PAGE} limit={PAGE} total={sorted.length} onChange={(off) => setPage(off / PAGE + 1)} />
        </>
      )}
      <QuestionEditDialog question={editing} onSave={save} onClose={() => setEditing(null)} />
      <QuestionHistoryDialog question={history} onClose={() => setHistory(null)} />
      <ConfirmDialog open={!!deleting} danger title="Delete question" confirmLabel="Delete"
        message={`Delete this question permanently? “${deleting?.text?.slice(0, 80) ?? ""}”`}
        onClose={() => setDeleting(null)}
        onConfirm={async () => {
          try { await questionService.remove(deleting.id); toast.success("Question deleted"); list.reload({ silent: true }); }
          catch (e) { toast.error(errorMessage(e)); }
        }} />
    </>
  );
}
