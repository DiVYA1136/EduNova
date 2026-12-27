import Loader from "../common/Loader";
import Modal from "../common/Modal";
import { useApi } from "../../hooks/useApi";
import { questionService } from "../../services/questionService";
import { fmtDateTime } from "../../utils/format";

/** The review trail of one question (generated, edited, approved, rejected, regenerated). */
export default function QuestionHistoryDialog({ question, onClose }) {
  const h = useApi(() => (question ? questionService.history(question.id) : Promise.resolve([])), [question?.id]);
  return (
    <Modal open={!!question} title={`History of question #${question?.id ?? ""}`} onClose={onClose} size="md">
      {h.loading ? <Loader /> : h.error ? <p className="text-sm text-[#B42336]">{h.error}</p> : !h.data?.length ? (
        <p className="text-sm text-ink-500">No history recorded for this question yet (it was created before history was kept).</p>
      ) : (
        <ol className="space-y-3">
          {h.data.map((e, i) => (
            <li key={i} className="border-l-2 border-brand-200 pl-3 text-sm">
              <p className="font-medium text-ink-900">{e.description.replace(/ #\d+$/, "")}</p>
              <p className="text-xs text-ink-500">{e.actor_name || "System"} · {fmtDateTime(e.created_at)}</p>
              {e.details?.reason && <p className="mt-1 text-xs text-ink-700">Reason: {e.details.reason}</p>}
              {e.details?.previous_text && <p className="mt-1 text-xs text-ink-700">Replaced: “{e.details.previous_text}”</p>}
            </li>
          ))}
        </ol>
      )}
    </Modal>
  );
}
