import Modal from "../common/Modal";
import QuestionEditor from "../assessments/QuestionEditor";

/** Create (question === "new") or edit a question in a dialog. onSave(payload) must throw an Error on failure. */
export default function QuestionEditDialog({ question, onSave, onClose }) {
  const isNew = question === "new";
  return (
    <Modal open={!!question} title={isNew ? "Write a question" : `Edit question #${question?.id ?? ""}`} onClose={onClose} size="lg"
      footer={<>
        <button type="button" className="btn-secondary" onClick={onClose}>Cancel</button>
        <button type="submit" form="question-edit-form" className="btn-primary">{isNew ? "Save question" : "Save changes"}</button>
      </>}>
      {question && (
        <QuestionEditor key={isNew ? "new" : question.id} formId="question-edit-form" initial={isNew ? undefined : question}
          lockType={!isNew} onSubmit={onSave} />
      )}
    </Modal>
  );
}
